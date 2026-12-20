// Offline byte authoring for Emperor Profile 1. The released programs run without Node.
// Each named block becomes a separate 256:256 image. No embedded object definitions
// in the port. Only input windows, output prefix, numeric continuation and saved offsets.
import {readFileSync,writeFileSync} from "node:fs";
import {createHash} from "node:crypto";
import {fileURLToPath} from "node:url";
const path=fileURLToPath(new URL("../apps/folio/press/",import.meta.url));
const blocks=new Map(), check=process.argv.includes("--check");
const state=i=>["word",i], F=i=>["input",i], R=i=>["reg",i], byte=x=>["byte",x], mem=x=>["mem",x];
const add=(x,y)=>["+",x,y],sub=(x,y)=>["-",x,y],mul=(x,y)=>["*",x,y],div=(x,y)=>["/",x,y],mod=(x,y)=>["%",x,y],
 and=(x,y)=>["&",x,y],or=(x,y)=>["|",x,y],eq=(x,y)=>["=",x,y],lt=(x,y)=>["<",x,y],ne=(x,y)=>eq(eq(x,y),0),
 pick=(t,x,y)=>["?",t,x,y],min=(x,y)=>pick(lt(x,y),x,y);
const len=F(12),asset=F(13),out=F(14),avail=F(15),pos=R(0);
function image(name,fn){if(blocks.has(name))throw Error(name);blocks.set(name,fn)}
function pc(name){if(name===0)return 0;const n=[...blocks.keys()].indexOf(name);if(n<0)throw Error(name);return n+1}
let cells;
function op(code,x=0,y=0,z=0,k=0){
    if(Math.max(x,y,z)>15||!Number.isInteger(k)||k>0xffffffff||k<0)throw Error("cell");
    const b=Buffer.from([code,x,y,z,0,0,0,0]);b.writeUInt32LE(k,4);cells.push(b);
}
function imm(r,n){const v=BigInt(n);op(1,r,0,0,Number(v&0xffffffffn));if(v>0xffffffffn)op(3,r,r,0,Number(v>>32n))}
function expr(v,r=1){
    if(r>9)throw Error("temp limit "+JSON.stringify(v));
    if(!Array.isArray(v)){imm(r,v);return}
    const [a,b,c,d]=v;
    if(a==="reg")op(2,r,b);
    else if(a==="word"){imm(r,b*8);op(0x41,r,r)}
    else if(a==="input"){imm(r,b*8);op(5,r,r)}
    else if(a==="byte"){expr(add(b,128),r);op(4,r,r)}
    else if(a==="mem"){expr(b,r);op(0x41,r,r)}
    else if(a==="?"){expr(d,r);expr(c,r+1);cond(b,r+2);op(0x22,r,r+1,0)}
    else if(a==="="||a==="<"){cond(v,r);imm(r,0);imm(r+1,1);op(0x22,r,r+1,0)}
    else {
        const i="+-*/%&|".indexOf(a);
        if(i<0)throw Error(a);
        expr(b,r);expr(c,r+1);op(0x10+i,r,r,r+1);
    }
}
function cond(t,r=1){
    if(!Array.isArray(t)||!["=","<"].includes(t[0]))t=lt(0,t);
    expr(t[1],r);expr(t[2],r+1);op(t[0]==="="?0x20:0x21,0,r,r+1);
}
function need(t){cond(t);op(0x23)}
function iff(t,yes,no){cond(t);op(0x30);yes();if(no){op(0x31);no()}op(0x32)}
function repeat(n,max,body){expr(n);op(0x33,0,1,0,max);body();op(0x32,1)}
function set(i,v){expr(v);imm(9,i*8);op(0x43,1,9)}
function inc(i,v=1){set(i,add(state(i),v))}
function reg(r,v){expr(v);op(2,r,1)}
function go(name){imm(15,pc(name))}
function read(source,offset){reg(13,source);reg(12,offset)}
function mark(n){reg(14,n)}
function pushByte(v){expr(v);op(0x44,1,0);imm(1,1);op(0x10,0,0,1)}
function say(...parts){
    for(const part of parts){
        if(typeof part!=="string"){decimal(part);continue}
        const data=Buffer.from(part,"latin1");
        let p=0;
        for(;p+8<=data.length;p+=8){
            imm(1,data.readBigUInt64LE(p));op(0x45,1,0);imm(1,8);op(0x10,0,0,1);
        }
        for(;p<data.length;p++)pushByte(data[p]);
    }
}
// Decimal conversion runs in the image. Start at the highest possible divisor.
function decimal(v,width=0){
    reg(10,v);imm(11,1000000000);
    repeat(10,10,()=>{
        function digit(){pushByte(add(48,mod(div(R(10),R(11)),10)))}
        if(width===10)digit();else iff(or(lt(R(11),add(R(10),1)),eq(R(11),1)),digit);
        reg(11,div(R(11),10));
    });
}
function transfer(load){
    imm(10,0);
    repeat(12,12,()=>{
        op(load?5:0x41,1,10);
        op(load?0x43:0x45,1,10);
        imm(1,8);op(0x10,10,10,1);
    });
}
function build(base){
    const table=[],data=[];
    for(const [name,fn] of blocks){
        cells=[];transfer(true);imm(0,128);fn();reg(0,sub(R(0),128));transfer(false);
        [13,12,0,14].forEach((r,j)=>{imm(1,96+j*8);op(0x45,r,1)});
        op(0,15);
        if(cells.length>1024)throw Error(name+" has "+cells.length+" cells");
        const h=Buffer.from("a743521a010100000000000100010000","hex");h.writeUInt16LE(cells.length,8);
        const buf=Buffer.concat([h,...cells]);
        table.push({slot:pc(name),name,cells:cells.length,sha256:createHash("sha256").update(buf).digest("hex")});data.push(buf);
    }
    const bundle=Buffer.concat(data);
    for(const [f,b] of [[base+".emps",bundle],[base+".json",Buffer.from(JSON.stringify(table,null,2)+"\n")]]){
        if(check){if(!readFileSync(path+f).equals(b))throw Error(f)}
        else writeFileSync(path+f,b);
    }
    console.log(base,table.length,bundle.length,Math.max(...table.map(t=>t.cells)));
    blocks.clear();
}

// Press state F0 source cursor, F1 page, F2 baseline, F3 first stream byte,
// F4 style, F5 continuation, F6 glyph count, F7..9 raster geometry & data,
// F10 placements, F11 next text cursor. Other scratch words are turn-local.
const [at,page,Y,start,style,cont,size,W,H,pixels,used,next]=Array.from({length:12},(_,k)=>state(k));
const has=lt(0,asset),base=add(7,has);
const pageId=n=>add(base,mul(3,sub(n,1))), total=add(base,mul(page,3));
const header=n=>{mark(n);say(n," 0 obj\n")};
const byteIs=(index,c)=>eq(byte(index),c);
image("begin",()=>{
    need(lt(0,len));need(lt(len,1048577));
    say("%PDF-1.4\n%\xe2\xe3\xcf\xd3\n");
    iff(has,()=>{read(2,0);go("dimensions")},()=>go("catalog"));
});
// Restricted P6 transport: one ASCII space, LF delimiters, sample depth 8.
// Pixel bytes pass through unchanged, including embedded newlines and NULs.
image("dimensions",()=>{
    need(byteIs(0,80));need(byteIs(1,54));need(byteIs(2,10));
    set(9,3);
    for(const k of [7,8]){
        repeat(5,5,()=>{
            set(16,byte(pixels));
            iff(and(lt(47,state(16)),lt(state(16),58)),()=>{
                set(k,add(mul(state(k),10),sub(state(16),48)));inc(9);
            });
        });
        need(lt(0,state(k)));need(lt(state(k),10001));need(byteIs(pixels,k===7?32:10));inc(9);
    }
    for(const c of [50,53,53,10]){need(byteIs(pixels,c));inc(9)}
    need(eq(asset,add(pixels,mul(3,mul(W,H)))));
    need(lt(asset,33554433));go("catalog");
});
image("catalog",()=>{header(1);say("<< /Type /Catalog /Pages 2 0 R >>\nendobj\n");go("font3")});
for(const [num,name] of [[3,"Times-Roman"],[4,"Helvetica-Bold"],[5,"Courier"],[6,"Helvetica"]]){
    image("font"+num,()=>{
        header(num);say("<< /Type /Font /Subtype /Type1 /BaseFont /"+name+" /Encoding /WinAnsiEncoding >>\nendobj\n");
        if(num<6)go("font"+(num+1));else iff(has,()=>go("raster"),()=>go("page"));
    });
}
image("raster",()=>{
    header(7);say("<< /Type /XObject /Subtype /Image /Width ",W," /Height ",H,"\n");go("rgb");
});
image("rgb",()=>{
    say("/ColorSpace /DeviceRGB /BitsPerComponent 8 /Length ",sub(asset,pixels)," >>\nstream\n");
    set(11,pixels);read(2,pixels);go("samples");
});
image("samples",()=>{
    for(let j=0;j<16;j++){imm(1,128+8*j);op(5,2,1);op(0x45,2,1)}
    reg(0,add(avail,128));inc(11,avail);
    iff(lt(next,asset),()=>{read(2,next);go("samples")},()=>go("end-raster"));
});
image("end-raster",()=>{say("\nendstream\nendobj\n");go("page")});
image("page",()=>{
    inc(1);need(lt(page,1025));
    header(pageId(page));
    say("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792]\n/Contents ",add(pageId(page),1)," 0 R /Resources <<\n");
    go("resources");
});
image("resources",()=>{
    say("/Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R /F4 6 0 R >>");
    iff(has,()=>say(" /XObject << /Fig 7 0 R >>"));
    say(" >> >>\nendobj\n");go("content");
});
image("content",()=>{
    header(add(pageId(page),1));say("<< /Length ",add(pageId(page),2)," 0 R >>\nstream\n");go("running-head");
});
image("running-head",()=>{
    set(3,out);set(2,697);
    say("0.035 0.42 0.41 rg 56 751 26 4 re f\nBT /F2 9 Tf 90 748 Td (FOLIO    /    DOCUMENT) Tj ET\n");
    go("folio");
});
image("folio",()=>{
    say("0.34 0.42 0.47 rg 56 44 500 0.6 re f\nBT /F4 9 Tf 527 26 Td (",page,") Tj ET\n");
    read(1,at);go("read");
});
function advance(){
    iff(lt(at,len),()=>{read(1,at);go("read")},()=>go("close"));
}
const stop=eq(byte(0),10);
image("read",()=>{
    need(lt(0,avail));
    iff(eq(cont,0),()=>{
        set(4,1);
        // Space after a marker is required. All other input is plain text.
        for(const [marker,k] of [[35,2],[62,4],[58,5],[124,6]]){
            iff(and(byteIs(0,marker),byteIs(1,32)),()=>{set(4,k);set(12,2)});
        }
        iff(and(byteIs(0,35),and(byteIs(1,35),byteIs(2,32))),()=>{set(4,3);set(12,3)});
        for(const [c,k] of [[33,7],[126,8]]){
            iff(and(byteIs(0,c),or(eq(avail,1),or(byteIs(1,10),byteIs(1,13)))),()=>{set(4,k);set(12,1)});
        }
    });
    // Consume only known prefixes. An ordinary line may continue over several windows.
    iff(eq(style,7),()=>set(5,at));inc(0,state(12));
    iff(lt(6,style),()=>{read(1,at);go("special")},()=>{
        iff(and(eq(cont,0),or(stop,byteIs(0,13))),()=>{
            iff(byteIs(0,13),()=>{need(byteIs(1,10));inc(0)});
            inc(0);set(2,sub(Y,min(Y,8)));advance();
        },()=>{need(lt(at,len));read(1,at);go("space")});
    });
});
image("space",()=>{
    // Y is the previous row's advance, which can be smaller than the
    // ascent of a new heading. Charge extra space once, before pagination.
    iff(and(eq(cont,0),lt(Y,697)),()=>{
        for(const [k,gap] of [[2,18],[3,6]]){
            iff(eq(style,k),()=>set(2,sub(Y,min(Y,gap))));
        }
    });
    iff(lt(Y,pick(or(eq(style,2),eq(style,3)),136,69)),()=>{set(5,1);go("close")},()=>{
        for(let i=1;i<=6;i++)iff(eq(style,i),()=>go("fit-"+i));
        read(1,at);
    });
});
image("special",()=>{
    iff(lt(0,avail),()=>{
        iff(byteIs(0,13),()=>{need(byteIs(1,10));inc(0)},()=>need(byteIs(0,10)));
        inc(0);
    });
    iff(eq(style,7),()=>{need(has);go("fit-figure")},()=>{
        need(lt(at,len));need(lt(Y,697));go("close");
    });
});
image("fit-figure",()=>{
    set(6,min(496,div(mul(W,255),H)));
    need(lt(0,size));set(11,div(mul(H,size),W));need(lt(0,next));
    iff(lt(Y,add(109,next)),()=>{
        // Re-enter through the same marker on a fresh page. F11 is no longer needed then.
        // F5 holds the marker offset until the figure has been placed.
        set(0,cont);set(5,0);go("close");
    },()=>{
        set(5,0);inc(10);set(2,sub(Y,next));
        say("q ",size," 0 0 ",next," ",div(sub(612,size),2)," ",Y," cm /Fig Do Q\n");
        set(2,sub(Y,18));advance();
    });
});

// Printable ASCII advance widths in thousandths of an em for Times-Roman,
// Helvetica-Bold and Helvetica. The font choices are deliberate; no font files
// or layout engines are loaded by the writer. Widths are data, not source-specific.
const advances=[[250,333,408,500,500,833,778,180,333,333,500,564,250,333,250,278,500,500,500,500,500,500,500,500,500,500,278,278,564,564,564,444,921,722,667,667,722,611,556,722,722,333,389,722,611,889,722,722,556,722,667,556,611,722,722,944,722,722,611,333,278,333,469,500,333,444,500,444,500,444,333,500,500,278,278,500,278,778,500,500,500,500,333,389,278,500,500,722,500,500,444,480,200,480,541],[278,333,474,556,556,889,722,238,333,333,389,584,278,333,278,278,556,556,556,556,556,556,556,556,556,556,333,333,584,584,584,611,975,722,722,722,722,667,611,778,722,278,556,722,611,833,722,778,667,778,722,667,611,722,667,944,667,667,611,333,278,333,584,556,333,556,611,556,611,556,333,611,611,278,278,556,278,889,611,611,611,611,389,556,333,611,556,778,556,556,500,389,280,389,584],[278,278,355,556,556,889,667,191,333,333,389,584,278,333,278,278,556,556,556,556,556,556,556,556,556,556,278,278,584,584,584,556,1015,667,667,722,722,667,611,778,722,278,500,667,556,833,722,778,667,778,722,667,611,722,667,944,667,667,611,278,278,278,469,556,333,556,556,500,556,556,278,556,556,222,222,500,222,833,556,556,556,556,333,500,278,556,500,722,500,500,500,334,260,334,584]];
// The body measure leaves six points for overhang and minor substitutions.
// Words are never broken to hide an overrun. Code and formula rows refuse overflow.
for(const [type,font,pt,lead,margin,metric,pen] of [
    [1,1,12,16,58,0,"0.09 0.15 0.21"],
    [2,2,26,35,56,1,"0.05 0.16 0.23"],
    [3,2,15,23,57,1,"0.02 0.36 0.36"],
    [4,3,11,21,73,-1,"0.04 0.24 0.29"],
    [5,4,10,15,58,2,"0.27 0.35 0.4"],
    [6,3,10,15,58,-1,"0.09 0.19 0.25"]
]){
    image("fit-"+type,()=>{
        const ix=state(13),width=state(14),last=state(15),cost=state(16),done=state(17),c=state(18);
        if(metric>=0){
            // Four u16 widths per scratch word. Lookup is a byte address.
            const bytes=Buffer.alloc(192);
            advances[metric].forEach((v,i)=>bytes.writeUInt16LE(v,2*i));
            for(let j=0;j<24;j++)set(40+j,bytes.readBigUInt64LE(8*j));
        }
        repeat(avail,128,()=>{
            iff(eq(done,0),()=>{
                set(18,byte(ix));
                iff(or(eq(c,10),eq(c,13)),()=>set(17,1),()=>{
                    need(and(lt(31,c),lt(c,127)));
                    iff(eq(c,32),()=>set(15,ix));
                    const glyph=metric>=0?and(mem(add(320,mul(sub(c,32),2))),65535):600;
                    inc(14,mul(pt,glyph));
                    inc(16,add(1,or(or(eq(c,40),eq(c,41)),eq(c,92))));
                    iff(or(lt((606-2*margin)*1000,width),lt(114,cost)),()=>{
                        if(type===4||type===6)need(0);
                        need(lt(0,last));set(17,2);
                    },()=>inc(13));
                });
            });
        });
        iff(eq(done,2),()=>{
            set(6,last);set(11,add(at,add(last,1)));set(5,1);
            // If the break fell on the final separator, consume its line ending here.
            set(19,add(last,1));
            iff(byteIs(state(19),13),()=>{need(byteIs(add(state(19),1),10));inc(19);inc(11)});
            iff(byteIs(state(19),10),()=>{inc(11);set(5,0)});
        },()=>{
            set(6,ix);set(11,add(at,ix));set(5,0);
            iff(eq(done,1),()=>{
                iff(eq(c,13),()=>{need(byteIs(add(ix,1),10));inc(11)});
                inc(11);
            });
        });
        need(lt(at,next));
        // Text and a body line are separate turns because escaping can expand bytes.
        say(pen+" rg BT /F"+font+" "+pt+" Tf "+margin+" ",Y," Td (");
        set(2,sub(Y,lead));
        read(1,at);go("glyphs");
    });
}
image("glyphs",()=>{
    const ix=state(12),c=state(13);
    repeat(size,114,()=>{
        set(13,byte(ix));
        iff(or(or(eq(c,40),eq(c,41)),eq(c,92)),()=>pushByte(92));
        pushByte(c);inc(12);
    });
    say(") Tj ET\n");
    set(0,next);advance();
});
image("close",()=>{
    set(6,sub(out,start));say("\nendstream\nendobj\n");go("length");
});
image("length",()=>{
    header(add(pageId(page),2));say(size,"\nendobj\n");
    iff(lt(at,len),()=>go("page"),()=>go("pages"));
});
image("pages",()=>{
    iff(has,()=>need(lt(0,used)));
    header(2);say("<< /Type /Pages /Count ",page," /Kids [\n");
    set(0,1);go("kid");
});
image("kid",()=>{
    say(pageId(at)," 0 R\n");
    iff(lt(at,page),()=>{inc(0);go("kid")},()=>go("kids-end"));
});
image("kids-end",()=>{say("] >>\nendobj\n");go("xref")});
image("xref",()=>{
    set(3,out);say("xref\n0 ",total,"\n0000000000 65535 f \n");
    set(0,1);read(4,0);go("entry");
});
image("entry",()=>{
    need(lt(0,F(16)));need(lt(F(16),start));
    decimal(F(16),10);say(" 00000 n \n");
    inc(0);iff(lt(at,total),()=>{read(4,mul(8,sub(at,1)));go("entry")},()=>go("trailer"));
});
image("trailer",()=>{
    say("trailer\n<< /Size ",total," /Root 1 0 R >>\nstartxref\n",start,"\n%%EOF\n");
});
build("press");

// A second set of images reads the emitted PDF itself. Reject every other dialect.
// No source lines, display data, repaired xrefs or library objects reach this program.
function reader(html){
    const [cursor,pg,numPages,stream,xref,tab,entries,ww,hh,m,n,remaining]=Array.from({length:12},(_,i)=>state(i));
    const ptr=state(12), value=state(13),pic=eq(mod(entries,3),2);
    const id=add(add(7,pic),mul(3,sub(pg,1)));
    const loaded=()=>read(1,cursor);
    const jump=name=>{go(name);loaded()};
    function advanceTo(name){inc(0,ptr);jump(name)}
    function lit(s){
        const buf=Buffer.from(s,"latin1");need(lt(add(ptr,buf.length),add(avail,1)));
        let k=0;
        for(;k+8<=buf.length;k+=8){
            expr(add(ptr,128+k));op(5,1,1);
            imm(2,buf.readBigUInt64LE(k));op(0x20,0,1,2);op(0x23);
        }
        for(;k<buf.length;k++)need(byteIs(add(ptr,k),buf[k]));
        inc(12,buf.length);
    }
    function get(digits=8,pad=false){
        set(13,0);set(14,ptr);
        repeat(digits,digits,()=>{
            // Missing bytes in an input window are always zero.
            need(lt(ptr,128));set(15,byte(ptr));
            iff(and(lt(47,state(15)),lt(state(15),58)),()=>{
                set(13,add(mul(value,10),sub(state(15),48)));inc(12);
            });
        });
        if(pad)need(eq(sub(ptr,state(14)),digits));
        else {
            need(lt(state(14),ptr));
            iff(lt(add(state(14),1),ptr),()=>need(ne(byte(state(14)),48)));
        }
    }
    function number(v){get();need(eq(value,v))}
    function object(name,number,body){
        image(name,()=>{read(1,add(tab,mul(20,number)));go(name+"-offset")});
        image(name+"-offset",()=>{
            get(10,true);need(eq(value,cursor));lit(" 00000 n \n");jump(name+"-object");
        });
        image(name+"-object",()=>{get();need(eq(value,number));lit(" 0 obj\n");body()});
    }
    image("tail",()=>{
        need(eq(asset,0));need(lt(128,len));read(1,sub(len,128));go("eof");
    });
    image("eof",()=>{
        set(12,101);
        repeat(18,18,()=>{iff(ne(byte(ptr),115),()=>inc(12))});
        lit("startxref\n");get();set(4,value);lit("\n%%EOF\n");need(eq(ptr,128));
        read(1,xref);go("table");
    });
    image("table",()=>{
        lit("xref\n0 ");get();set(6,value);need(lt(9,entries));need(lt(entries,3081));
        need(ne(mod(entries,3),0));set(2,sub(div(entries,3),2));
        lit("\n");set(5,add(xref,ptr));lit("0000000000 65535 f \n");
        read(1,add(tab,mul(entries,20)));go("trailer");
    });
    image("trailer",()=>{
        lit("trailer\n<< /Size ");number(entries);lit(" /Root 1 0 R >>\nstartxref\n");
        number(xref);lit("\n%%EOF\n");need(eq(avail,ptr));jump("head");
    });
    image("head",()=>{
        lit("%PDF-1.4\n%\xe2\xe3\xcf\xd3\n");inc(0,ptr);
        if(html){say('<!doctype html><html lang="en"><meta charset="utf-8"><title>Folio proof</title><style>body{margin:0;background:#dbe4e7}');go("css")}
        else go("catalog");
    });
    if(html){
        image("css",()=>{say('svg.sheet{display:block;width:min(100%,850px);margin:1rem auto;background:white;box-shadow:0 2px 12px #18273036}');go("style")});
        image("style",()=>{say('text{white-space:pre}@media print{@page{size:letter;margin:0}svg.sheet{break-after:page;margin:0;box-shadow:none;');go("body")});
        image("body",()=>{say('width:100%}}</style><body>');go("catalog")});
    }
    object("catalog",1,()=>{lit("<< /Type /Catalog /Pages 2 0 R >>\nendobj\n");advanceTo("font3")});
    for(const [i,name] of [[3,"Times-Roman"],[4,"Helvetica-Bold"],[5,"Courier"],[6,"Helvetica"]]){
        object("font"+i,i,()=>{
            lit("<< /Type /Font /Subtype /Type1 /BaseFont /"+name+" /Encoding /WinAnsiEncoding >>\nendobj\n");
            inc(0,ptr);
            if(i<6)go("font"+(i+1));else iff(pic,()=>go("figure"),()=>go("start"));
        });
    }
    object("figure",7,()=>{
        lit("<< /Type /XObject /Subtype /Image /Width ");get(5);set(7,value);
        lit(" /Height ");get(5);set(8,value);lit("\n");advanceTo("rgb");
    });
    image("rgb",()=>{
        for(const dim of [ww,hh]){need(lt(0,dim));need(lt(dim,10001))}
        lit("/ColorSpace /DeviceRGB /BitsPerComponent 8 /Length ");number(mul(3,mul(ww,hh)));
        need(lt(value,33554433));lit(" >>\nstream\n");inc(0,ptr);set(11,mul(ww,hh));
        if(html)go("bitmap");else {inc(0,value);jump("rgb-end")}
    });
    if(html)bitmap();
    image("rgb-end",()=>{lit("\nendstream\nendobj\n");advanceTo("start")});
    image("start",()=>{inc(1);go("page")});
    object("page",id,()=>{
        lit("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792]\n/Contents ");number(add(id,1));
        lit(" 0 R /Resources <<\n");advanceTo("resources");
    });
    image("resources",()=>{
        lit("/Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R /F4 6 0 R >>");
        iff(pic,()=>lit(" /XObject << /Fig 7 0 R >>"));lit(" >> >>\nendobj\n");advanceTo("content");
    });
    object("content",add(id,1),()=>{
        lit("<< /Length ");number(add(id,2));lit(" 0 R >>\nstream\n");advanceTo("page-head");
    });
    image("page-head",()=>{
        set(3,cursor);
        lit("0.035 0.42 0.41 rg 56 751 26 4 re f\nBT /F2 9 Tf 90 748 Td (FOLIO    /    DOCUMENT) Tj ET\n");
        if(html)say('<svg class="sheet" viewBox="0 0 612 792"><path fill="#096b69" d="M56 37h26v4H56z"/>');
        advanceTo("page-number");
    });
    image("page-number",()=>{
        lit("0.34 0.42 0.47 rg 56 44 500 0.6 re f\nBT /F4 9 Tf 527 26 Td (");number(pg);lit(") Tj ET\n");
        if(html){say('<text x="90" y="44" fill="#096b69" font-family="Arial" font-size="9" font-weight="700">FOLIO    /    DOCUMENT</text>');advanceTo("footer")}
        else advanceTo("operator");
    });
    if(html)image("footer",()=>{
        say('<path fill="#576b78" d="M56 748h500v-0.6H56z"/><text x="527" y="766" font-family="Arial" font-size="9">',pg,'</text>');
        go("operator");loaded();
    });
    image("operator",()=>{
        iff(byteIs(0,10),()=>go("end"),
            ()=>iff(byteIs(0,113),()=>go("place"),()=>{
                need(byteIs(0,48));
                // Select the exact font and colour grammar by the first numeric token.
                iff(byteIs(2,50),()=>go("style5"),
                   ()=>iff(byteIs(3,53),()=>go("style2"),
                      ()=>iff(byteIs(3,50),()=>go("style3"),
                         ()=>iff(byteIs(3,52),()=>go("style4"),
                            ()=>iff(byteIs(8,53),()=>go("style1"),()=>go("style6"))))));
            }));
        loaded();
    });
    image("place",()=>{
        need(pic);lit("q ");get(3);set(9,value);lit(" 0 0 ");get(3);set(10,value);
        need(eq(m,min(496,div(mul(ww,255),hh))));need(eq(n,div(mul(hh,m),ww)));need(m);need(n);
        lit(" ");number(div(sub(612,m),2));lit(" ");get(3);need(lt(add(value,n),698));need(lt(50,value));set(11,value);
        lit(" cm /Fig Do Q\n");advanceTo("operator");
        if(html)say('<use href="#picture" x="',div(sub(612,m),2),'" y="',sub(sub(792,remaining),n),'" width="',m,'" height="',n,'"/>');
        else say("[Figure]\n");
    });
    for(const [i,prefix,font,pt,X,fill] of [
        [1,"0.09 0.15 0.21 rg BT /F1","Times New Roman",12,58,"172636"],
        [2,"0.05 0.16 0.23 rg BT /F2","Arial",26,56,"0d293b"],
        [3,"0.02 0.36 0.36 rg BT /F2","Arial",15,57,"055c5c"],
        [4,"0.04 0.24 0.29 rg BT /F3","Courier New",11,73,"0a3d4a"],
        [5,"0.27 0.35 0.4 rg BT /F4","Arial",10,58,"455966"],
        [6,"0.09 0.19 0.25 rg BT /F3","Courier New",10,58,"173040"]
    ]){
        image("style"+i,()=>{
            lit(prefix+" "+pt+" Tf "+X+" ");get(3);need(lt(68,value));need(lt(value,698));lit(" Td (");
            if(html)say('<text x="'+X+'" y="',sub(792,value),'" font-family="'+font+'" font-size="'+pt+'" fill="#'+fill+'"'+(i===2||i===3?' font-weight="700"':'')+'>');
            set(11,0);advanceTo("string");
        });
    }
    image("string",()=>{
        const done=state(16),c=state(17);
        repeat(20,20,()=>{
            iff(eq(done,0),()=>{
                need(lt(ptr,avail));set(17,byte(ptr));inc(12);
                iff(eq(c,41),()=>{lit(" Tj ET\n");set(16,1)},()=>{
                    iff(eq(c,92),()=>{
                        need(lt(ptr,avail));set(17,byte(ptr));inc(12);need(or(or(eq(c,40),eq(c,41)),eq(c,92)));
                    },()=>need(ne(c,40)));
                    need(and(lt(31,c),lt(c,127)));inc(11);need(lt(remaining,115));
                    if(html)iff(eq(c,38),()=>say("&amp;"),()=>iff(eq(c,60),()=>say("&lt;"),()=>iff(eq(c,62),()=>say("&gt;"),()=>pushByte(c))));
                    else pushByte(c);
                });
            });
        });
        iff(done,()=>{say(html?"</text>":"\n");go("operator")},()=>go("string"));
        inc(0,ptr);loaded();
    });
    image("end",()=>{
        set(3,sub(cursor,stream));lit("\nendstream\nendobj\n");advanceTo("length");
        if(html)say("</svg>\n");else say("\n");
    });
    object("length",add(id,2),()=>{
        number(stream);lit("\nendobj\n");inc(0,ptr);
        iff(lt(pg,numPages),()=>go("start"),()=>go("pages"));
    });
    object("pages",2,()=>{
        lit("<< /Type /Pages /Count ");number(numPages);lit(" /Kids [\n");set(1,1);advanceTo("kid");
    });
    image("kid",()=>{
        number(id);lit(" 0 R\n");inc(0,ptr);loaded();
        iff(lt(pg,numPages),()=>{inc(1);go("kid")},()=>go("finish"));
    });
    image("finish",()=>{
        lit("] >>\nendobj\n");need(eq(add(cursor,ptr),xref));
        if(html)say("</body></html>\n");
    });
    build(html?"proof":"extract");
}

// The proof embeds a 32-bit top-down BMP inside an SVG symbol. Repack RGB to
// BGRX in private scratch. Encode groups of three bytes without a native codec.
function bitmap(){
    const cursor=state(0), w=state(7), h=state(8), left=state(11);
    const off=state(18), bytes=state(19);
    function octet(v,a){expr(v);expr(a,5);op(0x42,1,5)}
    function dword(v,a){expr(v);imm(8,a);op(0x43,1,8)}
    function base64(limit){
        const chars=Buffer.from("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/");
        for(let i=0;i<8;i++)set(64+i,chars.readBigUInt64LE(i*8));
        set(18,0);
        repeat(div(add(bytes,2),3),limit,()=>{
            for(let j=0;j<3;j++){
                expr(add(off,256+j));op(0x40,2,1);imm(3,160+8*j);op(0x43,2,3);
            }
            const a=state(20),b=state(21),c=state(22);
            function digit(v){expr(add(512,v));op(0x40,1,1);op(0x44,1,0);imm(1,1);op(0x10,0,0,1)}
            digit(div(a,4));digit(add(mul(and(a,3),16),div(b,16)));
            iff(lt(add(off,1),bytes),()=>digit(add(mul(and(b,15),4),div(c,64))),()=>pushByte(61));
            iff(lt(add(off,2),bytes),()=>digit(and(c,63)),()=>pushByte(61));
            inc(18,3);
        });
    }
    image("bitmap",()=>{
        say('<svg width="0" height="0" style="position:absolute"><defs><symbol id="picture" viewBox="0 0 ',w,' ',h,'" ');
        go("picture");
    });
    image("picture",()=>{
        say('preserveAspectRatio="none"><image width="',w,'" height="',h,'" href="data:image/bmp;base64,');go("bmp-head");
    });
    image("bmp-head",()=>{
        dword(0x4d42,256);dword(add(54,mul(4,left)),258);
        dword(54,266);dword(40,270);dword(w,274);dword(sub(4294967296n,h),278);
        dword(0x200001,282);dword(mul(4,left),290);
        set(19,54);base64(18);read(1,cursor);go("bgr");
    });
    image("bgr",()=>{
        set(16,min(left,24));set(19,mul(4,state(16)));
        set(18,0);set(17,256);
        repeat(state(16),24,()=>{
            for(const j of [2,1,0]){octet(byte(add(off,j)),state(17));inc(17)}
            octet(255,state(17));inc(17);inc(18,3);
        });
        base64(32);inc(0,mul(3,state(16)));set(11,sub(left,state(16)));
        iff(left,()=>{read(1,cursor);go("bgr")},()=>go("bmp-end"));
    });
    image("bmp-end",()=>{
        say('"/></symbol></defs></svg>');read(1,cursor);go("rgb-end");
    });
}
reader(false);
reader(true);

// A small numerical example. The source file gives one amplitude digit.
// Integer division is applied to each summand. The last 40 rows show the scale.
image("field-start",()=>{
    need(eq(asset,0));need(and(lt(0,len),lt(len,4)));
    need(and(lt(47,byte(0)),lt(byte(0),58)));
    iff(eq(len,3),()=>need(byteIs(1,13)));
    iff(lt(1,len),()=>need(byteIs(sub(len,1),10)));
    set(1,add(15400,mul(800,sub(byte(0),48))));
    say("P6\n1080 504\n255\n");go("field-row");
});
image("field-row",()=>{
    const index=state(0), amplitude=state(1), x=state(13), y=state(14), z=state(15);
    const colors=[0x091733,0x164469,0x167984,0x43afa4,0xb9d897,0xf6dd85,0xf29d60,0xd74d40,0x8b2243];
    colors.forEach((color,j)=>set(40+j,color));
    function square(a,b){return sub(add(mul(a,a),b*b),mul(2*b,a))}
    function kernel(cx,cy,r,v){
        return div(mul(v,r*r),add(r*r,add(square(x,cx),square(y,cy))));
    }
    repeat(42,42,()=>{
        set(13,mod(index,1080));set(14,div(index,1080));
        iff(lt(y,464),()=>{
            set(15,kernel(368,182,116,23040));inc(15,kernel(701,271,88,amplitude));
            need(lt(z,25600));set(16,mod(z,3200));
            set(16,min(state(16),sub(3200,state(16))));set(16,sub(90,min(state(16),90)));
        },()=>{
            set(15,div(mul(x,25600),1080));
            set(17,or(lt(y,472),and(lt(y,487),lt(mod(x,135),3))));
        });
        const lo=state(18),hi=state(19),alpha=state(20),mix=state(21);
        set(22,add(320,mul(div(z,3200),8)));
        set(18,mem(state(22)));set(19,mem(add(8,state(22))));set(20,mod(z,3200));
        for(const unit of [65536,256,1]){
            const channel=v=>and(div(v,unit),255);
            set(21,div(add(mul(channel(lo),sub(3200,alpha)),mul(channel(hi),alpha)),3200));
            iff(state(16),()=>set(21,add(mix,div(mul(sub(255,mix),state(16)),180))));
            iff(state(17),()=>set(21,255));
            pushByte(mix);
        }
        inc(0);
    });
    iff(lt(index,544320),()=>go("field-row"));
});
build("field");
