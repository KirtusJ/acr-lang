//! Test-only bridge for the native and guest checks. Never exported by the library.
#![no_std]
#![deny(unsafe_op_in_unsafe_fn)]

use emperor_abi::{FRAME, Workspace};

// A bug in the harness must stop the test. There is no unwinder or recovery.
#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>) -> ! {
    // SAFETY: an intentional fatal fault if a test invariant fails.
    unsafe { core::arch::asm!("ud2", options(noreturn)) }
}

/// # Safety
/// Caller provides initialized, aligned and exclusive workspace and output,
/// and n readable request bytes, all disjoint and live until return.
#[unsafe(no_mangle)]
pub unsafe extern "win64" fn test_invoke(
    work: *mut Workspace, request: *const u8, n: u32, out: *mut [u8; FRAME],
) -> u32 {
    if !(8..=9000).contains(&n) { return 1; }
    // SAFETY: exclusive valid objects from the fixed test adapter.
    let (w, bytes, dst) = unsafe {
        (&mut *work, core::slice::from_raw_parts(request, n as usize), &mut *out)
    };
    let image_len = u32::from_le_bytes([bytes[0],bytes[1],bytes[2],bytes[3]]) as usize;
    let fuel = u32::from_le_bytes([bytes[4],bytes[5],bytes[6],bytes[7]]);
    let Some((img, data)) = bytes[8..].split_at_checked(image_len) else { return 2; };
    let Ok(ans) = w.run(img, data, fuel) else { return 3; };

    // Rebuild from typed accessors. This also checks the wire representation
    // seen by safe Rust code, including zero padding on the failure path.
    dst.fill(0);
    let (status, offset) = match ans.result() {
        Ok((v, data)) => {
            dst[12..16].copy_from_slice(&(data.len() as u32).to_le_bytes());
            dst[16..24].copy_from_slice(&v.to_le_bytes());
            dst[32..32+data.len()].copy_from_slice(data);
            (0, u32::MAX)
        }
        Err(err) => (err.status, err.offset)
    };
    dst[0..4].copy_from_slice(&status.to_le_bytes());
    dst[4..8].copy_from_slice(&offset.to_le_bytes());
    dst[8..12].copy_from_slice(&ans.steps().to_le_bytes());
    dst[24..28].copy_from_slice(&ans.bound().to_le_bytes());
    if dst != ans.frame() { return 4; }
    0
}
