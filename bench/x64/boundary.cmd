@echo off
setlocal
cd /d "%~dp0..\.." || exit /b 1
if not defined CLANG set "CLANG=clang.exe"
if not defined LLD set "LLD=lld.exe"
call desktop\concurrency\build.cmd "%~1" || exit /b 1
"%CLANG%" -target x86_64-pc-windows-msvc -std=c11 -ffreestanding -O3 -Wall -Wextra -Werror -fno-stack-protector -c bench\x64\boundary.c -o "%~1\boundary.obj" || exit /b 1
"%LLD%" -flavor link /machine:x64 /dll /noentry /nodefaultlib /timestamp:0 /export:claim_c /export:pass /export:repeat "/out:%~1\boundary.dll" "%~1\boundary.obj" || exit /b 1
"%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /platform:x64 /optimize+ /langversion:5 /target:exe "/out:%~1\Boundary.exe" desktop\concurrency\Native.cs bench\x64\Boundary.cs || exit /b 1
"%~1\Boundary.exe" "%~1\boundary.csv" || exit /b 1
exit /b 0
