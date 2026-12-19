"""Check checkout-local paths in Markdown documents. No requests to remote sites."""
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def inspect(p):
    total=0
    text=p.read_text(encoding="utf8")
    text=re.sub(r"^```[^\n]*\n.*?^```[ \t]*$", "", text, flags=re.S|re.M)
    text=re.sub(r"`[^`\n]*`","",text)
    targets=re.findall(r"\]\(([^ )\n]+)\)|(?:src|srcset|href)=\"([^\"\n]+)\"",text)
    for md,html in targets:
        target=md or html
        if target.startswith("https://"):
            continue
        path,_,fragment=target.partition("#")
        file=(p.parent/path).resolve() if path else p
        if not file.is_relative_to(ROOT) or not file.exists():
            raise ValueError(p.relative_to(ROOT),target)
        # A case-insensitive checkout must keep links usable on other hosts.
        logical=p.parent
        for part in Path(path).parts:
            if part=="..":
                logical=logical.parent
            else:
                if part not in {x.name for x in logical.iterdir()}:
                    raise ValueError("case",p,target,part)
                logical=logical/part
        if fragment and file.suffix==".md":
            heads=re.findall(r"^#+ (.*)$",file.read_text(encoding="utf8"),re.M)
            if fragment not in [re.sub(r"[^\w -]","",h).lower().replace(" ","-") for h in heads]:
                raise ValueError("heading",p,target)
        total+=1
    return total


def main():
    paths=[*ROOT.glob("*.md")]
    for folder in sorted(ROOT.iterdir()):
        if folder.is_dir() and not folder.name.startswith(".") and folder.name not in ("out","target"):
            paths.extend(p for p in folder.rglob("*.md") if "target" not in p.parts)
    n=sum(inspect(p) for p in paths)
    if len(paths)<12 or n<50:
        raise ValueError("insufficient documentation")
    print(len(paths),"Markdown files,",n,"local links")


if __name__=="__main__":
    main()
