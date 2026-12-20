using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Cryptography;

namespace Emperor.Desktop {
    // One process, one local catalog, one zoom request. No PDF, window or commit.
    internal static class Timing {
        const int Rounds=24, Calls=16384, Steps=23;
        const int StartZoom=100, EndZoom=125;
        static readonly string[] Order={"PCS","PSC","CPS","CSP","SPC","SCP"};

        [DllImport("emperor.dll",CallingConvention=CallingConvention.Cdecl)]
        static extern void emp_run(IntPtr mailbox);

        static void Check(bool ok,string message) {
            if(!ok)throw new InvalidDataException(message);
        }
        static string Digest(byte[] data) {
            using(var hash=SHA256.Create())
                return BitConverter.ToString(hash.ComputeHash(data)).Replace("-","").ToLowerInvariant();
        }
        static double Quantile(double[] sorted,double fraction) {
            double index=(sorted.Length-1)*fraction;
            int lo=(int)index,hi=(int)Math.Ceiling(index);
            return sorted[lo]+(index-lo)*(sorted[hi]-sorted[lo]);
        }
        static object Summary(long[] ticks,int count,double scale) {
            var values=Array.ConvertAll(ticks,t=>t*scale/Stopwatch.Frequency/count);
            Array.Sort(values);
            return new {p25=Quantile(values,.25),median=Quantile(values,.5),
                        p75=Quantile(values,.75),batch_ticks=ticks};
        }
        static void Stage(IntPtr box,long[] frame,byte[] image) {
            Marshal.WriteInt32(box,496,image.Length);
            Marshal.WriteInt32(box,500,256);
            Marshal.WriteInt32(box,504,1048576);
            Marshal.WriteInt32(box,508,0);
            Marshal.Copy(frame,0,IntPtr.Add(box,512),32);
            Marshal.Copy(image,0,IntPtr.Add(box,1024),image.Length);
        }
        static void VerifyReply(IntPtr box) {
            // Success, no continuation, one service 1 writing 125 to frame word 4.
            var expected=new int[72];
            expected[1]=-1;
            expected[2]=Steps;
            expected[3]=256;
            expected[6]=Steps;
            expected[8]=(4<<8)|1;
            expected[10]=EndZoom;
            for(int i=0;i<expected.Length;i++)
                Check(Marshal.ReadInt32(box,4*i)==expected[i],"Unexpected native zoom reply.");
        }
        static long Native(IntPtr box,long[] frame,byte[] image,bool copy) {
            Stage(box,frame,image);
            long start=Stopwatch.GetTimestamp();
            if(copy) {
                for(int i=0;i<Calls;i++) {
                    Stage(box,frame,image);
                    emp_run(box);
                }
            } else {
                for(int i=0;i<Calls;i++)emp_run(box);
            }
            long elapsed=Stopwatch.GetTimestamp()-start;
            VerifyReply(box);
            return elapsed;
        }
        static long Script(Machine machine,Job job,int entry) {
            job.Steps=job.Turns=0;
            long start=Stopwatch.GetTimestamp();
            for(int i=0;i<Calls;i++) {
                job.Frame[4]=StartZoom;
                machine.Run(job,entry);
            }
            long elapsed=Stopwatch.GetTimestamp()-start;
            Check(job.Turns==Calls && job.Steps==Calls*Steps,"Unexpected script cost.");
            for(int i=0;i<job.Frame.Length;i++)
                Check(job.Frame[i]==(i==4?EndZoom:0),"Unexpected zoom state.");
            return elapsed;
        }
        static void Measure(string folder,string catalog,Machine machine,IntPtr box) {
            var action=machine.App.Find("in");
            int entry=action.entry;
            Check(machine.App.images[entry-1]=="in.emp","Expected the zoom-in image.");
            var image=machine.Code[entry];
            string imageHash=Digest(image);
            var frame=new long[32];
            frame[4]=StartZoom;
            Stage(box,frame,image);
            emp_run(box);
            VerifyReply(box);

            // Time the constructor only. The first catalog and one reload warm this path.
            var load=new long[Rounds];
            for(int r=-1;r<Rounds;r++) {
                long start=Stopwatch.GetTimestamp();
                using(var reload=new Machine(folder)) {
                    long elapsed=Stopwatch.GetTimestamp()-start;
                    Check(elapsed>0 && reload.Code.Length==machine.Code.Length &&
                          reload.App.Find("in").entry==entry && Digest(reload.Code[entry])==imageHash &&
                          Digest(File.ReadAllBytes(Path.Combine(folder,"application.json")))==catalog,
                          "Invalid catalog timing or changed catalog.");
                    if(r>=0)load[r]=elapsed;
                }
            }

            var prepared=new long[Rounds];
            var copied=new long[Rounds];
            var scripted=new long[Rounds];
            using(var session=new Session(machine,false))
            using(var job=new Job(session,action)) {
                // P = prepared, C = copy request, S = scripted. Discard one batch per path.
                for(int r=-1;r<Rounds;r++) {
                    foreach(char path in Order[r<0?0:r%Order.Length]) {
                        long ticks=path=='S'?Script(machine,job,entry):Native(box,frame,image,path=='C');
                        Check(ticks>0,"Timer resolution.");
                        var samples=path=='S'?scripted:path=='C'?copied:prepared;
                        if(r>=0)samples[r]=ticks;
                    }
                }
            }
            Check(Digest(File.ReadAllBytes(Path.Combine(folder,"application.json")))==catalog,"Catalog changed.");
            Console.WriteLine(Program.Json(new {
                runtime=Environment.Version.ToString(),timer_hz=Stopwatch.Frequency,
                catalog_sha256=catalog,
                engine_dll_sha256=Digest(File.ReadAllBytes(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"emperor.dll"))),
                images=machine.App.images.Length,image="in.emp",image_bytes=image.Length,
                image_sha256=imageHash,zoom_before=StartZoom,zoom_after=EndZoom,steps=Steps,
                rounds=Rounds,calls_per_batch=Calls,order_cycle=Order,
                constructor_ms=Summary(load,1,1e3),
                prepared_native_ns=Summary(prepared,Calls,1e9),
                copy_and_native_ns=Summary(copied,Calls,1e9),
                scripted_ns=Summary(scripted,Calls,1e9)
            }));
        }
        [STAThread]
        public static int Main() {
            try {
                string folder=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"app");
                string catalog=Digest(File.ReadAllBytes(Path.Combine(folder,"application.json")));
                using(var machine=new Machine(folder)) {
                    var memory=Marshal.AllocHGlobal(16384+15);
                    try { Measure(folder,catalog,machine,new IntPtr((memory.ToInt64()+15)&~15L)); }
                    finally { Marshal.FreeHGlobal(memory); }
                }
                return 0;
            } catch(Exception error) {
                Console.Error.WriteLine(error.Message);
                return 1;
            }
        }
    }
}
