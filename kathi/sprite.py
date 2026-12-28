"""Draws pixel art in the terminal, straight from Aseprite (.ase) or PNG files.

Each character cell shows two pixels using the half-block trick, so a 32x32
sprite takes 32 columns by 16 rows.
"""
import os
import random
import struct
import zlib
from collections import Counter

CLEAR = (0, 0, 0, 0)


def _over(top, bottom):
    """Alpha-blend one RGBA pixel over another."""
    ta, ba = top[3] / 255, bottom[3] / 255
    alpha = ta + ba * (1 - ta)
    if alpha == 0:
        return CLEAR
    rgb = tuple(round((top[i] * ta + bottom[i] * ba * (1 - ta)) / alpha) for i in range(3))
    return (*rgb, round(alpha * 255))


def load_ase(path):
    """First frame of an RGBA Aseprite file as a list of pixel rows."""
    data = path.read_bytes()
    _, magic, _, width, height, depth = struct.unpack_from('<IHHHHH', data, 0)
    if magic != 0xA5E0 or depth != 32:
        raise ValueError('only RGBA .ase files are supported')
    if not (0 < width <= 256 and 0 < height <= 256):
        raise ValueError('sprite is too large')
    canvas = [[CLEAR] * width for _ in range(height)]

    _, _, old_count, _, _, new_count = struct.unpack_from('<IHHHHI', data, 128)
    offset, layers = 144, []
    for _ in range(new_count or old_count):
        size, kind = struct.unpack_from('<IH', data, offset)
        if size < 6:
            raise ValueError('broken .ase file')
        body = offset + 6
        if kind == 0x2004:                       # layer
            flags = struct.unpack_from('<H', data, body)[0]
            layers.append((bool(flags & 1), data[body + 12]))
        elif kind == 0x2005:                     # cel (one layer's pixels)
            layer, x, y, opacity, cel_type = struct.unpack_from('<HhhBH', data, body)
            visible, layer_opacity = layers[layer]
            if visible and cel_type in (0, 2):
                w, h = struct.unpack_from('<HH', data, body + 16)
                pixels = data[body + 20:offset + size]
                if cel_type == 2:
                    pixels = zlib.decompressobj().decompress(pixels, w * h * 4)
                strength = opacity * layer_opacity / 65025
                for row in range(h):
                    for col in range(w):
                        cx, cy = x + col, y + row
                        if 0 <= cx < width and 0 <= cy < height:
                            r, g, b, a = pixels[(row * w + col) * 4:(row * w + col) * 4 + 4]
                            canvas[cy][cx] = _over((r, g, b, round(a * strength)), canvas[cy][cx])
        offset += size
    return canvas


def load_png(path, size=32):
    """8-bit RGBA PNG, shrunk back to sprite size."""
    data = path.read_bytes()
    width, height, depth, color, _, _, interlace = struct.unpack('>IIBBBBB', data[16:29])
    if (depth, color, interlace) != (8, 6, 0) or width > 1024 or height > 1024:
        raise ValueError('only plain 8-bit RGBA PNG files are supported')
    offset, packed = 8, b''
    while offset < len(data):
        length, kind = struct.unpack_from('>I4s', data, offset)
        if kind == b'IDAT':
            packed += data[offset + 8:offset + 8 + length]
        offset += 12 + length
    stride = width * 4
    raw = zlib.decompressobj().decompress(packed, (stride + 1) * height)

    rows, previous = [], bytearray(stride)
    for y in range(height):
        start = y * (stride + 1)
        mode = raw[start]
        line = bytearray(raw[start + 1:start + 1 + stride])
        for i in range(stride):
            left = line[i - 4] if i >= 4 else 0
            up = previous[i]
            corner = previous[i - 4] if i >= 4 else 0
            if mode == 1:
                line[i] = (line[i] + left) & 255
            elif mode == 2:
                line[i] = (line[i] + up) & 255
            elif mode == 3:
                line[i] = (line[i] + (left + up) // 2) & 255
            elif mode == 4:
                p = left + up - corner
                nearest = min((left, up, corner), key=lambda v: abs(p - v))
                line[i] = (line[i] + nearest) & 255
        rows.append(line)
        previous = line

    step = max(1, width // size)
    return [[tuple(rows[y][x * 4:x * 4 + 4]) for x in range(step // 2, width, step)]
            for y in range(step // 2, height, step)]


def clear_background(pixels):
    """Makes the solid black around the round icon see-through.

    Flood fills from the corners, so black inside the outline is left alone.
    """
    height, width = len(pixels), len(pixels[0])
    todo = [(0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1)]
    while todo:
        x, y = todo.pop()
        if 0 <= x < width and 0 <= y < height and pixels[y][x] == (0, 0, 0, 255):
            pixels[y][x] = CLEAR
            todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
    return pixels


def load(path):
    loader = load_png if path.suffix.lower() == '.png' else load_ase
    return clear_background(loader(path))


def supports_truecolor():
    return (os.name == 'nt' or 'WT_SESSION' in os.environ
            or os.environ.get('COLORTERM', '') in ('truecolor', '24bit'))


def _color(pixel, layer, truecolor):
    r, g, b = pixel[:3]
    if truecolor:
        return f'\x1b[{layer};2;{r};{g};{b}m'
    cube = [round(c / 255 * 5) for c in (r, g, b)]
    index = 16 + 36 * cube[0] + 6 * cube[1] + cube[2]
    if max(r, g, b) - min(r, g, b) < 16:      # greys have a finer ramp
        index = 232 + min(23, max(0, round((r - 8) / 10)))
    return f'\x1b[{layer};5;{index}m'


def render(pixels, truecolor=None):
    """Returns the sprite as a list of printable lines."""
    truecolor = supports_truecolor() if truecolor is None else truecolor
    lines = []
    for y in range(0, len(pixels), 2):
        upper = pixels[y]
        lower = pixels[y + 1] if y + 1 < len(pixels) else [CLEAR] * len(upper)
        line = ''
        for top, bottom in zip(upper, lower):
            if top[3] < 128 and bottom[3] < 128:
                line += '\x1b[0m '
            elif top[3] < 128:
                line += '\x1b[0m' + _color(bottom, 38, truecolor) + '▄'
            elif bottom[3] < 128:
                line += '\x1b[0m' + _color(top, 38, truecolor) + '▀'
            else:
                line += _color(top, 38, truecolor) + _color(bottom, 48, truecolor) + '▀'
        lines.append(line + '\x1b[0m')
    return lines


def snowfall(pixels, frames, width=48, rng=None):
    """Yields pictures of the sprite with snow falling behind it."""
    rng = rng or random.Random()
    height, left = len(pixels), (width - len(pixels[0])) // 2
    # snow shows in the empty space and in the sprite's most common color (the sky)
    sky = Counter(p for row in pixels for p in row if p[3]).most_common(1)[0][0]
    flakes = [[rng.randrange(width), rng.randrange(height)] for _ in range(width // 2)]
    for _ in range(frames):
        picture = [[CLEAR] * left + list(row) + [CLEAR] * (width - left - len(row))
                   for row in pixels]
        for x, y in flakes:
            if picture[y][x] in (CLEAR, sky):
                picture[y][x] = (235, 235, 245, 255)
        yield picture
        for flake in flakes:
            flake[0] = (flake[0] + rng.choice((-1, 0, 0, 1))) % width
            flake[1] += 1
            if flake[1] >= height:
                flake[0], flake[1] = rng.randrange(width), 0
