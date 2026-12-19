// Exercise the actual inline script with deterministic timers and DOM stand-ins.
const fs=require('fs'),vm=require('vm'),assert=require('node:assert');
const url='http://127.0.0.1:8765';
async function replay(host){
 let html=host?await (await fetch(url)).text():fs.readFileSync('EmperorSnake.html','utf8');
 const els={},canvas={};
 let surface;
 try{surface=require('@napi-rs/canvas').createCanvas(384,336)}catch{}
 canvas.getContext=()=>surface?surface.getContext('2d'):new Proxy({},{get:()=>()=>{}});
 const ctx={atob,console,document:{querySelector:k=>k==='canvas'?canvas:els[k]??={},querySelectorAll:()=>[]},
 window:{},localStorage:{},setTimeout:()=>1,clearTimeout:()=>{},fetch:(p,opts)=>fetch(url+p,{...opts,headers:{Origin:url}})};
 vm.createContext(ctx);
 const run=s=>vm.runInContext(s,ctx);
 run(html.split('<script>')[1].split('</script>')[0]);
 assert.equal(run('native'),host);
 run('toggle();steer(2)');
 for(let i=0;i<3;i++)await run('tick()');
 assert.equal(run('a.length'),13);
 run('toggle()');await run('tick()');assert.equal(run('a[0]'),108);
 run('toggle()');
 for(let i=0;i<4;i++)await run('tick()');
 assert.equal(run('state'),'lost');
 run('toggle();steer(3)');await run('tick()');assert.equal(run('a[0]'),89);
 console.log(host?'Native HTTP':'Standalone','growth, reversal block, pause, wall, restart and turn passed');
 if(host)await run(`(async()=>{
 let path=Array.from({length:224},(_,i)=>Math.floor(i/16)%2?i+15-2*(i%16):i);
 for(let i=0;i<224;i++){
  let args=[[i],(i+1)%224,i%4,i*13%224];
  let n=1+i%223;
  for(let p of [args,[path.slice(1,n+1),0,2,i],[path.slice(1,n+1),0,0,i]]){
   let x=await advance(...p),y=localStep(...p);
   if(JSON.stringify(x)!==JSON.stringify(y))throw Error('Mismatch '+i);
  }
 }
 console.log('672 native vs JS frame comparisons passed')
 })()`)
}
replay(false).then(()=>replay(true)).catch(e=>{console.error(e);process.exitCode=1})
