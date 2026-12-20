#requires -Version 7.2
using namespace System.Security.Cryptography
param([string]$Checkpoint,[string]$Index)
$ErrorActionPreference='Stop'
Import-Module (Join-Path $PSScriptRoot '../cryptography/Emperor.psm1') -Force
function Confirm-Denied([hashtable]$Change) {
    $opts=$valid.Clone()
    foreach ($k in $Change.Keys) { $opts[$k]=$Change[$k] }
    $published=@()
    try { Read-EmperorArtifact @opts | ForEach-Object { $published+=$_ } }
    catch {
        if ($published.Count) { throw 'Unexpected output' }
        return
    }
    throw 'Accepted invalid artifact'
}
function Get-PointBytes($Signer) {
    $q=$Signer.ExportParameters($false).Q
    return ,([byte[]](@(4)+$q.X+$q.Y))
}
# Test-only ephemeral signing. The verification library contains no signing key.
$signer=[ECDsa]::Create([ECCurve+NamedCurves]::nistP256)
$wrong=[ECDsa]::Create([ECCurve+NamedCurves]::nistP256)
$other=[ECDsa]::Create([ECCurve+NamedCurves]::nistP384)
try {
    $cases=@(@('image',1,(Join-Path $PSScriptRoot '../mathematics/dot32.emp')),
             @('recipe',2,(Join-Path $PSScriptRoot '../library/packer/recipes/ctz64.req')))
    if ($Checkpoint) { $cases+=,@('weights',3,$Checkpoint) }
    if ($Index) { $cases+=,@('training-index',4,$Index) }
    foreach ($case in $cases) {
        $purpose,$tag,$path=$case
        $raw=[IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $path).Path)
        $len=$raw.Length
        # Independent byte encoder, using hexadecimal length in network order.
        $frame=[Convert]::FromHexString('456d7065726f72417274696661637401'+$tag.ToString('x2')+$len.ToString('x16')+
            (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash)
        $sig=$signer.SignData($frame,[HashAlgorithmName]::SHA256,[DSASignatureFormat]::IeeeP1363FixedFieldConcatenation)
        $valid=@{Artifact=$raw;Purpose=$purpose;ExpectedLength=$len;PublicKey=(Get-PointBytes $signer);Signature=$sig}
        $receipt=Read-EmperorArtifact @valid
        if ($receipt.Sha256 -ne (Get-FileHash -LiteralPath $path).Hash -or $receipt.Bytes.Length -ne $len) { throw 'digest' }
        $raw[0]=$raw[0] -bxor 1
        if ($receipt.Bytes[0] -eq $raw[0]) { throw 'alias' }
        Confirm-Denied @{}
        $raw[0]=$raw[0] -bxor 1
        Confirm-Denied @{ExpectedLength=$len+1}
        Confirm-Denied @{Artifact=[byte[]]$raw[0..14];ExpectedLength=15}
        Confirm-Denied @{Purpose=$(if ($purpose -ceq 'image') {'recipe'} else {'image'})}
        Confirm-Denied @{Purpose='Image'}
        Confirm-Denied @{PublicKey=(Get-PointBytes $wrong)}
        Confirm-Denied @{PublicKey=(Get-PointBytes $other)}
        Confirm-Denied @{Signature=$signer.SignData($frame,[HashAlgorithmName]::SHA256,[DSASignatureFormat]::Rfc3279DerSequence)}
        $sig[0]=$sig[0] -bxor 1
        Confirm-Denied @{}
        "$purpose $len bytes, one success and nine refusals"
    }
} finally { $signer.Dispose(); $wrong.Dispose(); $other.Dispose() }
