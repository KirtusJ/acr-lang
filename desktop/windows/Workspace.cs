using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.Windows.Forms;
using System.IO;

namespace Emperor.Desktop {
    // The form knows the desktop presentation contract. Event entries come from the catalog.
    internal sealed class Workspace : Form {
        readonly Session s;
        readonly Spec cfg;
        readonly string initial;
        sealed class Hit {
            internal Rectangle r;
            internal string id;
            internal int page;
        }
        readonly List<Hit> buttons=new List<Hit>();
        internal readonly DisplayQueue Display;
        internal DisplayQueue.Tile Presented {get;private set;}
        readonly Dictionary<string,Font> fonts=new Dictionary<string,Font>();
        readonly ToolTip tip=new ToolTip{InitialDelay=500,ReshowDelay=150};
        const int top=68,bottom=46;
        int left,right,first,panX,panY,limX,limY,toolScroll,toolMax,thumbCount;
        int W,H;
        float scale;
        string hover="",renderError="";
        bool busy;
        Point? drag;
        static readonly Color navy=C(0x102b38),soft=C(0xe7edef),muted=C(0x546a75),line=C(0xdde5e7),
            teal=C(0x00766b),pale=C(0xd9f2ec),paper=C(0xffffff),gold=C(0xfcbd64);
        static Color C(int rgb){return Color.FromArgb(unchecked((int)0xff000000)|rgb);}
        internal Workspace(Session session,string path) {
            s=session;cfg=s.Machine.App;initial=path;
            Display=new DisplayQueue(s.UseNative?s.Native:null,this);
            SizeChanged+=delegate { Presented=null;renderError="";Display.Supersede(false); };
            using(var g=CreateGraphics())scale=Math.Max(1,g.DpiX/96f);
            Font=new Font("Segoe UI",10);
            Text=cfg.name; BackColor=soft;DoubleBuffered=true;
            StartPosition=FormStartPosition.CenterScreen;
            Size workSize=Screen.FromControl(this).WorkingArea.Size;
            MinimumSize=new Size(Math.Min(workSize.Width,(int)(760*scale)),Math.Min(workSize.Height,(int)(540*scale)));
            ClientSize=new Size(Math.Min(workSize.Width-20,(int)(1270*scale)),Math.Min(workSize.Height-55,(int)(827*scale)));
            ResizeRedraw=true;KeyPreview=true;
            AllowDrop=true;
            DragEnter+=(o,e)=>{if(e.Data.GetDataPresent(DataFormats.FileDrop))e.Effect=DragDropEffects.Copy;};
            DragDrop+=(o,e)=>{var a=e.Data.GetData(DataFormats.FileDrop) as string[];if(a!=null&&a.Length==1)Choose(cfg.load,0,a[0]);};
            Shown+=(o,e)=>Choose(initial==null?cfg.home:cfg.load,0,initial);
            FormClosing+=(o,e)=>{if(busy||!MayDiscard())e.Cancel=true;};
        }
        bool MayDiscard(){
            return !s.Changed||MessageBox.Show(this,"Discard your unsaved changes? Choose No to keep working and save a copy.",
                cfg.name,MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)==DialogResult.Yes;
        }
        void ClearCache(){ Presented=null;renderError="";Display.Supersede(true); }
        protected override void Dispose(bool disposing) {
            if(disposing){ Display.Dispose();Presented=null;foreach(var f in fonts.Values)f.Dispose();fonts.Clear();tip.Dispose(); }
            base.Dispose(disposing);
        }
        void ConfirmRewrite(){
            UseWaitCursor=false;
            string message=Job.MetadataWarning+"\n"+Job.NavigationWarning+
                "\n\nKeep the original files and check the saved copies. Continue saving?";
            if(MessageBox.Show(this,message,cfg.name,MessageBoxButtons.OKCancel,
                MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.OK)
                throw new OperationCanceledException();
            UseWaitCursor=true;
        }
        internal Dictionary<string,object> Execute(ActionSpec a,Dictionary<int,object> request,Action confirmRewrite=null){
            var prior=s.View;var current=s.Current;int zoom=s.Zoom;
            if(a.group!="nav")Display.Supersede(false);
            Dictionary<string,object> result;
            try { result=s.Run(a,request,confirmRewrite); }
            finally { Invalidate(); }
            if(prior!=s.View||current!=s.Current||zoom!=s.Zoom) {
                panX=panY=0;renderError="";Presented=null;
                Display.Supersede(prior!=s.View);
                if(s.Current<first||s.Current>=first+thumbCount) first=Math.Max(0,s.Current-1);
            }
            Text=s.Title+(s.Changed?" *":"")+"   —   "+cfg.name;
            Invalidate();
            return result;
        }
        static bool VisibleField(ActionSpec a,Field f) {
            return !(a.active&&f.index==9)&&!(a.edit&&f.index==10)&&!(a.replace&&f.index==10);
        }
        bool EnabledAction(ActionSpec a) {
            return !a.active||s.View!=null;
        }
        internal void Choose(string id,int number=0,string path=null) {
            if(busy)return;
            if(id=="menu"){MenuList();return;}
            try {
                var a=cfg.Find(id);
                if(!EnabledAction(a))return;
                if(a.replace&&!MayDiscard())return;
                var input=new Dictionary<int,object>();
                var visible=new List<Field>();
                foreach(var f in a.fields)if(VisibleField(a,f))visible.Add(f);
                if(path!=null)input[visible[0].index]=Program.Bind(visible[0],new[]{path},true);
                else if(number!=0)input[visible[0].index]=Program.Bind(visible[0],new[]{number.ToString()},true);
                else if(visible.Count==1&&Entry.IsPath(visible[0])){
                    string[] paths=Entry.Browse(this,visible[0]);
                    if(paths==null)return;
                    input[visible[0].index]=Program.Bind(visible[0],paths,true);
                } else if(visible.Count!=0){
                    using(var e=new Entry(a,visible)){
                        if(e.ShowDialog(this)!=DialogResult.OK)return;
                        input=e.Values;
                    }
                }
                busy=true;UseWaitCursor=true;
                var report=Execute(a,input,ConfirmRewrite);
                if(a.area=="table"){
                    string[] selection=Table.Pick(this,a.title,(List<object>)report["rows"],((Permit)input[11]).Path);
                    if(selection!=null){
                        busy=false;UseWaitCursor=false;
                        if(selection.Length==1)Choose(cfg.load,0,selection[0]);
                        else if(MayDiscard()){
                            var merge=cfg.Find(cfg.bindings["combine"]);
                            foreach(var f in merge.fields)if(f.type=="pdfList") {
                                Execute(merge,new Dictionary<int,object>{{f.index,Program.Bind(f,selection,true)}});break;
                            }
                        }
                    }
                }
                if(a.area=="report"){
                    var text=new System.Text.StringBuilder();
                    foreach(var item in report)if(item.Key!="steps"&&item.Key!="turns"&&item.Key!="action")
                        text.AppendLine(item.Key.Replace('_',' ')+"     "+item.Value);
                    MessageBox.Show(this,text.ToString(),a.title,MessageBoxButtons.OK,MessageBoxIcon.Information);
                }
            } catch(OperationCanceledException){ }
              catch(Exception e){ MessageBox.Show(this,e.Message,cfg.name,MessageBoxButtons.OK,MessageBoxIcon.Warning); }
            finally {busy=false;UseWaitCursor=false;Invalidate();}
        }
        void MenuList(){
            var menu=new ContextMenuStrip {Font=Font,ShowImageMargin=false};
            string prev="";
            var groups=new Dictionary<string,ToolStripMenuItem>();
            foreach(var a in cfg.actions)if(a.ui) {
                var act=a;
                bool sub=Array.IndexOf(cfg.groups,a.group)>=0;
                if(!sub&&prev!=""&&prev!=a.group)menu.Items.Add(new ToolStripSeparator());
                if(sub&&!groups.ContainsKey(a.group)){
                    var tab=new ToolStripMenuItem(a.group);menu.Items.Add(tab);groups.Add(a.group,tab);
                }
                prev=a.group;
                var button=new ToolStripMenuItem(a.title){Enabled=EnabledAction(a),ShortcutKeyDisplayString=a.key??""};
                button.Click+=(o,e)=>Choose(act.id);
                if(sub)groups[a.group].DropDownItems.Add(button);else menu.Items.Add(button);
            }
            menu.Closed+=(o,e)=>BeginInvoke((Action)menu.Dispose);
            menu.Show(this,new Point((int)(12*scale),(int)(top*scale)));
        }
        protected override bool ProcessCmdKey(ref Message m,Keys key) {
            if(key==Keys.Escape){panX=panY=0;Invalidate();return true;}
            if(key==Keys.F10||key==(Keys.Control|Keys.M)){MenuList();return true;}
            if(key==Keys.PageDown)key=Keys.Right;
            if(key==Keys.PageUp)key=Keys.Left;
            if(key==Keys.Home||key==Keys.End){Choose(cfg.bindings["position"],key==Keys.Home?1:s.Count);return true;}
            if(key==Keys.Up||key==Keys.Down){panY=Math.Min(limY,Math.Max(0,panY+(key==Keys.Up?-60:60)));Invalidate();return true;}
            string k=new KeysConverter().ConvertToInvariantString(key);
            if(key==(Keys.Control|Keys.Oemplus)||key==(Keys.Control|Keys.Add))k="Ctrl++";
            if(key==(Keys.Control|Keys.OemMinus)||key==(Keys.Control|Keys.Subtract))k="Ctrl+-";
            if(key==(Keys.Control|Keys.D0))k="Ctrl+0";
            foreach(var a in cfg.actions)if(a.ui&&a.key!=null&&k==a.key){Choose(a.id);return true;}
            return base.ProcessCmdKey(ref m,key);
        }
        Hit Under(Point pt) {
            int x=(int)(pt.X/scale),y=(int)(pt.Y/scale);
            for(int i=buttons.Count-1;i>=0;i--)if(buttons[i].r.Contains(x,y))return buttons[i];
            return null;
        }
        protected override void OnMouseMove(MouseEventArgs e){
            if(drag.HasValue){
                panX=Math.Max(0,Math.Min(limX,panX+(int)((drag.Value.X-e.X)/scale)));
                panY=Math.Max(0,Math.Min(limY,panY+(int)((drag.Value.Y-e.Y)/scale)));
                drag=e.Location;Invalidate();return;
            }
            var b=Under(e.Location);
            string next=b==null?"":b.id+b.page;
            if(next!=hover){
                hover=next;
                Cursor=b!=null?Cursors.Hand:Cursors.Default;
                tip.SetToolTip(this,b==null?"":b.id=="menu"?"All commands    F10":b.page>0?"Page "+b.page:
                    cfg.Find(b.id).title+"   "+cfg.Find(b.id).key);
                Invalidate();
            }
        }
        protected override void OnMouseDown(MouseEventArgs e) {
            if(e.Button==MouseButtons.Right){MenuList();return;}
            var b=Under(e.Location);
            if(b!=null){Choose(b.id,b.page);return;}
            if(e.X/scale>left&&e.X/scale<W-right){drag=e.Location;Capture=true;Cursor=Cursors.SizeAll;}
        }
        protected override void OnMouseUp(MouseEventArgs e){Capture=false;drag=null;Cursor=Cursors.Default;}
        protected override void OnMouseWheel(MouseEventArgs e){
            int d=-Math.Sign(e.Delta);
            if(ModifierKeys==Keys.Control){Choose(d<0?cfg.bindings["larger"]:cfg.bindings["smaller"]);return;}
            if(e.X/scale<left)first=Math.Max(0,Math.Min(s.Count-thumbCount,first+d));
            else if(e.X/scale>W-right)toolScroll=Math.Min(toolMax,Math.Max(0,toolScroll+55*d));
            else if(limY>0)panY=Math.Max(0,Math.Min(limY,panY+65*d));
            else if(s.Count>0)Choose(d>0?cfg.bindings["next"]:cfg.bindings["previous"]);
            Invalidate();
        }

        Font Face(float px,bool bold=false,string family=null){
            string key=px+"/"+bold+"/"+family;
            Font face;
            if(!fonts.TryGetValue(key,out face)){
                face=new Font(family??(bold?"Segoe UI Semibold":"Segoe UI"),px,FontStyle.Regular,GraphicsUnit.Pixel);
                fonts.Add(key,face);
            }
            return face;
        }
        void Write(Graphics g,string text,Rectangle r,Color color,float px=14,bool strong=false,bool center=false,string family=null){
            using(var fmt=new StringFormat{LineAlignment=StringAlignment.Center,Alignment=center?StringAlignment.Center:StringAlignment.Near,
                Trimming=StringTrimming.EllipsisCharacter,FormatFlags=StringFormatFlags.NoWrap})
            using(var b=new SolidBrush(color))g.DrawString(text,Face(px,strong,family),b,r,fmt);
        }
        static void Box(Graphics g,Rectangle r,Color c,int radius=0){
            if(r.Width<1||r.Height<1)return;
            using(var b=new SolidBrush(c)){
                if(radius==0){g.FillRectangle(b,r);return;}
                using(var path=new GraphicsPath()){
                    int d=Math.Min(Math.Min(radius*2,r.Width),r.Height);
                    path.AddArc(r.X,r.Y,d,d,180,90);path.AddArc(r.Right-d,r.Y,d,d,270,90);
                    path.AddArc(r.Right-d,r.Bottom-d,d,d,0,90);path.AddArc(r.X,r.Bottom-d,d,d,90,90);
                    path.CloseFigure();g.FillPath(b,path);
                }
            }
        }
        void HitBox(string id,Rectangle r,int no=0){buttons.Add(new Hit{id=id,r=r,page=no});}
        void Button(Graphics g,string id,string text,Rectangle r,bool dark=false,bool active=false,bool symbol=false,bool enabled=true){
            bool over=hover==id+"0"&&enabled;
            if(enabled)HitBox(id,r);
            if(over||active)Box(g,r,active?(over?C(0x096353):teal):dark?C(0x284958):pale,7);
            Write(g,text,r,!enabled?C(0x879aa2):dark||active?paper:over?teal:navy,symbol?17:14,true,true,symbol?"Segoe MDL2 Assets":null);
        }
        void Header(Graphics g){
            Box(g,new Rectangle(0,0,W,top),navy);
            Button(g,"menu","\ue700",new Rectangle(10,15,36,38),true,false,true);
            using(var a=new SolidBrush(C(0x79dac4)))g.FillPolygon(a,new[]{new Point(57,21),new Point(78,17),new Point(78,43),new Point(57,48)});
            using(var b=new SolidBrush(paper))g.FillPolygon(b,new[]{new Point(64,24),new Point(83,22),new Point(83,48),new Point(64,51)});
            Write(g,cfg.name,new Rectangle(92,0,95,top),paper,23,true);
            int offset=W>=1020?437:290;
            Write(g,s.Title+(s.Changed?"  •":""),new Rectangle(190,0,W-200-offset,top),s.Changed?gold:C(0xd8e6e9),14);
            if(W>=1020){
                Button(g,cfg.bindings["new"],"New",new Rectangle(W-432,15,58,38),true);
                Button(g,cfg.bindings["combine"],"Merge",new Rectangle(W-368,15,75,38),true);
            }
            Button(g,cfg.load,"Open",new Rectangle(W-287,15,73,38),true);
            Button(g,cfg.bindings["print"],"\ue749",new Rectangle(W-203,15,44,38),true,false,true,s.Count>0);
            Button(g,cfg.bindings["save"],"Save a copy",new Rectangle(W-146,15,124,38),true,true,false,s.Count>0);
        }
        void Thumbnails(Graphics g){
            Box(g,new Rectangle(0,top,left,H-top-bottom),paper);
            Write(g,"Pages",new Rectangle(19,top+8,left-23,34),navy,15,true);
            int width=left-48;
            int step=(int)(width*1.24)+48;
            thumbCount=Math.Min(DisplayQueue.MaxThumbs,Math.Max(1,(H-top-bottom-56)/step));
            first=Math.Min(Math.Max(0,s.Count-thumbCount),first);
            for(int i=first;i<Math.Min(first+thumbCount,s.Count);i++){
                int yy=top+53+(i-first)*step;
                int available=step-47;
                var tile=Display.Show(new DisplayQueue.Key(s.View,i,width,available,0,scale,true));
                int ww=tile==null?width:tile.Width,hh=tile==null?available:tile.Height;
                Rectangle dst=new Rectangle((left-ww)/2,yy+(available-hh)/2,ww,hh);
                var bounds=new Rectangle(12,yy-5,left-24,step-5);
                if(i==s.Current||hover==cfg.bindings["position"]+(i+1))Box(g,bounds,i==s.Current?pale:soft,8);
                var frame=Rectangle.Inflate(dst,i==s.Current?2:1,i==s.Current?2:1);
                Box(g,frame,i==s.Current?teal:line);
                if(tile==null)Box(g,dst,paper);
                else g.DrawImage(tile.Image,dst);
                Write(g,(i+1).ToString(),new Rectangle(0,yy+available+2,left,32),i==s.Current?teal:muted,13,true,true);
                HitBox(cfg.bindings["position"],bounds,i+1);
            }
            if(s.Count>thumbCount)Box(g,new Rectangle(left-4,top+52+(int)((H-top-bottom-72)*(double)first/s.Count),3,Math.Max(18,(int)((H-top-bottom-72)*(double)thumbCount/s.Count))),C(0x9eb7bd),1);
        }
        static readonly Dictionary<string,string> glyphs=new Dictionary<string,string>{
            {"append","\ue8b7"},{"select","\ue8a9"},{"delete","\ue74d"},{"move","\ue8ab"},{"rotate","\ue7ad"},{"insert","\ue8a5"},
            {"stamp","\ue8d2"},{"number","\ue8ef"},{"image","\ue91b"},{"info","\ue946"},{"find","\ue721"},
            {"catalog","\ue838"},{"text","\ue8a4"},{"png","\ue722"},{"split","\ue8f1"},{"print-file","\ue749"}
        };
        void Tools(Graphics g){
            int xx=W-right;
            var pane=new Rectangle(xx,top,right,H-top-bottom);
            Box(g,pane,paper);
            var state=g.Save();g.SetClip(pane);
            int rows=0;
            foreach(var a in cfg.actions)if(a.ui&&Array.IndexOf(cfg.groups,a.group)>=0)rows++;
            int step=Math.Max(32,Math.Min(44,(pane.Height-24-cfg.groups.Length*40)/Math.Max(1,rows)));
            toolMax=Math.Max(0,rows*step+cfg.groups.Length*40+24-pane.Height);
            toolScroll=Math.Min(toolMax,toolScroll);
            int yy=top+6-toolScroll;
            foreach(string group in cfg.groups){
                Write(g,group.ToUpperInvariant(),new Rectangle(xx+22,yy+4,right-31,36),muted,11,true);
                yy+=40;
                foreach(var a in cfg.actions)if(a.ui&&a.group==group){
                    Rectangle r=new Rectangle(xx+10,yy,right-20,step-1);
                    bool enabled=EnabledAction(a);
                    bool over=enabled&&hover==a.id+"0";
                    if(over)Box(g,r,pale,6);
                    if(enabled&&r.IntersectsWith(pane))HitBox(a.id,Rectangle.Intersect(r,pane));
                    string icon;if(!glyphs.TryGetValue(a.icon,out icon))icon="\ue8a5";
                    Write(g,icon,new Rectangle(r.X+6,yy,28,step),enabled?teal:muted,15,false,true,"Segoe MDL2 Assets");
                    Write(g,a.title,new Rectangle(r.X+41,yy,r.Width-42,step),enabled?navy:muted,14,over);
                    yy+=step;
                }
            }
            if(toolMax>0)Box(g,new Rectangle(W-5,top+(int)((pane.Height-56)*(double)toolScroll/toolMax),3,56),line,1);
            g.Restore(state);
        }
        internal Rectangle PagePixels {get;private set;}
        void Canvas(Graphics g){
            Rectangle panel=new Rectangle(left,top,W-left-right,H-top-bottom);
            var state=g.Save();g.SetClip(panel);
            try{
                if(s.View==null||s.Count==0){Write(g,"Open a PDF or start a new document",panel,muted,15,false,true);return;}
                Presented=Display.Show(new DisplayQueue.Key(s.View,s.Current,Math.Max(1,panel.Width-50),
                    Math.Max(1,panel.Height-46),s.Zoom,scale,false));
                if(Presented==null){
                    limX=limY=0;
                    Write(g,"Rendering page "+(s.Current+1),panel,muted,15,false,true);
                    return;
                }
                int ww=Presented.Width,hh=Presented.Height;
                limX=Math.Max(0,ww+50-panel.Width);limY=Math.Max(0,hh+46-panel.Height);
                panX=Math.Min(limX,panX);panY=Math.Min(limY,panY);
                int xx=left+Math.Max((panel.Width-ww)/2,25)-panX,yy=top+Math.Max((panel.Height-hh)/2,23)-panY;
                for(int e=6;e>=1;e-=1)Box(g,new Rectangle(xx-e,yy+3-e,ww+2*e,hh+e*2),Color.FromArgb(6,8,30,38),3);
                // The worker already rasterized at device resolution. Keep
                // one source sample per device pixel even at fractional DPI.
                Bitmap page=Presented.Image;
                PagePixels=new Rectangle((int)Math.Round(xx*(double)scale),(int)Math.Round(yy*(double)scale),
                    page.Width,page.Height);
                var device=g.Save();
                g.ResetTransform();
                g.DrawImage(page,PagePixels,0,0,page.Width,page.Height,GraphicsUnit.Pixel);
                g.Restore(device);
                if(limY>0)Box(g,new Rectangle(panel.Right-9,top+5+(panel.Height-57)*panY/limY,5,46),muted,2);
            }finally{g.Restore(state);}
        }
        void Footer(Graphics g){
            int yy=H-bottom;
            Box(g,new Rectangle(0,yy,W,bottom),paper);
            Box(g,new Rectangle(0,yy,W,1),line);
            Button(g,cfg.bindings["back"],"\ue7a7",new Rectangle(11,yy+6,40,34),false,false,true,s.State[5]>0);
            Button(g,cfg.bindings["forward"],"\ue7a6",new Rectangle(54,yy+6,40,34),false,false,true,s.State[6]>0);
            int xx=(W+left-right)/2;
            Write(g,s.Notice.Length>0?s.Notice:s.Changed?"Unsaved changes":"Local document",new Rectangle(107,yy,Math.Max(0,xx-227),bottom),muted,12);
            Button(g,cfg.bindings["previous"],"\ue76b",new Rectangle(xx-113,yy+6,35,34),false,false,true,s.Current>0);
            Button(g,cfg.bindings["position"],(s.Count>0?s.Current+1:0)+"   /   "+s.Count,new Rectangle(xx-75,yy+6,150,34),false,false,false,s.Count>0);
            Button(g,cfg.bindings["next"],"\ue76c",new Rectangle(xx+77,yy+6,35,34),false,false,true,s.Current+1<s.Count);
            Button(g,cfg.bindings["smaller"],"\ue738",new Rectangle(W-191,yy+6,36,34),false,false,true,s.Count>0);
            Button(g,cfg.bindings["reset"],s.Zoom==0?"Fit page":s.Zoom+"%",new Rectangle(W-152,yy+6,94,34),false,false,false,s.Count>0);
            Button(g,cfg.bindings["larger"],"\ue710",new Rectangle(W-55,yy+6,36,34),false,false,true,s.Count>0);
        }
        protected override void OnPaint(PaintEventArgs e){
            base.OnPaint(e);buttons.Clear();
            var g=e.Graphics;g.ScaleTransform(scale,scale);
            W=(int)(ClientSize.Width/scale);H=(int)(ClientSize.Height/scale);
            Presented=null;PagePixels=Rectangle.Empty;Display.Begin();
            if(W<300||H<200){Display.End();return;}
            int oldLeft=left;
            left=W<940?123:161;right=W<940?187:228;
            if(left!=oldLeft)ClearCache();
            g.SmoothingMode=SmoothingMode.AntiAlias;
            g.TextRenderingHint=TextRenderingHint.ClearTypeGridFit;
            Header(g);
            try {
                if(Display.Error!=null)renderError=Display.Error;
                if(renderError==""){Canvas(g);Thumbnails(g);Display.End();}
            }catch(Exception ex){renderError=ex.Message;}
            if(renderError.Length>0)Write(g,renderError,new Rectangle(left+15,top,W-left-right-25,H-top-bottom),navy,14,false,true);
            Tools(g);Footer(g);
        }
    }
}
