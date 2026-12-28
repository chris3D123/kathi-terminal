"""Config, logs, the sandboxed workspace and case files."""
import hashlib
import json
import os
import re
import shutil
import zipfile
from datetime import datetime
from pathlib import Path

from . import report, ui
from .errors import KathiError

MAX_LOG_BYTES = 1_000_000
CASE_NAME = re.compile(r'^[A-Za-z0-9_-]{1,40}$')
SERVICE_NAME = re.compile(r'^[a-z0-9_]{2,30}$')
KEY_FORMAT = re.compile(r'^[A-Za-z0-9_-]{8,200}$')
# files KATHI makes from a case, left out of its own list of evidence
GENERATED = ('report.md', 'report.html', 'manifest.json')
MAX_SEARCHED = 2_000_000


def now():
    return datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %z')


class Config:
    def __init__(self, path):
        self.path = path
        self.data = {'passive': False, 'disabled_plugins': [], 'aliases': {}, 'theme': 'crow'}
        try:
            loaded = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(loaded, dict):
                for key, value in loaded.items():
                    if key not in self.data or type(value) is type(self.data[key]):
                        self.data[key] = value
        except (OSError, ValueError):
            pass

    def __getitem__(self, key):
        return self.data[key]

    def __setitem__(self, key, value):
        self.data[key] = value
        self.path.write_text(json.dumps(self.data, indent=2), encoding='utf-8')


class Keys:
    """API keys, kept outside the workspace in a file only you can read.

    An environment variable such as KATHI_KEY_VIRUSTOTAL wins over the file.
    """

    def __init__(self, path):
        self.path = path

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self, data):
        descriptor = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, 'w', encoding='utf-8') as handle:
            json.dump(data, handle)
        os.chmod(self.path, 0o600)

    def get(self, service):
        value = os.environ.get(f'KATHI_KEY_{service.upper()}') or self._load().get(service)
        value = str(value or '').strip()
        return value if KEY_FORMAT.match(value) else None

    def set(self, service, value):
        if not SERVICE_NAME.match(service):
            raise KathiError('service names: lowercase letters, numbers and _')
        if not KEY_FORMAT.match(value.strip()):
            raise KathiError('that does not look like an API key, nothing was saved')
        self._save({**self._load(), service: value.strip()})

    def remove(self, service):
        data = self._load()
        if data.pop(service, None) is None:
            raise KathiError(f'no saved key for {service}')
        self._save(data)

    def names(self):
        return sorted(self._load())


class Logs:
    def __init__(self, folder):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)

    def _write(self, name, message):
        path = self.folder / f'{name}.log'
        if path.exists() and path.stat().st_size > MAX_LOG_BYTES:
            path.replace(path.with_suffix('.log.old'))
        with path.open('a', encoding='utf-8', errors='replace') as handle:
            handle.write(f'[{now()}] {message}\n')

    def system(self, message):
        self._write('system', message)

    def error(self, message):
        self._write('error', message)

    def tail(self, name, count):
        path = self.folder / f'{name}.log'
        if not path.exists() or count < 1:
            return []
        return path.read_text(encoding='utf-8', errors='replace').splitlines()[-count:]


class Workspace:
    """A folder that fs commands cannot leave. "/" means the workspace root."""

    def __init__(self, root):
        root.mkdir(parents=True, exist_ok=True)
        self.root = root.resolve()
        self.cwd = self.root

    def resolve(self, path='.'):
        path = str(path)
        base = self.root if path.startswith(('/', '\\')) else self.cwd
        # resolve() follows ".." and links, then we check where we ended up
        target = (base / path.lstrip('/\\')).resolve()
        if target != self.root and self.root not in target.parents:
            raise KathiError('that path is outside the KATHI workspace')
        return target

    def virtual(self, path):
        relative = path.relative_to(self.root).as_posix()
        return '/' if relative == '.' else '/' + relative

    def file(self, path):
        target = self.resolve(path)
        if not target.is_file():
            raise KathiError(f'no such file: {path}  (use fs import to bring one in)')
        return target

    def write(self, path, text, append=False):
        target = self.resolve(path)
        if target.is_dir():
            raise KathiError(f'{path} is a folder')
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('a' if append else 'w', encoding='utf-8') as handle:
            handle.write(text)
        return target

    def import_file(self, source, name=None):
        source = Path(source).expanduser()
        if not source.is_file():
            raise KathiError(f'no such file on this computer: {source}')
        target = self.resolve(name or source.name)
        if target.is_dir():
            target = self.resolve(f'{self.virtual(target)}/{source.name}')
        if target.exists():
            raise KathiError(f'{self.virtual(target)} already exists')
        shutil.copyfile(source, target)
        return target


def sha256_of(path):
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(65536), b''):
            digest.update(chunk)
    return digest.hexdigest()


class Cases:
    """One folder per investigation inside /cases."""

    def __init__(self, workspace):
        self.workspace = workspace
        self.current = None

    def path(self, name):
        if not CASE_NAME.match(name):
            raise KathiError('case names use letters, numbers, - and _ (max 40)')
        return self.workspace.resolve(f'/cases/{name}')

    def new(self, name):
        folder = self.path(name)
        if folder.exists():
            raise KathiError(f'case "{name}" already exists, use: case open {name}')
        folder.mkdir(parents=True)
        (folder / 'notes.md').write_text(f'# Notes: {name}\n\n', encoding='utf-8')
        self.open(name)

    def open(self, name):
        folder = self.path(name)
        if not folder.is_dir():
            raise KathiError(f'no case called "{name}", use: case new {name}')
        self.current = name
        self.workspace.cwd = folder

    def close(self):
        self.current = None
        self.workspace.cwd = self.workspace.root

    def names(self):
        folder = self.workspace.resolve('/cases')
        return sorted(p.name for p in folder.iterdir() if p.is_dir()) if folder.exists() else []

    def _require(self):
        if not self.current:
            raise KathiError('no case is open, use: case new <name>')
        folder = self.path(self.current)
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def note(self, text):
        with (self._require() / 'notes.md').open('a', encoding='utf-8') as handle:
            handle.write(f'- {now()}  {ui.safe(text)}\n')

    def record(self, command_line, output):
        body = ui.safe(ui.strip_ansi(output), multiline=True).rstrip()
        body = body.replace('~~~~', '~~~')
        with (self._require() / 'findings.md').open('a', encoding='utf-8') as handle:
            handle.write(f'## {now()}\n\n`{ui.safe(command_line)}`\n\n~~~~\n{body}\n~~~~\n\n')

    def _evidence(self, folder):
        """Every file in the case that KATHI did not generate itself."""
        return {p.relative_to(folder).as_posix(): p for p in sorted(folder.rglob('*'))
                if p.is_file() and not p.is_symlink()
                and p.relative_to(folder).as_posix() not in GENERATED}

    def report(self):
        """Writes report.md, report.html and manifest.json. Returns (path, seal)."""
        folder = self._require()
        parts = [f'# KATHI case report: {self.current}', f'Generated {now()}']
        for filename, title in (('notes.md', None), ('findings.md', '# Findings')):
            source = folder / filename
            if source.exists():
                if title:
                    parts.append(title)
                parts.append(source.read_text(encoding='utf-8', errors='replace').rstrip())
        hashes = {name: sha256_of(path) for name, path in self._evidence(folder).items()}
        parts.append('# Case files\n\n' + '\n'.join(
            f'- `{ui.safe(name)}`  sha256 `{digest}`' for name, digest in hashes.items()))
        manifest = folder / 'manifest.json'
        manifest.write_text(json.dumps({'sealed': now(), 'files': hashes}, indent=2),
                            encoding='utf-8')
        markdown = '\n\n'.join(parts) + '\n'
        target = folder / 'report.md'
        target.write_text(markdown, encoding='utf-8', errors='replace')
        (folder / 'report.html').write_text(
            report.to_html(markdown, f'KATHI case: {self.current}'),
            encoding='utf-8', errors='replace')
        return target, sha256_of(manifest)

    def verify(self):
        """Compares the files with the manifest made by the last report."""
        folder = self._require()
        manifest = folder / 'manifest.json'
        try:
            saved = json.loads(manifest.read_text(encoding='utf-8'))
            old, sealed = dict(saved['files']), str(saved['sealed'])
        except (OSError, ValueError, KeyError, TypeError):
            raise KathiError('no readable manifest, run "case report" first') from None
        current = {name: sha256_of(path) for name, path in self._evidence(folder).items()}
        return {
            'sealed': sealed,
            'seal': sha256_of(manifest),
            'changed': sorted(n for n in old if n in current and old[n] != current[n]),
            'missing': sorted(n for n in old if n not in current),
            'new': sorted(n for n in current if n not in old),
        }

    def export(self):
        """Zips the whole case into /exports.

        An existing report is left alone, so exporting never re-seals a case.
        """
        folder = self._require()
        if not (folder / 'manifest.json').exists():
            self.report()
        exports = self.workspace.resolve('/exports')
        exports.mkdir(exist_ok=True)
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        target, number = exports / f'{self.current}-{stamp}.zip', 1
        while target.exists():
            number += 1
            target = exports / f'{self.current}-{stamp}-{number}.zip'
        with zipfile.ZipFile(target, 'x', zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(folder.rglob('*')):
                if path.is_file() and not path.is_symlink():
                    archive.write(path, f'{self.current}/{path.relative_to(folder).as_posix()}')
        return target

    def find(self, text, limit=100):
        """Yields (file, line number, line) for every match in any case."""
        needle, found = text.lower(), 0
        folder = self.workspace.resolve('/cases')
        for path in sorted(folder.rglob('*')) if folder.exists() else []:
            if (path.is_symlink() or not path.is_file() or path.name in GENERATED
                    or path.stat().st_size > MAX_SEARCHED):
                continue
            data = path.read_bytes()
            if b'\0' in data:
                continue
            for number, line in enumerate(data.decode('utf-8', 'replace').splitlines(), 1):
                if needle in line.lower():
                    yield self.workspace.virtual(path), number, line.strip()[:160]
                    found += 1
                    if found >= limit:
                        return
