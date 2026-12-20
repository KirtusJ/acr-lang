@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
if not defined CLANG set "CLANG=clang.exe"
if not defined LLD set "LLD=lld.exe"
if not exist out mkdir out
if not exist out exit /b 1
"%CLANG%" -c -target x86_64-unknown-none-elf engine/compact.s -o out/emperor.o || exit /b 1
"%LLD%" -flavor gnu -m elf_x86_64 -Ttext=0 --oformat=binary --entry=emp_run -o out/compact.bin out/emperor.o || exit /b 1
for %%n in (kernel32 shell32) do (
  "%LLD%" -flavor link /dll /noentry /nodefaultlib /def:cmd/%%n.def /machine:x64 /timestamp:0 /implib:out/%%n.lib /out:out/import-%%n.dll || exit /b 1
)
"%CLANG%" -target x86_64-pc-windows-msvc -c cmd/windows.s -o out/cli.obj || exit /b 1
"%CLANG%" -target x86_64-pc-windows-msvc -c -Wa,-defsym,EMP_COFF=1 engine/compact.s -o out/cli-core.obj || exit /b 1
"%LLD%" -flavor link /machine:x64 /nodefaultlib /subsystem:console /entry:start /timestamp:0 /out:out/emperor.exe out/cli.obj out/cli-core.obj out/kernel32.lib out/shell32.lib || exit /b 1
out\emperor.exe --help || exit /b 1
"%CLANG%" -target x86_64-pc-windows-msvc -c cmd/empdev.s -o out/empdev.obj || exit /b 1
"%LLD%" -flavor link /machine:x64 /nodefaultlib /subsystem:console /entry:start /timestamp:0 /out:out/empdev.exe out/empdev.obj out/kernel32.lib out/shell32.lib || exit /b 1
out\empdev.exe --help || exit /b 1
"%CLANG%" -target x86_64-pc-windows-msvc -c cmd/empflow.s -o out/empflow.obj || exit /b 1
"%LLD%" -flavor link /machine:x64 /nodefaultlib /subsystem:console /entry:start /timestamp:0 /out:out/empflow.exe out/empflow.obj out/kernel32.lib out/shell32.lib || exit /b 1
out\empflow.exe --help || exit /b 1
"%CLANG%" -target x86_64-pc-windows-msvc -c cmd/empfold.s -o out/empfold.obj || exit /b 1
"%LLD%" -flavor link /machine:x64 /nodefaultlib /subsystem:console /entry:start /timestamp:0 /out:out/empfold.exe out/empfold.obj out/kernel32.lib out/shell32.lib || exit /b 1
out\empfold.exe --help || exit /b 1
exit /b 0
