#requires -Version 7.2
using namespace System.Security.Cryptography
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'

function Get-EmperorStatement {
    param([byte[]]$Digest,[string]$Purpose,[uint64]$Length)
    $names=[string[]]@('image','recipe','weights','training-index')
    $id=[array]::IndexOf($names,$Purpose)
    if ($id -lt 0 -or $Digest.Length -ne 32) { throw 'Unrecognized artifact contract' }
    $n=[BitConverter]::GetBytes($Length)
    if ([BitConverter]::IsLittleEndian) { [array]::Reverse($n) }
    return ,([byte[]]([Text.Encoding]::ASCII.GetBytes("EmperorArtifact")+1+($id+1)+$n+$Digest))
}

function Read-EmperorArtifact {
    # Caller supplies all policy fields. PublicKey is the trusted SEC1 uncompressed point.
    [CmdletBinding()]
    param([Parameter(Mandatory)][byte[]]$Artifact,
          [Parameter(Mandatory)][string]$Purpose,
          [Parameter(Mandatory)][uint64]$ExpectedLength,
          [Parameter(Mandatory)][byte[]]$PublicKey,
          [Parameter(Mandatory)][byte[]]$Signature)
    if (!$ExpectedLength -or $ExpectedLength -gt 67108864 -or $ExpectedLength -ne $Artifact.LongLength) {
        throw 'Artifact length'
    }
    if ($PublicKey.Length -ne 65 -or $PublicKey[0] -ne 4) { throw 'Public key encoding' }
    if ($Signature.Length -ne 64) { throw 'Signature encoding' }
    $bytes=$Artifact.Clone()
    $digest=[SHA256]::HashData($bytes)
    $message=Get-EmperorStatement $digest $Purpose $ExpectedLength
    $point=[ECPoint]::new()
    $point.X=[byte[]]$PublicKey[1..32]
    $point.Y=[byte[]]$PublicKey[33..64]
    $params=[ECParameters]::new()
    $params.Curve=[ECCurve+NamedCurves]::nistP256
    $params.Q=$point
    $engine=[ECDsa]::Create()
    try {
        $engine.ImportParameters($params)
        if (!$engine.VerifyData($message,$Signature,[HashAlgorithmName]::SHA256,
                                [DSASignatureFormat]::IeeeP1363FixedFieldConcatenation)) {
            throw 'Signature rejected'
        }
        [pscustomobject]@{Purpose=$Purpose;Sha256=[Convert]::ToHexString($digest).ToLowerInvariant();Bytes=$bytes}
    } finally { $engine.Dispose() }
}

Export-ModuleMember -Function Read-EmperorArtifact
