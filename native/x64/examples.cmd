@echo off
setlocal
cd /d "%~dp0..\.." || exit /b 1
if not exist out\emx.exe exit /b 1
if "%~1"=="" exit /b 2
if exist "%~1" exit /b 2
mkdir "%~1" || exit /b 1
for %%n in (credit reserve sum) do (
  copy /b "native\x64\examples\%%n.bin" "%~1\%%n.bin" >nul || exit /b 1
  out\emx.exe check "%~1\%%n.bin" || exit /b 1
  out\emx.exe wrap %%n "%~1\%%n.bin" "%~1\%%n.obj" || exit /b 1
)
out\emx.exe pack "%~1\examples.dll" credit "%~1\credit.bin" reserve "%~1\reserve.bin" sum "%~1\sum.bin" || exit /b 1
out\emx.exe verify "%~1\examples.dll" || exit /b 1
exit /b 0
