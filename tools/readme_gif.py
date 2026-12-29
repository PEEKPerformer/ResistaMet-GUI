"""Cut the frames of desktop/e2e/docs/demo.spec.ts into the README's moving picture.

    DEMO_FRAMES=/tmp/light npx playwright test -c playwright.docs.config.ts demo.spec.ts   (in desktop/)
    python tools/readme_gif.py /tmp/light docs/screenshots/readme_four_point

Writes NAME.gif, NAME_phone.gif (the film alone) and NAME.png (the last frame,
for those who asked for less motion). Needs Pillow and gifsicle.
"""
import subprocess
import sys
from collections import Counter
from pathlib import Path

from PIL import Image, ImageChops

WIDTH, PHONE_WIDTH = 1500, 780
#: How long each part lasts, in ms: the first spot in full, the others shorter.
FIRST_RUN, RUN, RESULT, START, END = 2800, 1000, 950, 1500, 3500
STEP = 100


def running(frame: Image.Image) -> bool:
    """The Stop button is filled with red while a run is on."""
    w, h = frame.size
    r, g, _b = frame.getpixel((round(w * 0.905), round(h * 0.045)))
    return r > 150 and g < 90


def cut(frames, on):
    """(frame, ms) for the loop: the result, then the five spots."""
    starts = [i for i in range(1, len(on)) if on[i] and not on[i - 1]]
    ends = [i for i in range(1, len(on)) if not on[i] and on[i - 1]]
    shown = [(len(frames) - 1, START), (0, 500)]
    for k, (a, b) in enumerate(zip(starts, ends)):
        length = FIRST_RUN if k == 0 else RUN
        last = b - 2                       # the very last one of a run is half drawn
        n = length // STEP
        shown += [(a + round((last - a) * j / (n - 1)), STEP) for j in range(n)]
        if k < len(starts) - 1:
            shown.append((starts[k + 1] - 2, RESULT))
    return shown + [(len(frames) - 1, END)]


def palette(images) -> Image.Image:
    """One for all: what is most of the picture, then every colour that is a colour."""
    count = Counter()
    for image in images:
        count.update(dict((c, n) for n, c in image.getcolors(1 << 24)))
    chosen = []

    def far(c, gap):
        return all(sum((x - y) ** 2 for x, y in zip(c, d)) > gap * gap for d in chosen)
    common = [c for c, _n in count.most_common(6000)]
    for colours, gap in ((common[:40], 6), ([(g, g, g) for g in range(0, 256, 12)], 6),
                         *(([c for c in common if max(c) - min(c) >= 24], gap)
                           for gap in (40, 28, 20, 14, 10, 7))):
        for c in colours:
            if len(chosen) < 255 and far(c, gap):
                chosen.append(c)
    chosen += chosen[:1] * (256 - len(chosen))
    out = Image.new('P', (1, 1))
    out.putpalette([x for c in chosen for x in c])
    return out


def write(images, path: Path, box, width: int) -> None:
    shown = []
    for image, ms in images:
        w, h = image.size
        part = image.crop([round(a * b) for a, b in zip(box, (w, h, w, h))])
        part = part.resize((width, round(width * part.height / part.width)), Image.LANCZOS)
        if shown and not ImageChops.difference(part, shown[-1][0]).getbbox():
            shown[-1][1] += ms
        else:
            shown.append([part, ms])
    colours = palette([shown[len(shown) * k // 8][0] for k in range(8)])
    parts = [image.quantize(palette=colours, dither=Image.Dither.NONE) for image, _ms in shown]
    # Three times round, then it rests on the result.
    parts[0].save(path, save_all=True, append_images=parts[1:], loop=2, disposal=1,
                  duration=[ms for _image, ms in shown])
    subprocess.run(['gifsicle', '-O3', '--lossy=20', '-b', str(path)], check=True)
    print(path.name, f'{len(shown)} frames, {sum(ms for _i, ms in shown) / 1000:.1f} s, '
          f'{path.stat().st_size / 1e6:.2f} MB, {parts[0].size}')


def main(folder: str, name: str) -> None:
    files = sorted(Path(folder).glob('f*.png'))
    images = [Image.open(f).convert('RGB') for f in files]
    images_cut = [(images[i], ms) for i, ms in cut(images, [running(i) for i in images])]
    write(images_cut, Path(name + '.gif'), (0, 0, 1, 1), WIDTH)
    write(images_cut, Path(name + '_phone.gif'), PHONE, PHONE_WIDTH)
    images[-1].quantize(256, dither=Image.Dither.NONE).save(name + '.png', optimize=True)


#: The film with its probe, as fractions of the window.
PHONE = (0.592, 0.155, 0.984, 0.72)

if __name__ == '__main__':
    main(*sys.argv[1:])
