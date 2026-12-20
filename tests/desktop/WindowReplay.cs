using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.Globalization;
using System.Collections.Generic;
using System.Windows.Forms;
using System.IO;
using System.Security.Cryptography;
using System.Runtime.InteropServices;
using System.Reflection;

namespace Emperor.Desktop {
    // The same driver compiles against the synchronous and queued renderers.
    internal static class WindowReplay {
        static string Digest(Bitmap b){
            var data=b.LockBits(new Rectangle(0,0,b.Width,b.Height),ImageLockMode.ReadOnly,PixelFormat.Format32bppArgb);
            try {
                byte[] rows=new byte[checked(b.Width*4*b.Height)];
                for(int i=0;i<b.Height;i++)Marshal.Copy(IntPtr.Add(data.Scan0,i*data.Stride),rows,4*b.Width*i,b.Width*4);
                using(var sha=SHA256.Create())return BitConverter.ToString(sha.ComputeHash(rows)).Replace("-","");
            }finally{b.UnlockBits(data);}
        }
        static object Field(Workspace w,string name){
            return typeof(Workspace).GetField(name,BindingFlags.NonPublic|BindingFlags.Instance).GetValue(w);
        }
        // Compare source pixels and the surrounding window separately. The
        // legacy GDI+ interpolation can blend page edges into adjacent pixels.
        static string Proof(Workspace w,Bitmap frame){
            float scale=(float)Field(w,"scale");
            int W=(int)Field(w,"W"),H=(int)Field(w,"H"),left=(int)Field(w,"left"),right=(int)Field(w,"right");
#if BEFORE
            Bitmap page=(Bitmap)Field(w,"art");
            int ww=(int)Field(w,"seenWidth"),hh=(int)Field(w,"seenHeight");
#else
            Bitmap page=w.Presented.Image;
            int ww=w.Presented.Width,hh=w.Presented.Height;
#endif
            int x=left+Math.Max((W-left-right-ww)/2,25),y=68+Math.Max((H-68-46-hh)/2,23);
            var rect=new Rectangle((int)Math.Round(x*(double)scale),(int)Math.Round(y*(double)scale),page.Width,page.Height);
            string source=Digest(page),whole=Digest(frame);
#if !BEFORE
            if(w.PagePixels!=rect)throw new Exception("geometry changed");
            using(var crop=frame.Clone(rect,PixelFormat.Format32bppArgb))
                if(Digest(crop)!=source)throw new Exception("page resampled");
#endif
            using(var g=Graphics.FromImage(frame))g.FillRectangle(Brushes.Black,Rectangle.Inflate(rect,2,2));
            return String.Format(CultureInfo.InvariantCulture,"{0},{1},{2},{3},{4},{5},{6},{7}",
                scale,rect.X,rect.Y,rect.Width,rect.Height,source,Digest(frame),whole);
        }
        static string mode;
        static void Play(Workspace w,Session s){
            w.StartPosition=FormStartPosition.Manual;w.Location=new Point(-15000,-15000);
            w.ShowInTaskbar=false;w.Show();
            w.ClientSize=new Size(1080,740);
            Application.DoEvents();
            if(s.Count<6)throw new InvalidDataException("Choose a document of at least six pages.");
            var action=s.Machine.App.Find("page");
            int[] first={2,3,4,5,6,1},repeat={2,1,2,1,2,1,2,1,2,1,2,1};
            using(var b=Frames.Create(w)){
                Frames.Draw(w,b);Frames.Settle(w,b);
                Console.WriteLine("mode,trace,turn,page,first_paint_ticks,settled_ticks,frequency,width,height,scale,x,y,w,h,raster,exterior,bgra");
                foreach(string kind in new[]{"visit","repeat","burst"}){
                    var path=kind=="visit"?first:repeat;
                    for(int i=0;i<path.Length;i++){
                        var input=new Dictionary<int,object>{{11,(long)path[i]}};
                        long t0=Stopwatch.GetTimestamp();
                        if(kind=="burst"){
                            // Ten rapid requests followed by the requested page.
                            // Coalescing happens before painting in all three modes.
                            for(int j=0;j<10;j++)w.Execute(action,new Dictionary<int,object>{{11,3L+j%4}});
                        }
                        w.Execute(action,input);
                        Frames.Draw(w,b);
                        long t1=Stopwatch.GetTimestamp();
                        Frames.Settle(w,b);
                        long t2=Stopwatch.GetTimestamp();
                        if(s.Current!=path[i]-1||s.Zoom!=0)throw new Exception("unexpected page or zoom");
                        Console.WriteLine(String.Format(CultureInfo.InvariantCulture,"{0},{1},{2},{3},{4},{5},{6},{7},{8},{9}",
                            mode,kind,i,path[i],t1-t0,t2-t0,Stopwatch.Frequency,b.Width,b.Height,Proof(w,b)));
                        Application.DoEvents();
                    }
                }
            }
            w.Close();
        }
        [STAThread]
        public static int Main(string[] args){
            try {
                if(args.Length!=2||!File.Exists(args[1]))throw new ArgumentException("mode and trusted input required");
                mode=args[0];
                Application.EnableVisualStyles();
                Pdf.Init();
                try{
                    using(var m=new Machine(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"app")))
                    using(var s=new Session(m,true)){
#if BEFORE
                        if(mode!="legacy")throw new ArgumentException("Expected legacy mode");
#else
                        if(mode!="core"&&mode!="native")throw new ArgumentException("Expected core or native mode");
                        s.UseNative=mode=="native";
#endif
                        using(var w=new Workspace(s,Path.GetFullPath(args[1])))Play(w,s);
                    }
                }finally{Pdf.Shutdown();}
                return 0;
            }catch(Exception e){Console.Error.WriteLine(e);return 1;}
        }
    }
}
