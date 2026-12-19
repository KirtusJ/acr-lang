//! Keep the native library loaded for the entire process. Load trusted builds only.
use std::ffi::{c_char, c_void, CString};

#[cfg(unix)]
#[link(name = "dl")]
extern "C" {
    fn dlopen(path: *const c_char, flag: i32) -> *mut c_void;
    fn dlsym(handle: *mut c_void, name: *const c_char) -> *mut c_void;
}

#[cfg(windows)]
#[link(name = "kernel32")]
extern "system" {
    fn LoadLibraryW(path: *const u16) -> *mut c_void;
    fn GetProcAddress(handle: *mut c_void, name: *const c_char) -> *mut c_void;
}

pub fn load() -> unsafe extern "C" fn(*mut u8) {
    let default = if cfg!(windows) { "../out/emperor.dll" } else { "../out/emperor.so" };
    let path = std::fs::canonicalize(std::env::var_os("EMPEROR_SO")
        .unwrap_or_else(|| default.into())).expect("engine path");
    unsafe {
        #[cfg(unix)]
        let entry = {
            use std::os::unix::ffi::OsStrExt;
            let h = dlopen(CString::new(path.as_os_str().as_bytes()).unwrap().as_ptr(), 2);
            assert!(!h.is_null(), "engine not found");
            dlsym(h, CString::new("emp_sysv").unwrap().as_ptr())
        };
        #[cfg(windows)]
        let entry = {
            use std::os::windows::ffi::OsStrExt;
            let name: Vec<u16> = path.as_os_str().encode_wide().chain(Some(0)).collect();
            let h = LoadLibraryW(name.as_ptr());
            assert!(!h.is_null(), "engine not found");
            GetProcAddress(h, CString::new("emp_run").unwrap().as_ptr())
        };
        assert!(!entry.is_null(), "engine entry missing");
        std::mem::transmute::<*mut c_void, unsafe extern "C" fn(*mut u8)>(entry)
    }
}
