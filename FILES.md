# What every file does

`README.md` explains how to **use** KATHI. This file explains how it is **put
together**, so you know where to look when you want to change something.

## Start here

| file | what it does |
|---|---|
| `Terminal.py` | The file you run. It only calls `main()` in `kathi/app.py`. |
| `README.md` | User guide: commands, investigations, playbooks, writing plugins. |
| `FILES.md` | This file. |
| `COMMANDS.txt` | Plain-text list of every command, what it does and an example. |
| `build_exe.py` | Packs KATHI into one program, `KATHI.exe` on Windows. |
| `build_deb.py` | Wraps the Linux program into a `.deb` package with a Menu entry. |
| `.gitignore` | Tells Git not to upload caches and build output. |

## `kathi/` - the core

| file | what it does |
|---|---|
| `kathi/__init__.py` | Version number, update name, patch notes and the project links. Edit this for a new release. |
| `kathi/__main__.py` | Lets you start KATHI with `python -m kathi`. |
| `kathi/app.py` | The terminal itself. Reads a line, applies aliases, finds the command and runs it. Also handles `> file`, passive mode, playbook steps, Tab completion, history and the `-c` option. |
| `kathi/registry.py` | The list of all commands and `si doctor` checks. Defines what a command is (name, usage, reach, secret, and so on). |
| `kathi/plugins.py` | Finds and loads plugins (single files or folders), keeps a broken one from crashing KATHI, and holds the template for `pd plugin new`. |
| `kathi/ui.py` | All colored output, tables and themes. Also strips dangerous control characters from text that came from outside. |
| `kathi/banner.py` | The welcome message and which mascot to show (Christmas one in December). |
| `kathi/sprite.py` | Reads your `.ase` and PNG art and draws it in the terminal. Also makes the snow. |
| `kathi/storage.py` | Everything saved on disk: settings, logs, API keys, the sandboxed workspace, and case files (notes, report, verify, export, find). |
| `kathi/report.py` | Turns a case report into a safe web page (`report.html`). |
| `kathi/net.py` | The only code in KATHI that opens network connections: JSON lookups, web headers and TLS certificates. |
| `kathi/targets.py` | Cleans up domains, IP addresses and links, defang/refang, DNS queries, and refuses to send private addresses out. |
| `kathi/errors.py` | The few error types that are shown to you as one readable line. |

## `kathi/builtins/` - commands that are always there

| file | commands |
|---|---|
| `kathi/builtins/__init__.py` | Registers the three files below. |
| `kathi/builtins/general.py` | `pd` help and plugins, `cs home`, `cs close`, `cs passive`, `cs mascot`, `ol`, `si` logs and info. |
| `kathi/builtins/files.py` | `fs` (files) and `case` (investigations). |
| `kathi/builtins/extras.py` | `cs run`, `cs playbooks`, `cs key`, `cs alias`, `cs unalias`, `cs theme`, `cs snow`, `si doctor`. |

## `plugins/` - features you can switch off

Turn one off with `pd plugin disable <name>`.

| file | commands | uses the network |
|---|---|---|
| `plugins/network.py` | `nt dns`, `nt rdap`, `nt certs`, `nt headers`, `nt tls` | yes |
| `plugins/intel.py` | `nt ports`, `nt wayback`, `nt vt` | yes |
| `plugins/phishing.py` | `tk email`, `tk url` | no |
| `plugins/toolkit.py` | `tk hash`, `tk meta`, `tk iocs`, `tk defang`, `tk refang`, `tk encode`, `tk decode` | no |

## `playbooks/` - ready-made routines

A file of the same name in your workspace's `/playbooks` folder is used instead.

| file | what it runs |
|---|---|
| `playbooks/domain.kathi` | DNS, registration and certificate lookups for a domain. |
| `playbooks/ip.kathi` | Network owner and open ports of an IP address. |
| `playbooks/phishing.kathi` | Email analysis and indicator extraction for a `.eml` file. |

## `assets/` - your art

| file | what it is |
|---|---|
| `assets/kathi_mascot.ase` | The normal KATHI crow. |
| `assets/kathi_mascot_christmas.ase` | KATHI with the Santa hat. |
| `assets/kathi_mascot_snow.png` | The snowy night version (`cs mascot snow`). |
| `assets/kathi.ico` | The Windows program icon, made from the Christmas mascot. |
| `assets/kathi.png` | The same icon for the Linux Menu. |

## `tests/` - checks that nothing broke

Run them all with `python -m unittest discover tests`. No internet is needed.

| file | what it checks |
|---|---|
| `tests/support.py` | Not a test: a fake internet and a throwaway terminal that the tests share. |
| `tests/test_kathi.py` | The basics: your original commands, the sandbox, plugins, lookups, mascot and network code. |
| `tests/test_features.py` | The 0.9 features, plus a check that every file is listed here. |

## Files KATHI creates while you use it

These live in `~/.kathi/` (on Windows: `C:\Users\you\.kathi\`), not in the project.

| file or folder | what it is |
|---|---|
| `config.json` | Passive mode, disabled plugins, aliases and theme. |
| `keys.json` | Your API keys, as plain text. Never share it. |
| `history` or `history_libedit` | Commands for the arrow keys (Linux and macOS). The name depends on how Python was built. |
| `logs/system.log` | What was run and when. |
| `logs/error.log` | What went wrong, with details. |
| `plugins/` | Your own plugins: `.py` files, or folders with an `__init__.py`. |
| `workspace/` | Everything the `fs` commands can see. |
| `workspace/playbooks/` | Your own playbooks. |
| `workspace/cases/<name>/` | `notes.md`, `findings.md`, and after `case report`: `report.md`, `report.html`, `manifest.json`. |
| `workspace/exports/` | Zips made by `case export`. |

## "I want to change..."

| ...this | edit this |
|---|---|
| the welcome message | `kathi/banner.py` |
| the version or patch notes | `kathi/__init__.py` |
| the colors | `THEMES` in `kathi/ui.py` |
| add a lookup | make a plugin with `pd plugin new <name>` |
| add a playbook | a new `.kathi` file in `playbooks/` (and list it here) |
