"""Assemble kernel.S in each configuration to a flat binary. No linker needed:
the object must have no relocations against .text."""
import json, os, subprocess, sys
from elftools.elf.elffile import ELFFile

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIGS = {
    # name: (MASK, FUEL, FASTV, SKIPVAL)
    "k0_trust_count":    (0, 0, 0, 0),   # ordinary baseline
    "k1_mask_limit":     (1, 1, 0, 0),   # proposed variant
    "k2_mask_sentinel":  (1, 2, 0, 0),
    "k3_trust_sentinel": (0, 2, 0, 0),
    "k4_trust_count_fv": (0, 0, 1, 0),   # baseline executor, mask validator
    "k5_mask_sent_fv":   (1, 2, 1, 0),   # both changes
    "k6_mask_limit_fv":  (1, 1, 1, 0),   # no image mutation, mask validator
    # fault injection builds, validator removed
    "f0_trust_count":    (0, 0, 0, 1),
    "f1_mask_limit":     (1, 1, 0, 1),
    "f2_mask_sentinel":  (1, 2, 0, 1),
    "f3_trust_sentinel": (0, 2, 0, 1),
}


def build(name, out=None):
    mask, fuel, fastv, skip = CONFIGS[name]
    out = out or os.path.join(HERE, "bin")
    os.makedirs(out, exist_ok=True)
    obj = os.path.join(out, name + ".o")
    subprocess.run(["clang", "--target=x86_64-unknown-none-elf", "-c",
                    "-x", "assembler-with-cpp",
                    f"-DMASK={mask}", f"-DFUEL={fuel}", f"-DFASTV={fastv}",
                    f"-DSKIPVAL={skip}", os.path.join(HERE, "kernel.S"),
                    "-o", obj], check=True)
    with open(obj, "rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec.name.startswith(".rel") and sec.num_relocations():
                raise SystemExit(f"{name}: unexpected relocations in {sec.name}")
        text = elf.get_section_by_name(".text").data()
        sym = {s.name: s["st_value"] for s in
               elf.get_section_by_name(".symtab").iter_symbols() if s.name}
    assert sym["acr_entry"] == 0
    info = {"bytes": len(text), "code": sym["code_end"],
            "jtab": sym["jtab_end"] - sym["jtab"],
            "vtab": (sym["vtab_end"] - sym["vtab"]) if "vtab" in sym else 0,
            "sym": sym}
    with open(os.path.join(out, name + ".bin"), "wb") as f:
        f.write(text)
    with open(os.path.join(out, name + ".json"), "w") as f:
        json.dump(info, f, indent=1, sort_keys=True)
    os.remove(obj)
    return info


if __name__ == "__main__":
    for n in (sys.argv[1:] or CONFIGS):
        i = build(n)
        print(f"{n:20s} total {i['bytes']:5d}  code {i['code']:4d}  "
              f"jtab {i['jtab']:4d}  vtab {i['vtab']:4d}")
