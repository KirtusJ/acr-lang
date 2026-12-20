using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Threading.Tasks;

namespace Emperor.Desktop {
    // A window owns this queue, the cache and all completed bitmaps. The sole
    // worker sees one immutable key and owns its result until the task ends.
    internal sealed class DisplayQueue : IDisposable {
        internal struct Key : IEquatable<Key> {
            internal readonly Pdf View;
            internal readonly int Page, Width, Height, Zoom;
            internal readonly float Scale;
            internal readonly bool Small;
            internal Key(Pdf view,int page,int width,int height,int zoom,float scale,bool small){
                View=view;Page=page;Width=width;Height=height;Zoom=zoom;Scale=scale;Small=small;
            }
            public bool Equals(Key k){
                return View==k.View && Page==k.Page && Width==k.Width && Height==k.Height &&
                       Scale==k.Scale && Zoom==k.Zoom && Small==k.Small;
            }
        }
        internal sealed class Tile : IDisposable {
            internal readonly Key Key;
            internal readonly int Width,Height;
            internal readonly Bitmap Image;
            internal readonly long Bytes;
            internal Tile(Key key,int width,int height,Bitmap image){
                Key=key; Width=width; Height=height; Image=image;
                Bytes=4L*image.Width*image.Height;
            }
            public void Dispose(){ Image.Dispose(); }
        }
        internal sealed class Work {
            internal readonly Key Key;
            internal volatile bool Cancel;
            internal Task<Tile> Task;
            internal Work(Key k){Key=k;}
            internal Tile Render(){
                if(Cancel)return null;
                SizeF pt=Key.View.Size(Key.Page);
                if(Cancel)return null;
                double ratio=Key.Zoom==0?Math.Min((double)Key.Width/pt.Width,(double)Key.Height/pt.Height):Key.Zoom/75.0;
                float scale=Key.Scale;
                int bound=Key.Small?1024:11000;
                int area=Key.Small?512000:18000000;
                ratio=Math.Min(ratio,Math.Min(bound/(scale*Math.Max(pt.Width,pt.Height)),
                                               Math.Sqrt(area/(scale*scale*pt.Width*pt.Height))));
                int w=Math.Max(1,(int)(pt.Width*ratio)),h=Math.Max(1,(int)(pt.Height*ratio));
                int x=Math.Max(1,(int)(w*scale)),y=Math.Max(1,(int)(h*scale));
                Bitmap b=Key.View.Render(Key.Page,x,y,false,()=>Cancel);
                try {return new Tile(Key,w,h,b);}
                catch {b.Dispose();throw;}
            }
        }

        internal const long Limit=96L*1024*1024;
        internal const int MaxThumbs=12;
        readonly List<Tile> cache=new List<Tile>();
        readonly List<Key> visible=new List<Key>();
        readonly Navigation native;
        // A manually pumped thread can have a pool SynchronizationContext.
        // Always post to the actual window that owns the cache.
        readonly System.Windows.Forms.Control ui;
        readonly int owner=System.Threading.Thread.CurrentThread.ManagedThreadId;
        Work running;
        volatile bool disposed;
        internal string Error { get; private set; }
        internal long Used { get; private set; }
        internal int Started,Accepted,Discarded,PeakCount;
        internal long PeakBytes;
        internal bool CompleteFrame {get;private set;}
        internal bool Idle { get { return running==null; } }
#if DISPLAY_TESTS
        internal bool AwaitingPublication {get{return running!=null && running.Task.IsCompleted;}}
        internal Action<Key> BeforeRender { get; set; }
#endif

        internal DisplayQueue(Navigation nav,System.Windows.Forms.Control window){native=nav;ui=window;}
        internal void Begin(){visible.Clear();CompleteFrame=true;}
        internal Tile Find(Key k) {
            for(int i=cache.Count-1;i>=0;i--){
                if(!cache[i].Key.Equals(k))continue;
                Tile hit=cache[i];
                if(i!=cache.Count-1){cache.RemoveAt(i);cache.Add(hit);}
                return hit;
            }
            return null;
        }
        internal Tile Show(Key k){
            visible.Add(k);
            var found=Find(k);
            if(found==null)CompleteFrame=false;
            return found;
        }
        internal void End(){
            if(disposed||Error!=null)return;
            if(running!=null){
                if(running.Task.IsCompleted){Finish(running);return;}
                if(!visible.Contains(running.Key)||
                   (running.Key.Small&&visible.Count!=0&&!visible[0].Small&&Find(visible[0])==null))
                    running.Cancel=true;
                return;
            }
            foreach(var key in visible){
                if(Find(key)!=null)continue;
                var work=new Work(key);
#if DISPLAY_TESTS
                var hook=BeforeRender;
                work.Task=Task.Run(delegate {
                    if(hook!=null)hook(key);
                    return work.Render();
                });
#else
                work.Task=Task.Run((Func<Tile>)work.Render);
#endif
                running=work;Started++;
                // No worker waits on this continuation. Dispose can join the
                // rendering task even if the message loop has already ended.
                work.Task.ContinueWith(t=>{
                    if(disposed)return;
                    // If the HWND was recreated, End also harvests completed
                    // tasks on repaint. On final close Dispose does it directly.
                    try { ui.BeginInvoke((Action)(()=>Finish(work))); }
                    catch(InvalidOperationException){}
                    catch(System.ComponentModel.InvalidAsynchronousStateException){}
                },TaskScheduler.Default);
                break;
            }
        }

        bool Fits(Tile tile,out long updated){
            if(native!=null)return native.Admit(Used,tile.Bytes,Limit,out updated);
            updated=checked(Used+tile.Bytes);
            return updated<=Limit;
        }
        void Store(Tile tile){
            long updated;
            while(!Fits(tile,out updated)||cache.Count>=32){
                int victim=cache.FindIndex(t=>!visible.Contains(t.Key));
                if(victim<0)throw new InvalidDataException("Visible page budget exceeded.");
                Tile old=cache[victim];
                cache.RemoveAt(victim);Used-=old.Bytes;old.Dispose();
            }
            cache.Add(tile);Used=updated;
            PeakBytes=Math.Max(PeakBytes,Used);PeakCount=Math.Max(PeakCount,cache.Count);
        }

        void Finish(Work work){
            if(System.Threading.Thread.CurrentThread.ManagedThreadId!=owner)
                throw new InvalidOperationException("Display publication outside the window thread.");
            if(running!=work)return;
            running=null;
            Tile tile=null;
            try {
                tile=work.Task.GetAwaiter().GetResult();
                if(disposed || work.Cancel || !visible.Contains(work.Key) || tile==null)Discarded++;
                else { Store(tile);tile=null;Accepted++; }
            } catch(Exception e){
                if(!work.Cancel&&!disposed&&visible.Contains(work.Key))Error=e.Message;
                else Discarded++;
            } finally { if(tile!=null)tile.Dispose(); }
            if(!disposed){ui.Invalidate();End();}
        }
        internal void Supersede(bool clear){
            visible.Clear();
            Error=null;
            if(running!=null)running.Cancel=true;
            if(clear){
                foreach(var tile in cache)tile.Dispose();
                cache.Clear();Used=0;
            }
        }
        public void Dispose(){
            if(disposed)return;
            disposed=true;
            Supersede(true);
            if(running!=null)Finish(running);
        }
    }
}
