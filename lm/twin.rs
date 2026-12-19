// Fast Rust twin of RoBird. Same integers, same memory image, no engine.
// Every operation here must have an exact counterpart in the generated Emperor images.
mod robird;
mod sampling;
use std::env;
use std::fs;

pub const N: usize = 8;            // hashed contexts
pub const NIN: usize = N + 2;      // + match + bias
pub const SETS: usize = 3;
pub const STATES: u32 = 1024;
// Squash knots: round(4096/(1+e^-((k-16)/2))) clamped to 1..4095.
pub const KNOT: [i64; 33] = [1, 2, 4, 6, 10, 17, 27, 45, 73, 120, 194, 311, 488, 748, 1102, 1546, 2048,
    2550, 2994, 3348, 3608, 3785, 3902, 3976, 4023, 4051, 4069, 4079, 4086, 4090, 4092, 4094, 4095];

#[derive(Clone, Copy)]
pub struct Layout { pub slog: u32, pub slot: u32, pub sm: u32, pub msm: u32, pub w: [u32; SETS], pub w2: u32,
                    pub apm: u32, pub apm2: u32, pub mt: u32, pub hist: u32, pub words: u32, pub mtlog: u32 }
impl Layout {
    pub fn new(slog: u32, mtlog: u32, hist_len: u32) -> Layout {
        robird::layout(slog, mtlog);
        let mut a = 0u32;
        let mut take = |n: u32| { let b = a; a = a.checked_add(n).expect("word address"); b };
        let slot = take(16 << slog);
        let sm = take(N as u32 * STATES * 2);
        let msm = take(64 * 2);
        let w = [take(256 * NIN as u32), take(65 * NIN as u32), take(256 * NIN as u32)];
        let w2 = take(256 * SETS as u32);
        let apm = take(65536 * 17);
        let apm2 = take((1 << 22) * 17);
        let mt = take(2 << mtlog);
        let hist = take(hist_len);
        Layout { slog, slot, sm, msm, w, w2, apm, apm2, mt, hist, words: a, mtlog }
    }
}

#[inline] pub fn squash(d: i64) -> i64 {
    let t = d.clamp(-2047, 2047) + 2048;
    let i = (t >> 7) as usize; let w = t & 127;
    (KNOT[i] * (128 - w) + KNOT[i + 1] * w + 64) >> 7
}
const M32: u64 = 0xffff_ffff;
#[inline] pub fn mix(a: u64) -> u64 { (((a & M32) * 0x9E37_79B1) >> 15) & M32 }
#[inline] pub fn hash2(lo: u64, hi: u64, salt: u64) -> u64 { mix(mix(lo ^ salt) + (hi & M32)) }
// Stored words are offsets from their initial value, so an all-zero memory is the initial model.
#[inline] fn wget(u: u16, init: i64) -> i64 { (((u as i64) + init + 32768) & 0xffff) - 32768 }
#[inline] fn wput(w: i64, init: i64) -> u16 { ((w - init) & 0xffff) as u16 }

#[derive(Clone)]
pub struct Params { pub lr: i64, pub lr2: i64, pub sh: u32, pub nlim: i64, pub dmax: i64, pub winit: i64, pub w2init: i64,
                    pub apm_rate: u32, pub mlim: i64 }

#[derive(Clone)]
pub struct Model {
    pub lay: Layout, pub mem: Vec<u16>, pub par: Params,
    c0: u32, c4: u64, c8: u64, word: u64, word1: u64, inword: bool,
    keys: [u64; N], base: [u32; N], pos: u32, mptr: u32, mlen: u32, pred: u32, rng: u64,
    pub x1: u32, pub x2: u32, pub x: u32, pub out: Vec<u8>, pub bits: f64, pub quiet: bool, pub trace: u64,
    // For the pretraining experiment only, not part of the images: no parameter updates, and contexts
    // that are not in the table read as never seen.
    pub frozen: bool, miss: [bool; N],
}

impl Model {
    pub fn new(slog: u32, mtlog: u32, hist_len: u32, par: Params) -> Model {
        let lay = Layout::new(slog, mtlog, hist_len);
        let mem = vec![0u16; lay.words as usize];
        let mut m = Model { lay, mem, par, c0: 1, c4: 0, c8: 0, word: 0, word1: 0, inword: false, keys: [0; N],
                            base: [0; N], pos: 0, mptr: 0, mlen: 0, pred: 0, rng: 1, x1: 0, x2: 0xffff_ffff, x: 0,
                            out: Vec::new(), bits: 0.0, quiet: false, trace: 0, frozen: false, miss: [false; N] };
        m.set_keys();
        m.resolve();
        m
    }
    fn set_keys(&mut self) {
        let c4 = self.c4; let c8 = self.c8;
        // (lo, hi) pairs: orders 1,2,3,4,6,8, word, word bigram
        let k: [(u64, u64); N] = [
            (c4 & 0xff, 0), (c4 & 0xffff, 0), (c4 & 0xff_ffff, 0), (c4, 0),
            (c4, c8 & 0xffff), (c4, c8), (self.word, 0), (self.word, self.word1) ];
        for i in 0..N { self.keys[i] = hash2(k[i].0, k[i].1, (i as u64 + 1) * 0x632B_E5AB & M32); }
    }
    // Choose a slot for every context for the nibble that starts now.
    fn resolve(&mut self) {
        let lay = self.lay;
        let nib = if self.c0 == 1 { 0 } else { self.c0 as u64 }; // 0 or 16..31
        let mut plan = [(0u32, 0u16, false); N];
        for i in 0..N {
            let h = mix(self.keys[i] + nib * 0x2545_F491);
            let idx = (h >> (32 - lay.slog)) as u32;
            let ck = ((mix(h ^ 0x5bd1_e995) >> 16) as u16) | 1;
            let a = lay.slot + 16 * idx; let b = lay.slot + 16 * (idx ^ 1);
            let (ca, cb) = (self.mem[a as usize], self.mem[b as usize]);
            plan[i] = if ca == ck { (a, ck, false) } else if cb == ck { (b, ck, false) } else {
                let pri = |c: u16, s: u16| -> u32 { if c == 0 { 0 } else { 1 + (s & 15) as u32 + ((s >> 4) & 15) as u32 } };
                let (pa, pb) = (pri(ca, self.mem[a as usize + 1]), pri(cb, self.mem[b as usize + 1]));
                (if pb < pa { b } else { a }, ck, true)
            };
        }
        // All eight decisions see the memory as it was. Claims are then applied in context order.
        for i in 0..N {
            let (v, ck, claim) = plan[i];
            self.miss[i] = claim && self.frozen;
            if claim && !self.frozen { self.mem[v as usize] = ck; for j in 1..16 { self.mem[v as usize + j] = 0; } }
            self.base[i] = v;
        }
    }
    // Predict P(bit = 1) in 12 bits, then learn from the bit. `bit` None means decode with the coder.
    pub fn step(&mut self, bit_in: Option<u32>, src: &mut dyn FnMut() -> u8) -> u32 {
        let lay = self.lay; let par = &self.par;
        let c0 = self.c0;
        let node = if c0 < 16 { c0 } else { let k = 31 - (c0.leading_zeros()) - 4; (c0 & ((1 << k) - 1)) | (1 << k) };
        let mut st = [0i64; NIN]; let mut sa = [0usize; N]; let mut ea = [0usize; N + 1];
        let mut sv = [0u32; N]; let mut es = [0i64; N + 1]; let mut en = [0i64; N + 1];
        for i in 0..N {
            sa[i] = (self.base[i] + node) as usize;
            sv[i] = if self.miss[i] { 0 } else { self.mem[sa[i]] as u32 & (STATES - 1) };
            ea[i] = (lay.sm + (i as u32 * STATES + sv[i]) * 2) as usize;
            es[i] = wget(self.mem[ea[i]], 0); en[i] = self.mem[ea[i] + 1] as i64;
            st[i] = es[i] >> 4;
        }
        // match model
        let bitpos = 31 - c0.leading_zeros(); // 0..7 bits already seen
        let mut msel = 0usize;
        let live = self.mlen > 0 && ((self.pred | 256) >> (8 - bitpos)) == c0;
        // Without a live match the input is zero and entry 0, which no live match uses, absorbs the update.
        let mut midx = 0u32;
        if live {
            let eb = (self.pred >> (7 - bitpos)) & 1;
            let lb = self.mlen.min(31);
            midx = lb * 2 + eb;
            msel = 1 + midx as usize;
        }
        ea[N] = (lay.msm + midx * 2) as usize;
        es[N] = wget(self.mem[ea[N]], 0); en[N] = self.mem[ea[N] + 1] as i64;
        if live { st[N] = es[N] >> 4; }
        st[N + 1] = 256;
        let sel = [c0 as usize, msel, (self.c4 & 0xff) as usize];
        let mut x = [0i64; SETS]; let mut pk = [0i64; SETS]; let mut wa = [0usize; SETS];
        for k in 0..SETS {
            wa[k] = lay.w[k] as usize + sel[k] * NIN;
            let mut dot = 0i64;
            for j in 0..NIN { dot += wget(self.mem[wa[k] + j], par.winit) * st[j]; }
            x[k] = (dot >> 12).clamp(-2047, 2047);
            pk[k] = squash(x[k]);
        }
        let w2a = lay.w2 as usize + c0 as usize * SETS;
        let mut dot = 0i64;
        for k in 0..SETS { dot += wget(self.mem[w2a + k], par.w2init) * x[k]; }
        let d = (dot >> 12).clamp(-2047, 2047);
        let pmix = squash(d);
        // Two refinement tables of 17 knots: by (partial byte, previous byte) and by a hash of three bytes.
        let t = d + 2048; let lo = (t >> 8) as usize; let aw = t & 255;
        let row2 = (mix(((self.c4 & 0xff_ffff) << 8) | c0 as u64) >> 10) as usize;
        let aa = [lay.apm as usize + (c0 as usize | ((self.c4 & 0xff) as usize) << 8) * 17 + lo,
                  lay.apm2 as usize + row2 * 17 + lo];
        let mut av = [[0i64; 2]; 2]; let mut pr = [0i64; 2];
        for r in 0..2 {
            for j in 0..2 { av[r][j] = ((self.mem[aa[r] + j] as i64) + 16 * KNOT[2 * (lo + j)]) & 0xffff; }
            pr[r] = (av[r][0] * (256 - aw) + av[r][1] * aw) >> 12;
        }
        let p = ((pmix + pr[0] + 2 * pr[1] + 2) >> 2).clamp(1, 4095) as u32;
        // arithmetic coder, 32 bits, carryless
        let xmid = self.x1 + ((self.x2 - self.x1) >> 12) * p;
        let bit = match bit_in { Some(b) => b, None => if self.x <= xmid { 1 } else { 0 } };
        if bit == 1 { self.x2 = xmid; } else { self.x1 = xmid + 1; }
        while (self.x1 ^ self.x2) & 0xff00_0000 == 0 {
            if bit_in.is_some() { if !self.quiet { self.out.push((self.x2 >> 24) as u8); } } else { self.x = (self.x << 8) | src() as u32; }
            self.x1 <<= 8; self.x2 = (self.x2 << 8) | 255;
        }
        self.bits -= ((if bit == 1 { p } else { 4096 - p }) as f64 / 4096.0).log2();
        if self.frozen {
            self.c0 = c0 * 2 + bit;
            if self.c0 >= 256 { self.byte_end(); } else if self.c0 >= 16 && self.c0 < 32 { self.resolve(); }
            return bit;
        }
        // learn
        let b = bit as i64;
        self.rng = mix(self.pos as u64 * 256 + c0 as u64);
        for k in 0..SETS {
            let err = ((b << 12) - pk[k]) * par.lr;
            for j in 0..NIN {
                self.rng += 0x9E37_79B1;
                let r = (self.rng >> 8) & ((1 << par.sh) - 1);
                let wv = wget(self.mem[wa[k] + j], par.winit) + ((st[j] * err + r as i64) >> par.sh);
                self.mem[wa[k] + j] = wput(wv.clamp(-32767, 32767), par.winit);
            }
        }
        let err = ((b << 12) - pmix) * par.lr2;
        for k in 0..SETS {
            self.rng += 0x9E37_79B1;
            let r = (self.rng >> 8) & ((1 << par.sh) - 1);
            let wv = wget(self.mem[w2a + k], par.w2init) + ((x[k] * err + r as i64) >> par.sh);
            self.mem[w2a + k] = wput(wv.clamp(-32767, 32767), par.w2init);
        }
        for i in 0..N + 1 {
            let s = es[i]; let n = en[i];
            // The rate uses the midpoint of the two knots around the stored logit.
            let t = ((s >> 4).clamp(-2047, 2047) + 2048) as usize >> 7;
            let q2 = if bit == 1 { KNOT[t] + KNOT[t + 1] } else { 8192 - KNOT[t] - KNOT[t + 1] };
            let dlt = (67108864 / ((2 * n + 3) * q2)).min(par.dmax);
            let ns = (if bit == 1 { s + dlt } else { s - dlt }).clamp(-32752, 32752);
            self.mem[ea[i]] = wput(ns, 0);
            let lim = if i == N { par.mlim } else { par.nlim };
            self.mem[ea[i] + 1] = if n < lim { n + 1 } else { n } as u16;
        }
        for i in 0..N {
            let v = sv[i];
            let (mut n0, mut n1) = (v & 15, (v >> 4) & 15);
            if bit == 1 { if n1 < 15 { n1 += 1; } if n0 > 2 { n0 = 2 + (n0 - 2) / 2; } }
            else { if n0 < 15 { n0 += 1; } if n1 > 2 { n1 = 2 + (n1 - 2) / 2; } }
            let h = ((v >> 8) << 1 | bit) & 3;
            self.mem[sa[i]] = (n0 | n1 << 4 | h << 8) as u16;
        }
        for r in 0..2 {
            for j in 0..2 {
                let a = av[r][j];
                let g = if bit == 1 { a + ((65535 - a) >> par.apm_rate) } else { a - (a >> par.apm_rate) };
                self.mem[aa[r] + j] = ((g - 16 * KNOT[2 * (lo + j)]) & 0xffff) as u16;
            }
        }
        if self.trace > 0 { self.trace -= 1; eprintln!("T {} {} {} {} {:08x} {:08x}", self.pos, c0, p, bit, self.x1, self.x2); }
        // advance
        self.c0 = c0 * 2 + bit;
        if self.c0 >= 256 { self.byte_end(); } else if self.c0 >= 16 && self.c0 < 32 { self.resolve(); }
        bit
    }
    fn byte_end(&mut self) {
        let c = (self.c0 & 255) as u64;
        let lay = self.lay;
        self.mem[(lay.hist + self.pos) as usize] = c as u16;
        self.pos += 1;
        self.c8 = ((self.c8 << 8) | (self.c4 >> 24)) & M32;
        self.c4 = ((self.c4 << 8) | c) & M32;
        let letter = (c >= 65 && c <= 90) || (c >= 97 && c <= 122) || c >= 128;
        if letter {
            let lc = if c >= 65 && c <= 90 { c + 32 } else { c };
            self.word = mix(self.word * 2 + lc + 1);
            self.inword = true;
        } else if self.inword { self.word1 = self.word; self.word = 0; self.inword = false; }
        self.c0 = 1;
        self.set_keys();
        // match model: follow or look up
        if self.mlen > 0 && self.pred as u64 == c { if self.mlen < 255 { self.mlen += 1; } self.mptr += 1; } else { self.mlen = 0; }
        let h = (hash2(self.c4, self.c8 & 0xffff, 0x7F4A_7C15) >> (32 - lay.mtlog)) as u32;
        let ma = (lay.mt + 2 * h) as usize;
        if self.mlen == 0 {
            let ptr = self.mem[ma] as u32 | (self.mem[ma + 1] as u32) << 16;
            if ptr > 0 { self.mptr = ptr; self.mlen = 1; }
        }
        self.mem[ma] = self.pos as u16; self.mem[ma + 1] = (self.pos >> 16) as u16;
        self.pred = if self.mlen > 0 { self.mem[(lay.hist + self.mptr) as usize] as u32 } else { 0 };
        self.resolve();
    }
    pub fn encode_byte(&mut self, c: u8) {
        let mut none = || 0u8;
        for i in (0..8).rev() { self.step(Some(((c >> i) & 1) as u32), &mut none); }
    }
    pub fn flush(&mut self) { for i in (0..4).rev() { self.out.push((self.x1 >> (8 * i)) as u8); } }
    pub fn start_decode(&mut self, src: &mut dyn FnMut() -> u8) {
        self.x1 = 0; self.x2 = 0xffff_ffff; self.x = 0;
        for _ in 0..4 { self.x = (self.x << 8) | src() as u32; }
    }
    pub fn decode_byte(&mut self, src: &mut dyn FnMut() -> u8) -> u8 {
        let mut c = 0u32;
        for _ in 0..8 { c = c * 2 + self.step(None, src); }
        c as u8
    }
    pub fn fnv(&self) -> u64 {
        let mut h = 0xcbf2_9ce4_8422_2325u64;
        for &w in &self.mem { h = (h ^ w as u64).wrapping_mul(0x100_0000_01b3); }
        h
    }
}

fn main() {
    // twin c|d|g|t|p <in> <out> [n] [k=v ...]   (g: n = bytes to generate after the prompt in <in>)
    let args: Vec<String> = env::args().collect();
    assert!(args.len() >= 4, "twin c|d|g|t IN OUT [slots=N] [mt=N] [prior=FILE]");
    let mode = args[1].as_str();
    let data = fs::read(&args[2]).unwrap();
    let mut par = Params { lr: 10, lr2: 2, sh: 20, nlim: 1023, dmax: 2048, winit: 1228, w2init: 1365, apm_rate: 7, mlim: 1023 };
    let mut slog = 22; let mut mtlog = 22; let mut n = usize::MAX; let mut seed = 1u64; let mut trace = 0u64;
    let mut prior = None;
    let mut custom = false;
    let mut tests: Vec<String> = Vec::new();
    let mut limit = robird::LIMIT;
    for a in args.iter().skip(4) {
        let (k, v) = a.split_once('=').unwrap();
        match k {
            "prior" => { assert!(prior.is_none()); prior = Some(robird::Prior::read(v)); continue; }
            "seed" => { seed = robird::seed(v); continue; }
            "limit" => { limit = v.parse().unwrap(); assert!(limit <= robird::LIMIT); continue; }
            "slots" => { slog = v.parse::<u32>().unwrap(); continue; }
            "mt" => { mtlog = v.parse::<u32>().unwrap(); continue; }
            "n" => { n = v.parse::<usize>().unwrap(); assert!(n <= robird::LIMIT); continue; }
            "trace" => { trace = v.parse::<u64>().unwrap(); continue; }
            "tests" => { tests = v.split(',').map(|x| x.to_string()).collect(); continue; }
            _ => custom = true,
        }
        let v: i64 = v.parse().unwrap();
        match k { "lr" => par.lr = v, "lr2" => par.lr2 = v, "sh" => par.sh = v as u32, "nlim" => par.nlim = v, "dmax" => par.dmax = v,
                  "winit" => par.winit = v, "w2init" => par.w2init = v, "apmrate" => par.apm_rate = v as u32,
                  "mlim" => par.mlim = v,
                  _ => panic!("arg") }
    }
    assert!(!custom || (mode != "t" && prior.is_none()), "RBP1 uses default parameters");
    let logs = (slog, mtlog);
    if mode == "p" {
        // Pretraining experiment (see LANDSCAPE.md): learn the first n bytes of <in>, then code each test
        // file five ways and print range payload sizes. <out> is not written.
        assert!(prior.is_none() && !custom);
        let n = n.min(data.len());
        let files: Vec<Vec<u8>> = tests.iter().map(|t| fs::read(t).unwrap()).collect();
        let room = files.iter().map(|f| f.len()).max().unwrap_or(0);
        let mut base = Model::new(slog, mtlog, robird::history(n + room, limit), par.clone());
        base.quiet = true;
        for i in 0..n { base.encode_byte(data[i]); }
        let code = |m: &mut Model, f: &[u8]| -> usize {
            m.quiet = false; m.out.clear(); m.x1 = 0; m.x2 = 0xffff_ffff;
            for &c in f { m.encode_byte(c); }
            m.flush();
            m.out.len()
        };
        let clear = |m: &mut Model, from: u32, to: u32| { for x in &mut m.mem[from as usize..to as usize] { *x = 0; } };
        for (name, f) in tests.iter().zip(&files) {
            let mut cold = Model::new(slog, mtlog, robird::history(f.len(), limit), par.clone());
            let c = code(&mut cold, f);
            drop(cold);
            let mut m = base.clone();
            let w = code(&mut m, f);
            let mut m = base.clone(); m.frozen = true;
            let z = code(&mut m, f);
            // small: estimators, weights and both refinement tables. prior: only the RBP1 slice.
            let mut m = base.clone();
            let lay = m.lay;
            clear(&mut m, lay.slot, lay.sm); clear(&mut m, lay.mt, lay.hist); m.mlen = 0;
            let s = code(&mut m, f);
            let mut m = base.clone();
            clear(&mut m, lay.slot, lay.sm); clear(&mut m, lay.apm, lay.hist); m.mlen = 0;
            let r = code(&mut m, f);
            let bpc = |x: usize| x as f64 * 8.0 / f.len().max(1) as f64;
            println!("{{\"test\":\"{}\",\"bytes\":{},\"pretrain\":{},\"cold\":{},\"warm\":{},\"frozen\":{},\"small\":{},\"prior\":{},\"bpc\":[{:.3},{:.3},{:.3},{:.3},{:.3}]}}",
                     name, f.len(), n, c, w, z, s, r, bpc(c), bpc(w), bpc(z), bpc(s), bpc(r));
        }
        return;
    }
    let init = |len| {
        let mut m = Model::new(slog, mtlog, robird::history(len, limit), par);
        // new() resolves only empty context slots. They are outside the transfer region.
        if let Some(p) = &prior {
            p.install(&mut m.mem[m.lay.sm as usize..m.lay.apm as usize]);
        }
        m
    };
    match mode {
        "c" | "t" => {
            let n = n.min(data.len());
            let mut m = init(n);
            m.quiet = mode == "t";
            m.trace = trace;
            for i in 0..n {
                m.encode_byte(data[i]);
                if (i + 1) % 10_000_000 == 0 { eprintln!("{} {}", i + 1, m.out.len()); }
            }
            if mode == "t" {
                robird::write_prior(&args[3], &m.mem[m.lay.sm as usize..m.lay.apm as usize]);
                println!("{{\"bytes\":{},\"prior_words\":{},\"fnv\":\"{:016x}\"}}", n, robird::WORDS, m.fnv());
                return;
            }
            m.flush();
            let out = robird::frame(&data[..n], &m.out, prior.as_ref(), logs);
            fs::write(&args[3], &out).unwrap();
            println!("{{\"bytes\":{},\"coded\":{},\"bpc\":{:.4},\"model_bpc\":{:.4},\"words\":{},\"fnv\":\"{:016x}\"}}",
                     n, out.len(), out.len() as f64 * 8.0 / n.max(1) as f64, m.bits / n.max(1) as f64, m.lay.words, m.fnv());
        }
        "d" => {
            let (n, payload, check) = robird::unframe(&data, prior.as_ref(), logs, limit);
            let mut iter = payload.iter();
            let mut src = || *iter.next().expect("truncated range code");
            let mut m = init(n);
            m.start_decode(&mut src);
            let mut out = Vec::with_capacity(n);
            for _ in 0..n { out.push(m.decode_byte(&mut src)); }
            robird::finish(iter.len(), m.x, m.x1, &out, check);
            fs::write(&args[3], &out).unwrap();
            println!("{{\"bytes\":{},\"fnv\":\"{:016x}\"}}", n, m.fnv());
        }
        "g" => {
            let g = if n == usize::MAX { 256 } else { n };
            let mut m = init(data.len().checked_add(g).unwrap());
            m.quiet = true;
            for &c in &data { m.encode_byte(c); }
            let mut rng = sampling::Source::new(seed);
            let mut consumed = 0usize;
            let mut src = || { consumed += 1; rng.next() };
            if g != 0 { m.start_decode(&mut src); }
            let mut out = Vec::with_capacity(g);
            for _ in 0..g { out.push(m.decode_byte(&mut src)); }
            fs::write(&args[3], &out).unwrap();
            println!("{{\"prompt\":{},\"generated\":{},\"consumed\":{},\"fnv\":\"{:016x}\"}}",
                     data.len(), g, consumed, m.fnv());
        }
        _ => panic!("mode"),
    }
}
