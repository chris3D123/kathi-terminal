import shutil
import sys
from datetime import date
from pathlib import Path

from . import CREATOR_URL, UPDATE_NAME, VERSION, sprite, ui

ASSETS = Path(__file__).resolve().parent.parent / 'assets'
MASCOTS = {
    'classic': 'kathi_mascot.ase',
    'christmas': 'kathi_mascot_christmas.ase',
    'snow': 'kathi_mascot_snow.png',
}


def seasonal_mascot(today=None):
    today = today or date.today()
    return 'christmas' if today.month == 12 else 'classic'


def mascot_lines(name):
    """Empty list when the terminal can't draw it."""
    if not ui.COLOR:
        return []
    try:
        '▀▄'.encode(sys.stdout.encoding or 'ascii')
        return sprite.render(sprite.load(ASSETS / MASCOTS[name]))
    except (OSError, ValueError, LookupError, UnicodeError):
        return []


#literally just the welcome message pretty self explanatory
def welcome(today=None):
    today = today or date.today()
    text = [
        ui.paint(f'Welcome to KATHI terminal version V{VERSION}', 'bold', ui.accent()),
        ui.paint(UPDATE_NAME, 'green'),
        '',
        'please support the creator!!!',
        ui.paint(CREATOR_URL, 'cyan'),
        'and welcome to the kathi community',
        '',
        'Type "pd help" for further information',
    ]
    if today.month == 12 and today.day in (24, 25, 26):
        text[1] += ui.paint('  -  Merry Christmas!', 'red')

    art = mascot_lines(seasonal_mascot(today))
    print()
    if art and shutil.get_terminal_size().columns >= 78:
        top = (len(art) - len(text)) // 2
        for row, line in enumerate(art):
            side = text[row - top] if 0 <= row - top < len(text) else ''
            print(f' {line}   {side}'.rstrip())
    else:
        for line in art + text:
            print(' ' + line)
    print()
