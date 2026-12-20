using System;
using System.Diagnostics;
using System.Threading;
using System.Threading.Tasks;

namespace Emperor.Concurrency
{
    internal enum Policy { Local, Shared, Batch, Managed }
    internal sealed class Result
    {
        internal long Attempts, Wins, Units, Conflicts, Rejected, Overflow, PeakStreak;
        internal double Milliseconds;
        internal ulong Final;
        internal double Rate { get { return Units / (Milliseconds * 1000.0); } }
        internal void Merge(Result r)
        {
            Attempts += r.Attempts;
            Wins += r.Wins;
            Units += r.Units;
            Conflicts += r.Conflicts;
            Rejected += r.Rejected;
            Overflow += r.Overflow;
            PeakStreak = Math.Max(PeakStreak, r.PeakStreak);
        }
    }

    internal sealed class Trial
    {
        [System.Runtime.InteropServices.StructLayout(System.Runtime.InteropServices.LayoutKind.Explicit, Size=256)]
        private sealed class Padded
        {
            [System.Runtime.InteropServices.FieldOffset(128)] internal long Value;
        }
        private readonly Padded managed = new Padded();
        private readonly Policy mode;
        private readonly int threads, units;
        private readonly ulong start, cap;
        private readonly bool retry;
        internal Action AfterFirst;
        internal long Progress;
        internal bool Meter = true;
        internal Policy Mode { get { return mode; } }

        internal Trial(Policy mode, int threads, int units, ulong start, ulong cap, bool retry)
        {
            if (threads < 1 || threads > 64 || units < threads || start > cap)
                throw new ArgumentOutOfRangeException();
            if (mode == Policy.Local && (start != 0 || cap < (ulong)units))
                throw new ArgumentException("Local sums do not enforce a shared cap.");
            this.mode = mode;
            this.threads = threads;
            this.units = units;
            this.start = start;
            this.cap = cap;
            this.retry = retry;
        }

        private uint Managed(ulong n)
        {
            long old = Volatile.Read(ref managed.Value);
            ulong x = unchecked((ulong)old);
            if (n > ulong.MaxValue-x) return 33;
            if (x+n > cap) return 37;
            long next = unchecked((long)(x+n));
            return Interlocked.CompareExchange(ref managed.Value, next, old) == old ? 0u : 39u;
        }

        private Result Work(int id, Words arena, CancellationToken token)
        {
            int left = units / threads + (id < units % threads ? 1 : 0);
            int pending = 0, streak = 0;
            var r = new Result();
            ulong local = 0;
            while (left > 0)
            {
                token.ThrowIfCancellationRequested();
                int n = mode == Policy.Batch ? Math.Min(64, left) : 1;
                uint status = mode == Policy.Local ? arena.AddPrivate(id, local) :
                              mode == Policy.Managed ? Managed((ulong)n) :
                              arena.TryClaim((ulong)n, cap);
                r.Attempts++;
                switch (status)
                {
                    case 0:
                        r.Wins++;
                        r.Units += n;
                        if (mode == Policy.Local) local = arena.ReadPrivate(id);
                        break;
                    case 33: r.Overflow++; break;
                    case 37: r.Rejected++; break;
                    case 39:
                        r.Conflicts++;
                        r.PeakStreak = Math.Max(r.PeakStreak, ++streak);
                        if (retry)
                        {
                            if (streak >= 4096) throw new InvalidOperationException("Retry budget exhausted.");
                            continue;
                        }
                        break;
                    default: throw new InvalidOperationException("Unexpected status " + status);
                }
                if (id == 0 && r.Attempts == 1 && AfterFirst != null) AfterFirst();
                streak = 0;
                left -= n;
                pending += n;
                if ((Meter && pending >= 4096) || left == 0)
                {
                    Interlocked.Add(ref Progress, pending);
                    pending = 0;
                }
            }
            if (mode == Policy.Local && local != (ulong)r.Units)
                throw new InvalidOperationException("Private result differs from the work assigned.");
            return r;
        }

        internal Result Run(CancellationToken cancel)
        {
            Native.Ready();
            cancel.ThrowIfCancellationRequested();
            managed.Value = unchecked((long)start);
            using (var arena = new Words(threads, start))
            using (var stop = CancellationTokenSource.CreateLinkedTokenSource(cancel))
            using (var ready = new CountdownEvent(threads))
            using (var gate = new ManualResetEventSlim(false))
            {
                var workers = new Thread[threads];
                var counts = new Result[threads];
                Exception error = null;
                int started = 0;
                var clock = new Stopwatch();
                try
                {
                    for (int i = 0; i < threads; i++)
                    {
                        int id = i;
                        workers[i] = new Thread(delegate()
                        {
                            try
                            {
                                ready.Signal();
                                gate.Wait(stop.Token);
                                counts[id] = Work(id, arena, stop.Token);
                            }
                            catch (Exception e)
                            {
                                if (!(e is OperationCanceledException && stop.IsCancellationRequested))
                                {
                                    Interlocked.CompareExchange(ref error, e, null);
                                    stop.Cancel();
                                }
                            }
                        });
                        workers[i].Start();
                        started++;
                    }
                    ready.Wait();
                    clock.Start();
                }
                finally
                {
                    if (started < threads) stop.Cancel();
                    gate.Set();
                    for (int i = 0; i < started; i++)
                    {
                        while (true)
                        {
                            try { workers[i].Join(); break; }
                            catch (ThreadInterruptedException ex)
                            {
                                Interlocked.CompareExchange(ref error, ex, null);
                                stop.Cancel();
                            }
                        }
                    }
                }
                clock.Stop();
                if (error != null) throw new InvalidOperationException("Worker failed.", error);
                cancel.ThrowIfCancellationRequested();
                var sum = new Result();
                foreach (Result r in counts) sum.Merge(r);
                ulong shared = arena.JoinedValue();
                if (mode == Policy.Local || mode == Policy.Managed)
                {
                    if (shared != start) throw new InvalidOperationException("Unused word changed.");
                    if (mode == Policy.Managed) sum.Final = unchecked((ulong)managed.Value);
                    else for (int i = 0; i < threads; i++)
                        sum.Final = checked(sum.Final + arena.ReadPrivate(i));
                }
                else sum.Final = shared;
                if (sum.Final != checked(start+(ulong)sum.Units) || sum.Final > cap ||
                    sum.Attempts != sum.Wins + sum.Conflicts + sum.Rejected + sum.Overflow ||
                    Progress != units || (threads == 1 && sum.Conflicts != 0))
                    throw new InvalidOperationException("Accounting failed.");
                sum.Milliseconds = clock.Elapsed.TotalMilliseconds;
                return sum;
            }
        }
    }

    // Each request owns all of its state. The message loop alone owns the queue.
    internal sealed class Run
    {
        internal readonly int Id, Threads, Count;
        internal readonly Result[] Rows = new Result[4];
        internal readonly CancellationTokenSource Stop = new CancellationTokenSource();
        internal Trial Current;
        internal Task Task;
        internal Action Hook { get; set; }

        internal Run(int id, int threads, int count) { Id=id; Threads=threads; Count=count; }
        internal void Start()
        {
            Task = System.Threading.Tasks.Task.Run(delegate
            {
                for (int i = 0; i < Rows.Length; i++)
                {
                    var test = new Trial((Policy)i, Threads, Count, 0, (ulong)Count, true);
                    if (i == 0) test.AfterFirst = Hook;
                    Volatile.Write(ref Current, test);
                    Result r = test.Run(Stop.Token);
                    int calls = 0;
                    for (int k=0; k<Threads; k++)
                    {
                        int quota = Count / Threads + (k < Count % Threads ? 1 : 0);
                        calls += test.Mode == Policy.Batch ? (quota+63)/64 : quota;
                    }
                    if (r.Final != (ulong)Count || r.Wins != calls || r.Rejected + r.Overflow != 0)
                        throw new InvalidOperationException("Incorrect total.");
                    Volatile.Write(ref Rows[i], r);
                }
            }, Stop.Token);
        }
    }
}
