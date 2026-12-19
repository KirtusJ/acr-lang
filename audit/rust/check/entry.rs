//! Test entry for instruction-level emulation of the evaluator.
//! This file is linked only into emulated test artifacts.
#![no_std]

use core::panic::PanicInfo;

#[panic_handler]
fn test_panic(_: &PanicInfo) -> ! {
    loop {}
}

/// # Safety
/// The emulator maps `n` image bytes, `m` input bytes and 288 result bytes.
#[no_mangle]
pub unsafe extern "C" fn evaluate(
    image: *const u8,
    n: usize,
    input: *const u8,
    m: usize,
    budget: u32,
    out: *mut [u8; 288],
) {
    let image = unsafe { core::slice::from_raw_parts(image, n) };
    let input = unsafe { core::slice::from_raw_parts(input, m) };
    let reply = evaluator::run(image, input, budget);
    unsafe { *out = reply };
}
