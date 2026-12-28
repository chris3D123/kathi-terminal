"""fs (sandboxed files) and case (investigations)."""
import re
import shutil

from .. import ui
from ..errors import KathiError, UsageError

MAX_SHOWN = 200_000


def register(kathi):
    command = kathi.command

    @command('fs ls', usage='fs ls [folder]', files=True, summary='list files')
    def ls(term, args):
        folder = term.files.resolve(args[0] if args else '.')
        if not folder.is_dir():
            raise KathiError('not a folder')
        entries = sorted(folder.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        for entry in entries:
            if entry.is_dir():
                print('  ' + ui.paint(ui.safe(entry.name) + '/', 'blue', 'bold'))
            else:
                size = entry.stat().st_size if entry.exists() else 0
                print(f'  {ui.safe(entry.name):<32} {size:>10,} B')
        if not entries:
            ui.info('(empty)')

    @command('fs tree', usage='fs tree [folder]', files=True, summary='list everything')
    def tree(term, args):
        def walk(folder, depth):
            for entry in sorted(folder.iterdir()):
                is_folder = entry.is_dir() and not entry.is_symlink()
                ui.item('  ' * depth + entry.name + ('/' if is_folder else ''))
                if is_folder and depth < 8:
                    walk(entry, depth + 1)

        start = term.files.resolve(args[0] if args else '.')
        if not start.is_dir():
            raise KathiError('not a folder')
        ui.heading(term.files.virtual(start))
        walk(start, 0)

    @command('fs pwd', summary='where am I')
    def pwd(term, args):
        print(term.files.virtual(term.files.cwd))

    @command('fs cd', usage='fs cd [folder]', files=True, summary='change folder')
    def cd(term, args):
        folder = term.files.resolve(args[0] if args else '/')
        if not folder.is_dir():
            raise KathiError('not a folder')
        term.files.cwd = folder

    @command('fs cat', usage='fs cat <file>', min_args=1, files=True, summary='read a file')
    def cat(term, args):
        path = term.files.file(args[0])
        with path.open('rb') as handle:
            data = handle.read(MAX_SHOWN + 1)
        if b'\0' in data:
            raise KathiError('that is a binary file, try: tk meta ' + args[0])
        print(ui.safe(data[:MAX_SHOWN].decode('utf-8', 'replace'), multiline=True).rstrip('\n'))
        if len(data) > MAX_SHOWN:
            ui.warn('(cut off, the file is longer)')

    def save(term, args, append):
        # the file name may be "quoted", everything after it is kept as typed
        match = re.match(r'(?:"([^"]+)"|(\S+))\s+(.+)', args[0])
        if not match:
            raise UsageError()
        name = match.group(1) or match.group(2)
        target = term.files.write(name, match.group(3) + '\n', append)
        ui.ok(f'{"added to" if append else "wrote"} {term.files.virtual(target)}')

    @command('fs write', usage='fs write <file> <text>', min_args=1, raw=True,
             redirect=False, files=True, summary='write a text file')
    def write(term, args):
        save(term, args, False)

    @command('fs append', usage='fs append <file> <text>', min_args=1, raw=True,
             redirect=False, files=True, summary='add a line to a file')
    def append_(term, args):
        save(term, args, True)

    @command('fs mkdir', usage='fs mkdir <folder>', min_args=1, summary='make a folder')
    def mkdir(term, args):
        term.files.resolve(args[0]).mkdir(parents=True, exist_ok=True)

    @command('fs rm', usage='fs rm <path> [-r]', min_args=1, files=True,
             summary='delete (-r for folders with content)')
    def rm(term, args):
        recursive = '-r' in args
        paths = [a for a in args if a != '-r']
        if len(paths) != 1:
            raise UsageError()
        target = term.files.resolve(paths[0])
        if target == term.files.root or target == term.files.cwd or target in term.files.cwd.parents:
            raise KathiError('cannot delete the folder you are in')
        if target.is_dir():
            if recursive:
                shutil.rmtree(target)
            elif any(target.iterdir()):
                raise KathiError('folder is not empty, add -r to delete it')
            else:
                target.rmdir()
        elif target.is_file():
            target.unlink()
        else:
            raise KathiError(f'no such file: {paths[0]}')
        ui.ok('deleted')

    @command('fs mv', usage='fs mv <from> <to>', min_args=2, files=True, summary='move or rename')
    def mv(term, args):
        source = term.files.resolve(args[0])
        target = term.files.resolve(args[1])
        if target.is_dir():
            target = target / source.name
        if source == term.files.root or not source.exists():
            raise KathiError(f'no such file: {args[0]}')
        if source == term.files.cwd or source in term.files.cwd.parents:
            raise KathiError('cannot move the folder you are in')
        if target.exists():
            raise KathiError('the destination already exists')
        source.rename(target)

    @command('fs import', usage='fs import <file on this computer> [new name]', min_args=1,
             summary='copy a file into the workspace')
    def import_(term, args):
        target = term.files.import_file(args[0], args[1] if len(args) > 1 else None)
        ui.ok(f'imported as {term.files.virtual(target)}')

    @command('fs where', usage='fs where [path]', files=True, summary='real location on disk')
    def where(term, args):
        print(term.files.resolve(args[0] if args else '.'))

    # ---- case -------------------------------------------------------------

    @command('case new', usage='case new <name>', min_args=1, summary='start an investigation')
    def new(term, args):
        term.cases.new(args[0])
        ui.ok(f'case "{args[0]}" is open. Lookups are now saved to it.')

    @command('case open', usage='case open <name>', min_args=1, summary='continue one')
    def open_(term, args):
        term.cases.open(args[0])
        ui.ok(f'case "{args[0]}" is open')

    @command('case list', summary='all investigations')
    def list_(term, args):
        for name in term.cases.names():
            ui.item(('* ' if name == term.cases.current else '  ') + name)
        if not term.cases.names():
            ui.info('no cases yet')

    @command('case note', usage='case note <text>', min_args=1, raw=True, redirect=False,
             summary='add a timestamped note')
    def note(term, args):
        term.cases.note(args[0])
        ui.ok('noted')

    @command('case report', summary='build report.md from notes and findings')
    def report(term, args):
        try:
            before = term.cases.verify()
        except KathiError:
            before = {'changed': [], 'missing': []}
        target, seal = term.cases.report()
        for kind in ('changed', 'missing'):
            for name in before[kind]:
                if name not in ('notes.md', 'findings.md'):   # these grow normally
                    ui.warn(f'{kind} since the previous report: {name}')
        ui.ok(f'report written: {term.files.virtual(target)} (and report.html)')
        ui.info(str(target.with_suffix('.html')))
        ui.field('seal', seal)
        ui.info('write the seal down somewhere else, "case verify" shows it again')

    @command('case verify', record=False, summary='check nothing changed since the report')
    def verify(term, args):
        result = term.cases.verify()
        ui.field('sealed', result['sealed'])
        ui.field('seal', result['seal'])
        for kind in ('changed', 'missing', 'new'):
            for name in result[kind]:
                ui.warn(f'  {kind}: {name}')
        if not (result['changed'] or result['missing'] or result['new']):
            ui.ok('all files match the last report')

    @command('case export', summary='zip the case so you can share it')
    def export(term, args):
        target = term.cases.export()
        result = term.cases.verify()
        if result['changed'] or result['missing'] or result['new']:
            ui.warn('files changed since the last report, see: case verify')
        ui.ok(f'exported: {term.files.virtual(target)}')
        ui.info(str(target))

    @command('case find', usage='case find <text>', min_args=1, raw=True,
             summary='search every case')
    def find(term, args):
        matches = list(term.cases.find(args[0].strip('"')))
        for path, number, line in matches:
            ui.item(f'{path}:{number}  {line}')
        if not matches:
            ui.info('no matches')

    @command('case close', summary='stop saving to the case')
    def close(term, args):
        term.cases.close()
        ui.ok('case closed')
