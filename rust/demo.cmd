@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
if not defined CLANG set "CLANG=clang.exe"
if not defined LLD set "LLD=lld.exe"
if not defined RUSTC set "RUSTC=rustc.exe"
if not exist out mkdir out
if not exist out exit /b 1
set "FLAGS=--edition=2024 --target=x86_64-pc-windows-msvc -Dwarnings -C opt-level=s -C codegen-units=1 -C panic=abort"
"%RUSTC%" %FLAGS% --crate-name emperor_abi --crate-type rlib rust/lib.rs -o out/libdemo.rlib || exit /b 1
"%RUSTC%" %FLAGS% --crate-type staticlib -C lto=fat --extern emperor_abi=out/libdemo.rlib rust/demo.rs -o out/demo.lib || exit /b 1
"%CLANG%" -c -target x86_64-pc-windows-msvc -Wa,-defsym,EMP_COFF=1 engine/compact.s -o out/demo-engine.obj || exit /b 1
"%CLANG%" -c -target x86_64-pc-windows-msvc rust/win-mem.s -o out/demo-mem.obj || exit /b 1
"%LLD%" -flavor link /dll /noentry /nodefaultlib /def:cmd/kernel32.def /machine:x64 /timestamp:0 /implib:out/demo-io.lib /out:out/import-demo.dll || exit /b 1
"%LLD%" -flavor link /entry:start /subsystem:console /nodefaultlib /machine:x64 /timestamp:0 /opt:ref /out:out/demo.exe out/demo.lib out/demo-io.lib out/demo-engine.obj out/demo-mem.obj || exit /b 1
out\demo.exe || exit /b 1
exit /b 0
