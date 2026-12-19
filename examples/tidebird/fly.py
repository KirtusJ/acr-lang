"""Play directly against the native VM. Supply an island number or a chart path."""
import sys
from pathlib import Path
from charts import CHARTS, HERE, Engine, pack


def run(rows):
    data, start = pack(rows)
    image = (HERE / 'tidebird.acr').read_bytes()
    engine = Engine(extended=True)

    def entry(page, state):
        record = engine.run(image, data + bytes([page]))
        if record[:4] != bytes(4):
            raise RuntimeError(record[:32].hex())
        return record[32 + state]

    def square(state):
        return chr(64+state%11) + str(state%121//11)

    par = entry(0, start)
    if not par:
        raise ValueError('This launch cannot reach the beacon.')
    print(f'Fly to {square(data[121])}. Par {par-1}. Commands: n e s w . (wait), h (hint), u (undo), q.')
    path = [start]
    while path[-1] % 121 != data[121]:
        s = path[-1]
        moves = {key: entry(i, s) for i, key in enumerate('nesw.', 1)}
        tide = 'high' if s < 121 else 'low'
        options = ' '.join(key for key, target in moves.items() if target)
        try:
            action = input(f'{square(s)} • next {tide} • turn {len(path)} [{options}] > ').strip().lower()
        except EOFError:
            return
        if action == 'q':
            return
        if action == 'u':
            if len(path) > 1:
                path.pop()
        elif action == 'h':
            hint = entry(6, s)
            print('Hint:', next(k for k, v in moves.items() if v == hint))
        elif moves.get(action):
            path.append(moves[action])
        else:
            print('No turn spent.')
    print(f'Keeper rescued in {len(path)-1} turns. Par {par-1}.')


if __name__ == '__main__':
    arg = sys.argv[1] if len(sys.argv) > 1 else '1'
    if arg in map(str, range(1, len(CHARTS)+1)):
        run(CHARTS[int(arg)-1][2])
    else:
        run(Path(arg).read_text(encoding='utf8').splitlines())
