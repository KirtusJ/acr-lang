//! Audit-only entry for instruction counting under an emulator.
//! Never linked into a host program and never run natively by the audit.
#![no_std]

use core::panic::PanicInfo;

#[panic_handler]
fn audit_panic(_: &PanicInfo) -> ! {
    loop {}
}

/// # Safety
/// The emulator harness maps `n` image bytes, `m` input bytes and 288 output bytes.
#[no_mangle]
pub unsafe extern "C" fn ref_run(
    image: *const u8,
    n: usize,
    input: *const u8,
    m: usize,
    budget: u32,
    out: *mut [u8; 288],
) {
    let image = unsafe { core::slice::from_raw_parts(image, n) };
    let input = unsafe { core::slice::from_raw_parts(input, m) };
    let reply = emperor_ref::run(image, input, budget);
    unsafe { *out = reply };
}
