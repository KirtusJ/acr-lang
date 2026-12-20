using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Windows.Forms;
using System.Reflection;
using System.Drawing.Imaging;
using System.Diagnostics;

namespace Emperor.Desktop {
    internal static class Interaction {
        static int checks;
        static void Check(bool ok,string name) {
            if(!ok)throw new Exception(name);
            checks++;
        }
        static byte[] Snap(Workspace win,string dest) {
            Application.DoEvents();win.Refresh();
            using(var b=new Bitmap(win.ClientSize.Width,win.ClientSize.Height)){
                using(var g=win.CreateGraphics())b.SetResolution(g.DpiX,g.DpiY);
                var r=typeof(Workspace).GetMethod("OnPaint",BindingFlags.NonPublic|BindingFlags.Instance);
                using(var g=Graphics.FromImage(b)){
                    g.Clear(win.BackColor);
                    r.Invoke(win,new object[]{new PaintEventArgs(g,win.ClientRectangle)});
                }
                if(dest!=null)b.Save(dest,ImageFormat.Png);
                using(var m=new MemoryStream()){b.Save(m,ImageFormat.Png);return m.ToArray();}
            }
        }
        static void Click(Workspace w,string action,int page=0){
            Snap(w,null);
            var opt=BindingFlags.Instance|BindingFlags.NonPublic|BindingFlags.Public;
            var t=w.GetType();
            var list=(System.Collections.IEnumerable)t.GetField("buttons",opt).GetValue(w);
            float scale=(float)t.GetField("scale",opt).GetValue(w);
            foreach(var b in list) {
                var cls=b.GetType();
                if((string)cls.GetField("id",opt).GetValue(b)!=action || (int)cls.GetField("page",opt).GetValue(b)!=page)continue;
                var r=(Rectangle)cls.GetField("r",opt).GetValue(b);
                t.GetMethod("OnMouseDown",opt).Invoke(w,new object[]{new MouseEventArgs(MouseButtons.Left,1,
                    (int)((r.X+r.Width/2)*scale),(int)((r.Y+r.Height/2)*scale),0)});
                Application.DoEvents();w.Refresh();return;
            }
            throw new Exception("Missing button "+action);
        }
        [STAThread]
        public static void Main(string[] args){
            if(args.Length!=1||Directory.Exists(args[0]))throw new ArgumentException("Provide a fresh result folder.");
            string folder=Path.GetFullPath(args[0]);Directory.CreateDirectory(folder);
            Application.EnableVisualStyles();
            Pdf.Init();
            try{
                using(var m=new Machine(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"app")))
                using(var s=new Session(m,true))
                using(var w=new Workspace(s,null)) {
                    w.StartPosition=FormStartPosition.Manual;w.Location=new Point(-15000,-15000);
                    w.ShowInTaskbar=false;w.Show();
                    w.ClientSize=new Size(1845,1200);
                    var picture=Snap(w,Path.Combine(folder,"workspace.png"));
                    Check(s.Count==3&&s.Current==0&&!s.Changed,"initial");
                    Check(s.View.Text(0).Contains("Coastal Atlas"),"title");
                    Click(w,"next");Check(s.Current==1,"next");
                    Click(w,"prev");Check(s.Current==0,"prev");
                    Click(w,"page",2);Check(s.Current==1,"thumb");
                    Click(w,"out");Check(s.Zoom==50,"zoom out fit");
                    Click(w,"in");Check(s.Zoom==75,"zoom in");
                    Click(w,"fit");Check(s.Zoom==0,"fit");
                    var original=s.Pool[s.State[1]];
                    Func<string,Dictionary<int,object>,Dictionary<string,object>> run=(name,input)=>w.Execute(m.App.Find(name),input);
                    var rotation=new Dictionary<int,object>{{11,"current"},{12,90L}};
                    run("rotate",rotation);
                    Check(s.View.Rotation(1)==1&&s.Changed,"rotate");
                    Snap(w,Path.Combine(folder,"rotated.png"));
                    Click(w,"undo");Check(s.View.Rotation(1)==0&&s.Pool[s.State[1]]==original,"snapshot");
                    Click(w,"redo");Check(s.View.Rotation(1)==1,"redo");
                    var current=s.State[1];
                    bool failed=false;try{run("delete",new Dictionary<int,object>{{11,"all"}});}catch(ArgumentException){failed=true;}
                    Check(failed&&s.State[1]==current&&s.Count==3&&s.View.Rotation(1)==1,"discard");
                    run("move",new Dictionary<int,object>{{11,3L},{12,1L}});
                    Check(s.View.Text(0).Contains("Harbor Lights"),"move");
                    run("delete",new Dictionary<int,object>{{11,"1,3"}});Check(s.Count==1&&s.Current==0,"clamp");
                    Click(w,"undo");Check(s.Count==3,"undo delete");
                    run("select",new Dictionary<int,object>{{11,"3,2,1,1"}});
                    Check(s.Count==4&&s.State[6]==0,"new branch");
                    run("find",new Dictionary<int,object>{{11,"Harbor"}});
                    Check(s.Current==2,"find");
                    for(int i=0;i<6;i++)run("rotate",rotation);
                    Check(s.State[5]==4,"bounded history");
                    for(int i=0;i<4;i++)run("undo",new Dictionary<int,object>());
                    Check(s.State[5]==0&&s.State[6]==4,"undo limit");
                    w.ClientSize=new Size(1229,837);
                    Snap(w,Path.Combine(folder,"compact.png"));
                    string path=Path.Combine(folder,"roundtrip.pdf");
                    run("save",new Dictionary<int,object>{{10,new Permit(path,"pdfOut")}});
                    Check(!s.Changed,"save");
                    using(var disk=Pdf.Open(File.ReadAllBytes(path)))Check(disk.Count==4&&disk.Text(2).Contains("Harbor"),"reopen");
                    run("create",new Dictionary<int,object>{{11,"A typed paragraph.\nA second line."},{12,"Dispatches"}});
                    Check(s.Count==1&&s.View.Text(0).Contains("typed")&&s.State[5]==0,"create");
                    run("open",new Dictionary<int,object>{{9,new Permit(path,"pdfIn")}});
                    Check(s.Count==4&&!s.Changed&&s.Current==0&&s.State[5]==0,"open reset");
                    w.Close();
                    Console.WriteLine("GUI checks {0}, screenshot {1} bytes",checks,picture.Length);
                }
            }finally{Pdf.Shutdown();}
        }
    }
}
