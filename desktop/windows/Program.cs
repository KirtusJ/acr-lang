using System;
using System.Collections.Generic;
using System.IO;
using System.Globalization;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using System.Runtime.InteropServices;

namespace Emperor.Desktop {
    internal static class Program {
        [DllImport("user32.dll")]static extern bool SetProcessDPIAware();
        internal static object Bind(Field f,string[] args,bool gui) {
            var val=args[0];
            if(String.IsNullOrWhiteSpace(val))throw new ArgumentException("Enter "+f.label+".");
            switch(f.type) {
                case "number": {
                    long n;
                    if(!long.TryParse(val,NumberStyles.None,CultureInfo.InvariantCulture,out n)||n<f.min||n>f.max)
                        throw new ArgumentException(f.label+" must be an integer from "+f.min+" to "+f.max+".");
                    return n;
                }
                case "range":
                case "text":
                    if(val.Length>8192||val.IndexOfAny(new[]{'\r','\n','\0'})>=0)throw new ArgumentException("Use one line of text.");
                    return val;
                case "textIn":if(gui)return val;goto case "pdfIn";
                case "pdfIn":
                case "imageIn":return new Permit(val,f.type);
                case "pdfList":
                    if(args.Length>128)throw new ArgumentException("Choose at most 128 files.");
                    return Array.ConvertAll(args,s=>new Permit(s,"pdfIn"));
                case "folderIn":
                case "folderOut":
                    if(!Directory.Exists(val))throw new IOException("Choose an existing folder.");
                    return new Permit(val,f.type);
                case "pdfOut":
                case "txtOut":
                case "pngOut":
                    return new Permit(Files.Fresh(val,"."+f.type.Substring(0,3)),f.type);
                default:throw new ArgumentException("Unknown field binding.");
            }
        }
        static string Usage(ActionSpec a) {
            string s=a.id;
            foreach(var f in a.fields)s+=" <"+f.id+(f.type=="pdfList"?"...":"")+">";
            return s;
        }
        static void Help(Spec app) {
            Console.WriteLine(app.name+"  "+app.version+"     "+app.tagline);
            Console.WriteLine("  view [file.pdf]     Open the desktop window");
            foreach(var a in app.actions)if(a.cli)Console.WriteLine("  "+Usage(a).PadRight(53)+"  "+a.hint);
            Console.WriteLine("Pages start at 1. Ranges support all, current, 1,3-5 and 4-2.");
            Console.WriteLine("Use a UTF-8 text file for create. Output files must be new.");
        }
        internal static string Json(object v){return new JavaScriptSerializer{MaxJsonLength=16000000}.Serialize(v);}
        [STAThread]
        static int Main(string[] args) {
#if WINDOW
            bool gui=true;
#else
            bool gui=args.Length==0||args[0]=="view"||args[0].EndsWith(".pdf",StringComparison.OrdinalIgnoreCase);
#endif
            try {
                if(gui){SetProcessDPIAware();Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);}
                else Console.OutputEncoding=new UTF8Encoding(false);
                using(var m=new Machine(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"app"))){
                    if(!gui&&(args[0]=="--help"||args[0]=="-h"||args[0]=="help")){Help(m.App);return 0;}
                    Pdf.Init();
                    try {
                        using(var s=new Session(m,gui)) {
                            if(gui){
                                int start=args.Length>0&&args[0]=="view"?1:0;
                                if(args.Length>start+1)throw new ArgumentException("Open one file at a time.");
                                using(var win=new Workspace(s,args.Length>start?args[start]:null))Application.Run(win);
                                return 0;
                            }
                            var a=m.App.Find(args[0]);
                            if(!a.cli)throw new ArgumentException("This command needs a window.");
                            var input=new Dictionary<int,object>();
                            int i=1;
                            foreach(var f in a.fields){
                                int n=f.type=="pdfList"?args.Length-a.fields.Length:1;
                                if(n<1||i+n>args.Length)throw new ArgumentException("Usage  "+Usage(a));
                                input.Add(f.index,Bind(f,new ArraySegment<string>(args,i,n).ToArrayCompat(),false));
                                i+=n;
                            }
                            if(i!=args.Length)throw new ArgumentException("Usage  "+Usage(a));
                            Console.WriteLine(Json(s.Run(a,input)));
                            return 0;
                        }
                    } finally {Pdf.Shutdown();}
                }
            }catch(Exception ex){
                if(gui)MessageBox.Show(ex.Message,"Emperor Desktop",MessageBoxButtons.OK,MessageBoxIcon.Error);
                else Console.Error.WriteLine(Json(new{error=ex.Message}));
                return 1;
            }
        }
        static string[] ToArrayCompat(this ArraySegment<string> s) {
            var result=new string[s.Count];Array.Copy(s.Array,s.Offset,result,0,s.Count);return result;
        }
    }
}
