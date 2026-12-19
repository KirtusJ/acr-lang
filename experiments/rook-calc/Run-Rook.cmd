@echo off
setlocal
cd /d "%~dp0"
if not defined QEMU set "QEMU=qemu-system-x86_64.exe"
if exist "%ProgramFiles%\qemu\qemu-system-x86_64.exe" if "%QEMU%"=="qemu-system-x86_64.exe" set "QEMU=%ProgramFiles%\qemu\qemu-system-x86_64.exe"
"%QEMU%" -machine pc,accel=tcg -cpu qemu64 -m 16M -smp 1 -nic none -monitor none -no-reboot -no-shutdown -serial stdio -drive file=Rook.img,format=raw,if=ide,snapshot=on
if errorlevel 1 pause
