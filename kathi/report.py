"""Turns a case report into a web page.

It only understands the small set of Markdown that KATHI writes itself:
headings, "- " lists, `code` and ~~~~ blocks. Everything is escaped, so text
collected from strangers cannot become HTML.
"""
import html
import re

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>{title}</title>
<style>
body {{ font: 16px/1.5 system-ui, sans-serif; max-width: 52rem; margin: 2rem auto; padding: 0 1rem; }}
h1 {{ color: #45328a; border-bottom: 2px solid #45328a; }}
pre {{ background: #17161c; color: #e4e2ee; padding: 1rem; border-radius: 6px; overflow-x: auto; }}
code {{ font-family: ui-monospace, Consolas, monospace; overflow-wrap: anywhere; }}
</style>
</head>
<body>
{body}
</body>
</html>
"""


def _inline(text):
    return re.sub(r'`([^`]*)`', r'<code>\1</code>', html.escape(text))


def to_html(markdown, title):
    out, in_code, in_list = [], False, False
    for line in markdown.split('\n'):
        if in_list and not line.startswith('- '):
            out.append('</ul>')
            in_list = False
        if line == '~~~~':
            out.append('</pre>' if in_code else '<pre>')
            in_code = not in_code
        elif in_code:
            out.append(html.escape(line))
        elif line.startswith('- '):
            if not in_list:
                out.append('<ul>')
                in_list = True
            out.append(f'<li>{_inline(line[2:])}</li>')
        elif heading := re.match(r'(#{1,3}) (.*)', line):
            level = len(heading.group(1))
            out.append(f'<h{level}>{_inline(heading.group(2))}</h{level}>')
        elif line.strip():
            out.append(f'<p>{_inline(line)}</p>')
    if in_list:
        out.append('</ul>')
    if in_code:
        out.append('</pre>')
    return PAGE.format(title=html.escape(title), body='\n'.join(out))
