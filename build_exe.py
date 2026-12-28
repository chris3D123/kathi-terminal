"""Builds KATHI as one program file for the system you run this on.

    pip install pyinstaller
    python build_exe.py

The result is dist/KATHI.exe on Windows, or dist/KATHI on Linux and macOS.
"""
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUNDLED_FOLDERS = ('assets', 'plugins', 'playbooks')
# large or pointless inside a terminal program
NOT_NEEDED = {'antigravity', 'ensurepip', 'idlelib', 'lib2to3', 'test', 'this',
              'tkinter', 'turtle', 'turtledemo', 'venv'}


def stdlib_options():
    """Plugins are read while KATHI runs, so PyInstaller cannot see what they
    import. Pack the whole standard library so any plugin can use it."""
    options = []
    for name in sorted(sys.stdlib_module_names):
        if name.startswith('_') or name in NOT_NEEDED:
            continue
        found = importlib.util.find_spec(name)
        if found is None:          # belongs to another operating system
            continue
        is_package = found.submodule_search_locations is not None
        options += ['--collect-submodules' if is_package else '--hidden-import', name]
    return options


def host_preloads():
    """Libraries the build computer forces into every program (rare, Linux only).
    They belong to that computer, so they must not be packed into KATHI."""
    try:
        text = Path('/etc/ld.so.preload').read_text()
    except OSError:
        return set()
    return {Path(item).name for item in text.split()}


def pyinstaller(module, *options):
    subprocess.run([sys.executable, '-m', module, *options], check=True, cwd=ROOT)


def main():
    for cache in ROOT.rglob('__pycache__'):
        shutil.rmtree(cache)
    build = ROOT / 'build'

    # step 1: write PyInstaller's recipe (the "spec" file)
    options = ['--onefile', '--console', '--name', 'KATHI', '--specpath', str(build),
               '--paths', str(ROOT), '--collect-submodules', 'kathi']
    if os.name == 'nt' or sys.platform == 'darwin':
        options += ['--icon', str(ROOT / 'assets' / 'kathi.ico')]
    for folder in BUNDLED_FOLDERS:
        options += ['--add-data', f'{ROOT / folder}{os.pathsep}{folder}']
    pyinstaller('PyInstaller.utils.cliutils.makespec', *options, *stdlib_options(),
                str(ROOT / 'Terminal.py'))

    spec = build / 'KATHI.spec'
    skip, marker = host_preloads(), 'pyz = PYZ('
    if skip:
        recipe = spec.read_text()
        assert marker in recipe, 'PyInstaller changed its spec layout'
        spec.write_text(recipe.replace(
            marker, f'a.binaries = [b for b in a.binaries if b[0] not in {skip!r}]\n{marker}', 1))

    # step 2: build from the recipe
    pyinstaller('PyInstaller', '--noconfirm', '--clean', '--log-level', 'WARN',
                '--distpath', str(ROOT / 'dist'), '--workpath', str(build), str(spec))
    print('built:', ROOT / 'dist' / ('KATHI.exe' if os.name == 'nt' else 'KATHI'))


if __name__ == '__main__':
    main()
