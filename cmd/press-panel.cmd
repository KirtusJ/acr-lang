@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
if not defined CLANG set "CLANG=clang.exe"
if not defined LLD set "LLD=lld.exe"
if not exist out mkdir out
if not exist out exit /b 1
for %%n in (press-panel-kernel press-panel-ole press-panel-controls press-panel-user shell32) do (
  "%LLD%" -flavor link /dll /noentry /nodefaultlib /def:cmd/%%n.def /machine:x64 /timestamp:0 /implib:out/panel-%%n.lib /out:out/panel-%%n.dll || exit /b 1
)
"%CLANG%" -target x86_64-pc-windows-msvc -c cmd/press-panel.s -o out/press-panel.obj || exit /b 1
"%LLD%" -flavor link /machine:x64 /nodefaultlib /subsystem:windows /entry:start /timestamp:0 /out:out/Folio-Press.exe ^
  /manifest:embed /manifestdependency:"type='win32' name='Microsoft.Windows.Common-Controls' version='6.0.0.0' processorArchitecture='amd64' publicKeyToken='6595b64144ccf1df' language='*'" ^
  out/press-panel.obj out/panel-press-panel-kernel.lib out/panel-press-panel-ole.lib out/panel-press-panel-controls.lib out/panel-press-panel-user.lib out/panel-shell32.lib || exit /b 1
exit /b 0
