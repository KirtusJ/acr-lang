using System;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Cryptography;

namespace Emperor.Concurrency
{
    // These two trusted, import-free images stay mapped for the process lifetime.
    internal static class Native
    {
        [DllImport("kernel32.dll", ExactSpelling=true, CharSet=CharSet.Unicode, SetLastError=true)]
        private static extern IntPtr LoadLibraryExW(string path, IntPtr file, uint flags);
        [DllImport("kernel32.dll", ExactSpelling=true, CharSet=CharSet.Ansi, SetLastError=true)]
        private static extern IntPtr GetProcAddress(IntPtr library, string name);
        [UnmanagedFunctionPointer(CallingConvention.Winapi)]
        internal delegate uint Leaf(ulong a, ulong b, ulong c, IntPtr cell);
        internal static readonly Leaf Sum, Claim;

        static Native()
        {
            if (IntPtr.Size != 8) throw new PlatformNotSupportedException("Use x64.");
            Sum = Bind("Private.dll", "sum", 31,
                "76E914A5560C8074A7A6D32FBEFE2EA2A8306B1DD351200A49D2209C12B10D6B",
                "72566130D1AFCA227446B5F3BA5BA79E761FB7002DEBFC54B0F140D2A64BA188");
            Claim = Bind("Shared.dll", "claim", 46,
                "F04FF92EB904B3134A0D1545200588795EDDD4D365137524607CEEAA039B8534",
                "D06C8565DEAFC8DB5C15ACF6E7B617834656B30820A7F772FC678EF80A6926A4");
        }

        private static void Check(byte[] digest, string expected, string name)
        {
            if (BitConverter.ToString(digest).Replace("-", "") != expected)
                throw new InvalidDataException("Unexpected bytes in " + name + ".");
        }

        private static Leaf Bind(string file, string name, int size, string image, string code)
        {
            string path = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, file);
            using (var sha = SHA256.Create())
            using (var stream = File.Open(path, FileMode.Open, FileAccess.Read, FileShare.Read))
            {
                if (stream.Length != 1536) throw new InvalidDataException(file);
                Check(sha.ComputeHash(stream), image, file);
                IntPtr library = LoadLibraryExW(path, IntPtr.Zero, 0x900);
                if (library == IntPtr.Zero) throw new Win32Exception();
                IntPtr entry = GetProcAddress(library, name);
                if (entry == IntPtr.Zero) throw new Win32Exception();
                byte[] actual = new byte[size];
                Marshal.Copy(entry, actual, 0, size);
                Check(sha.ComputeHash(actual), code, name);
                return (Leaf)Marshal.GetDelegateForFunctionPointer(entry, typeof(Leaf));
            }
        }

        internal static void Ready() { } // Force the type initializer before starting any worker.
    }

    // The coordinator owns the allocation. No pointer escapes to the UI.
    internal sealed class Words : IDisposable
    {
        private const long Guard = 0x6c121237a01ba5c4L;
        private readonly IntPtr[] cells;
        private IntPtr raw;

        internal Words(int count, ulong sharedInitial)
        {
            cells = new IntPtr[count+1];
            raw = Marshal.AllocHGlobal(checked(128 * (count+2)));
            try
            {
                for (int i = 0; i < cells.Length; i++)
                {
                    var p = new IntPtr(((raw.ToInt64()+135) & ~127L) + i*128);
                    cells[i] = p;
                    Marshal.WriteInt64(p, -8, Guard);
                    Marshal.WriteInt64(p, i == 0 ? unchecked((long)sharedInitial) : 0);
                    Marshal.WriteInt64(p, 8, Guard);
                }
            }
            catch { Dispose(); throw; }
        }

        internal uint TryClaim(ulong n, ulong cap)
        {
            return Native.Claim(n, cap, 0, cells[0]);
        }

        internal uint AddPrivate(int worker, ulong previous)
        {
            return Native.Sum(previous, 1, 0, cells[worker+1]);
        }

        internal ulong ReadPrivate(int worker) { return unchecked((ulong)Marshal.ReadInt64(cells[worker+1])); }
        internal ulong JoinedValue()
        {
            foreach (IntPtr p in cells)
                if (Marshal.ReadInt64(p, -8) != Guard || Marshal.ReadInt64(p, 8) != Guard)
                    throw new InvalidDataException("Guard word changed.");
            return unchecked((ulong)Marshal.ReadInt64(cells[0]));
        }

        public void Dispose()
        {
            if (raw != IntPtr.Zero) Marshal.FreeHGlobal(raw);
            raw = IntPtr.Zero;
        }
    }
}
