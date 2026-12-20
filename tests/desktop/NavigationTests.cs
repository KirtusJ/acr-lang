using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;

namespace Emperor.Desktop {
    internal static class NavigationTests {
        static int checks;
        static readonly Dictionary<int,object> Empty=new Dictionary<int,object>();
        static void Need(bool ok,string reason) { if(!ok)throw new InvalidDataException(reason); }
        static string Try(Session s,ActionSpec a,Dictionary<int,object> input,bool accelerated) {
            s.UseNative=accelerated;
            try {
                var r=s.Run(a,input);
                if(accelerated!=r.ContainsKey("nativeCalls"))throw new Exception("wrong path "+a.id);
                return "ok";
            } catch(InvalidDataException e) {return e.GetType().Name+" "+e.Message;}
              catch(InvalidOperationException e) {return e.GetType().Name+" "+e.Message;}
        }
        static void Compare(Session s,string id,int start,long k=0){
            var a=s.Machine.App.Find(id);
            var input=id=="page"?new Dictionary<int,object>{{11,k}}:Empty;
            int field=(id=="in"||id=="out"||id=="fit")?4:3;
            s.State[field]=start;
            s.Notice="before";
            var initial=(long[])s.State.Clone();
            var slots=(long[])s.Slots.Clone();
            var original=s.View;
            string old=Try(s,a,input,false);
            long[] state=(long[])s.State.Clone();
            string notice=s.Notice;
            Array.Copy(initial,s.State,9);s.Notice="before";
            string now=Try(s,a,input,true);
            Need(old==now && s.Notice==notice && s.View==original,id+" "+start+" "+k+" "+old+" / "+now);
            for(int i=0;i<state.Length;i++){
                Need(s.State[i]==state[i],"state mismatch "+i);
                if(old!="ok"||field!=i)Need(s.State[i]==initial[i],"unexpected effect");
            }
            for(int i=0;i<slots.Length;i++)Need(s.Slots[i]==slots[i],"history changed");
            checks++;
        }
        static long Batch(Session s,bool native,int n) {
            s.UseNative=native;
            s.State[3]=0;
            var next=s.Machine.App.Find("next");
            var prev=s.Machine.App.Find("prev");
            long total=0;
            long start=Stopwatch.GetTimestamp();
            for(int i=0;i<n;i++){
                s.Run((i&1)==0?next:prev,Empty);
                total+=s.Current;
            }
            long delta=Stopwatch.GetTimestamp()-start;
            Need(total==n/2&&s.Current==0,"navigation total");
            return delta;
        }
        [STAThread]
        public static int Main(string[] args){
            try {
                Pdf.Init();
                try {
                    using(var m=new Machine(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"app")))
                    using(var s=new Session(m,true)){
                        if(args.Length==1 && args[0]=="--alternate"){
                            Need(s.Native==null,"alternate application acquired native leaves");
                            s.Run(m.App.Find("demo"),Empty);
                            var receipt=s.Run(m.App.Find("next"),Empty);
                            Need(!receipt.ContainsKey("nativeCalls") && s.Current==1,"expected portable navigation");
                            Console.WriteLine("Alternate catalog used Core");
                            return 0;
                        }
                        s.Run(m.App.Find("demo"),Empty);
                        Need(s.Count==3&&s.Native!=null,"stock session");
                        foreach(var id in new[]{"in","out","fit"})
                            for(int z=0;z<=500;z++)if(z==0||z>=25)Compare(s,id,z);
                        s.State[4]=0;
                        for(int i=0;i<s.Count;i++){
                            Compare(s,"prev",i);Compare(s,"next",i);
                            for(int k=1;k<=s.Count+1;k++)Compare(s,"page",i,k);
                        }
                        s.Run(m.App.Find("delete"),new Dictionary<int,object>{{11,"2,3"}});
                        Need(s.Count==1&&s.Changed,"single-page fixture");
                        Compare(s,"prev",0);Compare(s,"next",0);Compare(s,"page",0,1);Compare(s,"page",0,2);
                        s.Run(m.App.Find("undo"),Empty);
                        Need(s.Count==3&&s.State[6]==1,"redo history");
                        Compare(s,"page",2,1);
                        long t;
                        Need(s.Native.Admit(0,42,42,out t)&&t==42,"exact cache limit");
                        Need(!s.Native.Admit(1,42,42,out t)&&t==0,"budget failure reused output");
                        Need(!s.Native.Admit(long.MaxValue,1,long.MaxValue,out t)&&t==0,"high bit");
                        bool refused=System.Threading.Tasks.Task.Run(delegate{
                            long value;
                            try { s.Native.Admit(1,2,3,out value);return false; }
                            catch(InvalidOperationException){return true;}
                        }).Result;
                        Need(refused,"wrong thread admitted");
                        Console.WriteLine("Equivalent session cases: "+checks);
                        const int n=20000;
                        Batch(s,false,2000); Batch(s,true,2000);
                        Console.WriteLine("round,position,native,actions,ticks,frequency,ns_per_action");
                        for(int i=0;i<12;i++)for(int j=0;j<2;j++){
                            bool native=(i+j)%2==1;
                            long ticks=Batch(s,native,n);
                            Console.WriteLine(String.Format(CultureInfo.InvariantCulture,"{0},{1},{2},{3},{4},{5},{6:F4}",
                                i,j,native?1:0,n,ticks,Stopwatch.Frequency,ticks*1e9/n/Stopwatch.Frequency));
                        }
                    }
                } finally {Pdf.Shutdown();}
                return 0;
            }catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
        }
    }
}
