// Optional PR 3 review. Run only on the inspected, pinned HTML.
// Node emulation with inert drawing, timers and network. No browser claim.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const cp = require('node:child_process')
const crypto = require('node:crypto')
const path = require('node:path')
const vm = require('node:vm')

const root = path.dirname(__dirname)
const rev = '3068a5df7682c61cc92c9cadc00d221e21f23227'
const blob = cp.execFileSync('git',
  ['-c','safe.directory='+root.replaceAll('\\','/'),'cat-file','blob',
    rev+':examples/arcade/EmperorSnake.html'],{cwd:root})
assert.equal(crypto.createHash('sha256').update(blob).digest('hex'),
  'ad6fbd74702f4a39b8a7ffb77b261ddfa5a8f36bff3b1553008f80fc9e185af6')

const js = blob.toString().split('<script>')[1].split('</script>')[0]
const records = JSON.parse(fs.readFileSync(path.join(root,'out','arcade-js.json')))
const value = v => JSON.parse(JSON.stringify(v))

function stub (network) {
  const elements = new Map()
  const noop = ()=>{}
  const canvas = {getContext:()=>({fillRect:noop,clearRect:noop,save:noop,
    restore:noop,rotate:noop,translate:noop})}
  const document = {
    querySelectorAll:()=>[],
    querySelector:q=>{
      if(q==='canvas') return canvas
      if(!elements.has(q)) elements.set(q,{})
      return elements.get(q)
    }
  }
  const state = {atob,document,window:{},localStorage:{},clearTimeout:noop,
    setTimeout:(_,ms)=>{ state.sleep=ms; return 1 },
    fetch:(url,opts)=>new Promise(resolve=>{
      assert.equal(url,'/tick')
      state.arrive=override=>resolve({ok:true,json:()=>override??
        state.localStep(...JSON.parse(opts.body))})
    })}
  vm.createContext(state)
  vm.runInContext(network ? js.replace('const native=false','const native=true') : js,state)
  state.read=()=>value(vm.runInContext('[state,a[0],a.length,f,msg.textContent]',state))
  return state
}

async function main(){
  const offline = stub(false)
  assert.equal(records.length,1151)
  for (const [args,out] of records)
    assert.deepEqual(value(await offline.advance(...args)),out)
  console.log('complete logic comparisons',records.length)
  // The interpreter advertises a smaller domain than the native interface.
  const bad = new Uint8Array(225)
  bad.set([2,0,224])
  const [n,tiles]=offline.execute('raster',bad)
  assert.deepEqual([n,tiles.length,tiles[224]],[2,225,2])
  console.log('outside domain, invalid raster accepted')
  // The first 232 records form one actual game. Step the page via its queue.
  offline.toggle()
  for (const [[a,f,d,s],[event,b,g,p]] of records.slice(0,232)) {
    assert.deepEqual(offline.read().slice(0,4),['run',a[0],a.length,f])
    vm.runInContext('Math.random=()=>'+(s+0.25)/224,offline)
    offline.steer(d)
    await offline.tick()
    assert.deepEqual(offline.read().slice(0,4),[event===3?'win':'run',b[0],b.length,g])
    assert.deepEqual(value(vm.runInContext('[a,pixels]',offline)),[b,p])
    if(event!==3) assert.equal(offline.sleep,Math.max(85,205-5*(b.length-12)))
  }
  assert.equal(offline.read()[0],'win')
  assert.equal(offline.localStorage.empSnakeBest,212)
  console.log('page queue and controlled fruit, score 212')

  for (const mode of ['pause','hide','wall']){
    const page = stub(true)
    page.toggle()
    if (mode==='wall') {
      // Deliberately prepare a legal state at the right wall.
      vm.runInContext('a=Array.from({length:12},(_,k)=>111-k); f=0; d=0; draw()',page)
    }
    const pending = page.tick()
    if(mode==='hide') {
      page.document.hidden = true
      page.document.onvisibilitychange()
    } else page.toggle()
    const before = page.read()
    assert.equal(before[0],'pause')
    page.arrive()
    await pending
    const after = page.read()
    console.log(mode,before,after)
    if(mode==='wall') assert.equal(after[0],'lost')
    else assert.deepEqual([before[1],after[1],after[0]],[105,106,'pause'])
  }
}
main().catch(e=>{ console.error(e); process.exitCode=1 })
