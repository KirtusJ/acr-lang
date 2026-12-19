// Host for the language model images. It owns a word memory and calls the Emperor engine.
// It gathers the words each image names, runs the image, and stores what comes back.
// There is no model arithmetic here: no hashing, no probabilities, no coding, no learning.
//
//   host c|d|g <images dir> <in> <out> [n=bytes] [seed=1]
use std::env;
use std::ffi::{c_char, c_int, c_void, CString};
use std::fs;
use std::time::Instant;

#[link(name = "dl")]
extern "C" {
    fn dlopen(path: *const c_char, flag: c_int) -> *mut c_void;
    fn dlsym(handle: *mut c_void, name: *const c_char) -> *mut c_void;
}

const C: usize = 56;
const IN_C: usize = 5;

#[derive(Clone, Copy, Default)]
struct Field { off: usize, width: usize, shr: u32, scale: u64 }
#[derive(Clone, Copy, Default)]
struct Gather { at: usize, n: usize, base: u64, reg: i64, rq: Field, via: bool, vbase: u64, vreg: i64, vrq: Field,
                vwords: usize, vmask: u64, vscale: u64 }
#[derive(Default)]
struct Image { code: Vec<u8>, size: usize, xw: i64, zf: i64, sr: i64, req: usize, req_len: usize, carry: usize,
               gather: Vec<Gather>, echo: Vec<[usize; 3]>, wb: Vec<[usize; 2]> }

#[inline] fn field(f: &Field, req: &[u8]) -> u64 {
    let mut v = 0u64;
    for j in 0..f.width { v |= (req[f.off + j] as u64) << (8 * j); }
    f.scale * (v >> f.shr)
}

#[repr(align(64))]
struct Mailbox([u8; 16384]);

fn main() {
    let args: Vec<String> = env::args().collect();
    let mode = args[1].as_str();
    let dir = &args[2];
    let data = fs::read(&args[3]).unwrap();
    let (mut n, mut seed) = (usize::MAX, 1u64);
    for a in args.iter().skip(5) {
        let (k, v) = a.split_once('=').unwrap();
        match k { "n" => n = v.parse().unwrap(), "seed" => seed = v.parse().unwrap(), _ => panic!("arg") }
    }
    // manifest
    let mut words = 0usize;
    let mut imgs: Vec<Image> = (0..3).map(|_| Image::default()).collect();
    let mut cur = 0usize;
    for line in fs::read_to_string(format!("{}/manifest.txt", dir)).unwrap().lines() {
        let t: Vec<&str> = line.split(' ').collect();
        let v = |i: usize| -> i64 { t[i].parse().unwrap() };
        match t[0] {
            "words" => words = v(1) as usize,
            "image" => {
                cur = v(1) as usize;
                let m = &mut imgs[cur];
                m.code = fs::read(format!("{}/{}", dir, t[2])).unwrap();
                m.size = v(3) as usize; m.xw = v(5); m.zf = v(6); m.sr = v(7);
                m.req = v(8) as usize; m.req_len = v(9) as usize; m.carry = v(10) as usize;
            }
            "g" => {
                let f = |i: usize| Field { off: v(i) as usize, width: v(i + 1) as usize, shr: v(i + 2) as u32, scale: v(i + 3) as u64 };
                imgs[cur].gather.push(Gather { at: v(1) as usize, n: v(2) as usize, base: v(3) as u64, reg: v(4), rq: f(5),
                    via: v(9) != 0, vbase: v(10) as u64, vreg: v(11), vrq: f(12), vwords: v(16) as usize,
                    vmask: v(17) as u64, vscale: v(18) as u64 });
            }
            "e" => imgs[cur].echo.push([v(1) as usize, v(2) as usize, v(3) as usize]),
            "w" => imgs[cur].wb.push([v(1) as usize, v(2) as usize]),
            _ => panic!("manifest"),
        }
    }
    // the job: one stream in, one stream out
    let (m0, stream, rem, rem2): (u8, Vec<u8>, usize, usize) = match mode {
        "c" => { let n = n.min(data.len()); (0, data[..n].to_vec(), n, 0) }
        "d" => { let n = u32::from_le_bytes([data[0], data[1], data[2], data[3]]) as usize; (1, data[4..].to_vec(), n, 0) }
        "g" => {
            let g = if n == usize::MAX { 256 } else { n };
            let mut s = data.clone();
            let mut st = seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) | 1;
            for _ in 0..4 * g + 64 { st ^= st << 13; st ^= st >> 7; st ^= st << 17; s.push((st >> 24) as u8); }
            (2, s, data.len(), g)
        }
        _ => panic!("mode"),
    };
    let mut mem = vec![0u16; words + rem + rem2 + 1];
    let entry: extern "C" fn(*mut u8) = unsafe {
        let so = CString::new(env::var("EMPEROR_SO").unwrap_or("../out/emperor.so".into())).unwrap();
        let h = dlopen(so.as_ptr(), 2);
        assert!(!h.is_null(), "engine not found");
        let name = CString::new("emp_sysv").unwrap();
        std::mem::transmute(dlsym(h, name.as_ptr()))
    };
    let mut boxed = Box::new(Mailbox([0; 16384]));
    let mb = &mut boxed.0;
    let mut reg = [0u64; 8];
    let mut carry = [0u8; C];
    carry[0] = m0;
    carry[32..36].copy_from_slice(&(rem as u32).to_le_bytes());
    carry[36..40].copy_from_slice(&(rem2 as u32).to_le_bytes());
    let mut req = [0u8; 64];
    let mut addrs = [0usize; 64];
    let (mut at, mut img, mut loaded) = (0usize, 0usize, usize::MAX);
    let mut out: Vec<u8> = Vec::new();
    let (mut calls, mut cells) = (0u64, 0u64);
    let t0 = Instant::now();
    let mut mark = 1usize << 20;
    while img != 255 {
        let m = &imgs[img];
        if loaded != img { mb[1024..1024 + m.code.len()].copy_from_slice(&m.code); loaded = img; }
        mb[496..500].copy_from_slice(&(m.code.len() as u32).to_le_bytes());
        mb[500..504].copy_from_slice(&(m.size as u32).to_le_bytes());
        mb[504..508].copy_from_slice(&(1u32 << 20).to_le_bytes());
        let inp = &mut mb[512..512 + m.size];
        inp[0] = 0;
        for j in 0..4 { inp[1 + j] = if at + j < stream.len() { stream[at + j] } else { 0 }; }
        inp[IN_C..IN_C + C].copy_from_slice(&carry);
        for e in &m.echo { inp[e[0]..e[0] + e[2]].copy_from_slice(&req[e[1]..e[1] + e[2]]); }
        for (gi, x) in m.gather.iter().enumerate() {
            let mut a = x.base + field(&x.rq, &req);
            if x.reg >= 0 { a += reg[x.reg as usize]; }
            if x.via {
                let mut va = x.vbase + field(&x.vrq, &req);
                if x.vreg >= 0 { va += reg[x.vreg as usize]; }
                let mut w = 0u64;
                for j in 0..x.vwords { w |= (mem[va as usize + j] as u64) << (16 * j); }
                a += x.vscale * (w & x.vmask);
            }
            let a = a as usize;
            addrs[gi] = a;
            for j in 0..x.n { inp[x.at + 2 * j..x.at + 2 * j + 2].copy_from_slice(&mem[a + j].to_le_bytes()); }
        }
        entry(mb.as_mut_ptr());
        let status = u32::from_le_bytes([mb[0], mb[1], mb[2], mb[3]]);
        if status != 0 {
            let off = u32::from_le_bytes([mb[4], mb[5], mb[6], mb[7]]);
            panic!("image {} stopped: status {} at cell {}", img, status, (off - 16) / 8);
        }
        calls += 1;
        cells += u32::from_le_bytes([mb[8], mb[9], mb[10], mb[11]]) as u64;
        let o = &mb[32..288];
        let next = o[0] as usize;
        at += o[1] as usize;
        for j in 0..o[2] as usize { out.push(o[7 - j]); }
        for w in &m.wb {
            let x = &m.gather[w[0]];
            for j in 0..x.n { mem[addrs[w[0]] + j] = u16::from_le_bytes([o[w[1] + 2 * j], o[w[1] + 2 * j + 1]]); }
        }
        if m.xw >= 0 {
            let p = m.xw as usize;
            for j in 0..o[p] as usize {
                let q = p + 1 + 6 * j;
                let a = u32::from_le_bytes([o[q], o[q + 1], o[q + 2], o[q + 3]]) as usize;
                mem[a] = u16::from_le_bytes([o[q + 4], o[q + 5]]);
            }
        }
        if m.zf >= 0 {
            let p = m.zf as usize;
            for j in 0..o[p] as usize {
                let q = p + 1 + 4 * j;
                let a = u32::from_le_bytes([o[q], o[q + 1], o[q + 2], o[q + 3]]) as usize;
                for k in 0..15 { mem[a + k] = 0; }
            }
        }
        if m.sr >= 0 {
            let p = m.sr as usize;
            for j in 0..8 { reg[j] = u32::from_le_bytes([o[p + 4 * j], o[p + 4 * j + 1], o[p + 4 * j + 2], o[p + 4 * j + 3]]) as u64; }
        }
        req[..m.req_len].copy_from_slice(&o[m.req..m.req + m.req_len]);
        carry.copy_from_slice(&o[m.carry..m.carry + C]);
        img = next;
        if at >= mark && mode == "c" {
            eprintln!("{} bytes in, {} out, {:.0} s", at, out.len(), t0.elapsed().as_secs_f64());
            mark += 1 << 20;
        }
    }
    let mut h = 0xcbf2_9ce4_8422_2325u64;
    for &w in &mem { h = (h ^ w as u64).wrapping_mul(0x100_0000_01b3); }
    let body = if mode == "c" { let mut b = (rem as u32).to_le_bytes().to_vec(); b.extend_from_slice(&out); b } else { out };
    fs::write(&args[4], &body).unwrap();
    println!("{{\"out\":{},\"calls\":{},\"cells\":{},\"words\":{},\"seconds\":{:.1},\"fnv\":\"{:016x}\"}}",
             body.len(), calls, cells, mem.len(), t0.elapsed().as_secs_f64(), h);
}
