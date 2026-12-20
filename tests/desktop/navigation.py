"""Rebuild the seven leaves and check DLL/catalog admission in fresh processes."""
from hashlib import sha256
from pathlib import Path
from shutil import copyfile, copytree
from subprocess import run
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[2]
dist, emx = root / "out/Folio", root / "out/emx.exe"
src = root / "apps/folio/native"
names = "admit fit next page prev zoomin zoomout".split()


def check(condition, message):
    if not condition:
        raise ValueError(message)


def invoke(*cmd, fail=False):
    p = run(cmd, capture_output=True, timeout=45)
    if fail:
        check(p.returncode != 0 and b"Cannot verify or load folio-nav.dll" in p.stderr,
              (p.returncode, p.stderr[:500]))
    else:
        check(p.returncode == 0, (p.returncode, p.stderr[:500]))
    return p.stdout


with TemporaryDirectory() as td:
    work = Path(td)
    args = []
    for name in names:
        new = work / (name + ".bin")
        invoke(emx, "--raw", src / (name + ".emx"), new)
        check(new.read_bytes() == (src / new.name).read_bytes(), name)
        args.extend((name, new))
    packed = work / "rebuilt.dll"
    invoke(emx, "pack", packed, *args)
    invoke(emx, "verify", packed)
    lib = work / "folio-nav.dll"
    original = (dist / lib.name).read_bytes()
    check(packed.read_bytes() == original, "DLL rebuild")
    app = work / "app"
    copytree(dist / "app", app)
    exe = work / "NavigationTests.exe"
    for path in (exe, work / "emperor.dll", work / "pdfium.dll"):
        copyfile(dist / path.name, path)
    invoke(exe, fail=True)
    for offset in (880, 1024, 1024 + 6 * 128):
        data = bytearray(original)
        data[offset] ^= 1
        lib.write_bytes(data)
        invoke(exe, fail=True)
    catalog = app / "application.json"
    variant = catalog.read_bytes() + b"\n"
    catalog.write_bytes(variant)
    (app / "application.sha256").write_text(sha256(variant).hexdigest(), encoding="ascii")
    # Same meanings and action names, different bytes. A damaged native DLL
    # must not affect a catalog that never acquired the accelerator.
    check(b"Alternate catalog used Core" in invoke(exe, "--alternate"), "wrong admission")
    print("7 streams and DLL identical, 4 refusals, alternate GUI catalog used Core")
