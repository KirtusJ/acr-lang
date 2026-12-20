using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.Globalization;
using System.IO;
using System.Threading;
using System.Windows.Forms;

namespace Emperor.Concurrency
{
    internal static class Checks
    {
        static void Need(bool ok, string problem)
        {
            if (!ok) throw new InvalidDataException(problem);
        }

        static Result Try(Policy mode, int workers, int units, ulong start, ulong cap, bool retry)
        {
            var r = new Trial(mode,workers,units,start,cap,retry).Run(CancellationToken.None);
            Need(r.Attempts == units + (retry ? r.Conflicts : 0), "attempt count");
            return r;
        }

        static void Boundaries()
        {
            foreach (var mode in new[]{Policy.Shared,Policy.Managed})
            foreach (int w in new[]{1,2,4,8})
            {
                var r = Try(mode,w,200003,0,200003,false);
                Need(r.Rejected+r.Overflow==0 && r.Wins==r.Units && r.Final==(ulong)(200003-r.Conflicts),
                    "no-retry conservation");
                r = Try(mode,w,30011,7,10007,true);
                Need(r.Wins==10000 && r.Final==10007 && r.Rejected==20011 && r.Overflow==0, "saturation");
                ulong max = ulong.MaxValue;
                r = Try(mode,w,4097,max-1,max,true);
                Need(r.Wins==1 && r.Final==max && r.Overflow==4096 && r.Rejected==0, "near maximum");
                r = Try(mode,w,17,max,max,true);
                Need(r.Wins==0 && r.Final==max && r.Overflow==17 && r.Conflicts==0, "overflow");
                r = Try(mode,w,31,0,0,true);
                Need(r.Wins==0 && r.Final==0 && r.Rejected==31 && r.Conflicts==0, "zero cap");
                r = Try(mode,w,1001,(1UL<<63)-5,(1UL<<63)+3,true);
                Need(r.Wins==8 && r.Rejected==993 && r.Final==(1UL<<63)+3,"sign bit");
            }
            var failure = new Trial(Policy.Local,4,20000,0,20000,true);
            failure.AfterFirst = delegate { throw new IOException("forced worker failure"); };
            try { failure.Run(CancellationToken.None); throw new Exception("worker error lost"); }
            catch (InvalidOperationException ex) { Need(ex.GetBaseException().Message=="forced worker failure","wrong worker error"); }
            Console.WriteLine("Passed 48 status trials and worker fault propagation.");
        }

        static void Sweep(string destination)
        {
            using (var fs = new FileStream(destination, FileMode.CreateNew))
            using (var csv = new StreamWriter(fs))
            {
                csv.WriteLine("workers,round,position,mode,progress,units,calls,wins,conflicts,peak_streak,total,ms,million_units_s,million_calls_s");
                const int n = 1000003;
                foreach (int w in new[]{1,2,4,8})
                {
                    for (int i=0; i<4; i++)
                        new Trial((Policy)i,w,50000,0,50000,true).Run(CancellationToken.None);
                    for (int pass=0; pass<8; pass++)
                    for (int pos=0; pos<4; pos++)
                    {
                        Policy mode = (Policy)((pos+pass/2)%4);
                        bool meter = (pass%2==0) ^ (pass/2%2==1);
                        var t = new Trial(mode,w,n,0,n,true) { Meter=meter };
                        var r = t.Run(CancellationToken.None);
                        long expected = n;
                        if (mode == Policy.Batch)
                        {
                            int q = n/w;
                            expected = (w-n%w)*((q+63)/64) + (n%w)*((q+64)/64);
                        }
                        Need(r.Wins==expected && r.Attempts==expected+r.Conflicts && r.Final==n &&
                             r.Units==n && r.Milliseconds>0, "throughput oracle");
                        csv.WriteLine(String.Format(CultureInfo.InvariantCulture,
                            "{0},{1},{2},{3},{4},{5},{6},{7},{8},{9},{10},{11:F4},{12:F5},{13:F5}",
                            w,pass,pos,mode,meter?1:0,r.Units,r.Attempts,r.Wins,r.Conflicts,
                            r.PeakStreak,r.Final,r.Milliseconds,r.Rate,r.Attempts/(1000*r.Milliseconds)));
                    }
                }
            }
            Console.WriteLine("Passed 128 measured trials with rotated order.");
        }

        static void Capture(Window form, string path)
        {
            using (var b = new Bitmap(form.ClientSize.Width,form.ClientSize.Height))
            using (var s = new FileStream(path,FileMode.CreateNew))
            {
                // Capture only this test window, even when it is off screen.
                using (var whole = new Bitmap(form.Width,form.Height))
                {
                    form.DrawToBitmap(whole,new Rectangle(Point.Empty,form.Size));
                    var pt = form.PointToScreen(Point.Empty);
                    using (Graphics g = Graphics.FromImage(b)) g.DrawImageUnscaled(whole,form.Left-pt.X,form.Top-pt.Y);
                }
                b.Save(s,ImageFormat.Png);
            }
        }

        static void Lifecycle(string dir)
        {
            Application.EnableVisualStyles();
            Application.SetUnhandledExceptionMode(UnhandledExceptionMode.ThrowException);
            using (var window = new Window())
            using (var blocked = new ManualResetEventSlim())
            using (var release = new ManualResetEventSlim())
            using (var heartbeat = new System.Windows.Forms.Timer { Interval=10 })
            {
                int stage=0, beats=0, expected=0, cycles=0, previous=0, dropped=0;
                bool joined=false;
                var elapsed = Stopwatch.StartNew();
                Action hold = delegate {
                    blocked.Set();
                    if (!release.Wait(8000)) throw new TimeoutException("UI stopped responding.");
                };
                Action bad = delegate { Interlocked.Increment(ref dropped); };
                Action begin = delegate {
                    blocked.Reset(); release.Reset(); beats=0;
                    window.Request(2,40003,hold);
                };
                window.StartPosition=FormStartPosition.Manual;
                window.Location=new Point(-3000,-3000);
                window.ShowInTaskbar=false;
                window.Opacity=0;
                window.Shown += delegate { begin(); heartbeat.Start(); };
                heartbeat.Tick += delegate {
                    Need(elapsed.Elapsed.TotalSeconds < 90, "UI timeout");
                    Need(window.Error==null, window.Error);
                    if (stage==0)
                    {
                        if (!blocked.IsSet) return;
                        window.CancelRun();
                        window.Request(2,9001,bad);
                        Need(window.CanCancel,"queued work cannot be cancelled");
                        window.CancelRun();
                        Need(!window.CanCancel,"pending work did not cancel");
                        window.Request(2,8000,bad);
                        expected=window.Request(4,10001+cycles,null);
                        stage=1;
                    }
                    else if (stage==1)
                    {
                        Need(!window.Idle && window.Completed==previous,"early or stale completion");
                        if (++beats<2) return;
                        release.Set();
                        stage=2;
                    }
                    else if (stage==2 && window.Idle)
                    {
                        Need(window.Completed==expected && dropped==0,"queued run mismatch");
                        previous=expected;
                        if (++cycles<50) { begin(); stage=0; }
                        else { expected=window.Request(4,4000000,null); stage=3; }
                    }
                    else if (stage==3 && window.Idle)
                    {
                        Need(window.Completed==expected,"result not published");
                        Capture(window,Path.Combine(dir,"comparison.png"));
                        window.Size=window.MinimumSize;
                        Capture(window,Path.Combine(dir,"compact.png"));
                        begin();
                        stage=4;
                    }
                    else if (stage==4 && blocked.IsSet)
                    {
                        window.Request(4,10001,bad);
                        window.Close();
                        Need(window.Draining && !window.IsDisposed && window.Request(1,20,bad)==-1,"early close");
                        stage=5;
                    }
                    else if (stage==5)
                    {
                        Need(window.Draining && window.Completed==expected,"close changed run");
                        release.Set();
                        stage=6;
                    }
                };
                window.FormClosed += delegate { heartbeat.Stop(); joined=window.Idle; };
                try { Application.Run(window); }
                finally { release.Set(); }
                Need(joined && stage==6 && cycles==50 && dropped==0 && window.Error==null,"drain failure");
            }
            using (var form = new Window())
            using (var held = new ManualResetEventSlim())
            using (var unblock = new ManualResetEventSlim())
            {
                form.Request(2,20000,delegate { held.Set(); unblock.Wait(5000); });
                var task = form.ActiveTask;
                try
                {
                    Need(held.Wait(5000),"disposal setup");
                    form.Dispose();
                    Need(form.Request(1,1,null)==-1, "restart after disposal");
                }
                finally { unblock.Set(); }
                Need(SpinWait.SpinUntil(() => task.IsCompleted, 5000) && task.IsCanceled,"disposal did not cancel");
            }
            Console.WriteLine("Passed 50 blocked cancel/restart cycles, complete display, blocked close and direct disposal guard.");
        }

        [STAThread]
        static int Main(string[] args)
        {
            try
            {
                Native.Ready();
                if (args.Length==0) { Boundaries(); return 0; }
                if (args.Length!=2 || (args[0]!="ui" && args[0]!="sweep"))
                    throw new ArgumentException("Checks.exe [ui NEW_FOLDER | sweep NEW.csv]");
                if (args[0]=="sweep") Sweep(args[1]);
                else
                {
                    if (Directory.Exists(args[1])) throw new IOException("Use a new folder.");
                    Directory.CreateDirectory(args[1]);
                    Lifecycle(args[1]);
                }
                return 0;
            }
            catch (Exception e) { Console.Error.WriteLine(e); return 1; }
        }
    }
}
