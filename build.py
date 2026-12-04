"""Compile the handbook with relative links between local pages and assets."""
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
from collections import Counter
from html import escape as e
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
from markup import Markdown
import matrix

ROOT = Path(__file__).resolve().parent
GROUPS = {"rust_crates": "Rust 核心", "sdk_packages": "双语言 SDK", "providers": "官方 Providers",
          "packaging_and_docs": "构建、打包与文档"}
TRACKS = {"user": "用户视角", "dev": "开发者视角"}
ICONS = {
    "layers": '<path d="m3 8 9-5 9 5-9 5z M3 12l9 5 9-5 M3 16l9 5 9-5"/>',
    "book": '<path d="M3 4h6q3 0 3 3v13q0-3-3-3H3z M21 4h-6q-3 0-3 3v13q0-3 3-3h6z"/>',
    "code": '<path d="m8 7-5 5 5 5 M16 7l5 5-5 5 M14 4l-4 16"/>',
    "nodes": '<circle cx="5" cy="12" r="2.5"/><circle cx="18" cy="5" r="2.5"/><circle cx="18" cy="19" r="2.5"/><path d="m7 11 9-5 M7 13l9 5"/>',
    "box": '<path d="m3 7 9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5 M12 12v10 M7 5l9 5"/>',
    "pulse": '<path d="M2 12h5l3-8 4 16 3-8h5"/>',
    "plug": '<path d="M8 3v5 M16 3v5 M6 8h12v2a6 6 0 0 1-12 0z M12 16v5"/>',
    "arrow": '<path d="M4 12h15m-6-6 6 6-6 6"/>',
}


def icon(name):
    return f'<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">{ICONS[name]}</svg>'


def load_json(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def read_articles():
    tracks = {}
    routes = {}
    for track in TRACKS:
        posts = []
        for path in sorted((ROOT / "content" / track).glob("*.md")):
            match = re.fullmatch(r"---json\n(.*?)\n---\n(.*)", path.read_text(encoding="utf-8"), re.S)
            if not match:
                raise ValueError(f"{path.name}: malformed JSON front matter")
            post = json.loads(match[1])
            slug = post["slug"]
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or slug == "index" or post["perspective"] != track:
                raise ValueError(f"{path.name}: invalid slug or perspective")
            key = f"{track}/{path.name}"
            route = f"{track}/{slug}.html"
            if route in routes.values():
                raise ValueError(f"Duplicate article route {route}")
            routes[key] = route
            posts.append(dict(post, body=match[2], source=key, route=route))
        tracks[track] = sorted(posts, key=lambda p: (p["order"], p["slug"]))
    return tracks, routes


def link(url, label, cls=""):
    return f'<a class="{cls}" href="{e(url)}">{label}</a>'


def layout(page, title, body, spec, current):
    prefix = "../" if "/" in page else "./"
    links = []
    for key, route, label in (("home", "index.html", "总览"), ("user", "user/index.html", "用户视角"),
                              ("dev", "dev/index.html", "开发者视角"), ("matrix", "matrix.html", "能力矩阵"),
                              ("crates", "crates.html", "Crate 目录"),
                              ("architecture", "architecture.html", "架构图集")):
        state = ' aria-current="page"' if key == current else ""
        links.append(f'<a href="{prefix}{route}"{state}>{label}</a>')
    brand = link(prefix + "index.html", f'<span class="mark">{icon("layers")}</span><b>Agentic Warden</b>', "brand")
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} · {e(spec["site_title"])}</title><link rel="stylesheet" href="{prefix}assets/style.css">
<script defer src="{prefix}assets/site.js"></script></head><body>
<a class="skip" href="#main">跳至正文</a><header><div class="bar">{brand}<span class="brand-sub">工程手册</span>
<nav aria-label="主导航">{"".join(links)}</nav></div></header><main id="main">{body}</main>
<footer><span>Agentic Warden <i>/</i> 工程手册</span><span class="mono">v{e(spec["baseline"]["version"])} · {e(spec["baseline"]["commit"])}</span></footer></body></html>'''


def heading(kicker, title, desc):
    return f'<div class="intro"><span class="eyebrow">{e(kicker)}</span><h1>{e(title)}</h1><p>{e(desc)}</p></div>'


def route_list(posts, prefix, detailed=False):
    rows = []
    for number, post in enumerate(posts, 1):
        summary = f'<small>{e(post["summary"])}</small>' if detailed else ""
        rows.append(link(prefix + post["route"], f'<span class="rownum">{number:02}</span><span><b>{e(post["title"])}</b>{summary}</span><span class="row-end">{post["reading_minutes"]} 分钟 {icon("arrow")}</span>', "route-row"))
    return "".join(rows)


def preview(roles):
    planes = []
    # Draw bottom to top. Each plate is linked to its role selector below the diagram.
    for index, y, fill, side, caption in [(2, 164, "#c5d9b9", "#8ba88b", "PROVIDER"),
                                          (1, 116, "#48dfae", "#259a76", "AW SERVICE"),
                                          (0, 68, "#e1edda", "#9db7aa", "USER POLICY")]:
        t = f'translate(0 {y})'
        planes.append(f'''<g transform="{t}" data-layer="{index}"><path d="M95 40l113-48 119 45-114 53z" fill="{fill}"/>
<path d="m95 40 118 50v7L95 47z" fill="{side}"/><path d="m213 90 114-53v7L213 97z" fill="{side}"/>
<path d="m109 40 99-41 103 38-98 46z" fill="none" stroke="#263f39" stroke-opacity=".38" stroke-dasharray="3 3"/>
<path d="m141 38 65-27 66 25-64 29z" fill="none" stroke="#47675c"/>
<path d="m158 37 49-20 48 18-48 22z" fill="none" stroke="#47675c"/>
<text x="218" y="69" fill="#25433c" font-size="10" font-weight="bold" transform="rotate(-24 218 69)">{caption}</text></g>''')
    labels = '<path d="M122 95H72l-13-13H17 M305 163h39l12-12h47 M122 218H76l-14 13H17" fill="none" stroke="#7a9c90" stroke-width="1.3"/>'
    labels += '<g fill="#c4d8cc" font-size="11"><text x="17" y="76">配置目标</text><text x="352" y="145">核验 / 组装</text><text x="17" y="247">策略判断</text></g>'
    controls = "".join(f'<button type="button" data-role="{i}" aria-pressed="{str(i==1).lower()}">{e(role["name"])}</button>' for i, role in enumerate(roles))
    notes = "".join(f'<p data-role-note="{i}" {"" if i==1 else "hidden"}><strong>{e(r["title"])}</strong> · {e(r["description"])}</p>' for i, r in enumerate(roles))
    return f'''<section class="schematic" aria-label="交互式架构预览"><div class="schematic-head"><span>{icon("layers")} 策略架构</span><a href="./architecture.html">完整图集 ↗</a></div>
<svg class="exploded" viewBox="0 0 425 275" role="img" aria-label="从用户配置、AW 核验到 Provider 判断的三层架构">
<path d="M95 108v96 M327 105v96 M213 155v100 M208 52v112" stroke="#8fb6a5" stroke-dasharray="3 5"/>
{"".join(planes)}{labels}</svg><div class="role-selector" aria-label="预览角色">{controls}</div>
<div class="role-notes" aria-live="polite">{notes}</div></section>'''


def task_section(tasks, prefix):
    if not tasks:
        return ""
    cards = []
    for task in tasks:
        label = f'<strong>{e(task["title"])}{icon("arrow")}</strong><span>{e(task["description"])}</span>'
        cards.append(link(prefix + task["href"], label, "task-card"))
    return ('<section class="home-section" aria-labelledby="task-heading"><h2 id="task-heading">按任务快速进入</h2>'
            f'<div class="task-grid">{"".join(cards)}</div></section>')


def homepage(overview, tracks, routes):
    hero = overview["hero"]
    title = e(hero["title"]).replace("\n", "<br>")
    stats = []
    for i, metric in enumerate(overview["metrics"]):
        glyph = ("nodes", "box", "pulse", "plug")[i % 4]
        stats.append(f'<div class="metric"><div>{icon(glyph)}<b>{e(metric["value"])}</b></div><h3>{e(metric["label"])}</h3><p>{e(metric["description"])}</p></div>')
    paths = []
    buttons = []
    for section in overview["perspectives"]:
        key = section["id"]
        glyph = "book" if key == "user" else "code"
        buttons.append(link(f"./{key}/index.html", icon(glyph) + e(section["title"]) + icon("arrow"), "button " + key))
        paths.append(f'<section class="track-card {key}"><div class="track-head">{icon(glyph)}<h3>{e(section["title"])}</h3></div>'
                     f'<p>{e(section["description"])}</p>{route_list(tracks[key], "./")}'
                     f'{link("./" + routes[section["entry"]], e(section["action"]) + " →", "track-link")}</section>')
    return f'''<div class="hero"><div class="hero-copy"><span class="eyebrow"><span class="dot"></span> 运行时策略工程手册 <i>/</i> v{e(hero["version"])}</span>
<h1>{title}</h1><p>{e(hero["summary"])}</p><div class="actions">{"".join(buttons)}</div></div>{preview(overview["roles"])}</div>
{task_section(overview.get("tasks"), "./")}
<section class="home-section"><h2>核心能力</h2><div class="metrics">{"".join(stats)}</div></section>
<section class="home-section"><h2>选择阅读路线</h2><div class="tracks">{"".join(paths)}</div></section>'''


def article(post, siblings, routes, diagrams, modules):
    view = post["perspective"]
    md = Markdown(post["source"], routes)
    body = md.render(post["body"])
    for filename in post["diagrams"]:
        if filename not in diagrams:
            raise ValueError(f"Unknown diagram {filename}")
        if filename not in md.images:
            body += md.figure(diagrams[filename][0], "../diagrams/" + filename)
    toc = "".join(link("#" + anchor, e(title), "level-" + str(level)) for anchor, title, level in md.toc)
    related = "".join(link("../crates.html#" + key, e(modules[key]["name"]), "chip") for key in post["related_crates"])
    refs = ""
    if md.sources:
        rows = "".join(f'<li id="reference-{n}"><code>{e(url)}</code></li>' for url, n in md.sources.items())
        refs = '<details class="refs"><summary>公开来源地址</summary><ol>' + rows + '</ol></details>'
    index = siblings.index(post)
    paging = []
    for j, label in [(index - 1, "← 上一篇"), (index + 1, "下一篇 →")]:
        if 0 <= j < len(siblings):
            nxt = siblings[j]
            paging.append(link("./" + nxt["slug"] + ".html", f'<small>{label}</small>{e(nxt["title"])}', "pager-link"))
    tags = " · ".join(e(t) for t in post["tags"])
    return f'''<div class="article-top"><a href="./index.html">← {TRACKS[view]}专栏</a>
<div class="article-meta">{e(TRACKS[view])} <i>/</i> {post["reading_minutes"]} 分钟阅读</div>
<h1>{e(post["title"])}</h1><p>{e(post["summary"])}</p><span class="tags">{tags}</span></div>
<div class="reading"><article class="prose">{body}{refs}<div class="related"><h3>相关模块</h3>{related}</div>
<div class="paging">{"".join(paging)}</div></article><aside><div class="toc"><b>本篇目录</b>{toc}</div></aside></div>'''


def catalog(modules):
    counts = Counter(m["group"] for m in modules.values())
    buttons = "".join(f'<button data-filter="{group}" aria-pressed="{str(group=="all").lower()}">{label} <span>{n}</span></button>'
                      for group, label, n in [("all", "全部", len(modules))] + [(k, v, counts[k]) for k,v in GROUPS.items()])
    cards = []
    for m in modules.values():
        deps = "".join(link("#" + key, e(modules[key]["name"]), "chip") for key in m["internal_deps"]) or "无直接内部依赖"
        entries = "".join(f'<code>{e(entry)}</code>' for entry in m["key_types_or_files"])
        duties = "".join(f'<li>{e(r)}</li>' for r in m["responsibilities"])
        cards.append(f'''<details class="module" id="{e(m["id"])}" data-group="{e(m["group"])}"><summary>
<span class="module-icon">{icon("box")}</span><span class="module-summary"><small>{e(GROUPS[m["group"]])}</small><b>{e(m["name"])}</b><span>{e(m["summary"])}</span></span><span class="expand" aria-hidden="true">+</span></summary>
<div class="module-body"><h3>模块职责</h3><ul>{duties}</ul><h3>源码入口</h3><code>{e(m["repo_path"])}</code><div class="entries">{entries}</div>
<h3>内部依赖</h3><div>{deps}</div><div class="touchpoints"><p><b>用户何时接触</b>{e(m["user_touchpoint"])}</p><p><b>开发者何时修改</b>{e(m["dev_touchpoint"])}</p></div></div></details>''')
    return (heading("工程目录", "Crate 与模块全景", "沿源码分层查看职责、依赖和修改入口。展开模块可查看关键文件与使用场景。") +
            f'<div class="filters" aria-label="模块分层">{buttons}</div><p class="result-count" aria-live="polite">共 {len(modules)} 个模块</p><div class="modules">{"".join(cards)}</div>')


def build():
    spec = load_json("SPEC.json")
    overview = load_json("content/overview.json")
    records = load_json("content/crates.json")
    modules = {m["id"]: m for m in records}
    if len(modules) != len(records):
        raise ValueError("Duplicate module ID")
    tracks, routes = read_articles()
    diagrams = {}
    for svg in sorted((ROOT / "diagrams").glob("*.svg")):
        root = ET.parse(svg).getroot()
        diagrams[svg.name] = (root.findtext("{*}title") or svg.stem, root.findtext("{*}desc") or "")
    pages = {"index.html": ("总览", homepage(overview, tracks, routes), "home"),
             "crates.html": ("Crate 目录", catalog(modules), "crates"),
             "matrix.html": ("能力矩阵", matrix.page(lambda route, label: link("./" + route, label)), "matrix")}
    gallery = []
    for filename, (title, desc) in diagrams.items():
        dest = "./diagrams/" + filename
        gallery.append(f'<section class="plate" id="{e(Path(filename).stem)}"><h2>{e(title)}</h2><p>{e(desc)}</p><a href="{dest}" aria-label="查看原图 · {e(title)}"><img src="{dest}" alt="{e(title)}"></a>{link(dest, "查看原图 ↗", "track-link")}</section>')
    pages["architecture.html"] = ("架构图集", heading("架构拓扑", "架构图集", "从运行时分层进入调用时序、源码依赖与身份边界。选择图稿可打开原始矢量图。") + '<div class="gallery">' + "".join(gallery) + "</div>", "architecture")
    for section in overview["perspectives"]:
        key = section["id"]
        posts = tracks[key]
        if key == "user":
            extra = task_section(overview.get("tasks"), "../")
        else:
            extra = '<div class="actions">' + link("../architecture.html", icon("layers") + "架构图集", "button") + link("../crates.html", icon("box") + "Crate 目录", "button") + '</div>'
        intro = heading(section["title"], "快速上手与场景配置" if key == "user" else "架构拓扑与底层原理", section["description"])
        pages[f"{key}/index.html"] = (section["title"], intro + extra + '<div class="contents">' + route_list(posts, "../", True) + '</div>', key)
        for post in posts:
            pages[post["route"]] = (post["title"], article(post, posts, routes, diagrams, modules), key)
    # Stage a complete tree before replacing generated files, including deleted articles.
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".build-") as workspace:
        stage = Path(workspace) / "site"
        shutil.copytree(ROOT / "assets", stage / "assets")
        (stage / "diagrams").mkdir()
        for filename in diagrams:
            shutil.copy(ROOT / "diagrams" / filename, stage / "diagrams" / filename)
        for route, (title, body, current) in pages.items():
            dest = stage / route
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(layout(route, title, body, spec, current), encoding="utf-8")
        dest = ROOT / "site"
        old = Path(workspace) / "previous"
        if dest.exists():
            dest.rename(old)
        try:
            stage.rename(dest)
        except OSError:
            if old.exists():
                old.rename(dest)
            raise
    print(f"Built {len(pages)} pages, {len(modules)} modules and {len(diagrams)} diagrams.")


if __name__ == "__main__":
    build()
