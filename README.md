# KATHI terminal V2.1 - Christmas Update

A plugin-based OSINT terminal. Pure Python, nothing to install.

```
python Terminal.py
```

Needs Python 3.9 or newer (`KATHI.exe` does not need Python). Please support the creator:
https://www.youtube.com/@CK_programming

To see what each file does, read `FILES.md`.
For a plain list of every command, read `COMMANDS.txt`. After the first start, run
`si doctor` to check that the online services work from your computer.

## Making the program file

```
pip install pyinstaller
python build_exe.py
```

This gives `dist/KATHI.exe` on Windows, or `dist/KATHI` on Linux and macOS. It
only builds for the system you run it on.

On Linux Mint, Ubuntu or Debian, you can also make an installable package:

```
sudo apt install python3-venv binutils
python3 -m venv ~/kathi-build
~/kathi-build/bin/pip install pyinstaller
~/kathi-build/bin/python build_exe.py
python3 build_deb.py
sudo apt install ./dist/kathi_*_amd64.deb
```

A program built this way may not run on a Linux older than yours. Rebuild after changing the code or a
bundled plugin. Your own plugins in `~/.kathi/plugins` work without rebuilding,
but inside the program they can only use Python's standard library.

## Commands

| prefix | what it is | examples |
|---|---|---|
| `pd` | help and plugins | `pd help`, `pd help nt`, `pd plugins` |
| `cs` | console | `cs home`, `cs passive on`, `cs run domain example.com`, `cs close` |
| `ol` | links | `ol open source`, `ol version` |
| `si` | system info | `si doctor`, `si filesystem`, `si system logs`, `si error logs` |
| `fs` | files | `fs ls`, `fs cat`, `fs import C:\path\file.eml` |
| `case` | investigations | `case new`, `case note`, `case report`, `case verify`, `case export`, `case find` |
| `nt` | network lookups | `nt dns`, `nt rdap`, `nt certs`, `nt ports`, `nt wayback`, `nt vt`, `nt headers`, `nt tls` |
| `tk` | offline tools | `tk email`, `tk url`, `tk iocs`, `tk hash`, `tk meta`, `tk defang`, `tk decode` |

`pd help advanced` lists everything. Add `> name.txt` to save a command's output.
Tab completion and arrow-key history work on Linux and macOS (on Windows the
arrow keys work, Tab completion does not).

Run commands without opening the terminal:

```
python Terminal.py -c "nt dns example.com" -c "nt rdap example.com"
```

## A typical investigation

```
case new phishing1
fs import /path/to/suspicious.eml
cs run phishing suspicious.eml
tk url hxxp://bad-domain[.]example/login
cs run domain bad-domain.example
case note sender domain was registered recently
case report
case export
```

While a case is open, lookups are saved to it with a timestamp.

- `case report` builds `report.md` and `report.html` with your notes, findings
  and a SHA-256 of every case file. It prints a **seal**: write it down
  somewhere else.
- `case verify` shows which files changed since that report. Compare the seal
  too, because someone who can edit the files could also edit the manifest.
- `case export` zips the case into `/exports`.

(`tk defang`, `tk refang`, `tk encode` and `tk decode` are not recorded.)

## API keys

Only `nt vt` needs one (free at virustotal.com):

```
cs key set virustotal
```

Paste the key when asked. It stays hidden, is not logged, and is saved in
`~/.kathi/keys.json` as plain text. You can use the environment variable
`KATHI_KEY_VIRUSTOTAL` instead. `nt vt` on a file sends only its SHA-256,
never the file itself. The free VirusTotal API allows 4 lookups a minute and,
like Shodan InternetDB (`nt ports`), is for non-commercial use.

## Shortcuts and looks

```
cs alias dns nt dns
cs theme matrix
cs snow
```

## Who sees what

| reach | meaning |
|---|---|
| offline | stays on your computer |
| passive | asks a third party (dns.google, rdap.org, crt.sh, Shodan, Internet Archive, VirusTotal), who sees your query and IP |
| active | connects to the target, which can see and log your IP |

`cs passive on` blocks every active command. Only use active commands where you
are allowed to.

## Playbooks

A playbook is a text file of commands. `{1}`, `{2}` are replaced by arguments.
Three come with KATHI (`cs playbooks` lists them):

```
cs run domain example.com
cs run ip 1.1.1.1
cs run phishing mail.eml
```

Put your own in the workspace folder `/playbooks` as `name.kathi`.

## Writing a plugin

```
pd plugin new mytool
```

This creates a file in `~/.kathi/plugins/`. Edit it, then `pd reload`.

```python
from kathi import ui

DESCRIPTION = 'counts lines in a file'


def register(kathi):
    @kathi.command('mytool lines', usage='mytool lines <file>', min_args=1,
                   summary='count lines', contact='offline',
                   record=True, files=True)
    def lines(term, args):
        path = term.files.file(args[0])
        ui.field('lines', len(path.read_bytes().splitlines()))
```

- `term.files` is the sandboxed workspace, `term.net` the network helpers,
  `term.keys.get('name')` a saved API key.
- `@kathi.check('name')` adds your service to `si doctor`.
- Set `contact` to `passive` or `active` if your command uses the network,
  otherwise passive mode cannot protect you.
- Print outside data with `ui.field`, `ui.item` or `ui.table`. They strip the
  escape codes a hostile server could use to mess with your screen.
- `raw=True` gives you the rest of the line as one string.

### Plugins with several files and folders

A plugin can also be a folder with an `__init__.py` that has `register(kathi)`:

```
~/.kathi/plugins/
    mytool/
        __init__.py        register(kathi) goes here
        lookups.py
        parsers/
            email.py
        data/
            words.txt
```

`pd plugin new mytool folder` makes a small one to start from.

- Import your own files relatively: `from .lookups import dns`, or
  `from .parsers import email`. From inside `parsers/`, `from ..lookups import dns`.
- Find data files next to the code: `Path(__file__).parent / 'data' / 'words.txt'`.
- The folder name is the plugin name (letters, numbers and `_`). Rename a
  downloaded `mytool-main` folder to `mytool`.
- To install one, copy the whole folder into `plugins/`, then `pd reload`.
  `pd reload` rereads every file in it.

**Plugins are normal Python with full access to your computer.** The `fs`
sandbox limits the `fs` commands, not plugins. Only install plugins you trust.

## Where things live

Your data is in `~/.kathi/` (change it with `KATHI_HOME` or `--home`). Logs
include the commands you type, so treat that folder as private. `FILES.md`
lists what is in it, and what every project file does.

## Ideas for next

- more key-based plugins (urlscan, Have I Been Pwned domain search)
- a shared plugin repository for the community
