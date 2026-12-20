#requires -Version 7.2
# Work of piecewise constant forces in a fixed orthonormal plane.
param([Parameter(Mandatory)][string]$InputFile,
      [Parameter(Mandatory)][ValidateSet('N',IgnoreCase=$false)][string]$ForceUnit,
      [Parameter(Mandatory)][ValidateSet('m',IgnoreCase=$false)][string]$LengthUnit,
      [uint64]$Steps=1000000)
$ErrorActionPreference='Stop'
if (![BitConverter]::IsLittleEndian) { throw 'Little-endian host required' }
$base=Split-Path -Parent $PSScriptRoot
$dot=Join-Path $base 'mathematics/dot32.emp'
$round=Join-Path $base 'mathematics/round32.emp'
$runner=Join-Path $base 'out/empfold.exe'
if ((Get-FileHash -LiteralPath $dot).Hash -ne 'd1d420810e8e22cf69b6a475c62ba7f9ae757930689006f83bf862bca4dcb63b' -or
    (Get-FileHash -LiteralPath $round).Hash -ne '92a0bf2311cadc2a8a31e758557552b23fb7cf6efb335d1fda951a358b2d3c38') {
    throw 'Unrecognized Mathematics images'
}
$file=(Get-Item -LiteralPath $InputFile).FullName
$lock=[IO.File]::Open($file,'Open','Read','Read')
try {
    $n=$lock.Length
    if (!$n -or $n -gt 4294967295L -or ($n % 16)) { throw 'Expected complete planar segments' }
    $line=& $runner $dot $round $file 8 $Steps
    if ($LASTEXITCODE -ne 0) { throw "Work calculation failed. $line" }
    $r=$line | ConvertFrom-Json
    if ($r.phase -ne 6 -or $r.status -ne 0 -or $r.accepted -ne $n -or
        $r.calls -ne 3+[math]::Ceiling($n/168) -or $r.output -notmatch '^[0-9a-fA-F]{160}$' -or
        $r.value -notmatch '^[0-9]+$') { throw 'Invalid fold result' }
    $raw=[Convert]::FromHexString($r.output)
    if ($raw[74] -or $raw[75] -or [BitConverter]::ToUInt32($raw,76) -ne $n/8) { throw 'State mismatch' }
    $v=[uint64]$r.value
    $bits=[uint32]($v -band 4294967295L)
    if (($v -shr 33) -ne 0 -or ($bits -band 2139095040) -eq 2139095040) { throw 'Work outside binary32 range' }
    [pscustomobject]@{Segments=[int]($n/16);Joules=[BitConverter]::ToSingle([BitConverter]::GetBytes($bits),0)
                      Bits=$bits;Inexact=[bool]($v -shr 32);Steps=[uint64]$r.steps}
} finally { $lock.Dispose() }
