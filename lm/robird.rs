//! RoBird v1, shared Rust wire format. All multibyte fields are little endian.
//! Only generated, trusted profiles and trained priors are supported.
use std::fs;

pub const WORDS: usize = 8 * 1024 * 2 + 64 * 2 + (256 + 65 + 256) * 10 + 256 * 3;
pub const LIMIT: usize = 128 << 20;
const MAGIC: &[u8] = b"\xff\xff\xff\xffRBC1";
const PRIOR_LEN: usize = 4 + 2 * WORDS + 4;

fn crc(bytes: &[u8]) -> u32 {
    let mut c = !0u32;
    for &byte in bytes {
        c ^= byte as u32;
        for _ in 0..8 {
            c = (c >> 1) ^ (0xedb88320 & 0u32.wrapping_sub(c & 1));
        }
    }
    !c
}

fn word(b: &[u8]) -> u32 {
    u32::from_le_bytes([b[0], b[1], b[2], b[3]])
}

pub fn write_prior(path: &str, learned: &[u16]) {
    assert_eq!(learned.len(), WORDS);
    let mut b = Vec::with_capacity(PRIOR_LEN);
    b.extend_from_slice(b"RBP1");
    for &w in learned { b.extend_from_slice(&w.to_le_bytes()); }
    b.extend_from_slice(&crc(&b).to_le_bytes());
    fs::write(path, b).unwrap();
}

pub struct Prior {
    bytes: Vec<u8>,
    id: u32,
}

impl Prior {
    pub fn read(path: &str) -> Prior {
        assert_eq!(fs::metadata(path).unwrap().len(), PRIOR_LEN as u64, "prior size");
        let bytes = fs::read(path).unwrap();
        assert_eq!(bytes.len(), PRIOR_LEN);
        assert_eq!(&bytes[..4], b"RBP1", "prior version");
        let id = word(&bytes[PRIOR_LEN-4..]);
        assert_eq!(crc(&bytes[..PRIOR_LEN-4]), id, "damaged prior");
        Prior { bytes, id }
    }

    pub fn install(&self, dst: &mut [u16]) {
        assert_eq!(dst.len(), WORDS);
        for (w, pair) in dst.iter_mut().zip(self.bytes[4..PRIOR_LEN-4].chunks_exact(2)) {
            *w = u16::from_le_bytes([pair[0], pair[1]]);
        }
    }

    fn header(&self, logs: (u32,u32)) -> Vec<u8> {
        layout(logs.0, logs.1);
        let mut h = MAGIC.to_vec();
        h.extend_from_slice(&[logs.0 as u8, logs.1 as u8, 0, 0]);
        h.extend_from_slice(&self.id.to_le_bytes());
        h
    }
}

/// Raw frames stay byte-identical. A conditioned frame requires the same prior and target layout.
pub fn frame(plain: &[u8], payload: &[u8], prior: Option<&Prior>, logs: (u32,u32)) -> Vec<u8> {
    assert!(plain.len() <= LIMIT, "input exceeds limit");
    let mut h = Vec::new();
    if let Some(p) = prior {
        h = p.header(logs);
        h.extend_from_slice(&crc(plain).to_le_bytes());
    }
    h.extend_from_slice(&(plain.len() as u32).to_le_bytes());
    h.extend_from_slice(payload);
    h
}

pub fn unframe<'a>(data: &'a [u8], prior: Option<&Prior>, logs: (u32,u32), limit: usize)
    -> (usize, &'a [u8], Option<u32>)
{
    let (raw, check) = if let Some(p) = prior {
        assert!(data.len() >= 28 && data.starts_with(&p.header(logs)), "prior / layout mismatch");
        (&data[20..], Some(word(&data[16..])))
    } else {
        assert!(data.len() >= 8, "short frame");
        assert_ne!(word(data), u32::MAX, "prior required");
        (data, None)
    };
    let n = word(raw) as usize;
    assert!(n <= limit && n <= LIMIT, "decoded length exceeds limit");
    (n, &raw[4..], check)
}

pub fn finish(remaining: usize, x: u32, low: u32, plain: &[u8], check: Option<u32>) {
    assert!(remaining == 0 && x == low, "trailing or noncanonical range code");
    if let Some(c) = check { assert_eq!(crc(plain), c, "decoded CRC mismatch"); }
}

pub fn seed(s: &str) -> u64 {
    if s.starts_with('-') { s.parse::<i64>().unwrap() as u64 } else { s.parse().unwrap() }
}

pub fn layout(slots: u32, mt: u32) {
    assert!((1..=27).contains(&slots) && (1..=29).contains(&mt), "table exponents");
}

pub fn history(n: usize, limit: usize) -> u32 {
    assert!(n <= limit && n <= LIMIT, "stream length exceeds limit");
    n as u32 + 1
}
