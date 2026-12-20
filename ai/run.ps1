#requires -Version 7.2
# Invoke as a separate process. Trust only these launch arguments and the local build.
param([Parameter(Mandatory)][string]$Submission,
      [Parameter(Mandatory)][string]$Task,
      [Parameter(Mandatory)][string]$Operands)
$ErrorActionPreference='Stop'
try {
    . (Join-Path $PSScriptRoot 'proposal.ps1')
    $stream=[IO.File]::Open((Get-Item -LiteralPath $Submission).FullName,'Open','Read','Read')
    try {
        if ($stream.Length -lt 1 -or $stream.Length -gt 4096) { throw 'size' }
        $reader=[IO.BinaryReader]::new($stream)
        $data=$reader.ReadBytes([int]$stream.Length)
        if ($data.Length -ne $stream.Length) { throw 'short read' }
    } finally { $stream.Dispose() }
    $answer=Invoke-EmperorProposal $data $Task $Operands
    $answer | ConvertTo-Json -Compress
} catch {
    '{"error":"rejected"}'
    exit 1
}
