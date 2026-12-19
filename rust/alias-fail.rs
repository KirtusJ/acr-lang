//! This test must fail to compile. No second call while output is live.
#![no_std]
use emperor_abi::Workspace;

pub fn invalid(w: &mut Workspace, img: &[u8], data: &[u8]) -> u64 {
    let a = w.run(img, data, 99).unwrap();
    let (_, borrowed) = a.result().unwrap();
    let b = w.run(img, borrowed, 99).unwrap();
    b.steps() as u64
}
