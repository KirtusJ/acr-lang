"""Package one supplied image unchanged. No reference machine on the execution path."""
import argparse
import json
from pathlib import Path
import re
import struct
from guest import OUT, need, digest, link, boot

TAG = "EMP1 "


def pack(rows):
    need(1 <= len(rows) <= 64, "batch limit")
    buf = bytearray()
    for data,budget in rows:
        need(type(data) is bytes and len(data) <= 256, "input")
        need(type(budget) is int and 0 <= budget < 2**32, "budget field")
        buf.extend(struct.pack("<II",len(data),budget)+data)
    return bytes(buf)


def unpack(stream):
    result = []
    i = 0
    while i < len(stream):
        need(i+8 <= len(stream) and len(result) < 64, "missing header or oversize batch")
        n,b = struct.unpack_from("<II",stream,i)
        i += 8
        need(n <= 256 and i+n <= len(stream), "truncated or oversized row")
        result.append((stream[i:i+n],b))
        i += n
    need(len(result) > 0, "empty stream")
    return result


def decode(line):
    need(re.fullmatch(TAG+"[0-9a-f]{576}",line) is not None,"malformed response")
    return bytes.fromhex(line[len(TAG):])


def package(image, stream, name, work=None):
    need(re.fullmatch("[a-z][a-z0-9_]{0,30}",name) is not None, "label")
    need(type(image) is bytes and 0 < len(image) <= 8208, "image length")
    rows = unpack(stream)
    flat = OUT/"compact.bin"
    img = OUT/"application.emp"
    inp = OUT/"input.stream"
    img.write_bytes(image)
    inp.write_bytes(stream)
    elf = link("run_"+name,"pcpos/run.s",flat)
    need(image+stream in elf.read_bytes(), "linked data")
    result = dict(elf=digest(elf), engine=digest(flat), image=digest(img),
                  stream=digest(inp), count=len(rows))
    if work is not None:
        result.update(boot(work.resolve(),elf,label=TAG,capture=len(rows)))
        for line in result["responses"]:
            decode(line)
        (OUT/(elf.stem+".json")).write_bytes((json.dumps(result,indent=2)+"\n").encode())
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    parser.add_argument("stream", type=Path)
    parser.add_argument("--work",type=Path)
    args = parser.parse_args()
    need(args.image.stat().st_size <= 8208 and args.stream.stat().st_size <= 64*264, "file size")
    print(json.dumps(package(args.image.read_bytes(),args.stream.read_bytes(),"user",args.work)))
