using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;

namespace Emperor.Concurrency
{
    // Build and run only in a new, trusted directory with the local benchmark DLL.
    internal static class Boundary
    {
        [DllImport("kernel32.dll", ExactSpelling=true, CharSet=CharSet.Unicode)]
        private static extern IntPtr LoadLibraryExW(string path, IntPtr file, uint flags);
        [DllImport("kernel32.dll", ExactSpelling=true, CharSet=CharSet.Ansi)]
        private static extern IntPtr GetProcAddress(IntPtr library, string name);
        [UnmanagedFunctionPointer(CallingConvention.Winapi)]
        private delegate uint Loop(IntPtr fn, uint count, ulong cap, IntPtr cell);
        private const int N = 1048576;
        private static readonly string[] names = { "claim", "claim_c", "pass" };
        private static readonly int[] sizes = {1,16,256,N};

        private static IntPtr Find(string image, string name)
        {
            string path = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, image);
            IntPtr library = LoadLibraryExW(path, IntPtr.Zero, 0x900);
            if (library == IntPtr.Zero) throw new InvalidDataException(image);
            IntPtr p = GetProcAddress(library,name);
            if (p == IntPtr.Zero) throw new InvalidDataException(name);
            return p;
        }
        private static void Check(Native.Leaf fn, IntPtr p)
        {
            ulong max = ulong.MaxValue;
            ulong[] values = {0,1,17,1UL<<63,max-1,max};
            foreach (ulong x in values)
            foreach (ulong n in values)
            foreach (ulong cap in values)
            {
                uint expected = n>max-x ? 33u : (x+n>cap ? 37u : 0u);
                Marshal.WriteInt64(p,unchecked((long)x));
                uint status = fn(n,cap,max,p);
                ulong got = unchecked((ulong)Marshal.ReadInt64(p));
                if (expected != status || got != (expected==0 ? x+n : x))
                    throw new Exception("boundary mismatch");
            }
        }
        private static long Time(IntPtr p, Native.Leaf leaf, IntPtr address, Loop repeat, int block, bool empty)
        {
            Marshal.WriteInt64(p,0);
            Marshal.WriteInt64(p,-8,31);
            Marshal.WriteInt64(p,8,53);
            uint error = 0;
            long begin = Stopwatch.GetTimestamp();
            if (block == 1)
            {
                for (int i=0; i<N; i++) error |= leaf(1,N,0,p);
            }
            else
            {
                for (int i=0; i<N; i+=block) error |= repeat(address,(uint)block,N,p);
            }
            long ticks = Stopwatch.GetTimestamp()-begin;
            if (error!=0 || Marshal.ReadInt64(p)!=(empty?0:N) || ticks<=0 ||
                Marshal.ReadInt64(p,-8)!=31 || Marshal.ReadInt64(p,8)!=53)
                throw new Exception("bad sample");
            return ticks;
        }
        static void Main(string[] args)
        {
            Native.Ready();
            IntPtr raw = Marshal.AllocHGlobal(256);
            try
            {
                var p = new IntPtr((raw.ToInt64()+135) & ~127L);
                var repeat = (Loop)Marshal.GetDelegateForFunctionPointer(Find("boundary.dll","repeat"),typeof(Loop));
                var pointers = new IntPtr[3];
                var leaves = new Native.Leaf[3];
                for (int i=0; i<3; i++)
                {
                    pointers[i] = Find(i==0 ? "Shared.dll" : "boundary.dll",names[i]);
                    leaves[i] = (Native.Leaf)Marshal.GetDelegateForFunctionPointer(pointers[i],typeof(Native.Leaf));
                    if (i!=2) Check(leaves[i],p);
                }
                using (var output = new StreamWriter(new FileStream(args[0],FileMode.CreateNew)))
                {
                    output.WriteLine("round,position,routine,operations_per_transition,operations,ticks,frequency,ns_per_op");
                    // Rotate the full set of 12 conditions so each occupies every position.
                    for (int round=-1; round<12; round++)
                    for (int j=0; j<12; j++)
                    {
                        int k = (j*5+round+12)%12, id = k%3, block = sizes[k/3];
                        long ticks = Time(p,leaves[id],pointers[id],repeat,block,id==2);
                        if (round>=0)
                            output.WriteLine(String.Format(CultureInfo.InvariantCulture,"{0},{1},{2},{3},{4},{5},{6},{7:F5}",
                                round,j,names[id],block,N,ticks,Stopwatch.Frequency,1e9*ticks/Stopwatch.Frequency/N));
                    }
                }
                Console.WriteLine("Passed 432 boundary calls, 12 warm-ups and 144 timed batches.");
            }
            finally { Marshal.FreeHGlobal(raw); }
        }
    }
}
