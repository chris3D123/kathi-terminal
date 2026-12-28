"""Everything that prints. Plugins should use these helpers.

Lookup results come from strangers (DNS records, headers, file contents), so
they go through safe() first. Without it, a hostile record could send escape
codes that rewrite your screen.
"""
import os
import re
import sys

COLOR = False
ANSI = True    # False on an old Windows console that would print the codes as text

# name -> (accent color, label color)
THEMES = {
    'crow': ('magenta', 'cyan'),
    'christmas': ('red', 'green'),
    'matrix': ('green', 'green'),
    'ocean': ('blue', 'cyan'),
}
_theme = 'crow'

_STYLES = {
    'bold': '1', 'dim': '2', 'red': '31', 'green': '32',
    'yellow': '33', 'blue': '34', 'magenta': '35', 'cyan': '36',
}
_ANSI = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]')
# control characters (except newline) and the Unicode text-direction overrides
_UNSAFE = re.compile(r'[\x00-\x09\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]')


def setup():
    global ANSI, COLOR
    if os.name == 'nt' and sys.stdout.isatty():
        ANSI = _enable_windows_ansi()
    # never crash because the console can't show a character from a lookup
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='replace')
    COLOR = ANSI and sys.stdout.isatty() and 'NO_COLOR' not in os.environ


def _enable_windows_ansi():
    try:
        import ctypes
        kernel = ctypes.windll.kernel32
        handle = kernel.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if kernel.GetConsoleMode(handle, ctypes.byref(mode)):
            return bool(kernel.SetConsoleMode(handle, mode.value | 0x0004))
    except (AttributeError, OSError):
        return False
    return True      # not a classic console, such as Git Bash


def use_theme(name):
    global _theme
    _theme = name if name in THEMES else 'crow'


def accent():
    return THEMES[_theme][0]


def code(style):
    return _STYLES[style]


def safe(value, multiline=False):
    text = str(value).replace('\r\n', '\n').replace('\t', '    ')
    if not multiline:
        text = text.replace('\n', ' ')
    return _UNSAFE.sub('', text)


def strip_ansi(text):
    return _ANSI.sub('', text)


def paint(text, *styles):
    if not COLOR:
        return text
    codes = ';'.join(_STYLES[s] for s in styles)
    return f'\x1b[{codes}m{text}\x1b[0m'


def clear():
    if not sys.stdout.isatty():
        return
    if ANSI:
        print('\x1b[2J\x1b[3J\x1b[H', end='', flush=True)
    else:
        os.system('cls')


def heading(text):
    print(paint(safe(text), 'bold', accent()))


def field(label, value):
    print(f'  {paint(f"{label:<14}", THEMES[_theme][1])} {safe(value)}')


def item(value):
    print('  ' + safe(value))


def table(headers, rows):
    rows = [[safe(cell) for cell in row] for row in rows]
    widths = [max(len(str(h)), *(len(r[i]) for r in rows)) if rows else len(h)
              for i, h in enumerate(headers)]

    def line(cells):
        return '  ' + '  '.join(c.ljust(w) for c, w in zip(cells, widths)).rstrip()

    print(paint(line(headers), 'bold'))
    for row in rows:
        print(line(row))


def info(text):
    print(paint(safe(text), 'dim'))


def ok(text):
    print(paint(safe(text), 'green'))


def warn(text):
    print(paint(safe(text), 'yellow'))


def error(text):
    print(paint(safe(text), 'red'))
