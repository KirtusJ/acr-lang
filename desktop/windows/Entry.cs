using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Windows.Forms;

namespace Emperor.Desktop {
    internal sealed class Entry : Form {
        readonly Dictionary<Field,TextBox> edits=new Dictionary<Field,TextBox>();
        internal readonly Dictionary<int,object> Values=new Dictionary<int,object>();
        internal static bool IsPath(Field f){
            return f.type!="textIn" && (f.type.EndsWith("In")||f.type.EndsWith("Out")||f.type=="pdfList");
        }
        internal static string[] Browse(IWin32Window parent,Field f){
            if(f.type=="folderOut"||f.type=="folderIn"){
                using(var d=new FolderBrowserDialog{Description=f.label}){
                    if(d.ShowDialog(parent)==DialogResult.OK)return new[]{d.SelectedPath};
                }
                return null;
            }
            bool save=f.type.EndsWith("Out");
            using(FileDialog dialog=save?(FileDialog)new SaveFileDialog{OverwritePrompt=false}:new OpenFileDialog{Multiselect=f.type=="pdfList",CheckFileExists=true}){
                dialog.Title=f.label;
                dialog.RestoreDirectory=true;
                dialog.Filter=f.type=="txtOut"?"Text file|*.txt":f.type=="pngOut"?"PNG image|*.png":
                    f.type=="imageIn"?"PNG or JPEG|*.png;*.jpg;*.jpeg":"PDF document|*.pdf";
                dialog.AddExtension=true;
                if(dialog.ShowDialog(parent)!=DialogResult.OK)return null;
                return dialog.FileNames;
            }
        }
        static Button Btn(string text,int x,int y,bool primary){
            var b=new Button {Text=text,Left=x,Top=y,Width=132,Height=37,FlatStyle=FlatStyle.Flat,Cursor=Cursors.Hand,
                BackColor=primary?Color.FromArgb(0,116,104):Color.FromArgb(237,243,245),
                ForeColor=primary?Color.White:Color.FromArgb(24,49,56)};
            b.FlatAppearance.BorderSize=0;return b;
        }
        internal Entry(ActionSpec a,List<Field> fields) {
            AutoScaleDimensions=new SizeF(96,96);AutoScaleMode=AutoScaleMode.Dpi;
            FormBorderStyle=FormBorderStyle.FixedDialog;StartPosition=FormStartPosition.CenterParent;
            MinimizeBox=MaximizeBox=false;
            ShowInTaskbar=false;Text=a.title;Font=new Font("Segoe UI",10);
            BackColor=Color.White;ForeColor=Color.FromArgb(16,43,56);
            var panel=new Panel{Dock=DockStyle.Fill,AutoScroll=true};
            Controls.Add(panel);
            panel.Controls.Add(new Label{Left=22,Top=18,Width=500,Height=33,Text=a.title,Font=new Font("Segoe UI Semibold",15)});
            panel.Controls.Add(new Label{Left=23,Top=55,Width=495,Height=41,Text=a.hint,ForeColor=Color.FromArgb(69,96,104)});
            int yy=95;
            foreach(var f in fields){
                bool path=IsPath(f),multi=f.type=="textIn";
                panel.Controls.Add(new Label{Left=23,Top=yy,Width=489,Height=23,Text=f.label+(f.hint.Length>0?"      "+f.hint:"")});
                var box=new TextBox{Left=26,Top=yy+24,Width=path?364:485,Multiline=multi,Text=f.initial,AccessibleName=f.label};
                if(multi){box.Height=218;box.ScrollBars=ScrollBars.Vertical;box.MaxLength=200000;box.AcceptsReturn=true;}
                edits.Add(f,box);panel.Controls.Add(box);
                if(path){
                    var pick=Btn("Browse…",398,yy+21,false);
                    pick.Width=113;pick.Height=31;
                    pick.Click+=(sender,args)=>{
                        string[] v=Browse(this,f); if(v!=null)box.Text=String.Join("|",v);
                    };
                    panel.Controls.Add(pick);
                }
                yy+=multi?258:69;
            }
            var cancel=Btn("Cancel",234,yy+8,false);
            cancel.DialogResult=DialogResult.Cancel;CancelButton=cancel;
            var ok=Btn(a.title,379,yy+8,true);AcceptButton=ok;
            ok.Click+=(sender,args)=>{
                try {
                    Values.Clear();
                    foreach(var e in edits)Values.Add(e.Key.index,Program.Bind(e.Key,e.Key.type=="pdfList"?e.Value.Text.Split('|'):new[]{e.Value.Text},true));
                    DialogResult=DialogResult.OK;
                }catch(Exception ex){MessageBox.Show(this,ex.Message,a.title,MessageBoxButtons.OK,MessageBoxIcon.Warning);}
            };
            panel.Controls.Add(cancel);panel.Controls.Add(ok);
            ClientSize=new Size(545,yy+68);
            MaximumSize=Screen.FromControl(this).WorkingArea.Size;
        }
    }
}
