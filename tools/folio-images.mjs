// Rebuild Folio's binary source. No authoring tool or text interpreter is used at runtime.
// This file describes the individual instruction cells, bindings and link relocations.
import {createHash} from "node:crypto";
import {mkdirSync,writeFileSync,readFileSync,readdirSync} from "node:fs";
import {fileURLToPath} from "node:url";
const root=fileURLToPath(new URL("../apps/folio/",import.meta.url));
const services="unused set fetch store fail assert resource length item read write decode name join format vector push report readtext wrap new open save count width height rotation turn import remove blank text rect extract meta render image bitmap bw bh match queue print range ostream line encode reverse close echo contains measure json _ _ piece _ label note _ array entries bytes modified row relocate".split(" ");
const strings=[], actions=[], blocks=new Map();
const literal=s=>{if(!strings.includes(s))strings.push(s);return strings.indexOf(s)};
function block(id,calls,next=0){
    if(blocks.has(id)||calls.length>4)throw Error(id);
    blocks.set(id,{calls,next});
}
const set=(r,x)=>["set",r,x], put=(k,x)=>["store",0,k,x], note=s=>["note",0,literal(s)],
    resource=(r,s)=>["resource",r,literal(s)], report=(k,x,t=0)=>["report",0,literal(k),x,t],
    assert=(condition,s)=>["assert",0,condition,literal(s)], w=n=>({word:n}),
    add=(a,b)=>["+",a,b],sub=(a,b)=>["-",a,b],mul=(a,b)=>["*",a,b],div=(a,b)=>["/",a,b],
    mod=(a,b)=>["%",a,b],eq=(a,b)=>["=",a,b],lt=(a,b)=>["<",a,b],choose=(p,x,y)=>["?",p,x,y];
const [gui,blob,count,page,zoom,back,forward,dirty,title,src,dst,A,B,C,D,E,file,tmp,i,n,j,k,p,q,u,v,x,y,z,h,result,list]=Array.from({length:32},(_,i)=>w(i));
const field=(index,type,label,initial="",hint="",min=0,max=0)=>({index,type,label,initial:String(initial),hint,min,max,id:label.toLowerCase().replaceAll(" ","-")});
const integer=(r,label,value,min,max)=>field(r,"number",label,value,min+" to "+max,min,max);
const range=(r=11,a="all")=>field(r,"range","Pages",a,"Examples   1,3-5   /   4-2   /   all   /   current");
const source=field(9,"pdfIn","Source"),out=field(10,"pdfOut","Output");
function action(id,title,group,hint,fields=[],opts={}){
    actions.push({id,title,group,hint,fields,icon:id,entry:id,cli:true,ui:true,...opts});
}
function edit(id,title,group,hint,fields=[],opts={}){
    action(id,title,group,hint,[source,...fields,out],{active:true,edit:true,...opts});
    start(id,id+"-edit");
}
function start(id,go){
    block(id,[],[gui,id+"-existing",id+"-load"]);
    block(id+"-load",[["read",1,src]],id+"-existing");
    block(id+"-existing",[["open",16,blob]],id+"-cardinality");
    block(id+"-cardinality",[["count",2,file]],go);
}
// One machine image chooses the next after issuing at most four independent service requests.
function each(id,doc,items,r,first,done){
    block(id,[["range",31,items,count,page],set(18,0)],id+"-n");
    block(id+"-n",[["length",19,list]],id+"-get");
    block(id+"-get",[["item",r,list,i]],first);
    block(id+"-next",[set(18,add(i,1))],[lt(add(i,1),n),id+"-get",done]);
}
action("open","Open","file","Work on a local PDF copy.",[source],{cli:false,replace:true,key:"Ctrl+O"});
block("open",[["read",1,src],["name",8,src],set(7,0)],"reset");
block("reset",[["open",16,blob],set(3,0),set(4,0),set(5,0)],"reset-count");
block("reset-count",[["count",2,file],set(6,0),set(20,0)],"clear-history");
block("clear-history",[put(j,0),put(add(j,1),0),put(add(j,2),0),set(20,add(j,3))],[lt(j,15),"clear-history",0]);
action("save","Save a copy","file","Save the current revision under a fresh name.",[out],{cli:false,active:true,key:"Ctrl+Shift+S"});
block("save",[["write",0,dst,blob],["name",8,dst],set(7,0),note("Copy saved")]);
for(const [id,key,target] of [["prev","Left",sub(page,1)],["next","Right",add(page,1)],["page","Ctrl+G",sub(A,1)]]){
    action(id,id=="page"?"Go to page":id=="prev"?"Previous":"Next","nav","Choose a page.",id=="page"?[integer(11,"Page",1,1,10000)]:[],{cli:false,key,active:true});
    block(id,[],[id=="prev"?lt(0,page):lt(target,count),id+"-set",id=="page"?"bad-page":0]);
    block(id+"-set",[set(3,target)]);
}
block("bad-page",[["fail",0,literal("That page is outside the document.")]]);
for(const [id,t,key,value] of [["fit","Fit page","Ctrl+0",0],["in","Zoom in","Ctrl++",choose(eq(zoom,0),100,choose(lt(zoom,500),add(zoom,25),500))],["out","Zoom out","Ctrl+-",choose(eq(zoom,0),50,sub(choose(lt(25,zoom),zoom,50),25))]]){
    action(id,t,"nav",t,[],{cli:false,active:true,key});
    block(id,[set(4,value)]);
}
// Two four-deep stacks of immutable snapshots. Even the order of restoration lives in the images.
function push(id,base,depth,reg,next){
    block(id,[["fetch",25,base],["fetch",26,base+1],["fetch",27,base+2]],id+"-shift");
    block(id+"-shift",[put(base+1,v),put(base+2,x),put(base+3,y),put(base,blob)],id+"-more");
    block(id+"-more",[set(reg,choose(lt(depth,4),add(depth,1),4))],next);
}
for(const [id,t,key,r,dep,base,other,nd] of [["undo","Undo","Ctrl+Z",5,back,0,forward,6],["redo","Redo","Ctrl+Y",6,forward,4,back,5]]){
    action(id,t,"nav",t,[],{cli:false,active:true,key});
    block(id,[assert(lt(0,dep),"No history in that direction.")],id+"-push");
    push(id+"-push",4-base,other,nd,id+"-pop");
    block(id+"-pop",[["fetch",1,base],["fetch",25,base+1],["fetch",26,base+2],["fetch",27,base+3]],id+"-shrink");
    block(id+"-shrink",[put(base,v),put(base+1,x),put(base+2,y),put(base+3,0)],id+"-finish");
    block(id+"-finish",[set(r,sub(dep,1)),set(7,1),["open",16,blob],note(t)],"recount");
}
block("recount",[["count",2,file]],"clamp");
block("clamp",[set(3,choose(lt(page,count),page,sub(count,1)))]);
block("edited",[["save",30,file],["count",2,file]],"publish");
block("publish",[],[gui,"history","disk"]);
block("disk",[["write",0,dst,result],report("pages",count)]);
push("history",0,back,5,"replace");
block("replace",[set(1,result),set(6,0),set(7,1),note("Updated in memory")],"clear-redo");
block("clear-redo",[put(4,0),put(5,0),put(6,0),put(7,0)],"clamp");
block("created",[["save",30,file],["count",2,file]],[gui,"created-apply","disk"]);
block("created-apply",[set(1,result),set(7,1)],"reset");
block("replace-file",[set(16,tmp)],"edited");

// Page assembly
const other=field(11,"pdfList","Files","","One or more PDFs, in the order to append");
action("merge","Merge files","file","Combine pages from the selected files.",[out,other],{replace:true});
block("merge",[["new",16],set(2,0),resource(8,"Merged document"),set(1,0)],"append-init");
edit("append","Append files","Organize","Add every page to the end.",[other]);
block("append-edit",[],"append-init");
block("append-init",[["length",19,A],set(18,0)],"append-file");
block("append-file",[["item",20,A,i]],"append-read");
block("append-read",[["read",21,j]],"append-other");
block("append-other",[["open",17,k],set(22,0)],"append-count");
block("append-count",[["count",23,tmp]],"append-page");
block("append-page",[["import",0,file,tmp,p,count],set(2,add(count,1)),set(22,add(p,1))],[lt(add(p,1),q),"append-page","append-more"]);
block("append-more",[["close",0,tmp],set(18,add(i,1))],[lt(add(i,1),n),"append-file","append-done"]);
block("append-done",[],[src,"edited",[blob,"edited","created"]]);
edit("select","Arrange pages","Organize","Reorder all pages once for best link retention. Subsets and repeats can lose links.",[range()]);
block("select-edit",[["range",31,A,count,page],["vector",24],set(18,0)],"check-size");
each("select-loop",file,A,22,"select-add","replace-file");
block("select-add",[["import",0,tmp,file,p,i]],"select-loop-next");
edit("delete","Delete pages","Organize","Remove selected pages. Keep at least one.",[range(11,"current")]);
block("delete-edit",[["range",31,A,count,page],set(18,0),["vector",17]],"drop-length");
block("drop-length",[["length",19,list]],"drop-at");
block("drop-at",[["item",22,list,i]],"drop-mark");
block("drop-mark",[["push",0,tmp,p],set(18,add(i,1)),set(20,count)],[lt(add(i,1),n),"drop-at","drop-descend"]);
block("drop-descend",[set(20,sub(j,1)),["contains",21,tmp,sub(j,1)]],"drop-query");
block("drop-query",[],[k,"drop-now","drop-more"]);
block("drop-now",[assert(lt(1,count),"Keep at least one page."),["remove",0,file,j],set(2,sub(count,1))],"drop-more");
block("drop-more",[],[j,"drop-descend","edited"]);
edit("move","Move page","Organize","Move one page to a new position.",[integer(11,"From",1,1,10000),integer(12,"To",2,1,10000)]);
block("move-edit",[assert(lt(sub(A,1),count),"Source out of range."),assert(lt(sub(B,1),count),"Destination out of range."),["vector",17]],"move-copy");
block("move-copy",[["push",0,tmp,sub(A,1)]],"move-put");
block("move-put",[["relocate",0,file,tmp,sub(B,1)],set(3,sub(B,1))],"edited");
edit("rotate","Rotate","Organize","Turn the chosen pages clockwise.",[range(11,"current"),integer(12,"Degrees",90,90,270)],{key:"Ctrl+R"});
block("rotate-edit",[assert(eq(mod(B,90),0),"Choose 90, 180 or 270 degrees.")],"rotate-loop");
each("rotate-loop",file,A,22,"read-angle","edited");
block("read-angle",[["rotation",23,file,p]],"rotate-page");
block("rotate-page",[["turn",0,file,p,mod(add(q,div(B,90)),4)]],"rotate-loop-next");
const sizes=[integer(12,"Width",612,36,5000),integer(13,"Height",792,36,5000)];
action("blank","Blank document","file","Start with empty pages. Sizes are in PDF points.",[integer(11,"Pages",1,1,500),...sizes,out],{replace:true});
block("blank",[["new",16],resource(8,"Untitled"),set(18,0)],"blank-page");
block("blank-page",[["blank",0,file,i,B,C],set(18,add(i,1))],[lt(add(i,1),A),"blank-page","created"]);
edit("insert","Insert blank","Organize","Insert at a page position. Use 0 to append.",[integer(11,"Position",0,0,10000),...sizes]);
block("insert-edit",[],[A,"insert-at","insert-after"]);
block("insert-at",[["blank",0,file,sub(A,1),B,C],set(3,sub(A,1))],"edited");
block("insert-after",[["blank",0,file,count,B,C],set(3,count)],"edited");
// Page content
const ink=0x132d41,teal=0x087c70,muted=0x536e7a,white=0xffffff,gold=0xefaa4c;
const newPage=(at)=>["blank",0,file,at,612,792];
const label=(at,s,X,Y,pt,col)=>["label",0,file,at,literal(s),X,Y,pt,col];
const rect=(at,X,Y,W,H,col)=>["rect",0,file,at,X,Y,W,H,col];
action("create","New from text","file","Typeset paragraphs on letter pages.",[field(11,"textIn","Text"),field(12,"text","Title","Untitled"),out],{replace:true,key:"Ctrl+N"});
block("create",[["new",16],["readtext",25,A],set(8,B),["measure",22,B,19]],"wrap");
block("wrap",[assert(lt(p,507),"Shorten the document title."),["wrap",31,v,506,12],set(18,0),set(20,0)],"new-page");
block("new-page",[newPage(j),["length",19,list],set(21,667),["format",22,add(j,1)]],"heading");
block("heading",[[ "text",0,file,j,B,53,717,19,ink],rect(j,53,697,506,2,teal),rect(j,53,48,506,1,muted),["text",0,file,j,p,53,28,9,muted]],"line-get");
block("line-get",[["item",22,list,i]],"line-write");
block("line-write",[["text",0,file,j,p,53,k,12,ink],set(18,add(i,1)),set(21,sub(k,17))],[lt(add(i,1),n),[lt(k,84),"line-more","line-get"],"created"]);
block("line-more",[set(20,add(j,1))],"new-page");
edit("stamp","Add text","Content","Single line. X and Y start at the visible lower left.",[range(11,"current"),field(12,"text","Text"),integer(13,"X",45,0,9999),integer(14,"Y",45,0,9999),integer(15,"Size",14,4,200)]);
block("stamp-edit",[["measure",24,B,E]],"stamp-loop");
each("stamp-loop",file,A,22,"stamp-size","edited");
block("stamp-size",[["width",26,file,p],["height",27,file,p]],"stamp-mark");
block("stamp-mark",[assert(lt(add(C,u),add(1,x)),"Text extends beyond the page width."),assert(lt(add(D,E),add(1,y)),"Text extends beyond the page height."),["text",0,file,p,B,C,D,E,teal]],"stamp-loop-next");
edit("number","Page numbers","Content","Place a sequence in the lower right.",[range(),integer(12,"First",1,0,99999)]);
block("number-edit",[],"number-loop");
each("number-loop",file,A,22,"num-size","edited");
block("num-size",[["width",26,file,p],["format",23,add(B,i)]],"num-mark");
block("num-mark",[assert(lt(72,x),"Page too narrow."),["text",0,file,p,q,sub(x,62),24,10,ink]],"number-loop-next");
edit("image","Place image","Content","Use a PNG or JPEG. Height follows the source aspect ratio.",[range(11,"current"),field(12,"imageIn","Image"),integer(13,"X",48,0,9999),integer(14,"Y",48,0,9999),integer(15,"Width",210,1,9999)]);
block("image-edit",[["bitmap",24,B]],"image-info");
block("image-info",[["bw",25,u],["bh",26,u]],"image-scale");
block("image-scale",[set(29,div(mul(E,x),v))],"image-loop");
each("image-loop",file,A,22,"image-size","edited");
block("image-size",[["width",26,file,p],["height",27,file,p]],"image-mark");
block("image-mark",[assert(lt(add(E,C),add(1,x)),"Image too wide."),assert(lt(add(h,D),add(1,y)),"Image too tall."),["image",0,file,p,u,C,D,E,h]],"image-loop-next");

// Reading, printing and export
function read(id,title,group,hint,fields,begin,opts={}) {
    action(id,title,group,hint,[source,...fields],{active:true,...opts});
    start(id,begin);
}
read("info","Properties","Inspect","Page geometry and document information.",[],"meta",{area:"report"});
block("meta",[["meta",20,file,literal("Title")],["meta",21,file,literal("Author")],["meta",22,file,literal("Creator")],["meta",23,file,literal("Producer")]],"metadata");
block("metadata",[report("title",j,1),report("author",k,1),report("creator",p,1),report("producer",q,1)],"geometry");
block("geometry",[report("pages",count),["width",20,file,page],["height",21,file,page],["rotation",22,file,page]],"properties");
block("properties",[report("page",add(page,1)),report("width_pt",j),report("height_pt",k),report("degrees",mul(p,90))]);
read("find","Find next","Inspect","Find the first match in the CLI, or search from the next page in the workspace.",[field(11,"text","Search")],"search",{key:"Ctrl+F"});
block("search",[set(18,choose(gui,mod(add(page,1),count),0)),set(20,0)],"scan");
block("scan",[["extract",22,file,i]],"contains");
block("contains",[["match",23,p,A]],"found");
block("found",[],[q,"jump","keep"]);
block("jump",[report("match",add(i,1)),set(3,i),note("Text found")]);
block("keep",[set(18,mod(add(i,1),count)),set(20,add(j,1))],[lt(add(j,1),count),"scan","miss"]);
block("miss",[report("match",0),note("No matching page")]);
read("text","Export text","Export","Export embedded text in UTF-8.",[range(),field(12,"txtOut","Text file")],"extract");
block("extract",[["ostream",17]],"text-loop");
each("text-loop",file,A,22,"text-line","text-encode");
block("text-line",[["extract",23,file,p]],"text-write");
block("text-write",[["line",0,tmp,q]],"text-loop-next");
block("text-encode",[["encode",30,tmp]],"text-publish");
block("text-publish",[["write",0,B,result],report("exported",n),note("Text saved")]);
read("png","Export PNG","Export","Render one page to an image. Page 0 uses the current page.",[integer(11,"Page",0,0,10000),integer(12,"Width",1600,16,8192),field(13,"pngOut","Image file")],"png-index");
block("png-index",[],[A,"png-page","png-use"]);
block("png-page",[set(3,sub(A,1))],"png-use");
block("png-use",[["render",30,file,page,B]],"png-save");
block("png-save",[["write",0,C,result],report("page",add(page,1)),note("Image saved")]);
read("split","Split to folder","Export","Create one file per page in an existing folder.",[field(11,"folderOut","Folder")],"split-check");
block("split-check",[assert(lt(count,513),"Select at most 512 pages before splitting."),set(18,0)],"split-open");
block("split-open",[["new",17],["piece",22,A,add(i,1)]],"split-add");
block("split-add",[["import",0,tmp,file,i,0]],"split-save");
block("split-save",[["save",30,tmp]],"split-write");
block("split-write",[["write",0,p,result],["close",0,tmp],set(18,add(i,1))],[lt(add(i,1),count),"split-open","split-done"]);
block("split-done",[report("exported",count),note("Pages saved")]);
read("print","Print","file","Send the page selection through the system print dialog.",[range()],"print-loop",{key:"Ctrl+P",area:"print"});
read("print-file","Print to PDF","Export","Use the local Microsoft Print to PDF driver. Pages are rasterized.",[range(),field(12,"pdfOut","Print output")],"print-loop",{area:"print"});
each("print-loop",file,A,22,"print-add","print-submit");
block("print-add",[["queue",0,file,p]],"print-loop-next");
block("print-submit",[["print",0,B],note("Print job sent")]);
// Startup sample is itself created and saved by the image set.
action("demo","Example","file","Open the built-in sample.",[out],{ui:false,replace:true});
const art=[["new",16],resource(8,"Coastal Atlas.pdf")];
for(const [idx,heading,subhead,caption] of [
    [0,"Coastal Atlas","Field notes from the outer islands","The tidal shelf"],
    [1,"South Channel","Contours of a sheltered passage","Islands in the sound"],
    [2,"Harbor Lights","Observations after sunset","A changing horizon"]
]){
    const night=idx===2;
    art.push(newPage(idx),rect(idx,0,0,612,792,night?ink:0xfffdf7),rect(idx,0,240,612,552,[0x123d4b,0x235470,0x112137][idx]),
        label(idx,"S  U  R  V  E  Y      /      0"+(idx+1),45,729,12,0xa2dfcd),
        label(idx,heading,42,634,55,white),label(idx,subhead,46,597,18,0xdcebef));
    // Horizontal engraving lines describe the sun, islands and reflections.
    const center=[415,180,319][idx];
    for(let a=-78;a<=78;a+=3){
        const radius=Math.floor(Math.sqrt(80*80-a*a));
        art.push(rect(idx,center-radius,419+a,radius*2,3,night?0xd5efde:0xf5bc65));
    }
    for(let a=0;a<102;a+=3){
        const width=Math.round(52+Math.pow((101-a)/102,1.35)*270+14*Math.sin(a/14+idx));
        art.push(rect(idx,0,293+a,width,3,[0x207570,0x183d52,0x1a555d][idx]));
        const r=Math.round(48+(104-a)*2+30*Math.sin(a/32+idx));
        art.push(rect(idx,612-r,283+a,r,3,night?0x204454:0x0b5658));
    }
    art.push(rect(idx,0,240,612,64,night?0x32777a:0x4fada3));
    for(let a=0;a<11;a++){
        const width=20+(a*17)%51;
        art.push(rect(idx,center-width/2|0,244+5*a,width,2,night?0x95c6c2:0xf7dc9b));
    }
    art.push(label(idx,caption,46,170,27,night?white:ink),label(idx,[
        "On the ebb tide, a chain of dark rocks appears below the headland.",
        "The narrow cut divides the dunes from the cliffs along the south shore.",
        "Across the inlet, the last fishing boats return to their moorings."
    ][idx],46,129,13,night?0xcfe8e4:muted),rect(idx,46,74,520,1,0x87aca7),
        label(idx,"FOLIO     /     EXAMPLE DOCUMENT",46,40,10,night?white:teal),
        label(idx,"0"+(idx+1),541,40,12,night?white:ink));
}
const artwork=art.filter(r=>r[0]==="rect").map(r=>r.slice(3));
const letters=art.filter(r=>r[0]!=="rect");
const init=letters.slice(0,2).concat(letters.filter(r=>r[0]==="blank"));
const labels=letters.filter(r=>r[0]==="label");
function chain(id,calls,end) {
    for(let b=0;b<calls.length;b+=4)block(b?id+"-"+b:id,calls.slice(b,b+4),b+4<calls.length?id+"-"+(b+4):end);
}
block("demo",init.slice(0,2),"sheets");
chain("sheets",init.slice(2),"engrave");
block("engrave",[["array",31,0],set(18,0)],"art-count");
block("art-count",[["length",19,list]],"art-get");
block("art-get",[["item",17,list,i]],"art-x");
block("art-x",[0,1,2,3].map(r=>["item",20+r,tmp,r]),"art-y");
block("art-y",[4,5].map(r=>["item",20+r,tmp,r]),"art-draw");
block("art-draw",[rect(j,k,p,q,u,v),set(18,add(i,1))],[lt(add(i,1),n),"art-get","letters"]);
chain("letters",labels,"demo-done");
block("demo-done",[],[gui,"demo-save","created"]);
block("demo-save",[["save",1,file],set(7,0)],"reset");

// Folder inventory never opens the listed files. One row per selected name.
action("catalog","Browse folder","Inspect","List local PDF names, sizes and modification times.",[field(11,"folderIn","Folder")],{area:"table",key:"Ctrl+B"});
block("catalog",[["entries",31,A],set(18,0),set(20,0)],"folder-size");
block("folder-size",[["length",19,list]],"folder-test");
block("folder-test",[],[lt(i,n),"folder-item","folder-end"]);
block("folder-item",[["item",22,list,i]],"folder-properties");
block("folder-properties",[["name",23,p],["bytes",24,p],["modified",25,p]],"folder-row");
block("folder-row",[["row",0,q,u,v],set(20,add(j,u)),set(18,add(i,1))],"folder-test");
block("folder-end",[report("documents",n),report("bytes",j),note("Folder listed")]);

// Keep the source object graph for a complete permutation. Duplicates need page import.
block("check-size",[["length",19,list]],"check-full");
block("check-full",[],[eq(n,count),"check-at","assemble"]);
block("check-at",[["item",22,list,i]],"check-member");
block("check-member",[["contains",23,u,p]],"check-repeat");
block("check-repeat",[],[q,"assemble","remember"]);
block("remember",[["push",0,u,p],set(18,add(i,1))],[lt(add(i,1),n),"check-at","reorder"]);
block("reorder",[["relocate",0,file,u,0],report("permutation",1)],"edited");
block("assemble",[["new",17],report("permutation",0)],"select-loop");
// Relocate only at authoring time. All decisions lower to ordinary profile 1 cells.
const ids=[...blocks.keys()];
function pc(key){if(key===0)return 0;const n=ids.indexOf(key);if(n<0)throw Error(key);return n+1}
function emit(id,{calls,next}) {
    const cells=[];
    function op(code,x=0,y=0,z=0,k=0) {
        if(!Number.isInteger(k)||k<0||k>0xffffffff||Math.max(x,y,z)>15)throw Error(id);
        const cell=Buffer.from([code,x,y,z,0,0,0,0]);
        cell.writeUInt32LE(k,4);cells.push(cell);
    }
    function expr(a,r=1){
        if(r>13)throw Error("registers "+id);
        if(typeof a==="number")op(1,r,0,0,a);
        else if(Number.isInteger(a.word)){op(1,r,0,0,a.word*8);op(5,r,r)}
        else if(a[0]==="?"){
            expr(a[3],r);expr(a[2],r+1);test(a[1],r+2);op(0x22,r,r+1,0);
        } else {
            expr(a[1],r);expr(a[2],r+1);
            const o="+-*/%".indexOf(a[0]);
            if(o<0){test2(a[0],r);op(1,r);op(1,r+1,0,0,1);op(0x22,r,r+1)}
            else op(0x10+o,r,r,r+1);
        }
    }
    function test2(o,r){if(o!="="&&o!="<")throw Error(id);op(o=="="?0x20:0x21,0,r,r+1)}
    function test(t,r=1){
        if(!Array.isArray(t))t=lt(0,t);
        expr(t[1],r);expr(t[2],r+1);test2(t[0],r);
    }
    const assigned=new Set();
    calls.forEach(([name,reg,...args],slot)=>{
        const tag=services.indexOf(name);
        if(tag<1||args.length>7||assigned.has(reg))throw Error(id+" "+name);
        if(reg)assigned.add(reg);
        [reg*256+tag,...args].forEach((value,k)=>{
            if(value===0)return;
            expr(value);op(1,14,0,0,slot*64+k*8);op(0x45,1,14);
        });
    });
    function branch(t){
        if(!Array.isArray(t))op(1,1,0,0,pc(t));
        else {test(t[0]);op(0x30);branch(t[1]);op(0x31);branch(t[2]);op(0x32)}
    }
    branch(next);op(0,1);
    const head=Buffer.from("a743521a010100000000000100010000","hex");
    if(cells.length>1024)throw Error(id);
    head.writeUInt16LE(cells.length,8);
    return Buffer.concat([head,...cells]);
}
const check=process.argv.includes("--check");
if(!check)mkdirSync(root+"images",{recursive:true});
function save(path,data){
    if(check){if(!readFileSync(root+path).equals(data))throw Error("mismatch "+path)}
    else writeFileSync(root+path,data);
}
const pins={},images=[];
let bytes=0;
for(const [id,b] of blocks){
    const data=emit(id,b),name=id+".emp";
    save("images/"+name,data);bytes+=data.length;
    pins[name]=createHash("sha256").update(data).digest("hex");images.push(name);
}
if(check&&readdirSync(root+"images").length!==images.length)throw Error("unexpected image");
const app={abi:1,name:"Folio",version:"1.1",tagline:"PDF workspace",home:"demo",load:"open",bindings:{new:"create",combine:"merge",print:"print",save:"save",position:"page",back:"undo",forward:"redo",previous:"prev",next:"next",smaller:"out",larger:"in",reset:"fit"},groups:["Organize","Content","Inspect","Export"],
    actions:actions.map(a=>({...a,entry:pc(a.entry)})),strings,arrays:[artwork],images,pins};
const data=Buffer.from(JSON.stringify(app,null,2)+"\n");
save("application.json",data);
save("application.sha256",Buffer.from(createHash("sha256").update(data).digest("hex")+"\n"));
console.log(actions.length+" actions, "+images.length+" images, "+bytes+" bytes");
