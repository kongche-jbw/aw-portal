"""Small, escaped Markdown renderer for the editorial formats used in this handbook."""

from html import escape
from pathlib import PurePosixPath
import posixpath
import re
from urllib.parse import urlsplit

FENCE = chr(96) * 3
INLINE = re.compile(r"\x60(?P<code>[^\x60]+)\x60|\[(?P<label>[^\]]+)\]\((?P<url>[^ )]+)\)|"
                    r"\*\*(?P<strong>.+?)\*\*|\*(?P<em>[^*\n]+)\*")
ITEM = re.compile(r"^(-|\*|\d+\.) (.+)")
TOKEN = re.compile(r"""(?P<comment>\#[^\n]*|//[^\n]*)|(?P<string>"(?:\\.|[^"\\\n])*"|'[^'\n]*')|"""
                   r"(?P<key>[\w.-]+(?=:\s))|(?P<var>\$\w+|--[\w-]+)|"
                   r"(?P<kw>\b(?:if|else|struct|import|return|true|false|null|aw|cd|export)\b)|(?P<num>\b\d+\b)")


def highlight(code, lang):
    if lang == "text":
        return escape(code)
    parts = []
    last = 0
    for match in TOKEN.finditer(code):
        parts += [escape(code[last:match.start()]),
                  f'<span class="tok-{match.lastgroup}">{escape(match[0])}</span>']
        last = match.end()
    return "".join(parts) + escape(code[last:])


class Markdown:
    def __init__(self, source, routes):
        self.source = source
        self.routes = routes
        self.toc = []
        self.sources = {}
        self.images = set()

    def destination(self, url):
        parsed = urlsplit(url)
        if parsed.scheme or parsed.netloc or parsed.path.startswith(("/", "\\")):
            raise ValueError(f"{self.source}: expected a relative destination: {url}")
        if parsed.path.endswith(".md"):
            key = posixpath.normpath(posixpath.join(posixpath.dirname(self.source), parsed.path))
            target = posixpath.relpath(self.routes[key], posixpath.dirname(self.routes[self.source]))
            return target + ("#" + parsed.fragment if parsed.fragment else "")
        return url

    def inline(self, value):
        parts = []
        last = 0
        for m in INLINE.finditer(value):
            parts.append(escape(value[last:m.start()]))
            if m.group("code"):
                parts.append(f'<code>{escape(m["code"])}</code>')
            elif m.group("url"):
                name, url = m["label"], m["url"]
                if url.startswith(("https://", "http://")):
                    self.sources.setdefault(url, len(self.sources) + 1)
                    parts.append(f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer">{self.inline(name)}</a>')
                else:
                    parts.append(f'<a href="{escape(self.destination(url))}">{self.inline(name)}</a>')
            elif m.group("strong"):
                parts.append(f'<strong>{self.inline(m["strong"])}</strong>')
            else:
                parts.append(f'<em>{self.inline(m["em"])}</em>')
            last = m.end()
        return "".join(parts) + escape(value[last:])

    def figure(self, label, url):
        dest = self.destination(url)
        self.images.add(PurePosixPath(dest).name)
        return (f'<figure class="figure"><a href="{escape(dest)}" aria-label="查看原图 · {escape(label)}">'
                f'<img src="{escape(dest)}" alt="{escape(label)}"></a>'
                f'<figcaption>{escape(label)} <a href="{escape(dest)}">查看原图 ↗</a></figcaption></figure>')

    def render(self, body):
        rows = body.splitlines()
        blocks = []
        i = 0
        while i < len(rows):
            line = rows[i].strip()
            i += 1
            if not line:
                continue
            if line.startswith(FENCE):
                lang = line[3:].strip() or "text"
                start = i
                while i < len(rows) and rows[i].strip() != FENCE:
                    i += 1
                if i == len(rows):
                    raise ValueError(f"{self.source}: unclosed code fence")
                code = highlight("\n".join(rows[start:i]), lang)
                blocks.append(f'<div class="codeblock"><div>{escape(lang)}</div><pre><code>{code}</code></pre></div>')
                i += 1
            elif heading := re.fullmatch(r"(#{1,6})\s+(.+)", line):
                level = max(2, len(heading[1]))
                title = heading[2]
                anchor = re.sub(r"[^\w-]+", "-", title.lower()).strip("-") or "section"
                base = anchor
                used = {entry[0] for entry in self.toc}
                n = 1
                while anchor in used:
                    n += 1
                    anchor = f"{base}-{n}"
                self.toc.append((anchor, title, level))
                blocks.append(f'<h{level} id="{anchor}">{self.inline(title)}</h{level}>')
            elif picture := re.fullmatch(r"!\[([^\]]*)\]\(([^ )]+)\)", line):
                blocks.append(self.figure(picture[1], picture[2]))
            elif line.startswith("|") and i < len(rows) and re.match(r"^\|\s*:?-{3,}", rows[i]):
                def cells(row, tag):
                    vals = re.split(r"(?<!\\)\|", row.strip().strip("|"))
                    return "<tr>" + "".join(f"<{tag}>{self.inline(v.strip().replace(chr(92)+'|','|'))}</{tag}>" for v in vals) + "</tr>"
                head = cells(line, "th")
                i += 1
                data = []
                while i < len(rows) and rows[i].startswith("|"):
                    data.append(cells(rows[i], "td"))
                    i += 1
                blocks.append('<div class="table-wrap"><table><thead>' + head + '</thead><tbody>' +
                              "".join(data) + '</tbody></table></div>')
            elif item := ITEM.match(line):
                ordered = item[1][0].isdigit()
                tag = "ol" if ordered else "ul"
                start = f' start="{int(item[1][:-1])}"' if ordered else ""
                items = [self.inline(item[2])]
                while i < len(rows) and (item := ITEM.match(rows[i])) and item[1][0].isdigit() == ordered:
                    items.append(self.inline(item[2]))
                    i += 1
                blocks.append(f'<{tag}{start}>' + "".join(f'<li>{v}</li>' for v in items) + f'</{tag}>')
            elif line.startswith("> "):
                blocks.append(f'<blockquote>{self.inline(line[2:])}</blockquote>')
            else:
                paragraph = [line]
                while i < len(rows) and rows[i].strip() and not rows[i].startswith((FENCE, "#", "|", "![", "> ")) and not ITEM.match(rows[i]):
                    paragraph.append(rows[i].strip())
                    i += 1
                blocks.append("<p>" + self.inline(" ".join(paragraph)) + "</p>")
        return "\n".join(blocks)
