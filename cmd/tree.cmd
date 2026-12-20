@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
if not defined CLANG set "CLANG=clang.exe"
if not defined LLD set "LLD=lld.exe"
call cmd\build.cmd || exit /b 1
"%CLANG%" -c -target x86_64-unknown-none-elf engine/tree.s -o out/tree.o || exit /b 1
"%LLD%" -flavor gnu -m elf_x86_64 -Ttext=0 --oformat=binary --entry=emp_run -o out/tree.bin out/tree.o || exit /b 1
"%CLANG%" -target x86_64-pc-windows-msvc -c cmd/tree.s -o out/tree-cli.obj || exit /b 1
"%CLANG%" -target x86_64-pc-windows-msvc -c -Wa,-defsym,EMP_COFF=1 engine/tree.s -o out/tree-core.obj || exit /b 1
"%LLD%" -flavor link /machine:x64 /nodefaultlib /subsystem:console /entry:start /timestamp:0 /out:out/emperor-tree.exe out/tree-cli.obj out/tree-core.obj out/kernel32.lib out/shell32.lib || exit /b 1
exit /b 0
