# Emperor Cryptography

This first interface verifies an artifact before a caller uses it. The [PowerShell module](Emperor.psm1) delegates to the host's [.NET SHA-256](https://learn.microsoft.com/en-us/dotnet/api/system.security.cryptography.sha256.hashdata) and [ECDSA verification](https://learn.microsoft.com/en-us/dotnet/api/system.security.cryptography.ecdsa.verifydata) implementations. Emperor Core has no new instructions. No secret keys enter Emperor programs. This is a host adapter. It has no bare-metal implementation or certification.

## Contract

Import the module into a trusted PowerShell 7.2+ application. The caller must provision the purpose, exact length and trusted public key independently of the submitted bytes. The key is the uncompressed 65-byte P-256 point (04 followed by two 32-byte big-endian coordinates). The signature is exactly 64 bytes in [.NET fixed-field P1363 format](https://learn.microsoft.com/en-us/dotnet/api/system.security.cryptography.dsasignatureformat). The algorithm is ECDSA with SHA-256 over the following fixed statement, in order.

| Bytes | Value |
|---:|---|
| 15 | ASCII EmperorArtifact |
| 1 | Version 1 |
| 1 | Purpose. 1 image, 2 recipe, 3 weights, 4 training-index |
| 8 | Unsigned big-endian artifact length from 1 to 67,108,864 |
| 32 | SHA-256 digest of the raw bytes |

~~~powershell
Import-Module ./cryptography/Emperor.psm1
$verified = Read-EmperorArtifact -Artifact $data -Purpose image -ExpectedLength 1168 -PublicKey $trustedPoint -Signature $signature
~~~

Treat any exception as rejection. On success consume the returned Bytes snapshot directly and keep it immutable. Do not reopen the original path. Bound untrusted reads **before** allocating input buffers. The header convention is specific to this adapter. Algorithm references are [FIPS 180-4](https://csrc.nist.gov/pubs/fips/180-4/upd1/final) and [FIPS 186-5](https://csrc.nist.gov/pubs/fips/186-5/final).

## Verification limits

Run `./tests/artifacts.ps1` from the root. Optional `-Checkpoint` and `-Index` supply local test artifacts. The test generates transient keys, independently encodes the statement and exercises wrong key, curve, purpose, encoding, length, signature, content and truncation cases. These fixtures are not release signatures. The public key pin and its rotation are the caller's responsibility. The wrapper has no freshness, revocation, rollback, confidentiality or code-correctness guarantee. A full distribution policy additionally needs trusted metadata and version checks such as those in [The Update Framework](https://theupdateframework.github.io/specification/latest/). Never infer permission to train from a signature.
