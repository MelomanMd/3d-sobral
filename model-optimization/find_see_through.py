"""Find see-through holes in doll_audit renders made with a key background.

Background-coloured pixels that are not connected to the image border are
places where the view goes straight through the figure. Large enclosed areas
(the gap between an arm and the body) are reported separately from small
holes. Writes <view>-holes.png with red boxes and prints a JSON summary.

    node model-optimization/doll_audit.mjs --views 'body*' --bg '#00ff00' --size 500x750 --out DIR
    python3 model-optimization/find_see_through.py DIR [--max-area 400]
"""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw


def is_key(rgb):
    r, g, b = rgb
    return g > 150 and r < 110 and b < 110


def holes(path, max_area):
    image = Image.open(path).convert('RGB')
    width, height = image.size
    pixels = image.load()
    key = [[is_key(pixels[x, y]) for x in range(width)] for y in range(height)]
    seen = [[False] * width for _ in range(height)]
    found = []
    for y0 in range(height):
        for x0 in range(width):
            if not key[y0][x0] or seen[y0][x0]:
                continue
            stack = [(x0, y0)]
            seen[y0][x0] = True
            area, border = 0, False
            box = [x0, y0, x0, y0]
            while stack:
                x, y = stack.pop()
                area += 1
                box = [min(box[0], x), min(box[1], y), max(box[2], x), max(box[3], y)]
                if x in (0, width - 1) or y in (0, height - 1):
                    border = True
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < width and 0 <= ny < height and key[ny][nx] and not seen[ny][nx]:
                        seen[ny][nx] = True
                        stack.append((nx, ny))
            if not border:
                found.append({'area': area, 'box': box, 'gap': area > max_area})
    if any(not h['gap'] for h in found):
        marked = image.copy()
        draw = ImageDraw.Draw(marked)
        for h in found:
            if not h['gap']:
                x0, y0, x1, y1 = h['box']
                draw.rectangle((x0 - 4, y0 - 4, x1 + 4, y1 + 4), outline=(255, 0, 0), width=2)
        marked.save(path.with_name(path.stem + '-holes.png'))
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('folder', type=Path)
    parser.add_argument('--max-area', type=int, default=400, help='larger enclosed areas count as body gaps')
    args = parser.parse_args()
    summary = {}
    for path in sorted(p for p in args.folder.glob('*.jpg') if not p.name.startswith('._')):
        found = holes(path, args.max_area)
        small = [h for h in found if not h['gap']]
        if small:
            summary[path.stem] = {'holes': len(small), 'pixels': sum(h['area'] for h in small),
                                  'boxes': [h['box'] for h in sorted(small, key=lambda h: -h['area'])[:6]]}
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
