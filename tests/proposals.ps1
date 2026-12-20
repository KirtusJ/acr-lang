#requires -Version 7.2
$ErrorActionPreference='Stop'
$base=Join-Path $PSScriptRoot '../ai'
. (Join-Path $base 'proposal.ps1')
$values=[uint64[]]@(0,1,2,3,4294967295L,4294967296L,[long]::MaxValue,9223372036854775808UL,18446744073709551614UL,[uint64]::MaxValue)
if (![BitConverter]::IsLittleEndian) { throw 'little endian test host required' }
$ran=0
foreach ($task in 'distance','mean') {
    $raw=[IO.File]::ReadAllBytes((Join-Path $base "submissions/$task.json"))
    $recipe=ConvertTo-EmperorRecipe $raw $task
    if ([Convert]::ToHexString($recipe) -cne [Convert]::ToHexString([IO.File]::ReadAllBytes((Join-Path $base "recipes/$task.req")))) {
        throw 'recipe disagreement'
    }
    $target=(Get-FileHash -LiteralPath (Join-Path $base "targets/$task.emp")).Hash
    foreach ($a in $values) {
        foreach ($b in $values) {
            $hex=[Convert]::ToHexString([byte[]]([BitConverter]::GetBytes($a)+[BitConverter]::GetBytes($b))).ToLowerInvariant()
            $r=Invoke-EmperorProposal $raw $task $hex
            if ($r.image_sha256 -ne $target -or $r.steps -ne 9 -or $r.producer_steps -ne 2374) { throw 'wrong target' }
            $ran++
        }
    }
}
# Wrong but structurally valid constant program must be caught by the postcondition.
$one='{"task":"mean","records":["0101000001000000"],"return":1,"reason":"irrelevant"}'
$zero='0'*32
function Confirm-Refusal([byte[]]$Bytes,[string]$Reason='.') {
    $responses=@()
    try { Invoke-EmperorProposal $Bytes mean $zero | ForEach-Object { $responses+=$_ } }
    catch {
        if ($responses.Count -or $_.Exception.Message -notmatch $Reason) { throw }
        return
    }
    throw 'accepted invalid response'
}
Confirm-Refusal ([Text.Encoding]::UTF8.GetBytes($one)) 'postcondition'
$bad=@(
    $one.Replace('0101000001000000','0501000001000000'),
    $one.Replace('0101000001000000','010f000001000000'),
    $one.Replace('0101000001000000','1301010000000000'),
    $one.Replace('0101000001000000','010B000001000000'),
    $one.Replace('0101000001000000','0101000001000000\n'),
    $one.Replace('0101000001000000','01010000010000'),
    $one.Replace('0101000001000000','0102000002000000","1101000200000000'),
    $one.Replace('mean','distance'),
    $one.Replace('reason','Reason'),
    $one.Replace('irrelevant','\ud800'),
    $one.Replace('irrelevant','\u0000'),
    $one.Replace('irrelevant',('x'*1100)),
    $one.Replace(':1,',':1e0,'),
    $one.Replace(':1,',':-0,'),
    $one.Replace(':1,',':15,'),
    $one.Replace(':1,',':true,'),
    $one.Replace('{','{"\u0074ask":"mean",'),
    $one.Replace('{','{"extra":"",'),
    $one.Replace('"0101000001000000"',''),
    $one.Replace('"0101000001000000"',((@('"0101000001000000"')*19) -join ',')),
    ($one+'{}'),(' '*4097)
)
foreach ($s in $bad) { Confirm-Refusal ([Text.Encoding]::UTF8.GetBytes($s)) }
Confirm-Refusal ([byte[]]@(192,128))
# A changed return can still succeed on a coincidental input. Detect it on unequal operands.
$changed=[Text.Encoding]::ASCII.GetBytes($one.Replace(':1,',':0,'))
if ((Invoke-EmperorProposal $changed mean $zero).value -cne '0') { throw 'coincidence' }
$zero='02000000000000000000000000000000'
Confirm-Refusal $changed 'postcondition'
"$ran comparisons, $($bad.Count+3) refusals, one coincidental match"
