# Compile the current frame driver against a separate, already built legacy tree.
param([Parameter(Mandatory=$true)][string]$Root)
$ErrorActionPreference='Stop'
$old=(Resolve-Path -LiteralPath $Root).Path
$dest=Join-Path $old 'out\Folio\WindowReplay.exe'
if(Test-Path -LiteralPath $dest){throw 'Select a separate baseline build with no existing driver.'}
if(!(Test-Path -LiteralPath "$old\out\Folio\folio.exe")){throw 'Build Folio in the baseline checkout first.'}
$fx="$env:windir\Microsoft.NET\Framework64\v4.0.30319"
$refs=@('/nologo','/platform:x64','/optimize+','/langversion:5','/r:System.Drawing.dll','/r:System.Windows.Forms.dll','/r:System.Web.Extensions.dll',"/r:$fx\WPF\WindowsBase.dll","/r:$fx\WPF\PresentationCore.dll")
& "$fx\csc.exe" @refs /define:BEFORE /target:exe /main:Emperor.Desktop.WindowReplay "/out:$dest" "$old\desktop\windows\*.cs" "$PSScriptRoot\Frames.cs" "$PSScriptRoot\WindowReplay.cs"
if($LASTEXITCODE){throw 'Legacy replay driver compilation failed.'}
Write-Output $dest
