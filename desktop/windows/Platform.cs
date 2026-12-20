using System;
using System.IO;
using System.Text;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.Globalization;
using System.Web.Script.Serialization;

namespace Emperor.Desktop {
    internal sealed class Permit {
        public readonly string Path,Kind;
        public Permit(string name,string kind){ Path=System.IO.Path.GetFullPath(name); Kind=kind; }
    }
    // Persistent words and immutable byte snapshots survive an event. Native PDF handles do not.
    internal sealed class Session : IDisposable {
        internal readonly Machine Machine;
        internal readonly bool Graphic;
        internal long[] State=new long[9], Slots=new long[64];
        internal Dictionary<long,object> Pool=new Dictionary<long,object>();
        internal HashSet<long> Rewritten=new HashSet<long>();
        internal long Serial=0x100000000L;
        internal Pdf View;
        internal string Title="Untitled";
        internal int Current {get{return (int)State[3];}}
        internal int Zoom {get{return (int)State[4];}}
        internal int Count {get{return (int)State[2];}}
        internal bool Changed {get{return State[7]!=0;}}
        internal string Notice="";
        internal readonly Navigation Native;
        internal bool UseNative=true;
        public Session(Machine m,bool gui){
            Machine=m; Graphic=gui; State[0]=gui?1:0;
            if(gui && m.Identity==Navigation.Catalog){
                try { Native=new Navigation(); }
                catch(TypeInitializationException ex){
                    throw new InvalidDataException("Cannot verify or load folio-nav.dll. Restore the complete Folio folder.",ex);
                }
            }
        }
        public void Dispose(){ if(View!=null)View.Dispose(); if(Native!=null)Native.Dispose(); }
        internal Dictionary<string,object> Run(ActionSpec action,Dictionary<int,object> input,Action confirmRewrite=null) {
            if(UseNative && Native!=null && Native.Move(this,action,input))
                return new Dictionary<string,object>{{"action",action.id},{"turns",0},{"steps",0},{"nativeCalls",1}};
            using(var job=new Job(this,action)){
                foreach(var e in input) {
                    if(e.Key<9 || e.Key>15)throw new ArgumentException("Unknown argument register.");
                    job.Frame[e.Key]=e.Value is long?(long)e.Value:job.Put(e.Value);
                }
                Machine.Run(job,action.entry);
                return job.Commit(confirmRewrite);
            }
        }
    }
    internal sealed class Job : IDisposable {
        internal const string MetadataWarning="XMP metadata may be lost or unreadable in the saved PDF.";
        internal const string NavigationWarning="Bookmarks and internal links may disappear, stop working or point to the wrong page.";
        readonly Session session;
        readonly ActionSpec action;
        internal readonly long[] Frame=new long[32];
        readonly long[] slots;
        readonly Dictionary<long,object> pool;
        // Track opened documents, imported pages and their saved bytes by handle.
        // Only snapshot handles retained for the current view or history survive commit.
        readonly HashSet<long> rewritten;
        bool publishingRewrite;
        readonly List<IDisposable> owned=new List<IDisposable>();
        readonly Dictionary<string,object> report=new Dictionary<string,object>();
        readonly List<object> rows=new List<object>();
        readonly List<int> printPages=new List<int>();
        readonly List<KeyValuePair<Permit,byte[]>> writes=new List<KeyValuePair<Permit,byte[]>>();
        long readBytes,writeBytes,work;
        string notice="";
        Pdf printSource;
        Permit printPath;
        bool spool;
        internal int Turns;
        internal long Steps;
        internal Job(Session s,ActionSpec a){
            session=s; action=a;
            Array.Copy(s.State,Frame,9); slots=(long[])s.Slots.Clone();
            pool=new Dictionary<long,object>(s.Pool);
            rewritten=new HashSet<long>(s.Rewritten);
        }
        public void Dispose(){foreach(var item in owned)item.Dispose();}
        internal long Put(object v) {
            if(pool.Count>=300000) throw new InvalidDataException("Handle limit.");
            long k=++session.Serial; pool.Add(k,v);
            if(v is IDisposable)owned.Add((IDisposable)v);
            return k;
        }
        T Get<T>(long i) where T:class {
            object v;
            if(!pool.TryGetValue(i,out v) || !(v is T)) throw new InvalidDataException("Invalid "+typeof(T).Name+" reference.");
            return (T)v;
        }
        string S(long i){ return Get<string>(i); }
        Pdf D(long i){return Get<Pdf>(i);}
        string Literal(long n){return session.Machine.App.strings[checked((int)n)];}
        static int I(long n){if(n<0||n>Int32.MaxValue)throw new ArgumentOutOfRangeException("numeric input");return (int)n;}
        static long Size(double n){return checked((long)Math.Floor(n));}
        byte[] Read(long h, string kind,int max) {
            var p=Get<Permit>(h);
            if(p.Kind!=kind)throw new InvalidOperationException("Input capability mismatch.");
            byte[] data=Files.Read(p.Path,max);
            if((readBytes+=data.Length)>384*1024*1024)throw new InvalidDataException("Read limit.");
            return data;
        }
        void Write(Permit file,byte[] data){
            if(file.Kind!="pdfOut"&&file.Kind!="pngOut"&&file.Kind!="txtOut"&&file.Kind!="jsonOut")
                throw new InvalidOperationException("Destination capability required.");
            if((writeBytes+=data.Length)>256*1024*1024 || writes.Count>=512)
                throw new InvalidOperationException("Output size limit.");
            writes.Add(new KeyValuePair<Permit,byte[]>(file,data));
        }
        static string[] Wrap(string raw,long width,long font){
            if(width<10||width>5000||font<1||font>100)throw new ArgumentException("Text dimensions.");
            if(raw.Length>200000)throw new InvalidDataException("Text exceeds 200,000 characters.");
            var lines=new List<string>();
            foreach(string para in raw.Replace("\r\n","\n").Replace('\r','\n').Replace('\t',' ').Split('\n')){
                string line="";
                foreach(string word in para.Split(new[]{' '},StringSplitOptions.RemoveEmptyEntries)){
                    string next=line.Length==0?word:line+" "+word;
                    if(next.Length<=2048 && Pdf.Measure(next,font)<=width){line=next;continue;}
                    if(line.Length>0)lines.Add(line);
                    line="";
                    foreach(char ch in word){
                        if(Pdf.Measure(line+ch,font)>width) { lines.Add(line);line=""; }
                        line+=ch;
                    }
                }
                lines.Add(line);
                if(lines.Count>12000)throw new InvalidDataException("Too many lines.");
            }
            return lines.ToArray();
        }
        // A numeric sequence is an ordered list. A caller can request descending runs and duplicates.
        static long[] Sequence(string input,int last,int current) {
            var result=new List<long>();
            if(input.Length>8192 || last<1 || last>10000)throw new ArgumentException("Invalid range.");
            foreach(var piece in input.Split(',')){
                string x=piece.Trim();
                if(x=="current")x=(current+1).ToString();
                if(x=="all")x="1-"+last;
                var ends=x.Split('-');
                if(ends.Length<1||ends.Length>2)throw new ArgumentException("Use 1,3-5 or all.");
                int start=Int32.Parse(ends[0],NumberStyles.None,CultureInfo.InvariantCulture);
                int end=ends.Length==1?start:Int32.Parse(ends[1],NumberStyles.None,CultureInfo.InvariantCulture);
                if(start<1||end<1||start>last||end>last)throw new ArgumentException("Page numbers must be between 1 and "+last+".");
                for(int v=start;;v+=(end>start?1:-1)){
                    if(result.Count>=10000)throw new InvalidDataException("Range too large.");
                    result.Add(v-1);
                    if(v==end)break;
                }
            }
            return result.ToArray();
        }
        long At(long id,int i) {
            object item=pool[id];
            if(item is long[]) return ((long[])item)[i];
            if(item is List<long>)return ((List<long>)item)[i];
            if(item is string)return ((string)item)[i];
            return Put(((Array)item).GetValue(i));
        }
        static byte[] Png(Pdf pdf,int page,int width){
            if(width<16||width>8192)throw new ArgumentException("PNG width outside 16–8192.");
            var size=pdf.Size(page);
            int h=checked((int)Math.Max(1,Math.Round(width*size.Height/size.Width)));
            using(var b=pdf.Render(page,width,h,false))
            using(var m=new MemoryStream()){b.Save(m,ImageFormat.Png);return m.ToArray();}
        }
        static Bitmap BitmapFrom(byte[] data){
            using(var ms=new MemoryStream(data))
            using(var img=Image.FromStream(ms,false,true)){
                if((long)img.Width*img.Height>24000000) throw new ArgumentException("Image exceeds 24 million pixels.");
                return new Bitmap(img);
            }
        }
        internal long Call(int op,long[] v){
            long a=v[0],b=v[1],c=v[2],d=v[3],e=v[4],f=v[5],g=v[6];
            switch(op){
            case 1:return a;
            case 2:return slots[I(a)];
            case 3:slots[I(a)]=b;return 0;
            case 4:throw new InvalidOperationException(Literal(a));
            case 5:if(a==0)throw new ArgumentException(Literal(b));return 0;
            case 6:return Put(Literal(a));
            case 7: {
                var item=pool[a];
                if(item is string)return S(a).Length;
                if(item is List<long>)return ((List<long>)item).Count;
                return ((Array)item).Length;
            }
            case 8:return At(a,I(b));
            case 9:return Put(Read(a,"pdfIn",96*1024*1024));
            case 10:{
                var output=Get<Permit>(a);
                Write(output,Get<byte[]>(b));
                if(output.Kind=="pdfOut"&&rewritten.Contains(b))publishingRewrite=true;
                return 0;
            }
            case 11:return Put(new UTF8Encoding(false,true).GetString(Get<byte[]>(a)));
            case 12:return Put(Path.GetFileName(Get<Permit>(a).Path));
            case 13:return Put(S(a)+S(b));
            case 14:return Put(a.ToString(CultureInfo.InvariantCulture));
            case 15:return Put(new List<long>());
            case 16:Get<List<long>>(a).Add(b);return 0;
            case 17:report.Add(Literal(a),c==0?(object)b:S(b));return 0;
            case 18:if(pool[a] is string)return a;return Put(new UTF8Encoding(false,true).GetString(Read(a,"textIn",1048576)).TrimStart('\uFEFF'));
            case 19:return Put(Wrap(S(a),b,c));
            case 20:return Put(Pdf.Create());
            case 21:{
                long doc=Put(Pdf.Open(Get<byte[]>(a)));
                rewritten.Add(doc);
                return doc;
            }
            case 22:{
                long bytes=Put(D(a).Save());
                if(rewritten.Contains(a))rewritten.Add(bytes);
                return bytes;
            }
            case 23:return D(a).Count;
            case 24:return Size(D(a).Size(I(b)).Width);
            case 25:return Size(D(a).Size(I(b)).Height);
            case 26:return D(a).Rotation(I(b));
            case 27:D(a).SetRotation(I(b),I(c));return 0;
            case 28:
                D(a).Import(D(b),I(c),I(d));
                if(rewritten.Contains(b))rewritten.Add(a);
                return 0;
            case 29:D(a).Remove(I(b));return 0;
            case 30:D(a).Blank(I(b),I(c),I(d));return 0;
            case 31:D(a).AddText(I(b),S(c),I(d),I(e),I(f),I(g));return 0;
            case 32:D(a).Rect(I(b),I(c),I(d),I(e),I(f),I(g));return 0;
            case 33:{string t=D(a).Text(I(b));if((work+=t.Length)>12000000)throw new Exception("Text limit.");return Put(t);}
            case 34:return Put(D(a).Metadata(Literal(b)));
            case 35:return Put(Png(D(a),I(b),I(c)));
            case 36:D(a).AddImage(I(b),Get<Bitmap>(c),I(d),I(e),I(f),I(g));return 0;
            case 37:return Put(BitmapFrom(Read(a,"imageIn",32*1024*1024)));
            case 38:return Get<Bitmap>(a).Width;
            case 39:return Get<Bitmap>(a).Height;
            case 40:return S(a).IndexOf(S(b),StringComparison.OrdinalIgnoreCase)>=0?1:0;
            case 41:
                if(printSource!=null&&printSource!=D(a))throw new InvalidOperationException("Print source changed.");
                printSource=D(a);
                if(I(b)>=printSource.Count||printPages.Count>=512)throw new InvalidOperationException("Print page limit.");
                printPages.Add(I(b)); return 0;
            case 42:
                if(spool || printPages.Count==0 || action.area!="print")throw new InvalidOperationException("Print authority required.");
                spool=true;
                if(a!=0){printPath=Get<Permit>(a);if(printPath.Kind!="pdfOut")throw new Exception("Print destination.");}
                return 0;
            case 43:return Put(Sequence(S(a),I(b),I(c)));
            case 44:return Put(new StringBuilder());
            case 45:{
                var builder=Get<StringBuilder>(a);
                if(builder.Length+S(b).Length>12000000)throw new InvalidOperationException("Output text too large.");
                builder.AppendLine(S(b));return 0;
            }
            case 46:return Put(Encoding.UTF8.GetBytes(pool[a].ToString()));
            case 47:Get<List<long>>(a).Reverse();return 0;
            case 48:{
                var obj=Get<IDisposable>(a); owned.Remove(obj); obj.Dispose();pool.Remove(a);return 0;
            }
            case 49:notice=S(a);report["message"]=notice;return 0;
            case 50:return Get<List<long>>(a).Contains(b)?1:0;
            case 51:return checked((long)Math.Ceiling(Pdf.Measure(S(a),I(b))));
            case 52:return Put(Encoding.UTF8.GetBytes(new JavaScriptSerializer().Serialize(report)));
            case 55:{
                var folder=Get<Permit>(a);
                if(folder.Kind!="folderOut"||b<1||b>10000)throw new Exception("Output folder required.");
                return Put(new Permit(Files.Fresh(Path.Combine(folder.Path,"page-"+b.ToString("D4")+".pdf"),".pdf"),"pdfOut"));
            }
            case 57:D(a).AddText(I(b),Literal(c),I(d),I(e),I(f),I(g));return 0;
            case 58:notice=Literal(a);return 0;
            case 59:return Put(S(a).Replace("\r"," ").Replace("\n"," "));
            case 60:return Put(session.Machine.App.arrays[I(a)]);
            case 61:{
                var dir=Get<Permit>(a);
                if(dir.Kind!="folderIn")throw new IOException("Folder permission required.");
                var names=new List<Permit>();
                foreach(var path in Directory.EnumerateFiles(dir.Path,"*.pdf",SearchOption.TopDirectoryOnly)){
                    if(!String.Equals(Path.GetExtension(path),".pdf",StringComparison.OrdinalIgnoreCase))continue;
                    if((File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)continue;
                    if(names.Count>=2048)throw new IOException("Choose a folder with at most 2,048 PDFs.");
                    names.Add(new Permit(path,"pdfIn"));
                }
                names.Sort((l,r)=>StringComparer.OrdinalIgnoreCase.Compare(l.Path,r.Path));
                return Put(names.ToArray());
            }
            case 62:case 63:{
                var item=Get<Permit>(a);
                if(item.Kind!="pdfIn")throw new IOException("Input permission required.");
                var fi=new FileInfo(item.Path);
                if(op==62)return fi.Length;
                return Put(fi.LastWriteTimeUtc.ToString("yyyy-MM-dd HH:mm:ss",CultureInfo.InvariantCulture));
            }
            case 64:rows.Add(new object[]{S(a),b,S(c)});return 0;
            case 65:D(a).Move(Get<List<long>>(b).ConvertAll(I).ToArray(),I(c));return 0;
            default:throw new InvalidOperationException("Unavailable service.");
            }
        }

        internal Dictionary<string,object> Commit(Action confirmRewrite=null) {
            if(spool&&writes.Count!=0)throw new Exception("Print jobs are separate from file writes.");
            var keep=new Dictionary<long,object>();
            long retained=0;
            foreach(long x in slots) if(x>=0x100000000L&&!keep.ContainsKey(x)){
                var bytes=Get<byte[]>(x); retained+=bytes.Length;keep[x]=bytes;
            }
            string title=Frame[8]==0?"Untitled":S(Frame[8]);
            if(Frame[8]!=0) keep[Frame[8]]=title;
            bool change=session.Graphic && session.State[1]!=Frame[1];
            Pdf next=null;
            try {
                if(session.Graphic && Frame[1]!=0){
                    var current=Get<byte[]>(Frame[1]);
                    if(!keep.ContainsKey(Frame[1]))retained+=current.Length;
                    keep[Frame[1]]=current;
                    if(retained>384L*1024*1024)throw new InvalidOperationException("Snapshot budget exceeded. Save and reopen to free history.");
                    if(change)next=Pdf.Open(current);
                    var doc=change?next:session.View;
                    if(doc.Count!=I(Frame[2])||I(Frame[3])>=doc.Count||(Frame[4]!=0&&(Frame[4]<25||Frame[4]>500)))
                        throw new InvalidDataException("Invalid presentation state.");
                }
                if(action.area=="table")report["rows"]=rows;
                report["action"]=action.id;
                report["turns"]=Turns;
                report["steps"]=Steps;
                if(publishingRewrite){
                    report["warnings"]=new[]{
                        new {code="xmp_metadata",message=MetadataWarning},
                        new {code="pdf_navigation",message=NavigationWarning}
                    };
                    // A split is one decision. Cancellation precedes every file write.
                    if(confirmRewrite!=null)confirmRewrite();
                }
                if(spool){
                    Spool.Send(printSource,printPages,printPath==null?null:printPath.Path);
                    report["printed"]=printPages.Count;
                    if(printPath!=null)report["output"]=printPath.Path;
                }
                var paths=new List<string>();
                foreach(var p in writes) {
                    Files.Write(p.Key.Path,p.Value);
                    paths.Add(p.Key.Path);
                }
                if(paths.Count!=0)report["files"]=paths;
                if(session.Graphic) {
                    if(change) {
                        var prior=session.View;session.View=next;next=null;
                        if(prior!=null)prior.Dispose();
                    }
                    Array.Copy(Frame,session.State,9);
                    session.Slots=slots; session.Pool=keep;
                    rewritten.IntersectWith(keep.Keys);
                    session.Rewritten=rewritten;
                    session.Title=title;session.Notice=notice;
                }
                return report;
            } finally { if(next!=null)next.Dispose(); }
        }
    }
}
