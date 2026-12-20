#requires -Version 7.2
# Host policy. Treat the JSON as untrusted data and never execute its text.
using namespace System.Text.Json
using namespace System.IO
$ErrorActionPreference='Stop'
function ConvertTo-EmperorRecipe {
    param([byte[]]$Proposal,[string]$Task)
    if (!$Proposal -or $Proposal.Length -gt 4096 -or $Task -cnotin 'mean','distance') { throw 'request size or task' }
    $text=[Text.UTF8Encoding]::new($false,$true).GetString($Proposal)
    if ($text -cmatch '[^\x09\x0a\x0d\x20-\x7e]') { throw 'request encoding' }
    $opt=[JsonDocumentOptions]::new()
    $opt.MaxDepth=3
    $doc=[JsonDocument]::Parse($text,$opt)
    try {
        $fields=[Collections.Generic.Dictionary[string,JsonElement]]::new([StringComparer]::Ordinal)
        foreach ($p in $doc.RootElement.EnumerateObject()) { $fields.Add($p.Name,$p.Value) }
        foreach ($k in 'task','return','records','reason') {
            if (!$fields.ContainsKey($k)) { throw 'missing key' }
        }
        if ($fields.Count -ne 4 -or !$fields['task'].GetString().Equals($Task,[StringComparison]::Ordinal) -or
            $fields['reason'].ValueKind -ne [JsonValueKind]::String -or
            $fields['reason'].GetString() -cmatch '[^\x20-\x7e]' -or $fields['reason'].GetString().Length -gt 1024 -or
            $fields['return'].GetRawText() -cnotmatch '\A([0-9]|1[0-4])\z') { throw 'field contract' }
        $n=$fields['records'].GetArrayLength()
        if ($n -lt 1 -or $n -gt 18) { throw 'record count' }
        $recipe=[byte[]]::new(256)
        ([byte[]]@(225,0,16,0,0,0,$n,(16*$fields['return'].GetInt32()+15))).CopyTo($recipe,0)
        $i=8
        foreach ($e in $fields['records'].EnumerateArray()) {
            $s=$e.GetString()
            if ($null -eq $s -or $s -cnotmatch '\A[0-9a-f]{16}\z') { throw 'record encoding' }
            $v=[Convert]::FromHexString($s)
            if ($v[0] -notin 1,5,16,17,21,22,23,25,33,34 -or
                ($v[0] -eq 33 -and $v[1]) -or ($v[0] -eq 34 -and $v[3])) { throw 'instruction policy' }
            $v.CopyTo($recipe,$i)
            $i+=8
        }
        return ,$recipe
    } finally { $doc.Dispose() }
}

function Invoke-EmperorProposal {
    param([byte[]]$Proposal,[string]$Task,[string]$Operands)
    if ($Operands -cnotmatch '\A[0-9a-f]{32}\z') { throw 'operands' }
    $recipe=ConvertTo-EmperorRecipe $Proposal $Task
    $root=Split-Path -Parent $PSScriptRoot
    $runner=Join-Path $root 'out/emperor.exe'
    $builder=Join-Path $root 'library/packer/reserved.emp'
    $lock=[File]::Open($builder,'Open','Read','Read')
    try {
        if ((Get-FileHash -InputStream $lock).Hash -ne '763120a25fe212aefc0cef710f003061930c4f64d35929118b6234c8d764fd87') {
            throw 'unexpected producer'
        }
        $line=& $runner $builder ([Convert]::ToHexString($recipe)) 15784 2>$null
        if ($LASTEXITCODE -ne 0) { throw 'producer trap' }
        $result=$line | ConvertFrom-Json
    } finally { $lock.Dispose() }
    $steps=$recipe[6]+1
    $len=16+8*$steps
    if ($result.status -ne 0 -or $result.value -cne [string]$len -or $result.bound -ne 15784 -or
        $result.size -ne 256 -or $result.steps -lt 1 -or $result.steps -gt 15784 -or
        $result.output -notmatch '\A[0-9a-fA-F]{512}\z') { throw 'producer refusal' }
    # Reconstruct every byte, including the required zero tail, for this plain-cell subset.
    $expected=[byte[]]::new(256)
    ([byte[]]@(167,67,82,26,1,0,0,0,$steps,0,16,0,0,0,0,0)).CopyTo($expected,0)
    [array]::Copy($recipe,8,$expected,16,$steps*8-8)
    $expected[$len-7]=$recipe[7] -shr 4
    if ($result.output -ine [Convert]::ToHexString($expected)) { throw 'image mismatch' }
    $image=[Convert]::FromHexString($result.output.Substring(0,2*$len))
    $path=[Path]::Combine([Path]::GetTempPath(),[guid]::NewGuid().ToString('N')+'.emp')
    $file=[File]::Open($path,'CreateNew','ReadWrite','Read')
    try {
        $file.Write($image,0,$image.Length)
        $file.Dispose()
        $file=[File]::Open($path,'Open','Read','Read')
        if ($file.Length -ne $len -or (Get-FileHash -InputStream $file).Hash -ine
            [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($image))) { throw 'stage mismatch' }
        $line=& $runner $path $Operands $steps 2>$null
        if ($LASTEXITCODE -ne 0) { throw 'program trap' }
        $r=$line | ConvertFrom-Json
    } finally { $file.Dispose(); [File]::Delete($path) }
    $data=[Convert]::FromHexString($Operands)
    $a=[bigint]::new([byte[]]$data[0..7],$true,$false)
    $b=[bigint]::new([byte[]]$data[8..15],$true,$false)
    $answer=if ($Task -ceq 'mean') { ($a+$b) -shr 1 } else { [bigint]::Abs($a-$b) }
    if ($r.status -ne 0 -or $r.offset -ne 4294967295L -or $r.size -ne 0 -or $r.bound -ne 0 -or
        $r.output -cne '' -or $r.steps -ne $steps -or $r.value -cne [string]$answer) { throw 'postcondition' }
    [ordered]@{task=$Task;input=$Operands;value=$r.value;steps=$steps;producer_steps=$result.steps;
               image_sha256=[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($image)).ToLowerInvariant()}
}
