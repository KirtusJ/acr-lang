using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.Globalization;
using System.Threading;
using System.Windows.Forms;

namespace Emperor.Concurrency
{
    internal sealed class Window : Form
    {
        private static readonly Color Ink = Color.FromArgb(13,32,51), Sea = Color.FromArgb(0,109,107),
            Note = Color.FromArgb(74,96,114), Track = Color.FromArgb(229,236,240),
            Paper = Color.FromArgb(244,247,249), Orange = Color.FromArgb(255,190,70);
        private static readonly string[] Names = { "Worker totals", "Shared word", "Batch of 64", ".NET reference" };
        private static readonly string[] Detail = { "sum    /    reduce after join", "claim    /    one per unit",
            "claim    /    up to 64 per call", "CAS    /    one per unit" };
        private static readonly int[] Workers = {1,2,4,8}, Loads = {250000,1000000,4000000,16000000};
        private readonly ComboBox workers = Choice("Workers", "1", "2", "4", "8");
        private readonly ComboBox loads = Choice("Units per method", "250,000", "1,000,000", "4,000,000", "16,000,000");
        private readonly Button start = Command("Run comparison", Sea, Color.White);
        private readonly Button stop = Command("Cancel", Track, Ink);
        private readonly System.Windows.Forms.Timer tick = new System.Windows.Forms.Timer { Interval = 33 };
        private Run next, active, show;
        private bool closing;
        private int issued;
        private string message = "Ready";
        internal int Completed { get; private set; }
        internal bool Idle { get { return active == null; } }
        internal System.Threading.Tasks.Task ActiveTask { get { return active.Task; } }
        internal bool CanCancel { get { return stop.Enabled; } }
        internal bool Draining { get { return closing && !Idle; } }
        internal string Error { get; private set; }

        [STAThread]
        private static void Main()
        {
            Application.EnableVisualStyles();
            try { Native.Ready(); Application.Run(new Window()); }
            catch (Exception e) { MessageBox.Show(e.GetBaseException().Message, "Emperor", MessageBoxButtons.OK, MessageBoxIcon.Error); }
        }

        internal Window()
        {
            Text = "Emperor   /   Concurrency";
            Font = new Font("Segoe UI", 11);
            AutoScaleMode = AutoScaleMode.None;
            ClientSize = new Size(1000, 650);
            MinimumSize = SizeFromClientSize(new Size(870,570));
            StartPosition = FormStartPosition.CenterScreen;
            DoubleBuffered = true;
            ResizeRedraw = true;
            BackColor = Paper;
            Controls.AddRange(new Control[]{workers, loads, start, stop});
            workers.SelectedIndex = 2;
            loads.SelectedIndex = 2;
            start.Click += delegate { Request(Workers[workers.SelectedIndex], Loads[loads.SelectedIndex], null); };
            stop.Click += delegate { CancelRun(); };
            stop.Enabled = false;
            AcceptButton = start;
            Resize += delegate { Arrange(); };
            Arrange();
            tick.Tick += delegate { Poll(); };
            tick.Start();
        }

        private static ComboBox Choice(string name, params string[] values)
        {
            var c = new ComboBox { DropDownStyle=ComboBoxStyle.DropDownList, AccessibleName=name };
            c.Items.AddRange(values);
            return c;
        }
        private static Button Command(string title, Color bg, Color fg)
        {
            var b = new Button { Text=title, FlatStyle=FlatStyle.Flat, BackColor=bg, ForeColor=fg };
            b.FlatAppearance.BorderSize = 0;
            return b;
        }
        private void Arrange()
        {
            int w = ClientSize.Width;
            workers.SetBounds(36, 164, 118, 32);
            loads.SetBounds(174, 164, 178, 32);
            start.SetBounds(w-352, 159, 203, 38);
            stop.SetBounds(w-138, 159, 102, 38);
        }
        internal int Request(int threads, int units, Action hook)
        {
            if (closing || IsDisposed) return -1;
            if (next != null) next.Stop.Dispose();
            next = new Run(++issued, threads, units) { Hook=hook };
            Error = null;
            if (active != null)
            {
                active.Stop.Cancel();
                stop.Enabled = true;
                message = "Restart pending";
                show = null;
            }
            else Launch();
            Invalidate();
            return issued;
        }
        private void Launch()
        {
            active = show = next;
            next = null;
            active.Start();
            start.Text = "Restart";
            stop.Enabled = true;
            message = "Running";
        }
        internal void CancelRun()
        {
            if (next != null) next.Stop.Dispose();
            next = null;
            if (active == null) return;
            active.Stop.Cancel();
            stop.Enabled = false;
            message = closing ? "Closing" : "Stopping";
            show = null;
            Invalidate();
        }
        private void Poll()
        {
            if (active == null) return;
            if (!active.Task.IsCompleted) { Invalidate(); return; }
            if (active.Task.IsFaulted)
            {
                Error = active.Task.Exception.GetBaseException().Message;
                message = next == null ? "Failed" : "Failed  /  restart discarded";
                show = null;
                if (next != null) next.Stop.Dispose();
                next = null;
            }
            else if (active.Stop.IsCancellationRequested || active.Task.IsCanceled)
            {
                message = "Cancelled";
                show = null;
            }
            else
            {
                Completed = active.Id;
                message = "Verified totals";
            }
            active.Stop.Dispose();
            active = null;
            start.Text = "Run comparison";
            stop.Enabled = false;
            if (closing) { Close(); return; }
            if (next != null) Launch();
            Invalidate();
        }
        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            if (active != null)
            {
                closing = true;
                start.Enabled = false;
                CancelRun();
                e.Cancel = true;
            }
            base.OnFormClosing(e);
        }
        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                closing = true;
                tick.Dispose();
                if (next != null) { next.Stop.Dispose(); next = null; }
                // Direct disposal can bypass FormClosing. Detach the UI and let
                // the coordinator finish joining before releasing its token.
                if (active != null)
                {
                    Run drain = active;
                    active = null;
                    drain.Stop.Cancel();
                    drain.Task.ContinueWith(t => {
                        if (t.IsFaulted) System.Diagnostics.Trace.TraceError(t.Exception.ToString());
                        drain.Stop.Dispose();
                    }, System.Threading.Tasks.TaskScheduler.Default);
                }
            }
            base.Dispose(disposing);
        }

        private static void Fill(Graphics g, Color c, float x, float y, float w, float h)
        {
            using (var brush = new SolidBrush(c)) g.FillRectangle(brush, x,y,w,h);
        }
        private static void Label(Graphics g, string text, float x, float y, float size, Color c,
                                  bool bold=false, bool right=false)
        {
            using (var font = new Font("Segoe UI", size, bold ? FontStyle.Bold : FontStyle.Regular, GraphicsUnit.Pixel))
            using (var brush = new SolidBrush(c))
            using (var fmt = new StringFormat { Alignment=right ? StringAlignment.Far : StringAlignment.Near })
                g.DrawString(text, font, brush, x, y, fmt);
        }
        // Compact vector treatment of the Emperor penguin mark.
        private static void Mark(Graphics g)
        {
            var state = g.Save();
            g.TranslateTransform(33, 8);
            g.ScaleTransform(.255f,.255f);
            using (var sky = new SolidBrush(Color.FromArgb(131,191,203))) g.FillEllipse(sky,8,15,132,132);
            using (var p = new GraphicsPath())
            {
                p.AddBezier(39,141,46,96,52,80,59,62);
                p.AddBezier(59,62,67,41,86,23,111,41);
                p.AddBezier(111,41,93,71,128,97,130,120);
                p.AddBezier(130,120,110,148,67,154,39,141);
                g.FillPath(Brushes.White,p);
            }
            using (var p = new GraphicsPath())
            using (var navy = new SolidBrush(Ink))
            {
                p.AddBezier(22,126,27,95,49,51,69,35);
                p.AddBezier(69,35,82,25,96,27,111,38);
                p.AddLine(111,38,155,41);
                p.AddLine(155,41,109,54);
                p.AddBezier(109,54,99,86,62,108,50,144);
                p.CloseFigure();
                g.FillPath(navy,p);
                g.FillEllipse(Brushes.White,97,41,4,4);
            }
            using (var gold = new SolidBrush(Orange))
            {
                g.FillPolygon(gold, new Point[] {new Point(108,49),new Point(149,42),new Point(103,59)});
                g.FillPolygon(gold, new Point[] {new Point(52,105),new Point(71,60),new Point(92,59),new Point(82,77)});
            }
            g.Restore(state);
        }
        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;
            var inv = CultureInfo.InvariantCulture;
            int w = ClientSize.Width, h = ClientSize.Height;
            Fill(g, Ink, 0,0,w,56);
            Mark(g);
            Label(g, "Emperor",82,12,22,Color.White,true);
            Label(g, "Native x64    /    Concurrency",202,19,14,Color.FromArgb(190,212,227));
            Label(g, message, w-36,17,15,Error==null ? Color.White : Orange,true,true);
            Label(g, "Counter throughput",33,71,28,Ink,true);
            Label(g, "Compare the same number of increments under four publication policies.",34,109,15,Note);
            Label(g, "WORKERS",34,140,12,Note,true);
            Label(g, "UNITS PER METHOD",172,140,12,Note,true);
            int top = 246, rh = (h-top-74)/4;
            int x1 = w-479, x2 = w-362, x3 = w-244, x4 = w-142, x5 = w-48;
            if (show != null)
                Label(g, String.Format(inv,"Run {0}    /    {1} {3}    /    {2:N0} units", show.Id, show.Threads, show.Count, show.Threads == 1 ? "worker" : "workers"),
                    w-36, 88,14,Sea,true,true);
            Label(g,"METHOD",46,220,12,Note,true);
            Label(g,"M UNITS/S",x1,220,12,Note,true,true);
            Label(g,"CALLS",x2,220,12,Note,true,true);
            Label(g,"CONFLICTS",x3,220,12,Note,true,true);
            Label(g,"TIME (ms)",x4,220,12,Note,true,true);
            Label(g,"TOTAL",x5,220,12,Note,true,true);
            var rows = new Result[4];
            double peak = 0;
            if (show != null)
                for (int i = 0; i < rows.Length; i++)
                {
                    rows[i] = Volatile.Read(ref show.Rows[i]);
                    if (rows[i] != null) peak = Math.Max(peak,rows[i].Rate);
                }
            for (int i = 0; i < 4; i++)
            {
                int y = top + i*rh, cy = y + rh/2;
                Color hue = i==3 ? Color.FromArgb(84,98,152) : Sea;
                Fill(g,Color.White,34,y,w-68,rh-2);
                Label(g,Names[i],46,cy-23,16,Ink,true);
                Label(g,Detail[i],46,cy,13,Note);
                Result r = rows[i];
                int span = x1-341;
                Fill(g,Track,248,cy-4,span,8);
                if (r != null)
                {
                    Fill(g,hue,248,cy-4,Math.Max(1,(float)(span*r.Rate/peak)),8);
                    Label(g,r.Rate.ToString("N2",inv),x1,cy-11,16,hue,true,true);
                    Label(g,r.Attempts.ToString("N0",inv),x2,cy-11,15,Ink,false,true);
                    Label(g,r.Conflicts.ToString("N0",inv),x3,cy-11,15,Ink,false,true);
                    Label(g,r.Milliseconds.ToString("N2",inv),x4,cy-11,15,Ink,false,true);
                    Label(g,r.Final.ToString("N0",inv),x5,cy-11,15,Ink,false,true);
                }
                else
                {
                    Trial t = show==null ? null : Volatile.Read(ref show.Current);
                    if (t != null && (int)t.Mode==i)
                        Label(g, (Interlocked.Read(ref t.Progress)*100/show.Count)+"% processed",x5,cy-11,15,Sea,true,true);
                    else Label(g, "—",x5,cy-11,15,Note,false,true);
                }
            }
            Label(g,Error ?? "Bar length shows relative speed. Time includes the host call and worker joins.",34,h-62,14,Error==null?Ink:Color.Firebrick,true);
            Label(g,"Shared and .NET publish every unit. Batching combines work before publication. Worker totals stay private.",34,h-37,14,Note);
        }
    }
}
