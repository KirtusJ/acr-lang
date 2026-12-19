"""B3 guest consistency. The shared fixture bytes are frozen in B1."""
import argparse
from receipt1 import ROOT, check

B3 = ROOT / "evidence/b3"
LABEL3 = "AL3 GCD8 SORTBITS PAIRS "
FILES3 = {"engine":"compact.bin","elf":"trial3.elf","suite":"../b1/suite1.bin"}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--rebuilt", action="store_true")
    p.add_argument("--live", action="store_true")
    args = p.parse_args()
    check(args, "B3", B3, FILES3, "trial3", LABEL3, 2325, {**FILES3, "suite":"suite1.bin"})
