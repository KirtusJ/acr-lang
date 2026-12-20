using System;
using System.Diagnostics;
using System.Drawing;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;

namespace Emperor.Desktop {
    // Occluded windows may receive no WM_PAINT. Drive the actual handler into
    // a client-sized bitmap. Repaint only if asynchronous work was necessary.
    internal static class Frames {
        static readonly MethodInfo paint=typeof(Workspace).GetMethod("OnPaint",BindingFlags.NonPublic|BindingFlags.Instance);
        internal static Bitmap Create(Workspace w){
            Bitmap b=new Bitmap(w.ClientSize.Width,w.ClientSize.Height);
            using(var g=w.CreateGraphics())b.SetResolution(g.DpiX,g.DpiY);
            return b;
        }
        internal static void Draw(Workspace w,Bitmap b){
            using(var g=Graphics.FromImage(b)){
                g.Clear(w.BackColor);
                paint.Invoke(w,new object[]{new PaintEventArgs(g,w.ClientRectangle)});
            }
        }
        internal static void Until(Func<bool> condition){
            var watch=Stopwatch.StartNew();
            while(!condition()){
                if(watch.ElapsedMilliseconds>20000)throw new TimeoutException("UI did not settle.");
                Application.DoEvents();
                if(!condition())Thread.Sleep(1);
            }
        }
        internal static void Settle(Workspace w,Bitmap b){
#if BEFORE
            if(typeof(Workspace).GetField("art",BindingFlags.NonPublic|BindingFlags.Instance).GetValue(w)==null)
                throw new Exception("Missing synchronous page.");
#else
            if(!w.Display.Idle||!w.Display.CompleteFrame){
                Until(()=>w.Display.Idle);
                Draw(w,b);
            }
            if(w.Display.Error!=null)throw new Exception(w.Display.Error);
            if(w.Presented==null||!w.Display.Idle||!w.Display.CompleteFrame)
                throw new Exception("Missing page or previews. Started "+w.Display.Started+", accepted "+w.Display.Accepted);
#endif
            string error=(string)typeof(Workspace).GetField("renderError",BindingFlags.NonPublic|BindingFlags.Instance).GetValue(w);
            if(error!="")throw new Exception(error);
        }
    }
}
