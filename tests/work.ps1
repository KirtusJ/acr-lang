#requires -Version 7.2
$ErrorActionPreference='Stop'
$app=Join-Path $PSScriptRoot '../science/work.ps1'
$file=[IO.Path]::GetTempFileName()
function Confirm-Rejected($Why,[scriptblock]$Action) {
    $published=@()
    try { & $Action | ForEach-Object { $published+=$_ } }
    catch {
        if ($published.Count -or $_.Exception.Message -notmatch $Why) { throw }
        return
    }
    throw "Expected rejection for $Why"
}
function Set-Segments([single[]]$Values) {
    [IO.File]::WriteAllBytes($file,[byte[]]($Values | ForEach-Object { [BitConverter]::GetBytes($_) }))
}
try {
    $square=[IO.File]::ReadAllBytes((Join-Path $PSScriptRoot '../science/square.bin'))
    [IO.File]::WriteAllBytes($file,$square)
    $s=& $app $file N m
    if ($s.Segments -ne 4 -or $s.Bits -ne 0 -or $s.Inexact -or $s.Steps -ne 4753) { throw 'closed path' }
    $naive=[single]0
    for ($i=0;$i -lt 64;$i+=8) {
        $naive=[single]($naive+[single]([BitConverter]::ToSingle($square,$i)*[BitConverter]::ToSingle($square,$i+4)))
    }
    if ($naive -ne -1) { throw 'cancellation control' }
    Confirm-Rejected 'status":32' { & $app $file N m 4752 }
    Confirm-Rejected 'ForceUnit' { & $app $file n m }
    Confirm-Rejected 'LengthUnit' { & $app $file N cm }
    [IO.File]::WriteAllBytes($file,[byte[]]$square[0..47])
    if ((& $app $file N m).Joules -ne 1) { throw 'open path' }
    Set-Segments @(2,-1,1,1)
    if ((& $app $file N m).Joules -ne -1) { throw 'negative work' }
    Set-Segments @(1,1,1,0.000000059604644775390625)
    $tie=& $app $file N m
    if (!$tie.Inexact -or $tie.Joules -ne 1) { throw 'tie' }
    Set-Segments @(1,2)
    Confirm-Rejected 'complete planar' { & $app $file N m }
    [IO.File]::WriteAllBytes($file,[byte[]]@())
    Confirm-Rejected 'complete planar' { & $app $file N m }
    Set-Segments @([single]::NaN,1,1,1)
    Confirm-Rejected 'status":37' { & $app $file N m }
    Set-Segments @([single]::MaxValue,2,0,0)
    Confirm-Rejected 'outside binary32' { & $app $file N m }
    Set-Segments (@(3,4,1,2)*12)
    if ((& $app $file N m).Joules -ne 168) { throw 'batch crossing' }
    'Work passed, including cancellation, rounding, cross-batch and refusal controls'
} finally { [IO.File]::Delete($file) }
