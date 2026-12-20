@echo off
setlocal
cd /d "%~dp0..\.." || exit /b 1
if not defined CLANG set "CLANG=clang.exe"
if not defined LLD set "LLD=lld.exe"
if not exist out mkdir out
if not exist out exit /b 1
for %%n in (kernel32 shell32 stream) do (
  "%LLD%" -flavor link /dll /noentry /nodefaultlib /def:cmd/%%n.def /machine:x64 /timestamp:0 /implib:out/emx-%%n.lib /out:out/emx-%%n.dll || exit /b 1
)
for %%n in (emx check) do (
  "%CLANG%" -target x86_64-pc-windows-msvc -c native/x64/%%n.s -o out/emx-%%n.obj || exit /b 1
)
"%LLD%" -flavor link /machine:x64 /entry:start /subsystem:console /nodefaultlib /timestamp:0 /out:out/emx.exe out/emx-emx.obj out/emx-check.obj out/emx-kernel32.lib out/emx-shell32.lib out/emx-stream.lib || exit /b 1
out\emx.exe --help || exit /b 1
exit /b 0
