"""Makes an installable package for Linux Mint, Ubuntu and Debian.

    python3 build_exe.py     (first: builds dist/KATHI)
    python3 build_deb.py     (then: wraps it into a .deb)

The result is dist/kathi_<version>_amd64.deb
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from kathi import REPO_URL, VERSION

ROOT = Path(__file__).resolve().parent

CONTROL = """Package: kathi
Version: {version}
Architecture: amd64
Maintainer: KATHI community <kathi@localhost>
Depends: libc6, zlib1g
Installed-Size: {size}
Section: utils
Priority: optional
Homepage: {homepage}
Description: plugin-based OSINT terminal
 Look up domains and addresses, check suspicious emails and links,
 and keep case files, all from one terminal.
"""

# Terminal=true makes the Menu entry open a terminal window for KATHI
DESKTOP = """[Desktop Entry]
Type=Application
Name=KATHI Terminal
Comment=OSINT terminal
Exec=/opt/kathi/KATHI
Icon=kathi
Terminal=true
Categories=Utility;
Keywords=osint;whois;dns;phishing;
"""


def put(root, path, mode, source=None, text=None):
    """Adds one file to the package with the right permissions."""
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    if source:
        shutil.copyfile(source, target)
    else:
        target.write_text(text, encoding='utf-8')
    target.chmod(mode)


def main():
    program = ROOT / 'dist' / 'KATHI'
    if not program.is_file():
        sys.exit('dist/KATHI is missing, run "python3 build_exe.py" first')
    if not shutil.which('dpkg-deb'):
        sys.exit('dpkg-deb is needed, build the package on Mint, Ubuntu or Debian')

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder) / 'package'
        put(root, 'opt/kathi/KATHI', 0o755, source=program)
        put(root, 'usr/share/applications/kathi.desktop', 0o644, text=DESKTOP)
        put(root, 'usr/share/icons/hicolor/256x256/apps/kathi.png', 0o644,
            source=ROOT / 'assets' / 'kathi.png')
        (root / 'usr' / 'bin').mkdir(parents=True)
        os.symlink('/opt/kathi/KATHI', root / 'usr' / 'bin' / 'kathi')   # the "kathi" command

        size = sum(p.stat().st_size for p in root.rglob('*')
                   if p.is_file() and not p.is_symlink())
        put(root, 'DEBIAN/control', 0o644, text=CONTROL.format(
            version=VERSION, size=size // 1024 + 1, homepage=REPO_URL))
        for directory in [root, *(p for p in root.rglob('*') if p.is_dir())]:
            directory.chmod(0o755)

        target = ROOT / 'dist' / f'kathi_{VERSION}_amd64.deb'
        subprocess.run(['dpkg-deb', '--root-owner-group', '-Zxz', '--build',
                        str(root), str(target)], check=True)
    print('built:', target)


if __name__ == '__main__':
    main()
