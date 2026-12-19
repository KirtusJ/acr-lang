//! Optional synchronous caller for the Emperor 1.1 engine.
//! Link the reviewed compact object that provides emp_run. No build script.
//! The caller supplies stable, exclusive ordinary RAM and a conforming stack.
#![no_std]
#![deny(unsafe_op_in_unsafe_fn)]

#[cfg(not(all(target_arch = "x86_64", target_pointer_width = "64")))]
compile_error!("Emperor currently requires x86-64 with 64-bit pointers");

unsafe extern "win64" {
    fn emp_run(mailbox: *mut u8);
}

pub const IMAGE_MAX: usize = 8208;
pub const DATA_MAX: usize = 256;
pub const BUDGET_MAX: u32 = 1 << 20;
pub const FRAME: usize = 288;
const NONE: u32 = u32::MAX;

/// The engine requires 16-byte alignment. This caller opts for 64.
/// Reuse retains request data. This type is not a secret store.
#[repr(C, align(64))]
pub struct Workspace {
    bytes: [u8; 16384],
}

/// Errors in the interface itself. Rejections and traps are valid replies.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    LengthNotRepresentable,
    InconsistentFrame,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Fault {
    pub status: u32,
    pub offset: u32,
}

/// Borrowing the frame prevents reusing this workspace while it is observed.
#[must_use]
pub struct Reply<'a> {
    frame: &'a [u8; FRAME],
    count: usize,
}

fn word(bytes: &[u8; FRAME], i: usize) -> u32 {
    u32::from_le_bytes([bytes[i], bytes[i + 1], bytes[i + 2], bytes[i + 3]])
}

impl<'a> Reply<'a> {
    fn checked(frame: &'a [u8; FRAME], budget: u32) -> Result<Self, Error> {
        let status = word(frame, 0);
        let offset = word(frame, 4);
        let spent = word(frame, 8);
        let count = word(frame, 12) as usize;
        let bound = word(frame, 24);
        // Structural checks on a returned frame only. The native implementation
        // is trusted, including its memory effects and interpretation of bytes.
        let consistent = match status {
            0 => offset == NONE && spent > 0,
            1..=15 => spent == 0 && bound == 0,
            32 => spent == budget,
            33..=38 => spent > 0,
            _ => false,
        };
        if !consistent || count > DATA_MAX || spent > budget || spent > BUDGET_MAX
            || bound > BUDGET_MAX || (bound != 0 && spent > bound)
            || word(frame, 28) != 0
            || (status != 0 && (count != 0 || word(frame, 16) != 0 || word(frame, 20) != 0))
            || frame[32 + count..].iter().any(|&b| b != 0)
        {
            return Err(Error::InconsistentFrame);
        }
        Ok(Self { frame, count })
    }

    /// Success yields the scalar and staged bytes, including empty output.
    pub fn result(&self) -> Result<(u64, &'a [u8]), Fault> {
        let status = word(self.frame, 0);
        if status != 0 {
            return Err(Fault { status, offset: word(self.frame, 4) });
        }
        let v = word(self.frame, 16) as u64 | ((word(self.frame, 20) as u64) << 32);
        Ok((v, &self.frame[32..32 + self.count]))
    }

    pub fn steps(&self) -> u32 { word(self.frame, 8) }
    pub fn bound(&self) -> u32 { word(self.frame, 24) }
    pub fn frame(&self) -> &'a [u8; FRAME] { self.frame }
}

impl Workspace {
    pub const fn new() -> Self { Self { bytes: [0; 16384] } }

    /// One call, no device access or pending background operation.
    /// Lengths outside storage are still passed to preserve diagnostic order.
    pub fn run<'a>(&'a mut self, image: &[u8], input: &[u8], budget: u32)
        -> Result<Reply<'a>, Error>
    {
        let n = u32::try_from(image.len()).map_err(|_| Error::LengthNotRepresentable)?;
        let m = u32::try_from(input.len()).map_err(|_| Error::LengthNotRepresentable)?;
        let b = &mut self.bytes;
        b[496..500].copy_from_slice(&n.to_le_bytes());
        b[500..504].copy_from_slice(&m.to_le_bytes());
        b[504..508].copy_from_slice(&budget.to_le_bytes());
        if image.len() <= IMAGE_MAX {
            b[1024..1024 + image.len()].copy_from_slice(image);
        }
        if input.len() <= DATA_MAX {
            b[512..512 + input.len()].copy_from_slice(input);
        }
        // SAFETY: exclusive borrow, full initialized buffer, no aliases or
        // callbacks. The linked win64 callee must honor spec/abi.md for *all*
        // u32 lengths, including rejection before any out-of-range fetch.
        unsafe { emp_run(b.as_mut_ptr()) };
        let frame = b.first_chunk::<FRAME>().ok_or(Error::InconsistentFrame)?;
        Reply::checked(frame, budget)
    }
}

impl Default for Workspace {
    fn default() -> Self { Self::new() }
}

const _: () = {
    assert!(core::mem::size_of::<Workspace>() == 16384);
    assert!(core::mem::align_of::<Workspace>() == 64);
};
