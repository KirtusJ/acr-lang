@echo off
setlocal
cd /d "%~dp0..\.." || exit /b 1
if not defined LLD set "LLD=lld.exe"
if not exist out\emx.exe exit /b 1
if "%~1"=="" exit /b 2
if exist "%~1" exit /b 2
mkdir "%~1" || exit /b 1
for %%n in (credit reserve sum) do (
  out\emx.exe --raw "native\x64\examples\%%n.emx" "%~1\%%n.bin" || exit /b 1
  out\emx.exe check "%~1\%%n.bin" || exit /b 1
  out\emx.exe object %%n "native\x64\examples\%%n.emx" "%~1\%%n.obj" || exit /b 1
)
"%LLD%" -flavor link /machine:x64 /dll /noentry /nodefaultlib /timestamp:0 "/out:%~1\examples.dll" "%~1\credit.obj" "%~1\reserve.obj" "%~1\sum.obj" /export:credit /export:reserve /export:sum || exit /b 1
exit /b 0
