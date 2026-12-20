using System;
using System.Collections.Generic;
using System.Windows.Forms;
using System.Drawing;
using System.IO;

namespace Emperor.Desktop {
    internal static class Table {
        internal static string[] Pick(IWin32Window parent,string title,List<object> rows,string folder) {
            using(var f=new Form {Text=title,StartPosition=FormStartPosition.CenterParent,Size=new Size(842,510),
                MinimumSize=new Size(610,330),Font=new Font("Segoe UI",10),BackColor=Color.White}) {
                var list=new ListView {View=View.Details,FullRowSelect=true,MultiSelect=true,HideSelection=false,Dock=DockStyle.Fill};
                var search=new TextBox {Dock=DockStyle.Top,AccessibleName="Filter files"};
                var path=new Label {Dock=DockStyle.Top,Height=38,Text=folder,AutoEllipsis=true};
                list.Columns.Add("Name",370);list.Columns.Add("Bytes",120,HorizontalAlignment.Right);
                list.Columns.Add("Modified (UTC)",220);
                var bar=new FlowLayoutPanel {Dock=DockStyle.Bottom,Height=58,Padding=new Padding(0,8,0,0),FlowDirection=FlowDirection.RightToLeft};
                var open=new Button {Text="Open",Width=165,Height=36,Enabled=false};
                var close=new Button {Text="Close",Width=95,Height=36,DialogResult=DialogResult.Cancel};
                var count=new Label {Text=rows.Count+" documents",Width=160,Height=36,TextAlign=ContentAlignment.MiddleLeft};
                bar.Controls.AddRange(new Control[]{open,close,count});
                Action fill=()=>{
                    list.BeginUpdate();list.Items.Clear();
                    foreach(object[] row in rows){
                        string name=(string)row[0];
                        if(name.IndexOf(search.Text,StringComparison.OrdinalIgnoreCase)<0)continue;
                        list.Items.Add(new ListViewItem(new[]{name,((long)row[1]).ToString("N0"),(string)row[2]}));
                    }
                    list.EndUpdate();count.Text=list.Items.Count+" documents";
                };
                search.TextChanged+=(o,e)=>fill();
                list.SelectedIndexChanged+=(o,e)=>{
                    open.Enabled=list.SelectedItems.Count>0;
                    open.Text=list.SelectedItems.Count>1?"Merge selection":"Open";
                };
                list.DoubleClick+=(o,e)=>open.PerformClick();
                open.Click+=(o,e)=>f.DialogResult=DialogResult.OK;
                f.AcceptButton=open;f.CancelButton=close;f.Padding=new Padding(15);
                f.Controls.AddRange(new Control[]{list,search,path,bar});
                fill();
                if(f.ShowDialog(parent)!=DialogResult.OK)return null;
                var result=new List<string>();
                foreach(ListViewItem item in list.SelectedItems){
                    if(item.Text!=Path.GetFileName(item.Text)||item.Text=="."||item.Text=="..")throw new IOException("Expected a local name.");
                    result.Add(Path.Combine(folder,item.Text));
                }
                return result.Count==0?null:result.ToArray();
            }
        }
    }
}
