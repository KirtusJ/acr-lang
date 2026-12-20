// Trusted bundled cells only. Small-number interpreter, no admission of outside code.
const native=false, programs=IMAGES;
function execute(name,data){
 const bytes=atob(programs[name]), r=Array(16).fill(0), b=[],scratch=new Uint8Array(2048), out=Array(bytes.charCodeAt(12)).fill(0),loops=[];
 let pc=16, fuel=1048576;
 function skip(either){
   let depth=0;
   while(pc<bytes.length){
     let op=bytes.charCodeAt(pc);pc+=8;
     if(op===48||op===51)depth++;
     if(op===49&&either&&!depth)return;
     if(op===50&&depth--===0)return;
   }
   throw Error('Structure')
 }
 while(fuel--){
   let [op,x,y,z,l,h]=Array.from(bytes.slice(pc,pc+6),s=>s.charCodeAt(0));pc+=8;
   switch(op){
    case 0:return [r[x],out];
    case 1:r[x]=l+256*h;break;
    case 2:r[x]=r[y];break;
    case 4:r[x]=data[r[y]];break;
    case 16:r[x]=r[y]+r[z];break;
    case 17:r[x]=r[y]-r[z];break;
    case 18:r[x]=r[y]*r[z];break;
    case 20:r[x]=r[y]%r[z];break;
    case 32:b[x]=r[y]===r[z];break;
    case 33:b[x]=r[y]<r[z];break;
    case 35:if(!b[x])throw Error('Precondition');break;
    case 48:if(!b[x])skip(true);break;
    case 49:skip(false);break;
    case 50:if(x){let f=loops.at(-1);if(--f.n)pc=f.pc;else loops.pop()}break;
    case 51:if(r[y]>l+256*h)throw Error('Count');if(r[y])loops.push({pc,n:r[y]});else skip(false);break;
    case 64:r[x]=scratch[r[y]];break;
    case 66:scratch[r[y]]=r[x];break;
    case 68:out[r[y]]=r[x];break;
    default:throw Error('Opcode')
   }
 }
 throw Error('Budget')
}
function localStep(a,f,d,s){
 let [t]=execute('move',[16,14,a[0],d]);
 let [e,b]=execute('snake',[t,a.length,f,s,...a]);
 if(e!==2){a=b.slice(2,2+b[0]);f=b[1]}
 return [e,a,f,execute('raster',[a.length,...a])[1]]
}
async function advance(...args){
 if(!native)return localStep(...args);
 let result=await fetch('/tick',{method:'POST',body:JSON.stringify(args)});
 if(!result.ok)throw Error('Native engine unavailable');
 return result.json()
}
