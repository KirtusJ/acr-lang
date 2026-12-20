"""Host-side chart packing and native extraction. All seven pages come from ACR."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
from native import Engine

# S launch, B beacon, o sandbar, l low, h high, . sea.
CHARTS = [
    ('First light', 'Follow the stepping stones. The beacon is northeast.', [
        '.........',
        '......oB.',
        '......h..',
        '..ooool..',
        '..oo..h..',
        '..l...o..',
        '.So......',
        '.........',
        '.........']),
    ('The long minute', 'Wait on sand to change the tide beneath your next step.', [
        '.........',
        '.........',
        '.....ooB.',
        '.....l...',
        '..oolh...',
        '..h..o...',
        '..l..ho..',
        '..S......',
        '.........']),
    ('Twin channels', 'A shortcut can cost a turn. Count the waits.', [
        '....B....',
        '..olohol.',
        '..h....h.',
        '.oololoo.',
        '.h..h..l.',
        '.l.ool.o.',
        '.ool.loo.',
        '...h.h...',
        '...oSo...']),
    ('The rookery', 'Both colors of water can carry you. Read the next tide.', [
        'Sohol..oo',
        'o...h..lh',
        'l.oolo.hl',
        'h.h..l.oo',
        'ool.ohol.',
        '..h.o..h.',
        '.ol.l.hoo',
        '.h..h.l.h',
        '.oolo.oBo']),
    ('Last lantern', 'One last crossing. Bring the light home.', [
        'oolholooB',
        'h....h..l',
        'l.oolol.o',
        'o.h...h.h',
        'h.loolo.o',
        'l...h...l',
        'ooh.lohol',
        '..l.....h',
        'Soolholoo'])
]


def pack(rows):
    board = ''.join(rows)
    if len(rows) != 9 or any(len(row) != 9 for row in rows):
        raise ValueError('chart must be 9 by 9')
    if board.count('B') != 1 or board.count('S') != 1:
        raise ValueError('need one launch and one beacon')
    padded = '.' * 11 + ''.join('.' + row + '.' for row in rows) + '.' * 11
    return bytes({'.': 0, 'l': 1, 'h': 2, 'o': 3, 'B': 3, 'S': 3}[x]
                 for x in padded) + bytes([padded.index('B')]), padded.index('S')


def charts():
    engine = Engine(extended=True)
    image = (HERE / 'tidebird.acr').read_bytes()
    levels = []
    for name, note, rows in CHARTS:
        data, start = pack(rows)
        pages = []
        for n in range(7):
            result = engine.run(image, data + bytes([n]))
            if result[:4] != bytes(4) or int.from_bytes(result[12:16], 'little') != 242:
                raise ValueError(name, result[:32].hex())
            pages.append(result[32:274].hex())
        if not bytes.fromhex(pages[0])[start]:
            raise ValueError('unreachable launch', name)
        levels.append(dict(name=name, note=note, board=list(data[:121]), goal=data[121],
                           start=start, pages=pages))
    return levels


def export():
    template = (HERE / 'shell.html.in').read_text(encoding='utf8')
    return template.replace('/*PAGES*/', json.dumps(charts(), separators=(',', ':')))


if __name__ == '__main__':
    (HERE / 'Tidebird.html').write_bytes(export().encode('utf8'))
