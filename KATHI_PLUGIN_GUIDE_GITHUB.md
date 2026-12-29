# KATHI Plugin Developer Guide

**For KATHI v0.9 — Christmas Update**

A KATHI plugin adds commands to the terminal. Plugins are ordinary Python files, so if you can write a Python function, you can build a plugin.

This version of the guide keeps the original KATHI v0.9 behavior and examples, but groups related information, explains terms before using them, and uses tables and code blocks to make things easier to scan.

## Start here

If this is your first plugin, follow these sections in order:

1. [Create your first plugin](#1-create-your-first-plugin)
2. [Understand where plugins live](#2-how-kathi-finds-and-loads-plugins)
3. [Choose a file or folder plugin](#3-choose-a-single-file-or-folder-plugin)
4. [Register commands](#4-register-commands)
5. [Read arguments and show output](#5-work-with-command-arguments) and [print output](#6-show-output-to-the-user)

Come back to the later sections when your plugin needs files, network access, API keys, saved settings, tests, or packaging.

## Contents

1. [Create your first plugin](#1-create-your-first-plugin)
2. [How KATHI finds and loads plugins](#2-how-kathi-finds-and-loads-plugins)
3. [Choose a single-file or folder plugin](#3-choose-a-single-file-or-folder-plugin)
4. [Register commands](#4-register-commands)
5. [Work with command arguments](#5-work-with-command-arguments)
6. [Show output to the user](#6-show-output-to-the-user)
7. [Handle errors](#7-handle-errors)
8. [Work with files and cases](#8-work-with-files-and-cases)
9. [Use the network safely](#9-use-the-network-safely)
10. [Handle API keys and secrets](#10-handle-api-keys-and-secrets)
11. [Add health checks](#11-add-health-checks)
12. [Save plugin settings and data](#12-save-plugin-settings-and-data)
13. [Run other commands and playbooks](#13-run-other-commands-and-playbooks)
14. [Example: a single-file plugin](#14-example-a-single-file-plugin)
15. [Example: a folder plugin](#15-example-a-folder-plugin)
16. [Test your plugin](#16-test-your-plugin)
17. [Debug and troubleshoot](#17-debug-and-troubleshoot)
18. [Write a safer plugin](#18-write-a-safer-plugin)
19. [Share and build plugins](#19-share-and-build-plugins)
20. [Common mistakes to avoid](#20-common-mistakes-to-avoid)
21. [Quick API reference](#21-quick-api-reference)
22. [Release checklist](#22-release-checklist)

---

## 1. Create your first plugin

You need **Python 3.9 or newer** and the KATHI project folder.

### Step 1: Start KATHI

From the KATHI folder, run:

```
python Terminal.py
```

### Step 2: Generate a starter plugin

At the KATHI prompt, enter:

```
pd plugin new mytool
```

KATHI creates and loads this file:

- **Linux/macOS:** `~/.kathi/plugins/mytool.py`
- **Windows:** `C:\Users\you\.kathi\plugins\mytool.py`

### Step 3: Try the new command

```
mytool hello
mytool hello crow
```

The generated file should look similar to this:

```
"""My KATHI plugin."""
from kathi import ui

DESCRIPTION = 'says hello'


def register(kathi):
    @kathi.command('mytool hello', usage='mytool hello [who]', summary='say hello')
    def hello(ctx, args):
        ui.field('hello', args[0] if args else 'world')
```

### Step 4: Edit and reload

Open the file in your editor, make a change, and save it. Then run this inside KATHI:

```
pd reload
```

You do **not** need to restart KATHI after changing your plugin. The usual development cycle is:

1. Edit the plugin.
2. Save the file.
3. Run `pd reload`.
4. Try the command again.

### Optional: use a separate development home

A separate home folder helps protect your real cases, API keys, and logs while you experiment.

```
python Terminal.py --home ./devhome
```

Your development plugins will be stored in `./devhome/plugins/`.

You can also run one command and close KATHI immediately:

```
python Terminal.py --home ./devhome -c "mytool hello"
```

---

## 2. How KATHI finds and loads plugins

KATHI searches for plugins in **two locations**, in this order:

1. The `plugins/` folder inside the KATHI project. This contains the bundled plugins: `intel`, `network`, `phishing`, and `toolkit`.
2. Your personal plugin folder: `<home>/plugins`. By default, `<home>` is `~/.kathi`. You can change it with the `KATHI_HOME` environment variable or the `--home` command-line option.

### Supported plugin layouts

A plugin can be a single Python file or a Python package folder:

```
name.py
name/
    __init__.py
```

Both layouts must provide a function named `register(kathi)`.

### Plugin loading rules

| Rule | What it means |
|---|---|
| Names beginning with `_` or `.` are ignored. | Use a normal visible name for your plugin. |
| The plugin name comes from its filename or folder name. | `mytool.py` and a folder named `mytool` both have the name `mytool`. |
| Files load before subfolders, in sorted name order. | This applies to items inside a plugin folder. |
| Plugin names must be unique. | If two plugins have the same name, the second is skipped. The message is only written to the error log, and the plugin will not appear in `pd plugins`. |
| A folder with no `.py` file directly inside it is treated as data. | It will not be loaded as a plugin. |
| A folder without `__init__.py` beside a `name.py` file is treated as that plugin's helper folder. | It can hold supporting files. |
| Disabled plugins are not imported. | KATHI does not load their Python code. |

Avoid naming your plugin `network`, `intel`, `phishing`, or `toolkit`, because those names are already used by bundled plugins.

### What happens when KATHI loads a plugin?

1. KATHI imports the file or package.
2. KATHI calls `register(kathi)` once.
3. KATHI reads the optional `DESCRIPTION` value for display in `pd plugins`.
4. If an error occurs during import or `register()`, KATHI removes every command and check that the plugin added, marks the plugin as **failed**, and keeps running. You will also see a warning at startup.

### When plugins are reloaded

These commands rebuild the command list and load plugins again:

- `pd reload`
- `pd plugin enable`
- `pd plugin disable`
- `pd plugin new`

Your plugin files are reread each time; KATHI does not use a stale `.pyc` copy for them. However, third-party libraries imported by your plugin are **not** reloaded. Restart KATHI if you need to reload one of those libraries.

> **Tip:** Keep `register()` quick. Do not make network requests or read large files at the top of your plugin or inside `register()`. Those steps run every time KATHI starts or reloads plugins. Put slower work inside the command handler instead.

---

## 3. Choose a single-file or folder plugin

Use a **single Python file** for a small plugin with a few commands. Use a **folder plugin** when you need multiple Python files or supporting data files.

### Example folder layout

```
~/.kathi/plugins/
└── mytool/
    ├── __init__.py       # register(kathi) goes here
    ├── lookups.py
    ├── parsers/
    │   ├── __init__.py   # optional
    │   └── email.py
    └── data/
        └── words.txt
```

Create a starter folder plugin with:

```
pd plugin new mytool folder
```

### Import files from your own plugin

Inside a folder plugin, imports of your own files **must be relative**:

```
from .lookups import dns       # correct
from .parsers import email     # correct
from ..lookups import dns      # correct, from inside parsers/

import lookups                 # incorrect: ModuleNotFoundError
from lookups import dns        # incorrect
```

Imports from KATHI itself should be absolute:

```
from kathi import ui
from kathi.errors import KathiError
```

### Find data files reliably

Build the path from the location of your Python file. Do not assume the current working directory will be the plugin folder.

```
from pathlib import Path

DATA = Path(__file__).resolve().parent / 'data' / 'words.txt'
```

### Naming and import limitations

- A folder plugin name may contain only letters, numbers, and underscores (`_`).
- If you download a folder named `mytool-main` from GitHub, rename it to `mytool`.
- A single-file plugin cannot use relative imports.

---

## 4. Register commands

KATHI passes a small object, usually named `kathi`, into your plugin's `register()` function.

You mainly use two decorators:

| Decorator | Purpose |
|---|---|
| `kathi.command(name, **options)` | Registers a command users can run. |
| `kathi.check(name)` | Registers a health check that appears in `si doctor`. |

### Basic command structure

```
def register(kathi):
    @kathi.command('mytool scan', usage='mytool scan <thing>', min_args=1,
                   summary='what it does')
    def scan(term, args):
        ...
```

### Command naming rules

- A command name must contain **1 to 4 words**.
- Command names are case-insensitive. For example, `MyTool Scan` works.
- The first word is the command group. `pd help mytool` lists commands in that group, and new groups automatically appear in `pd help`.
- You cannot replace a built-in command. If your command name or alias is already taken, **the entire plugin fails to load**.
- KATHI chooses the longest matching command name. For example, if you register both `mytool scan` and `mytool scan deep`, then `mytool scan deep x` runs the second command.
- Be careful when adding a longer command to an existing group. A command such as `nt dns mx` takes input that might otherwise have gone to `nt dns`.
- Choose a short, distinctive group name to avoid conflicts. Existing groups include `pd`, `cs`, `ol`, `si`, `fs`, `case`, `nt`, and `tk`. You may add commands to `nt` or `tk`, but a new group is safer.

### Command options

Pass options to `@kathi.command(...)` to control how a command behaves.

| Option | Default | What it does |
|---|---|---|
| `usage` | The command name | Text shown in help and when the user enters invalid arguments. |
| `summary` | `''` | Short description shown in help. |
| `aliases` | `()` | Other names for the same command. Must be a **tuple**. |
| `contact` | `'offline'` | Network contact level: `'offline'`, `'passive'`, or `'active'`. See [Using the network safely](#9-use-the-network-safely). |
| `min_args` | `0` | Minimum number of arguments. KATHI displays the usage line if fewer are provided. |
| `raw` | `False` | Passes the remaining command text as one unparsed string. See [command arguments](#5-work-with-command-arguments). |
| `redirect` | `True` | Allows output redirection, such as `command > file.txt`. |
| `record` | `False` | Saves successful command output to the open case. |
| `files` | `False` | Enables Tab completion for workspace filenames. |
| `secret` | `False` | Prevents command arguments from being written to logs. |

A misspelled option, such as `sumary=...`, raises `TypeError` and causes the plugin to fail to load.

> **Common mistake — one-item aliases:** Python needs a trailing comma to make a one-item tuple.

```
aliases=('mt',)     # correct: one alias, "mt"
aliases=('mt')      # incorrect: this is a string, so the aliases become "m" and "t"
```

---

## 5. Work with command arguments

Every command handler uses the same two-argument structure:

```
def handler(term, args):
    ...
```

- `term` is the running KATHI Terminal object. The starter template calls it `ctx`, but you can choose the variable name.
- `args` is a list of strings containing the words typed after the command.

KATHI ignores the handler's return value. Use `print()` or KATHI's UI helpers to show information to the user.

### Normal argument handling

By default, KATHI splits the text after the command like a shell would:

```
mytool scan one "two words" C:\temp\x.txt
```

The handler receives:

```
args == ['one', 'two words', 'C:\\temp\\x.txt']
```

Quoted words stay together, and backslashes are preserved so Windows paths work. If the user leaves a quote open, KATHI reports `unfinished quote`.

`min_args` checks only the **minimum** number of arguments. Your code must check whether there are too many:

```
if len(args) != 1:
    raise UsageError()
```

KATHI does not provide built-in command flags. Check for options such as `-r` or `--all` yourself:

```
deep = '--deep' in args
args = [a for a in args if a != '--deep']
```

### Raw argument handling (`raw=True`)

Set `raw=True` when you want the remaining command text exactly as the user typed it, rather than split into separate words.

For a raw command:

```
args == []                         # the user typed nothing after the command
args == ['all of "it", as typed'] # the user typed this text
```

There are two important details:

1. With `raw=True`, `args` can contain **no more than one item**. Therefore, `min_args=2` or higher will always fail. Use `min_args=1` and split the text yourself if needed:

   ```python
   parts = args[0].split(None, 1)
   if len(parts) < 2:
       raise UsageError()
   ```

2. Output redirection is still enabled by default. A line such as `note this > that` will save output to a file called `that`. For free-text commands, use `redirect=False` if you do not want this behavior.

---

## 6. Show output to the user

Import KATHI's UI helpers with:

```
from kathi import ui
```

### Available UI helpers

| Helper | What it displays or does |
|---|---|
| `ui.heading('Title')` | A bold heading in the theme color. |
| `ui.field('label', value)` | An aligned label-and-value row. |
| `ui.item(value)` | A single indented line. |
| `ui.table(('a', 'b'), rows)` | A table. Each row must have the same number of cells as there are headers. |
| `ui.info('...')` | Dim informational text. |
| `ui.ok('...')` | Green success message. |
| `ui.warn('...')` | Yellow warning message. |
| `ui.error('...')` | Red error-style message. **This does not make the command fail.** |
| `ui.safe(text, multiline=False)` | Removes terminal control characters from text. |
| `ui.paint(text, 'bold', 'red')` | Applies color or style, but does **not** clean the text. |
| `ui.clear()` | Clears the screen. |

Styles available with `ui.paint()` are: `bold`, `dim`, `red`, `green`, `yellow`, `blue`, `magenta`, and `cyan`.

### Keep outside data from changing the terminal display

Data from outside KATHI—such as DNS records, web pages, file contents, filenames, and email headers—can contain control characters that alter the user's terminal screen.

KATHI cleans these UI outputs automatically:

- `heading`, `item`, `info`, `ok`, `warn`, and `error`: the entire text is cleaned.
- `field`: the value is cleaned, but the label is not.
- `table`: the row values are cleaned, but the headers are not.

These are **not** cleaned automatically:

- The label passed to `ui.field()`
- The headers passed to `ui.table()`
- Text passed to `ui.paint()`
- Plain `print()` output

If outside data is used in one of those places, clean it first:

```
ui.field(ui.safe(header_name), header_value)
print(ui.safe(long_text, multiline=True))
```

Use `print()` and KATHI's UI helpers rather than `sys.__stdout__` or `sys.stderr`. KATHI captures normal printed output so it can save it to files and cases. Output sent through other streams is left out. Progress bars and spinners should also be avoided for the same reason.

---

## 7. Handle errors

Import the available error types with:

```
from kathi.errors import KathiError, UsageError, NotFound
```

### Choose the right error

| Error | When to use it | What the user sees |
|---|---|---|
| `KathiError('message')` | A command cannot complete, such as when a file is empty. | One red line, no traceback. The error is written to the error log. |
| `UsageError()` | The user entered the wrong number or format of arguments. | The command's usage line. |
| `UsageError('message')` | You want to show an additional explanation for incorrect usage. | The message, along with the usage information. |
| `NotFound` | A network service returned HTTP 404. It is a type of `KathiError`. | Catch it when a missing result is normal for your command. |

Example: treat a 404 as an ordinary “nothing found” result:

```
try:
    data = term.net.get_json(url)
except NotFound:
    ui.info('nothing known')
    return
```

Any other exception is caught by KATHI. The user sees the exception name, and the full traceback is written to the log. View it with `si error logs`.

Pressing `Ctrl+C` prints `cancelled`.

> **Important:** Never call `sys.exit()` inside a command. It is not caught and will close KATHI.

To mark a command as failed, **raise an exception**. Showing `ui.error(...)` and then returning still counts as success. KATHI may save the output, and playbooks will not treat that step as failed.

---

## 8. Work with files and cases

KATHI stores user files in a sandbox called the **workspace**, located at `<home>/workspace`.

When a command works with a file named by the user, use `term.files`. This keeps the command within the workspace instead of allowing it to access arbitrary file paths on the computer.

### Workspace helpers

| Helper or property | What it returns or does |
|---|---|
| `term.files.root` | The workspace folder as a `Path`. |
| `term.files.cwd` | The user's current workspace folder as a `Path`. |
| `term.files.resolve(path)` | A `Path`, or raises `KathiError` if the path is outside the workspace. It does not check whether the path exists. |
| `term.files.file(path)` | Like `resolve()`, but also requires the path to be an existing file. |
| `term.files.write(path, text, append=False)` | Writes text and returns the resulting `Path`. Set `append=True` to add to an existing file. |
| `term.files.virtual(path)` | Returns a workspace-style path for messages, such as `/cases/demo/x.txt`. |
| `term.files.import_file(source, name=None)` | Copies a file from the disk into the workspace. |

### Understand workspace paths

- A path beginning with `/` is relative to the workspace root.
- Any other path is relative to the user's current workspace folder.

**Cases change the current folder.** For example, after the user runs `case new demo`, the relative path `a.txt` means `/cases/demo/a.txt`. To refer to a file in the workspace root while inside that case, use `/a.txt`.

When reading files, set a maximum file size so a huge file cannot freeze the terminal. Use `errors='replace'` when reading text so unusual bytes do not crash the command.

### Case helpers

| Helper or property | What it does |
|---|---|
| `term.cases.current` | The name of the open case, or `None` if no case is open. |
| `term.cases.names()` | Returns all case names. |
| `term.cases.note(text)` | Adds a timestamped note to the open case. |
| `term.cases.path(name)` | Returns the folder for a case. |

### Automatically record command output

Set `record=True` on a lookup command and KATHI will save its output to the open case automatically, but only if a case is open and the command succeeds. You do not need to write extra recording code. Commands with `record=True` also appear in `si list`.

To save evidence files yourself, write them into the current folder using `term.files.write()`. When the user is in a case folder, those files are included in the case's SHA-256 manifest the next time `case report` is run.

> **Security warning:** Do not combine `record=True` with `secret=True`. The case saves the full command line, including its arguments.

---

## 9. Use the network safely

When you register a command, use its `contact` option to tell KATHI what kind of network activity it performs.

### Choose the right contact level

| Setting | Meaning |
|---|---|
| `contact='offline'` | Nothing leaves the computer. |
| `contact='passive'` | Your plugin asks a third-party service. The target itself is not contacted. |
| `contact='active'` | Your plugin connects to the target itself. |

The command `cs passive on` blocks commands marked `active`.

**The `contact` setting is only a label.** KATHI cannot inspect your code and determine what it really does. If your command contacts a target but is marked `offline`, you defeat the user's protection. When a command could perform active contact, mark it as `active`.

### Built-in `term.net` helpers

These helpers use Python's standard library and have a **20-second timeout**.

| Helper | What it does |
|---|---|
| `term.net.get_json(url)` | Makes a GET request and parses the response as JSON. |
| `term.net.get_json(url, headers={'x-apikey': key})` | Same as above, with request headers. |
| `term.net.head(url)` | Makes one request and returns `(status, headers)`. It tries HEAD, then GET. Redirects are not followed. |
| `term.net.certificate(host, port=443)` | Connects with TLS and returns version and certificate details. |

Additional details for `get_json()`:

- Only `http` and `https` URLs are accepted.
- Responses are limited to 8 MB.
- When you pass headers, redirects are **not** followed. This prevents an API key from being forwarded to another server.
- HTTP 404 raises `NotFound`.
- HTTP 429 and other errors raise `KathiError`.

Use `term.net` whenever possible. Tests can replace it with a fake network object.

### Clean hostnames and protect private IP addresses

KATHI provides helper functions in `kathi.targets`:

```
from kathi.targets import (
    clean_host, as_ip, public_ip, refang, defang, query_dns
)
```

| Helper | What it does |
|---|---|
| `clean_host(value)` | Accepts a hostname such as `example.com`, a URL such as `https://example.com/x`, or a defanged hostname such as `example[.]com`. Raises an error for invalid input. |
| `as_ip(value)` | Returns an IP address object, or `None` if the value is not an IP address. |
| `public_ip(address)` | Raises an error for private or reserved IP addresses. Call this before sending an IP address anywhere. |
| `refang(text)` / `defang(text)` | Converts between defanged and normal URL forms, such as `hxxp[:]//a[.]com` and `http://a.com`. |
| `query_dns(net, name, type)` | Returns DNS records as a list of strings, using `dns.google`. Supported types: `A`, `NS`, `CNAME`, `SOA`, `MX`, `TXT`, `AAAA`, and `CAA`. A missing name raises `KathiError`. |

### Encode user input before putting it in a URL

Always URL-encode user-provided values that become part of a URL:

```
from urllib.parse import quote

url = f'https://api.example.com/v1/search?q={quote(value, safe="")}'
```

`api.example.com` is only a placeholder. Replace it with the service you actually use.

### Making POST requests

`term.net` supports reading data, but it does not provide a POST helper. If your service requires POST requests, the following helper follows the same safety rules.

Put this code in your plugin. A fake `term.net` object will **not** intercept these requests, so replace or mock `post_json()` itself in your tests.

**Example file: `post_json.py`**

```
import json
import urllib.error
import urllib.request

from kathi.errors import KathiError
from kathi.net import MAX_BYTES, USER_AGENT


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def post_json(url, payload, headers=None, timeout=20):
    if not url.startswith('https://'):
        raise KathiError('only https addresses are allowed')
    request = urllib.request.Request(
        url, data=json.dumps(payload).encode(), method='POST',
        headers={'User-Agent': USER_AGENT, 'Content-Type': 'application/json',
                 **(headers or {})})
    opener = urllib.request.build_opener(_NoRedirect)   # never forward a key
    try:
        with opener.open(request, timeout=timeout) as response:
            data = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as err:
        err.close()
        raise KathiError(f'{request.host} answered {err.code}') from None
    except (OSError, ValueError):
        # don't show the error text: it can contain your header
        raise KathiError(f'could not reach {request.host}') from None
    if len(data) > MAX_BYTES:
        raise KathiError(f'{request.host}: answer too large')
    try:
        return json.loads(data)
    except ValueError:
        raise KathiError(f'{request.host}: did not answer with JSON') from None
```

Check the terms of any service you use. Tell users when a service is limited to non-commercial use or has rate limits.

---

## 10. Handle API keys and secrets

Never put an API key directly in your plugin's source code. Users should save their own keys through KATHI:

```
cs key set myservice
```

The service name must be **2–30 characters** and may contain only lowercase letters (`a-z`), numbers (`0-9`), and underscores (`_`).

### Read a saved key

```
key = term.keys.get('myservice')
if not key:
    raise KathiError('no key yet, run: cs key set myservice')

data = term.net.get_json(url, headers={'x-apikey': key})
```

### Key storage rules

- The environment variable `KATHI_KEY_MYSERVICE` takes priority over the saved key.
- Keys must be 8–200 characters long and contain only letters, digits, underscores (`_`), and hyphens (`-`). KATHI 0.9 cannot store keys containing other characters, such as `.` or `:`.
- KATHI stores keys as plain text in `<home>/keys.json`.
- Send keys in request headers, not in the URL.
- Never print a key or include it in an error message.

If a command must accept sensitive information on the command line, set `secret=True`. KATHI will then log only the command name, not its arguments.

An even safer option is to ask for the value with Python's `getpass.getpass()`, so the user does not type it into the command line at all.

---

## 11. Add health checks

If your plugin depends on an external service, you can register a health check. Users can run these checks with `si doctor`.

Example:

```
@kathi.check('myservice')
def check_myservice(term):
    key = term.keys.get('myservice')
    if not key:
        return 'skipped, no key'
    answer = term.net.get_json(URL, headers={'x-apikey': key})
    if 'data' not in answer:
        raise KathiError('the answer has a different shape than expected')
```

Health check rules:

- Return nothing when the check succeeds, or return a short string to display to the user.
- Raise `KathiError` to report a failure.
- Every check name must be unique across all plugins.
- Use a harmless, fixed test value. Health checks run even when passive mode is enabled, so they must **never contact a user's target**.

---

## 12. Save plugin settings and data

KATHI does not provide a dedicated plugin settings API. The suggested approach is to save your plugin's settings in its own JSON file inside the KATHI data folder.

```
import json


def load(term):
    try:
        return json.loads((term.home / 'mytool.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def save(term, data):
    (term.home / 'mytool.json').write_text(json.dumps(data, indent=2),
                                           encoding='utf-8')
```

Do **not** store user data inside the plugin folder:

- Users may replace that folder when updating the plugin.
- Bundled plugins are read-only inside the built program.

Also, module-level variables are reset every time the user runs `pd reload`. Save anything that needs to persist in a file instead.

---

## 13. Run other commands and playbooks

### Run another KATHI command

Use `term.execute()` to run another command. It returns `False` if that command failed.

```
term.execute('nt dns example.com')
```

Be careful when building the command string from outside data. A value containing quotes or text such as `> name` could change what the command does.

When you only need the result of a helper, importing and calling the helper directly—such as `query_dns`—is safer than building a command string.

### Use a playbook

A playbook is a text file containing KATHI commands. Use `{1}`, `{2}`, and so on as placeholders for arguments.

Example playbook:

```
# DNS and registration information for one domain
nt dns {1}
nt rdap {1}
```

Users can store their own playbooks in the workspace's `/playbooks` folder. Each playbook uses the `.kathi` extension and can be named by the user.

A plugin can also include a playbook and expose it through a command:

```
from pathlib import Path

ROUTINE = Path(__file__).resolve().parent / 'routine.kathi'

@kathi.command('mytool all', usage='mytool all <domain>', min_args=1,
               summary='run my whole routine')
def run_all(term, args):
    term.run_script(ROUTINE, args)
```

Playbooks can be nested up to **3 levels deep**.

---

## 14. Example: a single-file plugin

This example creates a plugin named `wordtool`. It counts the lines and words in a workspace file and can search that file for a word.

Save the following as `<home>/plugins/wordtool.py`, then run `pd reload`.

**File: `wordtool.py`**

```
"""Count lines and find words in workspace files."""
from kathi import ui
from kathi.errors import KathiError

DESCRIPTION = 'line counts and word search'

MAX_BYTES = 2_000_000


def read_text(term, name):
    path = term.files.file(name)          # sandboxed, fails if missing
    if path.stat().st_size > MAX_BYTES:
        raise KathiError('that file is too large (2 MB limit)')
    return path.read_text(encoding='utf-8', errors='replace')


def register(kathi):
    @kathi.command('word count', usage='word count <file>', min_args=1,
                   files=True, record=True, summary='count lines and words')
    def count(term, args):
        text = read_text(term, args[0])
        ui.heading(f'counts for {args[0]}')
        ui.field('lines', len(text.splitlines()))
        ui.field('words', len(text.split()))

    @kathi.command('word find', usage='word find <file> <word>', min_args=2,
                   files=True, record=True, summary='show lines containing a word')
    def find(term, args):
        needle = args[1].lower()
        lines = read_text(term, args[0]).splitlines()
        hits = [(n, line) for n, line in enumerate(lines, 1) if needle in line.lower()]
        if not hits:
            ui.info('no matches')
            return
        ui.table(('line', 'text'), hits[:50])
```

### Try the commands

```
fs write a.txt hello world
word count a.txt
word find a.txt hello
word count a.txt > counts.txt
```

---

## 15. Example: a folder plugin

This example plugin, called `mailcheck`, gives a simple grade for how well a domain is protected against email spoofing. It demonstrates:

- A plugin split across multiple Python files
- A separate data file
- A health check
- DNS lookups
- A batch command that checks multiple domains

> **Important:** The grading logic is intentionally simple. Treat it as a teaching example, not as a security verdict.

### Folder layout

```
<home>/plugins/mailcheck/
├── __init__.py
├── checks.py
└── data/
    └── providers.txt
```

### Main plugin file: `mailcheck/__init__.py`

```
"""mailcheck: how well is a domain protected against email spoofing?"""
from pathlib import Path

from kathi import ui
from kathi.errors import KathiError, UsageError
from kathi.targets import clean_host

from .checks import grade, lookup_mail

DESCRIPTION = 'MX, SPF and DMARC checks for domains'

HERE = Path(__file__).resolve().parent
PROVIDERS = HERE / 'data' / 'providers.txt'
MAX_DOMAINS = 25


def load_providers():
    """{ending of a mail server name: provider}"""
    found = {}
    for line in PROVIDERS.read_text(encoding='utf-8').splitlines():
        if line.strip() and not line.startswith('#'):
            ending, _, name = line.partition(' ')
            found[ending] = name.strip()
    return found


def provider_of(server, providers):
    server = server.rstrip('.').lower()
    for ending, name in providers.items():
        if server == ending or server.endswith('.' + ending):
            return name
    return 'unknown'


def register(kathi):
    @kathi.check('mailcheck dns')
    def health(term):
        if not lookup_mail(term.net, 'gmail.com')['mx']:
            raise KathiError('answered, but without MX records')

    @kathi.command('mail check', usage='mail check <domain>', min_args=1,
                   contact='passive', record=True,
                   summary='MX, SPF and DMARC of one domain')
    def check(term, args):
        host = clean_host(args[0])
        result = lookup_mail(term.net, host)
        providers = load_providers()
        ui.heading(f'mail setup of {host}')
        for server in result['mx']:
            ui.field('mx', f'{server}  ({provider_of(server, providers)})')
        if not result['mx']:
            ui.field('mx', 'none')
        ui.field('SPF', result['spf'] or 'missing')
        ui.field('DMARC', result['dmarc'] or 'missing')
        ui.field('grade', grade(result))

    @kathi.command('mail batch', usage='mail batch <file of domains>', min_args=1,
                   contact='passive', record=True, files=True,
                   summary='grade every domain in a file')
    def batch(term, args):
        text = term.files.file(args[0]).read_text(encoding='utf-8', errors='replace')
        lines = [s.strip() for s in text.splitlines()
                 if s.strip() and not s.startswith('#')]
        if len(lines) > MAX_DOMAINS:
            ui.warn(f'only the first {MAX_DOMAINS} of {len(lines)} are checked')
        rows = []
        for line in lines[:MAX_DOMAINS]:
            try:
                host = clean_host(line)
                rows.append((host, grade(lookup_mail(term.net, host))))
            except KathiError as err:        # one bad line must not stop the rest
                rows.append((line, f'error: {err}'))
        ui.table(('domain', 'grade'), rows)

    @kathi.command('mail provider', usage='mail provider <mail server name>',
                   min_args=1, summary='who runs a mail server (offline)')
    def provider(term, args):
        if len(args) != 1:
            raise UsageError()
        ui.field('provider', provider_of(args[0], load_providers()))
```

### Lookup and scoring code: `mailcheck/checks.py`

This file contains the lookup and scoring logic. It does not print anything, which makes it easier to test.

```
from kathi.errors import KathiError
from kathi.targets import query_dns


def txt_record(net, name, start):
    """The first TXT record beginning with `start`, or None."""
    try:
        records = query_dns(net, name, 'TXT')
    except KathiError as err:
        if 'NXDOMAIN' in str(err):       # a missing _dmarc name is normal
            return None
        raise
    for record in records:
        text = record.strip('"')
        if text.lower().startswith(start.lower()):
            return text
    return None


def lookup_mail(net, host):
    # an MX answer looks like "10 mail.example.com."
    mx = [record.split()[-1] for record in query_dns(net, host, 'MX')]
    return {
        'mx': mx,
        'spf': txt_record(net, host, 'v=spf1'),
        'dmarc': txt_record(net, f'_dmarc.{host}', 'v=DMARC1'),
    }


def grade(result):
    spf, dmarc = result['spf'], (result['dmarc'] or '').replace(' ', '').lower()
    if spf and ('p=reject' in dmarc.split(';') or 'p=quarantine' in dmarc.split(';')):
        return 'good'
    if spf or dmarc:
        return 'partial'
    return 'weak'
```

### Provider data: `mailcheck/data/providers.txt`

```
# mail server name ending, then the provider
google.com Google Workspace
googlemail.com Google
outlook.com Microsoft 365
pphosted.com Proofpoint
mimecast.com Mimecast
protonmail.ch Proton
```

### Try the commands

```
mail check example.com
mail batch domains.txt          # one domain per line
mail provider mx.pphosted.com
```

Ideas for extending this example:

- Add more providers to `providers.txt`.
- Add a DKIM check for a selector supplied by the user.
- Save batch results as a CSV file with `term.files.write()`.

---

## 16. Test your plugin

You do not need an internet connection to test a plugin. KATHI's `Terminal()` can accept a fake `net` object and a separate data folder. This lets you load a plugin into a temporary KATHI environment and run commands against predictable test responses.

The following test file is for the `mailcheck` example.

**File: `test_mailcheck.py`**

```
"""Tests for the mailcheck plugin. No internet needed.

    python test_mailcheck.py /path/to/kathi-terminal /path/to/mailcheck
"""
import contextlib
import io
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

KATHI = Path(sys.argv.pop(1)).resolve()
PLUGIN = Path(sys.argv.pop(1)).resolve()
sys.path.append(str(KATHI))

from kathi.app import Terminal      # noqa: E402


class FakeNet:
    """Answers DNS questions from a dictionary and remembers what was asked."""
    ANSWERS = {
        ('good.example', 'MX'): [(15, '10 aspmx.l.google.com.')],
        ('good.example', 'TXT'): [(16, 'v=spf1 -all')],
        ('_dmarc.good.example', 'TXT'): [(16, 'v=DMARC1; p=reject')],
    }

    def __init__(self):
        self.asked = []

    def get_json(self, url, headers=None):
        self.asked.append(url)
        query = dict(p.split('=') for p in url.split('?')[1].split('&'))
        answers = self.ANSWERS.get((query['name'], query['type']), [])
        return {'Status': 0, 'Answer': [{'type': t, 'data': d} for t, d in answers]}


class MailCheckTest(unittest.TestCase):
    def setUp(self):
        temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, temp)
        shutil.copytree(PLUGIN, temp / 'plugins' / 'mailcheck')
        self.net = FakeNet()
        self.term = Terminal(temp, net=self.net)

    def run_line(self, line):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            ok = self.term.execute(line)
        return ok, out.getvalue()

    def test_loads(self):
        self.assertEqual(self.term.plugins['mailcheck'].status, 'loaded')

    def test_good_domain(self):
        ok, out = self.run_line('mail check good.example')
        self.assertTrue(ok, out)
        self.assertIn('Google Workspace', out)
        self.assertIn('good', out)

    def test_bare_domain_is_weak(self):
        self.assertIn('weak', self.run_line('mail check bare.example')[1])

    def test_passive_mode_still_allows_third_party_lookups(self):
        self.run_line('cs passive on')
        self.assertTrue(self.run_line('mail check good.example')[0])

    def test_bad_input_sends_nothing(self):
        self.assertFalse(self.run_line('mail check not_a_domain')[0])
        self.assertEqual(self.net.asked, [])


if __name__ == '__main__':
    unittest.main()
```

### Run the test

Keep `test_mailcheck.py` **outside** the plugin folder, then run:

```
python test_mailcheck.py /path/to/kathi-terminal /path/to/mailcheck
```

### What should you test?

- The plugin loads successfully (`status == 'loaded'`).
- Good input, bad input, and empty results.
- Bad or private input sends **nothing** over the network.
- Active commands are blocked when `cs passive on` is enabled.
- Hostile text, such as `\x1b[2J`, never reaches the screen uncleaned.
- A missing API key produces a helpful message.

To run KATHI's own test suite from the KATHI project folder:

```
python -m unittest discover tests
```

The file `tests/support.py` contains a `TerminalCase` class and a `FakeNet` object you can use as examples.

---

## 17. Debug and troubleshoot

When a plugin does not work, start with these three commands:

| Command | What it tells you |
|---|---|
| `pd plugins` | Which plugins are loaded, disabled, or failed? |
| `si error logs 50` | What is the full error traceback? |
| `pd reload` | Reload the plugin after an edit. |

A `print()` statement inside a command is also a useful debugging tool.

### Common problems and likely causes

| What you see | Likely cause or fix |
|---|---|
| Plugin status is `failed`. | Check `si error logs`. |
| `has no attribute 'register'` | The plugin is missing `register(kathi)`, or the function name is misspelled. |
| `already belongs to core` | A command name or alias is already in use. |
| `No module named 'helper'` | Use a relative import, such as `from .helper import ...`. |
| `has no __init__.py` | The folder plugin is missing its `__init__.py` file. |
| KATHI asks you to rename the folder. | The folder name contains `-` or `.`. |
| Plugin is not listed at all. | Its name may begin with `_` or `.`, it may duplicate another plugin's name, or its folder may not contain a `.py` file directly inside it. |
| `command not found` | You may have forgotten `pd reload`, or the plugin may have failed to load or be disabled. |
| The command always prints its usage line. | `min_args` may be too high. Check this especially when using `raw=True`. |
| Output is saved to an unexpected file. | The text may contain ` > `. Set `redirect=False` if redirection is not wanted. |
| `no such file` while a case is open. | Use `/name` to refer to a file in the workspace root. |
| `dataclass AttributeError 'NoneType'` | See [Common mistakes to avoid](#20-common-mistakes-to-avoid). |

### Disable a plugin without deleting it

```
pd plugin disable mytool
pd plugin enable mytool
```

---

## 18. Write a safer plugin

> **Important: KATHI plugins are not sandboxed.** A plugin is ordinary Python code and has the same access to the computer as the user running it. The filesystem sandbox limits KATHI's filesystem commands; it does not restrict what plugin code itself can access. Only install plugins you have read or trust.

Use these practices when building and sharing plugins:

- Use `term.files` when working with files named by the user.
- Never run outside data as code. Do not use `eval`, `exec`, `pickle.loads`, or `os.system` with outside data. If you need to start another program, pass an argument list to `subprocess` and do not use `shell=True`.
- Never open a link or attachment just to inspect it.
- Defang suspicious links before printing them. For example: `ui.item(defang(url))`.
- Clean outside data before displaying it. Pay special attention to labels and table headers; see [Show output to the user](#6-show-output-to-the-user).
- Limit the size of files you read and the number of results you process.
- Set the correct `contact` level, and call `public_ip()` before sending an IP address anywhere.
- Tell users in your README which services receive their queries.
- Remember that commands are logged. Only investigate systems you are allowed to investigate.

---

## 19. Share and build plugins

### Share a plugin with someone else

You can share either:

- A single `.py` plugin file, or
- The entire plugin folder as a ZIP file.

To install it, the recipient copies it into `<home>/plugins` and runs:

```
pd reload
```

Include a short README that explains the available commands, which services the plugin uses, and which API keys (if any) are required.

### Install third-party Python packages

When running KATHI from source, install third-party packages into the same Python environment that runs KATHI.

KATHI itself has no dependencies, so consider carefully whether your plugin really needs an extra package. If a package is missing, show a helpful message from inside the command rather than when the plugin file is first imported:

```
try:
    import yaml
except ImportError:
    raise KathiError('this command needs: pip install pyyaml') from None
```

### Python version compatibility

KATHI supports Python **3.9 and newer**. To remain compatible with Python 3.9, avoid:

- `match` statements
- `str | None` type hints

### Plugins in the built program

Plugins placed in `<home>/plugins` work with the built KATHI program (`KATHI.exe` or the Linux build) without rebuilding it. However, these plugins can only use the standard library there, and some Python features or modules are not included—for example, `tkinter` and `venv`.

### Add a plugin to the KATHI project itself

If you want your plugin to become part of KATHI:

1. Copy it into the project's `plugins/` folder.
2. Add every new file to `FILES.md` using backticks and a path relative to the project root. Add every command to `COMMANDS.txt`. The tests will fail if you skip this.
3. Add tests, then run:

   ```bash
   python -m unittest discover tests
   ```

4. Rebuild KATHI:

   ```bash
   python build_exe.py
   ```

   The build script itself requires Python 3.10 or newer.

---

## 20. Common mistakes to avoid

Keep these details in mind while developing. They are easy to overlook and can stop a plugin from loading or make a command behave unexpectedly.

1. **A one-item alias needs a comma.** Use `aliases=('x',)`, not `aliases=('x')`.
2. **Raw commands cannot require two or more arguments.** With `raw=True`, `args` contains at most one item, so `min_args=2` will never succeed.
3. **Raw commands still support output redirection by default.** `note this > that` may redirect output to a file named `that`. Use `redirect=False` when appropriate.
4. **Plugin names must be unique.** A duplicate plugin is skipped, and the message appears only in the error log.
5. **A command name conflict can fail the entire plugin.** It does not only disable the conflicting command.
6. **Use relative imports for your own files.** For example, `from .x import y`.
7. **Opening a case changes the starting point for relative paths.** Use `/name` when you mean a file in the workspace root.
8. **Some UI helpers clean only part of the output.** `ui.field()` cleans its value but not its label; table headers also need cleaning.
9. **Do not call `sys.exit()` inside a command.** It closes KATHI.
10. **Single-file plugins have a `dataclass` limitation.** In a single-file plugin, `from __future__ import annotations` (or other string type hints) together with `@dataclass` fails to load. Remove that import and any quoted hints, or use a folder plugin, where it works.

---

## 21. Quick API reference

This section is a compact reminder of the main objects and helpers available to a plugin. For explanations and examples, use the section links below.

### Your plugin module

| Name | Purpose |
|---|---|
| `register(kathi)` | Required function. KATHI calls it to register your commands and checks. |
| `DESCRIPTION = '...'` | Optional description shown by `pd plugins`. |

### The `kathi` object inside `register()`

| Method | Purpose |
|---|---|
| `kathi.command(name, usage, summary, aliases, contact, min_args, raw, redirect, record, files, secret)` | Registers a command. See [Register commands](#4-register-commands). |
| `kathi.check(name)` | Registers a health check. See [Add health checks](#11-add-health-checks). |

### The `term` object inside command handlers and checks

| Attribute or method | Purpose |
|---|---|
| `term.files` | Workspace file access. See [Work with files and cases](#8-work-with-files-and-cases). |
| `term.cases` | Case information and notes. See [Work with files and cases](#8-work-with-files-and-cases). |
| `term.net` | Network helpers. See [Use the network safely](#9-use-the-network-safely). |
| `term.keys` | API key access: `get(service)` and `names()`. See [Handle API keys and secrets](#10-handle-api-keys-and-secrets). |
| `term.home` | KATHI data folder as a `Path`. See [Save plugin settings and data](#12-save-plugin-settings-and-data). |
| `term.config` | KATHI settings, such as `term.config['passive']`. Read-only; store your own settings in your own file. |
| `term.logs` | Logging helpers: `system(message)`, `error(message)`, and `tail(name, count)`. |
| `term.execute(line)` | Runs another KATHI command. |
| `term.run_script(path, args)` | Runs a playbook. |
| `term.running` | Set to `False` to close KATHI. |

### KATHI modules and helpers

| Module or name | Available items |
|---|---|
| `kathi.ui` | `heading`, `field`, `item`, `table`, `info`, `ok`, `warn`, `error`, `safe`, `paint`, `clear`, `strip_ansi` |
| `kathi.errors` | `KathiError`, `UsageError`, `NotFound` |
| `kathi.targets` | `refang`, `defang`, `clean_host`, `as_ip`, `public_ip`, `query_dns`, `HOSTNAME`, `RECORD_TYPES` |
| `kathi.storage` | `sha256_of(path)`, `now()` (returns a timestamp string) |
| `kathi.net` | `USER_AGENT`, `MAX_BYTES` |
| `kathi` | `VERSION` |

Anything not listed in this reference is internal and may change between versions.

---

## 22. Release checklist

Before sharing or publishing your plugin, check each item:

- [ ] `pd plugins` shows the plugin as loaded and displays its `DESCRIPTION`.
- [ ] Every command has a useful `usage` and `summary`. Check that `pd help <group>` reads well.
- [ ] Every command that uses the network has the correct `contact` value.
- [ ] Outside data is cleaned before display, and suspicious links are defanged.
- [ ] Invalid input raises `KathiError` or `UsageError` instead of producing an unexplained traceback.
- [ ] No API keys are stored in the source code, printed, or logged.
- [ ] The plugin works when a case is open, including recording and relative file paths.
- [ ] `pd plugin disable` and `pd plugin enable` work as expected.
- [ ] Tests pass without requiring an internet connection.
- [ ] The README lists the plugin's commands, services, and required API keys.

Happy building!
