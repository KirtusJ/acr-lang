using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Cryptography;

namespace Emperor.Desktop {
    // Only the exact Folio catalog gets native navigation. Alternate applications
    // still own the meaning of their actions, even if they use the same names.
    internal sealed class Navigation : IDisposable {
        internal const string Catalog="3e809d76f64afa7075a55cb29e2e5efd704f26b232fe4d99ba256ff58e9bf391";
        const string Approved="936A1B140202A8618A2B4449C068CAD4431BDF2433A03FA42E214AC8DD982446";
        [DllImport("kernel32.dll",ExactSpelling=true,CharSet=CharSet.Unicode,SetLastError=true)]
        static extern IntPtr LoadLibraryExW(string path, IntPtr file, uint flags);
        [DllImport("kernel32.dll",ExactSpelling=true,CharSet=CharSet.Ansi,SetLastError=true)]
        static extern IntPtr GetProcAddress(IntPtr lib, string name);
        [UnmanagedFunctionPointer(CallingConvention.Winapi)]
        delegate uint Leaf(ulong a, ulong b, ulong c, IntPtr dest);
        static readonly Leaf[] functions;
        static Navigation() {
            var names=new[]{"admit","fit","next","page","prev","zoomin","zoomout"};
            string path=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"folio-nav.dll");
            functions=new Leaf[names.Length];
            using(var file=File.Open(path,FileMode.Open,FileAccess.Read,FileShare.Read))
            using(var sha=SHA256.Create()){
                if(file.Length!=2048 || BitConverter.ToString(sha.ComputeHash(file)).Replace("-","")!=Approved)
                    throw new InvalidDataException("Unexpected Folio navigation library.");
                byte[] raw;
                file.Position=0;
                using(var reader=new BinaryReader(file,System.Text.Encoding.ASCII,true)){
                    raw=reader.ReadBytes(2048);
                    if(raw.Length!=2048)throw new EndOfStreamException();
                }
                var lib=LoadLibraryExW(path,IntPtr.Zero,0x900);
                if(lib==IntPtr.Zero)throw new Win32Exception();
                for(int i=0;i<names.Length;i++){
                    var p=GetProcAddress(lib,names[i]);
                    if(p==IntPtr.Zero)throw new Win32Exception();
                    if(raw[880+i]<1||raw[880+i]>128)throw new InvalidDataException("Invalid leaf length.");
                    for(int j=0;j<raw[880+i];j++)
                        if(Marshal.ReadByte(p,j)!=raw[1024+i*128+j])throw new InvalidDataException("Mapped leaf mismatch.");
                    functions[i]=(Leaf)Marshal.GetDelegateForFunctionPointer(p,typeof(Leaf));
                }
            }
        }

        // The session and its result slot belong to the UI thread only.
        readonly int owner=System.Threading.Thread.CurrentThread.ManagedThreadId;
        IntPtr slot=Marshal.AllocHGlobal(8);
        public void Dispose(){ if(slot!=IntPtr.Zero){Marshal.FreeHGlobal(slot);slot=IntPtr.Zero;} }
        uint Call(int op,ulong a,ulong b,ulong c,out long result){
            if(slot==IntPtr.Zero)throw new ObjectDisposedException("Navigation");
            if(owner!=System.Threading.Thread.CurrentThread.ManagedThreadId)
                throw new InvalidOperationException("Use the navigation slot on its owner thread.");
            Marshal.WriteInt64(slot,-1L);
            uint status=functions[op](a,b,c,slot);
            result=status==0?Marshal.ReadInt64(slot):0;
            return status;
        }
        internal bool Admit(long used,long bytes,long limit,out long total) {
            if(used<0||bytes<0||limit<0)throw new ArgumentOutOfRangeException();
            uint status=Call(0,(ulong)used,(ulong)bytes,(ulong)limit,out total);
            if(status==37)return false;
            if(status!=0||total<used||total>limit||total-used!=bytes)throw new InvalidDataException("Invalid cache accounting.");
            return true;
        }
        internal bool Move(Session s,ActionSpec action,Dictionary<int,object> input) {
            if(s.View==null || s.Count<1 || s.Count>10000 || s.Current<0 || s.Current>=s.Count ||
               (s.Zoom!=0&&(s.Zoom<25||s.Zoom>500)) || action.group!="nav")return false;
            int op;
            ulong k=0;
            switch(action.id) {
            case "fit": op=1;break;
            case "next": op=2;break;
            case "page":
                object value;
                if(input.Count!=1||!input.TryGetValue(11,out value)||!(value is long)||(long)value<1)return false;
                k=(ulong)(long)value;op=3;break;
            case "prev": op=4;break;
            case "in": op=5;break;
            case "out": op=6;break;
            default:return false;
            }
            if(op!=3 && input.Count!=0)return false;
            bool zoom=op==1||op>=5;
            long result;
            uint rc=Call(op,(ulong)(zoom?s.Zoom:s.Current),(ulong)s.Count,k,out result);
            if(rc==37&&op==3)throw new InvalidOperationException("That page is outside the document.");
            if(rc!=0)throw new InvalidDataException("Native navigation status "+rc);
            if((op==2 && result!=Math.Min(s.Count-1,s.Current+1)) ||
               (op==3 && result!=(long)k-1) || (op==4 && result!=Math.Max(0,s.Current-1)))
                throw new InvalidDataException("Invalid page transition.");
            if(zoom?(result!=0&&(result<25||result>500)):(result<0||result>=s.Count))
                throw new InvalidDataException("Invalid presentation state.");
            s.State[zoom?4:3]=result;
            s.Notice="";
            return true;
        }
    }
}
