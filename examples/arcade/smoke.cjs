const {chromium}=require('playwright'),assert=require('node:assert');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME||'/usr/bin/chromium'});
 try{
 for(let url of ['file://'+process.cwd()+'/EmperorSnake.html','http://127.0.0.1:8765/']){
 const page=await browser.newPage({viewport:{width:390,height:844}});
 page.on('pageerror',console.error);
 await page.goto(url);
 await page.click('#action');
 await page.keyboard.press('ArrowLeft');
 await page.waitForFunction(()=>a.length===13,null,{timeout:3000});
 await page.keyboard.press('Space');
 await page.waitForTimeout(350);
 assert.equal(await page.evaluate(()=>state),'pause');
 await page.keyboard.press('Space');
 await page.waitForFunction(()=>state==='lost',null,{timeout:3000});
 await page.click('#action');
 await page.click('[data-d="3"]');
 await page.waitForFunction(()=>a[0]===89,null,{timeout:2000});
 await page.keyboard.press('Space');
 console.log(url,'growth, reversal block, pause, wall, restart, steering passed');
 if(url.startsWith('http')){
 let n=await page.evaluate(async()=>{
 if(!native)throw Error('not native');
 for(let i=0;i<224;i++){
 let args=[[i],(i+1)%224,i%4,(i*13)%224];
 let x=await advance(...args),y=localStep(...args);
 if(JSON.stringify(x)!==JSON.stringify(y))throw Error('mismatch '+i)
 }
 return 224
 });console.log(n,'full frames matched')
 }
 await page.close()
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
