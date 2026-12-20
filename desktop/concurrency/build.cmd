@echo off
setlocal
cd /d "%~dp0..\.." || exit /b 1
if not exist out\emx.exe exit /b 1
if "%~1"=="" exit /b 2
if exist "%~1" exit /b 2
mkdir "%~1" || exit /b 1
set "x=native\x64\examples"
out\emx.exe pack "%~1\Private.dll" credit %x%\credit.bin reserve %x%\reserve.bin sum %x%\sum.bin || exit /b 1
out\emx.exe verify "%~1\Private.dll" || exit /b 1
out\emx.exe --shared pack "%~1\Shared.dll" claim %x%\claim.bin || exit /b 1
out\emx.exe --shared verify "%~1\Shared.dll" || exit /b 1
set "csc=%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
set "p=desktop\concurrency"
set "args=/nologo /codepage:65001 /platform:x64 /optimize+ /langversion:5 /r:System.Drawing.dll /r:System.Windows.Forms.dll %p%\Native.cs %p%\Trial.cs %p%\Window.cs"
"%csc%" /target:winexe "/out:%~1\Emperor.exe" %args% || exit /b 1
"%csc%" /target:exe /main:Emperor.Concurrency.Checks "/out:%~1\Checks.exe" %args% %p%\Checks.cs || exit /b 1
exit /b 0
