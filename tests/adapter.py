"""Host API misuse checks. These exceptions are outside the machine ABI."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import model
import blocks
from native import Engine


def main():
    class Buffer(bytes):
        pass

    count = 0
    image = (ROOT/'examples/answer.emp').read_bytes()

    def rejected(fn, *args):
        nonlocal count
        try:
            fn(*args)
        except ValueError:
            count += 1
            return
        raise ValueError("unexpected acceptance", fn)

    for decoder in [model.decode, blocks.decode]:
        for buf in [None, [], bytearray(image), memoryview(image), Buffer(image)]:
            rejected(decoder, buf)
    for run in [model.run, blocks.run, Engine().run, Engine(True).run, Engine(compact=True).run]:
        for buf in [None, [], bytearray(image), memoryview(image), Buffer(image)]:
            rejected(run, buf)
            rejected(run, image, buf)
        for n in [False, True, -1, 1<<32, 0.0, None]:
            rejected(run, image, b"", n)
    if count != 90:
        raise ValueError("missing test")
    print("Host argument rejections", count)


if __name__ == '__main__':
    main()
