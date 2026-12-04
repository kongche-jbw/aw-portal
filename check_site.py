"""Validate the public tree, local references, and Chromium rendering, offline."""
import argparse
import base64
from collections import Counter, defaultdict
from contextlib import contextmanager
from functools import partial
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import subprocess
import tempfile
import threading
import time
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"
VALIDATION = ROOT / "validation"
PRIVATE = re.compile(r"ali(?:docs|baba-inc)|a(?:one)|/(?:home|Users)/[\w.-]+|"
                     r"\b(?:10\.\d+|192\.168|172\.(?:1[6-9]|2\d|3[01]))(?:\.\d+){2}\b", re.I)
CREDENTIAL = re.compile(
    r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----|"
    r"(?:gh[pousr]_|github_pat_|glpat-|xox[baprs]-|sk-(?:proj-)?)"
    r"[A-Za-z0-9_-]{16,}|(?:AKIA|ASIA)[A-Z0-9]{16}"
)
CSS_URL = re.compile(r'''url\(\s*['"]?([^'")]+?)['"]?\s*\)|@import\s+['"]([^'"]+)['"]''', re.I)
PUBLIC_STYLE = re.compile(
    r"实机(?:功能验收|验证)|测试版\s*BPF-LSM|未运行\s*真实模型|仍需\s*独立验收|"
    r"需要\s*分别评估|评审\s*方案|2026\s*年\s*12\s*月|11\s*月\s*28\s*日", re.I
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def css_refs(value):
    return [match[1] or match[2] for match in CSS_URL.finditer(value)]


class References(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.page = page
        self.ids = []
        self.links = []
        self.external_links = 0
        self.style = False

    def handle_starttag(self, tag, attrs):
        self.style = tag == "style"
        attributes = dict(attrs)
        for key, value in attrs:
            if value is None:
                continue
            if key == "id":
                self.ids.append(value)
            if tag == "a" and key == "href":
                require(not re.fullmatch(r"#reference-\d+", value), f"{self.page}: indirect source link {value}")
                url = urlsplit(value)
                if url.scheme in ("https", "http"):
                    require(url.hostname and not url.username and attributes.get("target") == "_blank" and
                            {"noopener", "noreferrer"} <= set((attributes.get("rel") or "").split()),
                            f"{self.page}: invalid external link {value!r}")
                    self.external_links += 1
                    continue
            if key in ("href", "src", "poster", "action", "formaction", "xlink:href") or (key == "data" and tag == "object"):
                self.links.append(value)
            if key == "srcset":
                self.links.extend(item.strip().split()[0] for item in value.split(","))
            if key == "style" or "url(" in value:
                self.links.extend(css_refs(value))

    def handle_endtag(self, tag):
        if tag == "style":
            self.style = False

    def handle_data(self, data):
        if self.style:
            self.links.extend(css_refs(data))


def privacy():
    scanned = Counter()
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or set(path.relative_to(ROOT).parts) & {"__pycache__", ".git"}:
            continue
        relative = path.relative_to(ROOT)
        require(not PRIVATE.search(str(relative)), "Private reference in a file name")
        data = path.read_bytes()
        if path.suffix == ".png":
            require(not PRIVATE.search(data.decode("latin-1")), f"Private reference in {relative}")
            scanned["image_files"] += 1
            continue
        for n, line in enumerate(data.decode("utf-8").splitlines(), 1):
            require(not PRIVATE.search(line), f"Private reference: {relative}:{n}")
            require(not CREDENTIAL.search(line), f"Credential pattern: {relative}:{n}")
            if relative.parts[0] in {"site", "content"} and (match := PUBLIC_STYLE.search(line)):
                raise ValueError(f"Public wording: {relative}:{n}: {match[0]}")
        scanned["text_files"] += 1
    return scanned


def check_links():
    refs = defaultdict(list)
    counts = Counter()
    ids = {}
    pages = sorted(SITE.rglob("*.html"))
    require(bool(pages) and (SITE / "index.html").is_file(), "Run build.py first")
    for path in sorted(SITE.rglob("*")):
        if path.suffix == ".html":
            parser = References(path.relative_to(SITE))
            parser.feed(path.read_text(encoding="utf-8"))
            parser.close()
            anchors = parser.ids
            refs[path].extend(parser.links)
            counts["external_links"] += parser.external_links
        elif path.suffix == ".svg":
            root = ET.parse(path).getroot()
            anchors = []
            for node in root.iter():
                for key, val in node.attrib.items():
                    if key == "id":
                        anchors.append(val)
                    if key.rsplit("}", 1)[-1] == "href":
                        refs[path].append(val)
                    refs[path].extend(css_refs(val))
                if node.tag.endswith("}style"):
                    refs[path].extend(css_refs(node.text or ""))
        elif path.suffix == ".css":
            refs[path].extend(css_refs(path.read_text(encoding="utf-8")))
            continue
        else:
            continue
        require(len(anchors) == len(set(anchors)), f"{path.name}: duplicate ID")
        ids[path] = set(anchors)
    for path, urls in refs.items():
        for url in urls:
            parsed = urlsplit(url)
            rel = unquote(parsed.path)
            require(url and not (parsed.scheme or parsed.netloc or rel.startswith(("/", "\\")) or "\\" in rel),
                    f"{path.name}: non-relative reference {url!r}")
            dest = (path.parent / rel).resolve() if rel else path
            require(dest.is_relative_to(SITE) and dest.is_file(), f"{path.name}: missing or escaped reference {url}")
            if parsed.fragment:
                require(unquote(parsed.fragment) in ids.get(dest, set()), f"{path.name}: unknown anchor {url}")
                counts["fragment_references"] += 1
            counts["references"] += 1
    return [p.relative_to(SITE).as_posix() for p in pages], counts


class Chromium:
    """Chromium speaks NUL-delimited CDP JSON on inherited pipe descriptors 3 and 4."""
    def __init__(self, exe, profile):
        command = ["sh", "-c", 'exec 3<&0 4>&1 </dev/null >/dev/null; exec "$@"', "cdp",
                   str(exe), "--remote-debugging-pipe", "--disable-gpu", "--disable-dev-shm-usage",
                   "--no-first-run", "--disable-background-networking", "--user-data-dir=" + profile]
        namespace_policy = Path("/proc/sys/kernel/apparmor_restrict_unprivileged_userns")
        restricted = namespace_policy.exists() and namespace_policy.read_text().strip() == "1"
        if os.geteuid() == 0 or (restricted and not os.environ.get("CHROME_DEVEL_SANDBOX")):
            command.append("--no-sandbox")
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.selector = selectors.DefaultSelector()
        self.selector.register(self.process.stdout, selectors.EVENT_READ)
        self.buffer = b""
        self.serial = 0
        self.session = None
        self.errors = []

    def call(self, method, **params):
        self.serial += 1
        msg = dict(id=self.serial, method=method, params=params)
        if self.session:
            msg["sessionId"] = self.session
        self.process.stdin.write(json.dumps(msg).encode() + b"\0")
        self.process.stdin.flush()
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            while b"\0" not in self.buffer:
                require(self.selector.select(max(0, deadline-time.monotonic())), f"Chromium timed out: {method}")
                chunk = os.read(self.process.stdout.fileno(), 65536)
                require(chunk, f"Chromium closed its pipe: {method}; check browser runtime/sandbox")
                self.buffer += chunk
            frame, self.buffer = self.buffer.split(b"\0", 1)
            event = json.loads(frame)
            if event.get("id") == self.serial:
                require("error" not in event, f"{method}: {event.get('error')}")
                return event["result"]
            if event.get("method") in ("Network.loadingFailed", "Runtime.exceptionThrown"):
                self.errors.append(event["method"])
            if event.get("method") == "Network.responseReceived":
                if event["params"]["response"]["status"] >= 400:
                    self.errors.append("HTTP resource error")
            if event.get("method") == "Network.requestWillBeSent":
                parsed = urlsplit(event["params"]["request"]["url"])
                if parsed.scheme in ("https", "http") and parsed.hostname != "127.0.0.1":
                    self.errors.append("external network request")
        raise TimeoutError(method)

    def evaluate(self, expression):
        result = self.call("Runtime.evaluate", expression=expression, returnByValue=True, awaitPromise=True)
        require("exceptionDetails" not in result, f"Browser evaluation failed: {result.get('exceptionDetails')}")
        return result["result"].get("value")

    def open(self, url):
        nav = self.call("Page.navigate", url=url)
        require(not nav.get("errorText"), str(nav.get("errorText")))
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if self.evaluate("location.href === " + json.dumps(url) + " && document.readyState === 'complete'"):
                break
            time.sleep(.04)
        else:
            raise TimeoutError("Page did not finish loading: " + urlsplit(url).path.split("/")[-1])
        self.evaluate("document.fonts.ready.then(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))))")

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            self.process.wait(timeout=5)
        self.selector.close()
        self.process.stdout.close()


def browser_path():
    if configured := os.environ.get("CHROMIUM_BIN"):
        return Path(configured)
    cache = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH", Path.home() / ".cache/ms-playwright"))
    shells = sorted(cache.glob("chromium*/chrome*/chrome-headless-shell"),
                    key=lambda p: p.stat().st_mtime, reverse=True)
    require(shells, "Install a local Playwright Chromium shell or set CHROMIUM_BIN")
    return shells[0]


class QuietHTTP(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@contextmanager
def nested_host(folder):
    # Expose only the output, mounted below a non-root URL.
    (folder / "handbook").symlink_to(SITE, target_is_directory=True)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHTTP, directory=folder))
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield "http://127.0.0.1:" + str(server.server_port) + "/handbook/"
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)


LAYOUT = """({
  width: innerWidth, height: innerHeight, availableWidth: document.documentElement.clientWidth,
  scrollWidth: Math.max(document.documentElement.scrollWidth,document.body.scrollWidth),
  heading: !!document.querySelector('main h1')?.getBoundingClientRect().height,
  images: [...document.images].every(i => i.complete && i.naturalWidth > 0),
  styles: !!document.querySelector('header') && getComputedStyle(document.querySelector('header')).position === 'sticky'
})"""


def interactions(browser, route):
    if route == "index.html":
        return browser.evaluate("""(() => {
          const bs = [...document.querySelectorAll('[data-role]')];
          for (const b of bs) {
            b.click();
            const visible = [...document.querySelectorAll('[data-role-note]')].filter(e => !e.hidden);
            if (visible.length !== 1 || visible[0].dataset.roleNote !== b.dataset.role ||
                b.getAttribute('aria-pressed') !== 'true') return false;
          }
          return bs.length === 3;
        })()""")
    if route == "crates.html":
        return browser.evaluate("""(() => {
          const bs = [...document.querySelectorAll('[data-filter]')];
          const cards = [...document.querySelectorAll('.module')];
          for (const b of bs) {
            b.click();
            const group = b.dataset.filter;
            if (!cards.some(c => !c.hidden) || cards.some(c => c.hidden !== (group !== 'all' && group !== c.dataset.group))) return false;
          }
          bs[0].click();
          cards[0].querySelector('summary').click();
          return bs.length === 5 && cards[0].open;
        })()""")
    if route == "matrix.html":
        return browser.evaluate("""(() => {
          const toggle = document.getElementById('show-optin');
          const grid = document.querySelector('.bp-matrix');
          const shown = () => [...grid.querySelectorAll('.fx.optin')].filter(t => t.offsetParent).length;
          const before = shown();
          toggle.click();
          const hidden = shown();
          toggle.click();
          const cell = grid.querySelector('td.cell[data-col="tool.before"]');
          cell.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
          const hot = grid.querySelectorAll('.hot[data-col="tool.before"]').length;
          return before > 0 && hidden === 0 && shown() === before && hot > 10;
        })()""")
    return True


def render(pages, work):
    samples = {"index.html": "home", "crates.html": "crates", "matrix.html": "matrix"}
    for track, preferred in [("user", "quickstart"), ("dev", "admission-and-descriptor")]:
        options = [p for p in pages if p.startswith(track + "/") and not p.endswith("/index.html")]
        require(options, f"No {track} articles")
        route = f"{track}/{preferred}.html"
        samples[route if route in options else options[0]] = track
    snapshots = []
    layouts = 0
    actions = 0
    http_root = work / "http"
    http_root.mkdir()
    with nested_host(http_root) as http:
        browser = Chromium(browser_path(), str(work / "profile"))
        try:
            target = browser.call("Target.createTarget", url="about:blank")["targetId"]
            browser.session = browser.call("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
            for domain in ("Page", "Network", "Runtime"):
                browser.call(domain + ".enable")
            for width, height, label in [(1440, 900, "desktop"), (390, 844, "mobile")]:
                browser.call("Emulation.setDeviceMetricsOverride", width=width, height=height,
                             deviceScaleFactor=1, mobile=label == "mobile")
                for base in (SITE.as_uri() + "/", http):
                    for route in pages:
                        browser.open(base + route)
                        result = browser.evaluate(LAYOUT)
                        require(result["width"] == width and result["height"] == height and
                                result["scrollWidth"] <= result["availableWidth"] and all(result[k] for k in ("heading", "images", "styles")),
                                f"{route} {label}: {result}")
                        layouts += 1
                        if base.startswith("file:") and route in samples:
                            data = browser.call("Page.captureScreenshot", format="png", captureBeyondViewport=False)
                            filename = f"{samples[route]}-{label}.png"
                            (work / filename).write_bytes(base64.b64decode(data["data"]))
                            snapshots.append(filename)
                        if route in ("index.html", "crates.html", "matrix.html"):
                            require(interactions(browser, route), f"{route} interaction failed")
                            actions += 1
                    # Exercise the article-to-catalog deep link using its actual markup.
                    browser.open(base + next(p for p in samples if p.startswith("user/")))
                    dest = browser.evaluate("document.querySelector('.related a').href")
                    browser.open(dest)
                    require(browser.evaluate("document.querySelector(':target').open"), "Module deep link stayed closed")
                    actions += 1
            require(not browser.errors, f"Runtime/resource errors: {browser.errors}")
        finally:
            browser.close()
    return snapshots, layouts, actions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--static-only", action="store_true",
                        help="Check references and privacy without running Chromium")
    args = parser.parse_args()
    pages, counts = check_links()
    scanned = privacy()
    if args.static_only:
        print(json.dumps(dict(pages=len(pages), **counts, **scanned, private_matches=0)))
        return
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        shots, layouts, actions = render(pages, work)
        VALIDATION.mkdir(exist_ok=True)
        for name in shots:
            shutil.copyfile(work / name, VALIDATION / name)
    report = dict(pages=pages, **counts, broken_references=0, private_matches=0,
                  tested_layouts=layouts, overflow_failures=0, runtime_errors=0, interaction_runs=actions,
                  screenshots=["validation/" + name for name in shots])
    path = VALIDATION / "report.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Include the newly written textual evidence in the final privacy count.
    report.update(privacy())
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
