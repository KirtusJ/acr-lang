# Package the native panel and the Emperor images in a fresh directory.
param([Parameter(Mandatory=$true)][string]$Archive)
$ErrorActionPreference='Stop'
$repo=Split-Path $PSScriptRoot -Parent
$target=[IO.Path]::GetFullPath($Archive)
if([IO.Path]::GetExtension($target) -ne '.zip' -or (Test-Path -LiteralPath $target)){throw 'Choose a new ZIP path.'}
& "$repo/cmd/stream.cmd"
if($LASTEXITCODE){throw 'Runner build failed.'}
& "$repo/cmd/press-panel.cmd"
if($LASTEXITCODE){throw 'Panel build failed.'}
$stage=Join-Path "$repo/out" ([guid]::NewGuid().ToString('N'))
$app=Join-Path $stage 'Folio-Press'
New-Item -ItemType Directory -Path $app -Force | Out-Null
Copy-Item -LiteralPath "$repo/out/Folio-Press.exe","$repo/out/empstream.exe","$repo/LICENSE" -Destination $app
foreach($name in 'press.emps','proof.emps','extract.emps','field.emps','example.txt','field.txt','README.md'){
    Copy-Item -LiteralPath "$repo/apps/folio/press/$name" -Destination $app
}
& "$app/empstream.exe" "$app/field.emps" "$app/field.txt" - "$app/field.ppm"
if($LASTEXITCODE){throw 'Example image could not be generated.'}
$rows=foreach($file in Get-ChildItem -LiteralPath $app -File | Sort-Object Name){
    $hash=(Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  $($file.Name)"
}
[IO.File]::WriteAllLines("$app/SHA256SUMS.txt",[string[]]$rows,[Text.UTF8Encoding]::new($false))
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::CreateFromDirectory($app,$target,[IO.Compression.CompressionLevel]::Optimal,$true)
Get-FileHash -LiteralPath $target
