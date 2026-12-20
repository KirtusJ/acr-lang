using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Collections.Generic;
using System.Windows.Forms;
using System.Threading;
using System.IO;
using System.Security.Cryptography;

namespace Emperor.Desktop {
    internal static class DisplayTests {
        static int checks;
        static void Need(bool condition,string message) {
            if(!condition)throw new Exception(message);
            checks++;
        }
        static string Pixels(Bitmap b){
            using(var st=new MemoryStream())
            using(var digest=SHA256.Create()){
                using(var copy=b.Clone(new Rectangle(Point.Empty,b.Size),PixelFormat.Format32bppArgb)){
                    copy.SetResolution(96,96);
                    copy.Save(st,ImageFormat.Png);
                }
                return BitConverter.ToString(digest.ComputeHash(st.ToArray()));
            }
        }
        static void Confirm(Workspace w,Session s,Bitmap frame){
            Frames.Draw(w,frame);
            Frames.Settle(w,frame);
            var t=w.Presented;
            Need(t.Key.View==s.View && t.Key.Page==s.Current && t.Key.Zoom==s.Zoom && !t.Key.Small,"stale front");
            var r=w.PagePixels;
            Need(r.Size==t.Image.Size,"resampled rectangle");
            if(s.Zoom==0&&new Rectangle(Point.Empty,frame.Size).Contains(r)){
                using(var crop=frame.Clone(r,PixelFormat.Format32bppArgb))
                    Need(Pixels(crop)==Pixels(t.Image),"displayed pixels changed");
            }
            using(var reference=s.View.Render(s.Current,t.Image.Width,t.Image.Height,false))
                Need(Pixels(t.Image)==Pixels(reference),"different raster");
        }
        static void Withhold(Workspace w,Bitmap b,Action during,bool closing){
            var q=w.Display;
            q.Supersede(true);
            int n=q.Started,discarded=q.Discarded;
            using(var entered=new ManualResetEventSlim())
            using(var release=new ManualResetEventSlim()){
                int ui=Thread.CurrentThread.ManagedThreadId,worker=ui;
                q.BeforeRender=key=>{
                    worker=Thread.CurrentThread.ManagedThreadId;
                    entered.Set();
                    if(!release.Wait(10000))throw new TimeoutException("worker never released");
                };
                try {
                    Frames.Draw(w,b);
                    Need(entered.Wait(3000)&&worker!=ui,"worker thread");
                    q.BeforeRender=null;
                    during();
                    Need(q.Started==n+1 && !q.Idle,"unbounded submissions");
                    if(closing){
                        ThreadPool.QueueUserWorkItem(_=>{Thread.Sleep(60);release.Set();});
                        w.Dispose();
                        Need(q.Used==0 && q.Idle,"cache survived close");
                    }
                } finally {release.Set();}
                Frames.Until(()=>q.Idle);
                Application.DoEvents();
                Need(q.Discarded>discarded && q.Error==null,"stale raster was accepted");
            }
        }
        static void Exercise(Machine m,Session s,Workspace w) {
            var q=w.Display;
            Action<string> move=id=>w.Execute(m.App.Find(id),new Dictionary<int,object>());
            w.StartPosition=FormStartPosition.Manual;
            w.Location=new Point(-15000,-15000);w.ShowInTaskbar=false;w.Show();
            w.ClientSize=new Size(1040,720);Application.DoEvents();
            Need(s.Count==3 && s.Native!=null,"demo");
            using(var b=Frames.Create(w)){
                Confirm(w,s,b);
                // Allow a complete tile to wait in the queue. Switch pages
                // before processing the UI post. Cancellation alone is too late.
                q.Supersede(true);
                Frames.Draw(w,b);
                Need(SpinWait.SpinUntil(()=>q.AwaitingPublication,5000),"no queued completion");
                int discarded=q.Discarded;
                move("next");
                Frames.Draw(w,b);
                Frames.Until(()=>q.Idle);
                Need(q.Discarded==discarded+1,"completed stale tile committed");
                Confirm(w,s,b);
                move("prev");
                var scale=typeof(Workspace).GetField("scale",System.Reflection.BindingFlags.NonPublic|System.Reflection.BindingFlags.Instance);
                float original=(float)scale.GetValue(w);
                foreach(float factor in new float[]{1,1.25f,1.5f,2}){
                    scale.SetValue(w,factor);
                    Confirm(w,s,b);
                }
                scale.SetValue(w,original);
                int beats=0;
                Withhold(w,b,delegate{
                    for(int i=0;i<60;i++){
                        move(i%2==0?"next":"prev");
                        w.BeginInvoke((Action)(()=>beats++));
                        Frames.Draw(w,b);Application.DoEvents();
                        Need(w.Presented==null,"wrong page while waiting");
                    }
                    Need(beats==60,"UI messages blocked");
                    move("next");
                    w.ClientSize=new Size(1010,720);
                    w.ClientSize=new Size(1040,720);
                    Frames.Draw(w,b);
                },false);
                Confirm(w,s,b);
                Withhold(w,b,delegate{
                    var previous=s.View;
                    w.Execute(m.App.Find("rotate"),new Dictionary<int,object>{{11,"current"},{12,90L}});
                    Need(s.View!=previous && s.Changed,"replacement failed");
                    Frames.Draw(w,b);
                },false);
                Confirm(w,s,b);
                move("undo");
                Confirm(w,s,b);
                q.Supersede(true);
                q.BeforeRender=k=>{throw new IOException("Injected display error");};
                Frames.Draw(w,b);
                Frames.Until(()=>q.Idle);
                Frames.Draw(w,b);
                Need(q.Error=="Injected display error" && w.Presented==null,"worker error hidden");
                q.BeforeRender=null;
                move("prev");
                Confirm(w,s,b);
                int before=q.Started;
                for(int i=0;i<20;i++){Frames.Draw(w,b);}
                Need(q.Started==before,"cache miss on repaint");
                long fresh=0;
                for(int i=0;i<10;i++){
                    move("in");
                    Frames.Draw(w,b);Frames.Settle(w,b);
                    fresh+=w.Presented.Bytes;
                    Need(q.Used<=DisplayQueue.Limit && q.PeakCount<=32,"cache cap");
                }
                Need(fresh>DisplayQueue.Limit && q.PeakBytes<=DisplayQueue.Limit,"eviction not exercised");
                move("fit");
                Confirm(w,s,b);
                Withhold(w,b,delegate{},true);
                Console.WriteLine("Checks {0}, UI messages {1}, started {2}, accepted {3}, discarded {4}, injected failures 1, peak {5} tiles / {6} bytes",
                    checks,beats,q.Started,q.Accepted,q.Discarded,q.PeakCount,q.PeakBytes);
            }
        }
        [STAThread]
        public static int Main(){
            try {
                Application.EnableVisualStyles();
                Pdf.Init();
                try {
                    using(var m=new Machine(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"app")))
                    using(var s=new Session(m,true))
                    using(var w=new Workspace(s,null))Exercise(m,s,w);
                }finally{Pdf.Shutdown();}
                return 0;
            }catch(Exception e){Console.Error.WriteLine(e);return 1;}
        }
    }
}
