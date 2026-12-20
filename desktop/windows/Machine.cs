using System;
using System.IO;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Text;
using System.Runtime.InteropServices;
using System.Web.Script.Serialization;

namespace Emperor.Desktop {
    // A bundle contains only data and profile 1 images. Nothing loads plug-in code from it.
    public sealed class Field {
        public string id, label, type, hint, initial;
        public int index, min, max;
        public string[] items;
    }
    public sealed class ActionSpec {
        public string id, title, icon, group, hint, key, area;
        public int entry;
        public bool ui, cli, edit, active, replace;
        public Field[] fields;
    }
    public sealed class Spec {
        public string name, version, tagline, home, load;
        public int abi;
        public long[][][] arrays;
        public string[] strings, groups;
        public ActionSpec[] actions;
        public string[] images;
        public Dictionary<string,string> pins,bindings;
        public ActionSpec Find(string name) {
            foreach(var a in actions) if(a.id==name) return a;
            throw new ArgumentException("Unknown action. Use --help for available commands.");
        }
    }
    internal sealed class Machine : IDisposable {
        [DllImport("emperor.dll",CallingConvention=CallingConvention.Cdecl)]
        static extern void emp_run(IntPtr mailbox);
        readonly IntPtr mem, box;
        internal readonly Spec App;
        internal readonly string Identity;
        internal readonly byte[][] Code;
        public Machine(string folder) {
            var bytes=Files.Read(Path.Combine(folder,"application.json"),1900000);
            using(var hash=SHA256.Create()) {
                string identity=BitConverter.ToString(hash.ComputeHash(bytes)).Replace("-","").ToLowerInvariant();
                Identity=identity;
                if(identity!=File.ReadAllText(Path.Combine(folder,"application.sha256")).Trim())
                    throw new InvalidDataException("Application catalog identity mismatch.");
            }
            App=new JavaScriptSerializer().Deserialize<Spec>(new UTF8Encoding(false,true).GetString(bytes));
            if(App==null || App.abi!=1 || App.images==null || App.images.Length==0 || App.images.Length>2048) throw new Exception("Application catalog is invalid.");
            Code=new byte[App.images.Length+1][];
            using(var hash=SHA256.Create()) for(int n=1;n<Code.Length;n++){
                string path=App.images[n-1];
                if(!System.Text.RegularExpressions.Regex.IsMatch(path,@"\A[a-z0-9_-]+\.emp\z")) throw new Exception("Invalid image name.");
                var data=Files.Read(Path.Combine(folder,"images",path),8208);
                if(data.Length<24 || data[5]!=1 || BitConverter.ToUInt16(data,10)!=256 || BitConverter.ToUInt16(data,12)!=256 ||
                   BitConverter.ToString(hash.ComputeHash(data)).Replace("-","").ToLowerInvariant()!=App.pins[path])
                    throw new Exception("Image identity or interface mismatch. "+path);
                Code[n]=data;
            }
            var entries=new HashSet<string>();
            foreach(var a in App.actions) {
                if(a.entry<1||a.entry>=Code.Length||!entries.Add(a.id))throw new Exception("Invalid entry point.");
                var regs=new HashSet<int>();
                foreach(var f in a.fields)if(f.index<9||f.index>15||!regs.Add(f.index))throw new Exception("Invalid input binding.");
            }
            if(App.bindings!=null)foreach(var e in App.bindings)App.Find(e.Value);
            mem=Marshal.AllocHGlobal(16399); box=new IntPtr((mem.ToInt64()+15)&~15L);
        }
        public void Dispose(){ Marshal.FreeHGlobal(mem); }
        internal void Run(Job j,int pc){
            long remaining=16000000;
            while(pc!=0) {
                if(pc<1 || pc>=Code.Length || ++j.Turns>200000 || remaining<=0) throw new Exception("Application event limit.");
                var image=Code[pc];
                Marshal.WriteInt32(box,496,image.Length);
                Marshal.WriteInt32(box,500,256);
                Marshal.WriteInt32(box,504,(int)Math.Min(remaining,1048576));
                Marshal.WriteInt32(box,508,0);
                Marshal.Copy(j.Frame,0,IntPtr.Add(box,512),32);
                Marshal.Copy(image,0,IntPtr.Add(box,1024),image.Length);
                emp_run(box);
                var status=Marshal.ReadInt32(box);
                if(status!=0 || Marshal.ReadInt32(box,12)!=256)
                    throw new InvalidDataException(String.Format("Engine status {0} at {1} + {2}",status,App.images[pc-1],Marshal.ReadInt32(box,4)));
                var cost=Marshal.ReadInt32(box,8);
                if(cost<=0 || cost>remaining) throw new Exception("Step accounting.");
                j.Steps+=cost; remaining-=cost;
                int next=checked((int)Marshal.ReadInt64(box,16));
                if(next<0 || next>=Code.Length) throw new Exception("Unknown continuation.");
                uint selected=0;
                for(int q=0;q<4;q++) {
                    long op=Marshal.ReadInt64(box,32+64*q);
                    if(op<0||op>8191)throw new InvalidDataException("Service tag.");
                    if(op<256)continue;
                    uint bit=1U<<(int)(op>>8);
                    if((selected&bit)!=0)throw new InvalidDataException("Conflicting frame destinations.");
                    selected|=bit;
                }
                for(int q=0;q<4;q++){
                    int off=32+64*q;
                    long ins=Marshal.ReadInt64(box,off);
                    if(ins==0) continue;
                    if(ins<1 || ins>8191) throw new InvalidDataException("Service number.");
                    var args=new long[7];
                    Marshal.Copy(IntPtr.Add(box,off+8),args,0,7);
                    int dst=(int)(ins>>8);
                    long result=j.Call((int)(ins&255),args);
                    if(dst!=0) j.Frame[dst]=result;
                }
                pc=next;
            }
        }
    }
    internal static class Files {
        public static byte[] Read(string p,int cap) {
            using(var f=File.Open(p,FileMode.Open,FileAccess.Read,FileShare.Read)){
                if(f.Length<1 || f.Length>cap) throw new IOException("Empty or oversized file.");
                byte[] b=new byte[(int)f.Length];
                int n=0; while(n<b.Length) {
                    int k=f.Read(b,n,b.Length-n);
                    if(k<=0)throw new EndOfStreamException();
                    n+=k;
                }
                return b;
            }
        }
        public static void Write(string p,byte[] b) {
            // Same-directory, create-only publication. Existing paths are never replaced.
            string temp=Path.Combine(Path.GetDirectoryName(p),Guid.NewGuid().ToString("N")+".tmp");
            bool mine=false;
            try {
                using(var f=File.Open(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                    mine=true;
                    f.Write(b,0,b.Length); f.Flush(true);
                }
                File.Move(temp,p); mine=false;
            } finally { if(mine && File.Exists(temp)) File.Delete(temp); }
        }
        public static string Fresh(string p,string ext) {
            if(String.IsNullOrWhiteSpace(p) || !Path.GetExtension(p).Equals(ext,StringComparison.OrdinalIgnoreCase))
                throw new ArgumentException("Choose a new "+ext+" file.");
            var full=Path.GetFullPath(p);
            if(File.Exists(full)||Directory.Exists(full)||full.IndexOf(':',2)>=0||!Directory.Exists(Path.GetDirectoryName(full)))
                throw new IOException("Choose a new file name in an existing folder. Existing files are protected.");
            return full;
        }
    }
}
