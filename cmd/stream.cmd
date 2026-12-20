@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
if not defined CLANG set "CLANG=clang.exe"
if not defined LLD set "LLD=lld.exe"
if not exist out mkdir out
if not exist out exit /b 1
"%CLANG%" -c -target x86_64-unknown-none-elf engine/compact.s -o out/stream-engine.o || exit /b 1
"%LLD%" -flavor gnu -m elf_x86_64 --image-base=0 -Ttext=0 --oformat=binary --entry=emp_run -o out/stream-engine.bin out/stream-engine.o || exit /b 1
for %%n in (kernel32 shell32 stream) do (
  "%LLD%" -flavor link /dll /noentry /nodefaultlib /def:cmd/%%n.def /machine:x64 /timestamp:0 /implib:out/stream-%%n.lib /out:out/stream-%%n.dll || exit /b 1
)
"%CLANG%" -target x86_64-pc-windows-msvc -c cmd/empstream.s -o out/empstream.obj || exit /b 1
"%LLD%" -flavor link /machine:x64 /nodefaultlib /subsystem:console /entry:start /timestamp:0 /out:out/empstream.exe out/empstream.obj out/stream-kernel32.lib out/stream-shell32.lib out/stream-stream.lib || exit /b 1
out\empstream.exe --help || exit /b 1
exit /b 0
