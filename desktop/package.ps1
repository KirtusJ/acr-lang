# Assemble a clean portable bundle. Never mix it with a development test directory.
param(
    [Parameter(Mandatory=$true)][string]$PdfiumDirectory,
    [Parameter(Mandatory=$true)][string]$Archive,
    [string]$LicenseDirectory,
    [ValidatePattern('^(native/x86-64|[a-f0-9]{40})$')][string]$Ref='native/x86-64'
)
$ErrorActionPreference='Stop'
$target=[IO.Path]::GetFullPath($Archive)
if([IO.Path]::GetExtension($target) -ne '.zip' -or (Test-Path -LiteralPath $target)){throw 'Choose a fresh zip path.'}
$repo=Split-Path $PSScriptRoot -Parent
$stage=Join-Path $repo ('out/release-'+[guid]::NewGuid().ToString('N'))
$app=Join-Path $stage 'Folio'
& "$PSScriptRoot/build.ps1" -PdfiumDirectory $PdfiumDirectory -Destination $app -LicenseDirectory $LicenseDirectory
if(!$?){throw 'Build failed.'}
$cfg=Get-Content -LiteralPath "$app/app/application.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$files=Get-ChildItem "$app/app/images" -File
if(Compare-Object ($files.Name | Sort-Object) ($cfg.images | Sort-Object)){throw 'Image inventory differs.'}
Copy-Item "$repo/apps/folio/workspace.png" $app
# Convert the source-tree links in the portable copy of the manual.
$guide=[IO.File]::ReadAllText("$app/README.md")
$web="https://github.com/KirtusJ/emperor-lang/blob/$Ref/"
$guide=$guide.Replace('](../../',"]($web")
$guide=$guide.Replace('](press/README.md)',"]($($web)apps/folio/press/README.md)")
$guide=$guide.Replace('](images/','](app/images/').Replace('](application.json)','](app/application.json)')
[IO.File]::WriteAllText("$app/README.md",$guide,[Text.UTF8Encoding]::new($false))
$rows=foreach($file in Get-ChildItem -LiteralPath $app -Recurse -File | Sort-Object FullName) {
    $hash=(Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant()
    $name=$file.FullName.Substring($app.Length+1).Replace('\','/')
    "$hash  $name"
}
[IO.File]::WriteAllLines("$app/SHA256SUMS.txt",[string[]]$rows,[Text.UTF8Encoding]::new($false))
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::CreateFromDirectory($app,$target,[IO.Compression.CompressionLevel]::Optimal,$true)
Get-FileHash -LiteralPath $target
