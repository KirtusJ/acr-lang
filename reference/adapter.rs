//! Transport only. Never links the assembly implementation.
#![no_std]
#![deny(unsafe_op_in_unsafe_fn)]

#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>) -> ! {
    // SAFETY: halt a test on a violated invariant. No unwinding across ABIs.
    unsafe { core::arch::asm!("ud2", options(noreturn)) }
}

/// # Safety
/// The caller must keep n bytes readable from request, and an exclusive
/// disjoint 288-byte output alive for the whole call. No work arena used.
#[unsafe(no_mangle)]
pub unsafe extern "win64" fn test_invoke(
    _unused: *mut u8,
    request: *const u8,
    n: u32,
    out: *mut [u8; 288],
) -> u32 {
    if !(8..=9000).contains(&n) {
        return 1;
    }
    // SAFETY: the test transport guarantees these ranges.
    let bytes = unsafe { core::slice::from_raw_parts(request, n as usize) };
    let word = |i| u32::from_le_bytes([bytes[i], bytes[i+1], bytes[i+2], bytes[i+3]]);
    let Some((image, input)) = bytes[8..].split_at_checked(word(0) as usize) else {
        return 2;
    };
    // SAFETY: output pointer meets caller contract.
    unsafe { out.write(emp_reference::run(image, input, word(4))) };
    0
}
