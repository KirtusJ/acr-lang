"""Create a portable snapshot from the repo or unpacked standalone folder."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from hashlib import sha256
import os
os.chdir(Path(__file__).resolve().parent)
engine=Path('engine')
if not engine.is_dir():
    engine=Path('../../engine')
with ZipFile('Rook-Scientific.zip','w',ZIP_DEFLATED) as archive:
    for line in Path('SHA256SUMS').read_text().splitlines():
        digest,name=line.split('  ',1)
        blob=Path(name).read_bytes()
        if sha256(blob).hexdigest()!=digest:
            raise ValueError('changed file: '+name)
        archive.writestr(name,blob)
    archive.write('SHA256SUMS')
    for line in Path('evidence/report.txt').read_text().splitlines():
        if '  engine/' in line:
            digest,name=line.split('  ',1)
            blob=(engine/Path(name).name).read_bytes()
            if sha256(blob).hexdigest()!=digest:
                raise ValueError('assembly differs from tested revision: '+name)
            archive.writestr(name,blob)
