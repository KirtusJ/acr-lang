param(
    [Parameter(Mandatory=$true)][string]$PdfiumDirectory,
    [string]$LicenseDirectory,
    [string]$Destination,
    [switch]$Tests
)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$fx="$env:windir\Microsoft.NET\Framework64\v4.0.30319"
$csc="$fx\csc.exe"
if(!$Destination){$Destination=Join-Path $root 'out\Folio'}
if(!$LicenseDirectory){$LicenseDirectory=Join-Path $PdfiumDirectory '..\pypdfium2-5.15.2.dist-info\licenses'}
$dest=[IO.Path]::GetFullPath($Destination)
$pdf=Join-Path $PdfiumDirectory 'pdfium.dll'
if((Get-FileHash -LiteralPath $pdf).Hash -ne '42D87F68957D745CE9377DFB1D8D63691E19082A7EC29FF421D22779D3142B29'){
    throw 'Supply the pinned Windows x64 PDFium build. See desktop/README.md.'
}
foreach($folder in 'LICENSES','BUILD_LICENSES'){
    if(!(Test-Path -LiteralPath (Join-Path $LicenseDirectory $folder) -PathType Container)){throw "Missing $folder"}
}
Push-Location $root
try {
    New-Item -ItemType Directory -Force -Path out,$dest,"$dest\app\images","$dest\licenses" | Out-Null
    & clang.exe -target x86_64-pc-windows-msvc '-Wa,-defsym,EMP_COFF=1' -c engine/compact.s -o out/desktop.obj
    if($LASTEXITCODE){throw 'Assembling Core failed.'}
    & lld.exe -flavor link /dll /noentry /nodefaultlib /timestamp:0 /export:emp_run /export:acr_run "/out:$dest\emperor.dll" /implib:out/desktop.lib out/desktop.obj
    if($LASTEXITCODE){throw 'Linking Core failed.'}
    $refs=@('/nologo','/platform:x64','/optimize+','/langversion:5','/r:System.Drawing.dll','/r:System.Windows.Forms.dll','/r:System.Web.Extensions.dll',"/r:$fx\WPF\WindowsBase.dll","/r:$fx\WPF\PresentationCore.dll")
    & $csc @refs /target:exe "/out:$dest\folio.exe" desktop\windows\*.cs
    if($LASTEXITCODE){throw 'CLI build failed.'}
    & $csc @refs /target:winexe /define:WINDOW "/out:$dest\Folio-Desktop.exe" desktop\windows\*.cs
    if($LASTEXITCODE){throw 'GUI build failed.'}
    if($Tests) {
        foreach($test in 'Provider','Interaction','Timing') {
            if(Test-Path "tests\desktop\$test.cs"){
                $class=if($test -eq 'Provider'){'Provider'}else{"Emperor.Desktop.$test"}
                & $csc @refs /target:exe "/main:$class" "/out:$dest\$test.exe" desktop\windows\*.cs "tests\desktop\$test.cs"
                if($LASTEXITCODE){throw "Test build failed for $test"}
            }
        }
    }
    Copy-Item -LiteralPath $pdf -Destination $dest
    Copy-Item "$LicenseDirectory\*" -Recurse -Force -Destination "$dest\licenses"
    Copy-Item apps\folio\application.json,apps\folio\application.sha256 "$dest\app"
    Copy-Item apps\folio\images\*.emp "$dest\app\images"
    Copy-Item LICENSE $dest
    if(Test-Path apps\folio\README.md){Copy-Item apps\folio\README.md,apps\folio\workspace.png $dest}
    & "$dest\folio.exe" --help | Out-Null
    if($LASTEXITCODE){throw 'Catalog rejected.'}
    Write-Output "Built $dest"
} finally { Pop-Location }
