#requires -Version 7.2
# Supply exact.emp from the pinned RC-02 tree. Do not fetch or build a second calculator.
param([Parameter(Mandatory)][string]$Image)
$ErrorActionPreference='Stop'
$src=(Get-Item -LiteralPath $Image).FullName
$handle=[IO.File]::Open($src,'Open','Read','Read')
try {
    if ((Get-FileHash -InputStream $handle).Hash -ne '33918de9fdb5c9ce5af49e9aeb425b36da37626b3ee91f226ef5cdddec6dfcd2') {
        throw 'Expected pinned Rook Scientific exact.emp'
    }
    $runner=Join-Path $PSScriptRoot '../out/emperor.exe'
    foreach ($i in 0,1) {
        $raw=& $runner $src ("0"+($i+5)+"30000000000000001200000000000000") 1544
        if ($LASTEXITCODE) { throw 'integer program' }
        $msg=$raw | ConvertFrom-Json
        $goal=@('6','144')[$i]
        if ($msg.value -cne $goal -or $msg.status -ne 0 -or $msg.size -ne 20 -or
            [Text.Encoding]::ASCII.GetString([Convert]::FromHexString($msg.output)) -cne $goal.PadLeft(20,'0')) {
            throw 'scalar or digit disagreement'
        }
    }
    $raw=& $runner $src 06ffffffffffffffff0200000000000000 1544
    $code=$LASTEXITCODE
    $msg=$raw | ConvertFrom-Json
    if ($code -ne 1 -or $msg.status -ne 33 -or $msg.output -cne '' -or $msg.size -ne 0) { throw 'overflow' }
    'GCD, LCM, overflow passed'
} finally { $handle.Dispose() }
