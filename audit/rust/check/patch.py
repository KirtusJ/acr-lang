"""Derive and verify the proposed source and patch.

  python audit/rust/check/patch.py           verify lib.rs and decode.patch
  python audit/rust/check/patch.py --write   regenerate both from reference/lib.rs

The proposed file must equal the historical file with exactly the decode
routine replaced, and decode.patch must be the unified diff between them.
"""
import difflib
import sys

from common import HISTORICAL, PROPOSED, source_text, digest

PATCH = PROPOSED.with_name("decode.patch")


def expected():
    old = HISTORICAL.read_text(encoding="utf8")
    new = source_text("proposed")
    diff = "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                        "a/reference/lib.rs", "b/reference/lib.rs", n=3))
    return old, new, diff


def main():
    old, new, diff = expected()
    if sys.argv[1:] == ["--write"]:
        PROPOSED.write_text(new, encoding="utf8", newline="\n")
        PATCH.write_text(diff, encoding="utf8", newline="\n")
    if PROPOSED.read_text(encoding="utf8") != new or PATCH.read_text(encoding="utf8") != diff:
        raise SystemExit("lib.rs or decode.patch is not the derived text")
    changed = [l for l in diff.splitlines() if l[:1] in "+-" and l[:3] not in ("+++", "---")]
    print("historical", digest(old.encode()))
    print("proposed  ", digest(new.encode()))
    print("patch     ", digest(diff.encode()), f"{len(changed)} changed lines, one hunk"
          if diff.count("\n@@") + diff.startswith("@@") == 1 else "unexpected hunks")
    for attr in ("#![no_std]", "#![forbid(unsafe_code)]"):
        if attr not in new:
            raise SystemExit("crate attribute lost")


if __name__ == "__main__":
    main()
