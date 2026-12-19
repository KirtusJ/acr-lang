// RoBird host for the Emperor images. The model, updates and range coding run in Emperor.
mod engine;
mod robird;
mod sampling;

use std::env;
use std::fs;
use std::time::Instant;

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

/// Once the prompt has been consumed, peeks may repeat the same four bytes.
/// Refill only positions consumed by the last image.
struct Window {
    rng: sampling::Source,
    bytes: [u8; 4],
    end: usize,
}

impl Window {
    fn peek(&mut self, at: usize) -> [u8; 4] {
        assert!(at <= self.end && self.end <= at + 4);
        while self.end < at + 4 {
            self.bytes.rotate_left(1);
            self.bytes[3] = self.rng.next();
            self.end += 1;
        }
        self.bytes
    }
}

fn main() {
    let args: Vec<String> = env::args().collect();
    assert!(args.len() >= 5, "host c|d|g|t IMAGES IN OUT [prior=FILE]");
    let mode = args[1].as_str();
    let dir = &args[2];
    let data = fs::read(&args[3]).unwrap();
    let (mut n, mut seed) = (usize::MAX, 1u64);
    let mut prior = None;
    let mut limit = robird::LIMIT;
    for a in args.iter().skip(5) {
        let (k, v) = a.split_once('=').unwrap();
        match k {
            "n" => { n = v.parse().unwrap(); assert!(n <= robird::LIMIT); }
            "seed" => seed = robird::seed(v),
            "prior" => { assert!(prior.is_none()); prior = Some(robird::Prior::read(v)); }
            "limit" => { limit = v.parse().unwrap(); assert!(limit <= robird::LIMIT); }
            _ => panic!("arg")
        }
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
    // Old cold-only image folders need no sidecar.
    let (mut logs, mut start) = ((0, 0), 0usize);
    if mode == "t" || prior.is_some() {
        let profile = fs::read_to_string(format!("{}/profile.txt", dir)).expect("regenerate images with gen.py");
        let mut fields = profile.split_whitespace();
        assert_eq!(fields.next(), Some("RBP1"));
        let mut number = || fields.next().unwrap().parse::<u32>().unwrap();
        logs = (number(), number());
        robird::layout(logs.0, logs.1);
        start = number() as usize;
        let end = number() as usize;
        assert_eq!(start, 16usize << logs.0);
        assert_eq!(end, start + robird::WORDS);
        assert_eq!(imgs[2].gather[8].base as usize, start);
        assert_eq!(imgs[2].gather[21].base as usize, end);
        assert_eq!(words, end + (65536 + (1 << 22)) * 17 + (2usize << logs.1));
    }

    // Training uses the ordinary prompt path with zero samples.
    let (m0, stream, rem, rem2, check) = match mode {
        "c" | "t" => {
            let n = n.min(data.len());
            (if mode == "t" { 2 } else { 0 }, &data[..n], n, 0, None)
        }
        "d" => {
            let (n, payload, check) = robird::unframe(&data, prior.as_ref(), logs, limit);
            (1, payload, n, 0, check)
        }
        "g" => (2, &data[..], data.len(), if n == usize::MAX { 256 } else { n }, None),
        _ => panic!("mode"),
    };
    let history = robird::history(rem.checked_add(rem2).unwrap(), limit) as usize;
    assert!(words <= u32::MAX as usize - history);
    let mut mem = vec![0u16; words + history];
    if let Some(p) = &prior { p.install(&mut mem[start..start+robird::WORDS]); }
    let mut window = Window { rng: sampling::Source::new(seed), bytes: [0; 4], end: 0 };
    let entry = engine::load();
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
    let expected_calls = 12 * (rem + rem2) as u64 + 2;
    while img != 255 {
        assert!(calls < expected_calls, "job budget exhausted");
        let m = &imgs[img];
        if loaded != img { mb[1024..1024 + m.code.len()].copy_from_slice(&m.code); loaded = img; }
        mb[496..500].copy_from_slice(&(m.code.len() as u32).to_le_bytes());
        mb[500..504].copy_from_slice(&(m.size as u32).to_le_bytes());
        mb[504..508].copy_from_slice(&(1u32 << 20).to_le_bytes());
        let inp = &mut mb[512..512 + m.size];
        inp[0] = 0;
        if rem2 > 0 && at >= stream.len() {
            inp[1..5].copy_from_slice(&window.peek(at - stream.len()));
        } else {
            let peek = &stream[at..stream.len().min(at + 4)];
            inp[1..5].fill(0);
            inp[1..1+peek.len()].copy_from_slice(peek);
        }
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
        // Aligned private mailbox, ABI chosen for the current target in engine.rs.
        unsafe { entry(mb.as_mut_ptr()); }
        let status = u32::from_le_bytes([mb[0], mb[1], mb[2], mb[3]]);
        if status != 0 {
            let off = u32::from_le_bytes([mb[4], mb[5], mb[6], mb[7]]);
            panic!("image {} stopped: status {} at cell {}", img, status, (off - 16) / 8);
        }
        calls += 1;
        cells += u32::from_le_bytes([mb[8], mb[9], mb[10], mb[11]]) as u64;
        let o = &mb[32..288];
        let next = o[0] as usize;
        assert!(o[1] <= 4 && o[2] <= 4);
        at += o[1] as usize;
        if rem2 == 0 { assert!(at <= stream.len(), "truncated input"); }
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
        if carry[0] == 2 && o[m.carry] == 1 {
            assert!(rem2 > 0 && at == stream.len() + 4, "incorrect sampling boundary");
        }
        carry.copy_from_slice(&o[m.carry..m.carry + C]);
        img = next;
        if at >= mark && mode == "c" {
            eprintln!("{} bytes in, {} out, {:.0} s", at, out.len(), t0.elapsed().as_secs_f64());
            mark += 1 << 20;
        }
    }
    if mode == "d" {
        let u = |i: usize| u32::from_le_bytes([carry[i], carry[i+1], carry[i+2], carry[i+3]]);
        robird::finish(stream.len() - at, u(48), u(40), &out, check);
        assert_eq!(out.len(), rem);
    }
    assert_eq!(calls, expected_calls);
    let mut h = 0xcbf2_9ce4_8422_2325u64;
    for &w in &mem { h = (h ^ w as u64).wrapping_mul(0x100_0000_01b3); }
    let consumed = at.checked_sub(stream.len()).expect("incomplete stream");
    if rem2 > 0 { assert!((4..=32 * rem2 + 4).contains(&consumed)); }
    let size = if mode == "t" {
        assert!(out.is_empty());
        robird::write_prior(&args[4], &mem[start..start+robird::WORDS]);
        8 + 2 * robird::WORDS
    } else {
        if mode == "g" { assert_eq!(out.len(), rem2); }
        let body = if mode == "c" { robird::frame(stream, &out, prior.as_ref(), logs) } else { out };
        fs::write(&args[4], &body).unwrap();
        body.len()
    };
    println!("{{\"out\":{},\"calls\":{},\"cells\":{},\"words\":{},\"seconds\":{:.1},\"fnv\":\"{:016x}\",\"consumed\":{}}}",
             size, calls, cells, mem.len(), t0.elapsed().as_secs_f64(), h, consumed);
}
