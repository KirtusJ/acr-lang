"""Differential admission with iced-x86 and a Capstone boundary cross-check.

Windows x64 after native/x64/build.cmd. Candidate functions remain data.
The oracle uses the published entry and exit templates, with an independent
decoder and register data flow for the variable body.
"""
import _ctypes
import ctypes as ct
import os
from pathlib import Path
import subprocess
import tempfile

import capstone as cs
from iced_x86 import Code as K, Decoder, OpKind, Register as R
from x64_check import EXITS, ROOT
from x64_shared_check import PREFIX, EXITS as CAS

DIS = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
CONDITIONS = ("B", "AE", "E", "NE", "BE", "A")
SELECT = {getattr(K, "CMOV"+cc+"_R64_RM64") for cc in CONDITIONS}
BRANCH = {getattr(K, "J"+cc+"_REL8_64") for cc in CONDITIONS}
LOGIC = {K.AND_RM64_R64, K.OR_RM64_R64, K.XOR_RM64_R64}
ARITH = {K.ADD_RM64_R64, K.SUB_RM64_R64}
PAIR = LOGIC | ARITH | {K.MOV_RM64_R64, K.CMP_RM64_R64}


def oracle(raw, shared):
    prefix, tail = (PREFIX, CAS) if shared else (b"", EXITS)
    if len(raw) > 128 or not raw.startswith(prefix) or not raw.endswith(tail):
        return False
    body = raw[len(prefix):-len(tail)]
    ready = {R.RCX, R.RDX, R.R8}
    writable = ready | {R.RAX, R.R10}
    (ready if shared else writable).add(R.R11)
    stream = iter(Decoder(64, body, ip=len(prefix)))
    for op in stream:
        dst = op.op0_register
        if op.code == K.MOV_R64_IMM64:
            if op.len != 10 or raw[op.ip] not in (0x48, 0x49) or dst not in writable:
                return False
            ready.add(dst)
            continue
        if (op.code not in PAIR or op.len != 3 or op.op0_kind != OpKind.REGISTER or
                op.op1_register not in ready or raw[op.ip] not in (0x48, 0x49, 0x4c, 0x4d)):
            return False
        if dst not in writable and op.code != K.CMP_RM64_R64:
            return False
        if op.code == K.MOV_RM64_R64:
            ready.add(dst)
            continue
        if dst not in ready:
            return False
        if op.code in LOGIC:
            continue
        pair = next(stream, None)
        if pair is None:
            return False
        if op.code in ARITH:
            if pair.code != K.JB_REL8_64 or pair.len != 2 or pair.near_branch_target != len(raw)-12:
                return False
        elif pair.code in BRANCH:
            if pair.len != 2 or pair.near_branch_target != len(raw)-6:
                return False
        elif (pair.code not in SELECT or pair.len != 4 or pair.op0_register not in ready or
              pair.op0_register not in writable or pair.op1_register not in ready or
              raw[pair.ip] not in (0x48, 0x49, 0x4c, 0x4d)):
            return False
    return R.RAX in ready


def cross_decode(raw):
    a = [(i.ip, i.len) for i in Decoder(64, raw) if not i.is_invalid]
    b = [(addr, size) for addr, size, _, _ in DIS.disasm_lite(raw, 0)]
    if a != b or sum(n for _, n in b) != len(raw):
        raise AssertionError(("decode", raw.hex(), a, b))


def sweep(check, name, raw, shared):
    def evaluate(data):
        answer = check(data, len(data))
        valid = oracle(data, shared)
        if answer != int(not valid):
            raise AssertionError((name, data.hex(), answer, valid))
        if valid:
            cross_decode(data)
        return int(valid)

    if not evaluate(raw):
        raise AssertionError(("bad seed", name))
    accepted = 0
    for i, old in enumerate(raw):
        for byte in range(256):
            if byte != old:
                accepted += evaluate(raw[:i]+bytes([byte])+raw[i+1:])
    total = len(raw)*255
    print(name, total, "substitutions,", accepted, "accepted,", total-accepted, "rejected")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/"both.dll"
        subprocess.run([os.getenv("LLD", "lld"), "-flavor", "link", "/dll", "/noentry",
                        "/nodefaultlib", "/machine:x64", "/export:emx_check",
                        "/export:emx_check_shared", f"/out:{path}", "out/emx-check.obj"],
                       cwd=ROOT, check=True)
        dll = ct.WinDLL(str(path))
        try:
            for shared, cases in ((False, ("credit", "reserve", "sum")), (True, ("claim",))):
                check = dll.emx_check_shared if shared else dll.emx_check
                check.argtypes, check.restype = (ct.c_char_p, ct.c_uint32), ct.c_uint32
                for name in cases:
                    raw = (ROOT/"native/x64/examples"/(name+".bin")).read_bytes()
                    sweep(check, name, raw, shared)
                if shared:
                    # Maximum body. Also exercise all read-only R11 forms, CMOV,
                    # and immediate bytes which resemble an instruction prefix.
                    load = bytes.fromhex("4c89d8")
                    sweep(check, "limit", PREFIX + load*30 + bytes.fromhex("4801c87212") + CAS, True)
                    body = bytes.fromhex("49ba4d8b19f04d0fb119 4c89d8 4d39d3 490f47c3 4c21d0 4831c8 4809d0")
                    sweep(check, "select", PREFIX + body + CAS, True)
        finally:
            _ctypes.FreeLibrary(dll._handle)


if __name__ == "__main__":
    main()
