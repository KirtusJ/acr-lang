//! Minimal Windows console example. No Python, allocator or Rust standard library.
#![no_std]

use emperor_abi::Workspace;
use core::panic::PanicInfo;

unsafe extern "system" {
    fn ExitProcess(code: u32) -> !;
    fn GetStdHandle(kind: u32) -> *mut u8;
    fn WriteFile(handle: *mut u8, data: *const u8, count: u32, written: *mut u32,
                 overlapped: *mut u8) -> i32;
}

fn exit(code: u32) -> ! {
    // SAFETY: no borrowed operating-system resources outlive this process.
    unsafe { ExitProcess(code) }
}

#[panic_handler]
fn panic(_: &PanicInfo<'_>) -> ! { exit(3) }

static mut WORK: Workspace = Workspace::new();
const PROGRAM: &[u8;72] = include_bytes!("../examples/direct/reserve.emp");

fn print(mut msg: &[u8]) -> bool {
    // SAFETY: synchronous console or pipe. The data remain live through each call.
    let output = unsafe { GetStdHandle(-11i32 as u32) };
    while !msg.is_empty() {
        let mut n = 0;
        let ok = unsafe {
            WriteFile(output, msg.as_ptr(), msg.len() as u32, &mut n, core::ptr::null_mut())
        };
        if ok == 0 || n == 0 || n as usize > msg.len() { return false; }
        msg = &msg[n as usize..];
    }
    true
}

fn demo(work: &mut Workspace) -> bool {
    let Ok(report) = work.run(PROGRAM, &0xa0u64.to_le_bytes(), 7) else { return false };
    let Ok((remaining, [])) = report.result() else { return false };
    if remaining != 0x80 || report.steps() != 7 { return false; }
    let Ok(short) = work.run(PROGRAM, &0u64.to_le_bytes(), 6) else { return false };
    matches!(short.result(), Err(emperor_abi::Fault { status: 32, offset: 64 }))
        && short.steps() == 6
}

/// # Safety
/// Unique startup call in a single-threaded process with synchronous stdout.
#[unsafe(no_mangle)]
pub unsafe extern "system" fn start() -> ! {
    // SAFETY: the OS calls this entry once. No other references to WORK exist.
    if !demo(unsafe { &mut *(&raw mut WORK) }) { exit(1); }
    if !print(b"reserve.emp   0xa0 -> 0x80   budget 6 -> trap 32 at byte 64\r\n") { exit(2); }
    exit(0)
}
