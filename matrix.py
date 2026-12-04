"""Render the Hook × entry swimlane matrix from the upstream regression manifest."""
import json
from html import escape as e
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATUS = {
    "shipped": ("已交付", "默认 Profile 可用"),
    "optin": ("按需", "选择固定版本 Profile 后可用"),
    "contract": ("合同", "公共合同已定义，待原生 Profile 验收"),
    "planned": ("规划", "规划中"),
}
EFFECT_ORDER = ("observe", "block", "replace_input", "replace_result", "ask")
NO_CAPS = '<span class="none">—</span>'


def ext(url, label, cls=""):
    attr = f' class="{cls}"' if cls else ""
    return f'<a{attr} href="{e(url)}" target="_blank" rel="noopener noreferrer">{label}</a>'


def anchor(hook):
    return "hook-" + hook.replace(".", "-")


def load():
    data = json.loads((ROOT / "content/matrix/capability.json").read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / "content/matrix/hook-manifest.json").read_text(encoding="utf-8"))
    if manifest["source"]["commit"] != data["source"]["commit"]:
        raise ValueError("capability.json and hook-manifest.json must describe the same upstream commit")
    order = [h for phase in data["phases"] for h in phase["hooks"]]
    if sorted(order) != sorted(data["hooks"]):
        raise ValueError("Every hook must appear in exactly one phase")
    lanes = [lane for group in data["lanes"] for lane in group["items"]]
    cells = {}
    for lane in lanes:
        lid = lane["id"]
        if "events" in lane:
            source = {hook: {fx: [] for fx in fx_list} for hook, fx_list in lane["events"].items()}
        else:
            if lid not in manifest["agents"]:
                raise ValueError(f"{lid} is missing from the regression manifest")
            source = manifest["agents"][lid]["events"]
        for hook, effects in source.items():
            if hook not in data["hooks"]:
                raise ValueError(f"{lid}: unknown hook {hook}")
            cells[(lid, hook)] = {"default": [fx for fx in EFFECT_ORDER if fx in effects], "optin": [], "profiles": []}
    optins = []
    for lane in lanes:
        for name, prof in manifest["agents"].get(lane["id"], {}).get("approval_profiles", {}).items():
            optins.append(dict(lane=lane["id"], kind="approval", profile=name, version=prof["version"],
                               scope=prof["tool"], hooks=prof["events"], effects=["ask"]))
    for item in data["optin"]:
        optins.append(dict(lane=item["lane"], kind="final" if item["hook"] == "security.violation" else "lifecycle",
                           profile=item["profile"], version=item["version"], scope=item["scope"],
                           hooks=[item["hook"]], effects=item["effects"], enable=item["enable"]))
    for item in optins:
        for hook in item["hooks"]:
            cell = cells.setdefault((item["lane"], hook), {"default": [], "optin": [], "profiles": []})
            for fx in item["effects"]:
                if fx not in cell["default"] and fx not in cell["optin"]:
                    cell["optin"].append(fx)
            cell["profiles"].append(item["profile"])
    return data, manifest, order, lanes, cells, optins


def token(fx, data, optin, hook):
    meta = data["effects"][fx]
    cls = "fx optin" if optin else "fx"
    kind = "按需 Profile · " if optin else ""
    return f'<span class="{cls}" data-fx="{fx}" title="{e(hook)} · {kind}{e(meta["label"])}（{fx}）">{e(meta["glyph"])}</span>'


def coverage(order, lanes, cells, native):
    out = {}
    for hook in order:
        d = sum(1 for lane in native if cells.get((lane["id"], hook), {}).get("default"))
        o = sum(1 for lane in native if not cells.get((lane["id"], hook), {}).get("default")
                and cells.get((lane["id"], hook), {}).get("optin"))
        out[hook] = (d, o)
    return out


def grid(data, order, lanes, cells, cov, native):
    base = data["doc_base"]
    phase_row = "".join(f'<th scope="colgroup" colspan="{len(p["hooks"])}" class="phase">{e(p["label"])}</th>' for p in data["phases"])
    hook_row, cov_row = [], []
    for hook in order:
        meta = data["hooks"][hook]
        label, _ = STATUS[meta["status"]]
        hook_row.append(f'<th scope="col" class="hook st-{meta["status"]}" data-col="{e(hook)}">'
                        f'<a href="#{anchor(hook)}"><code>{e(hook).replace(".", ".<wbr>")}</code><span>{e(meta["title"])}</span></a>'
                        f'<em class="st">{label}</em></th>')
        d, o = cov[hook]
        text = f'<b>{d}</b>/{len(native)}' if d else '<b>0</b>'
        extra = f'<i class="plus">+{o}</i>' if o else ""
        cov_row.append(f'<td class="cov" data-col="{e(hook)}">{text}{extra}</td>')
    body = []
    for group in data["lanes"]:
        body.append(f'<tr class="lane-group"><th scope="rowgroup" colspan="{len(order) + 2}">{e(group["group"])}'
                    f'<span>{len(group["items"])}</span></th></tr>')
        for lane in group["items"]:
            row = [f'<th scope="row" class="lane"><b>{ext(base + lane["doc"], e(lane["name"]))}</b>'
                   f'<small>{e(lane["entry"])} · {e(lane["baseline"])}</small></th>']
            for hook in order:
                cell = cells.get((lane["id"], hook))
                if not cell or not (cell["default"] or cell["optin"]):
                    row.append(f'<td class="cell empty" data-col="{e(hook)}"><span aria-label="未声明">·</span></td>')
                    continue
                tokens = "".join(token(fx, data, False, hook) for fx in cell["default"])
                tokens += "".join(token(fx, data, True, hook) for fx in cell["optin"])
                kind = "has-default" if cell["default"] else "only-optin"
                row.append(f'<td class="cell {kind}" data-col="{e(hook)}">{tokens}</td>')
            badges = "".join(f'<span class="cap" title="{e(data["special"]["labels"][k]["hint"])}">{e(data["special"]["labels"][k]["label"])}</span>'
                             for k in lane.get("_special", []))
            row.append(f'<td class="caps">{badges or NO_CAPS}</td>')
            body.append("<tr>" + "".join(row) + "</tr>")
    head = (f'<thead><tr><th rowspan="3" class="corner" scope="col">接入入口<small>泳道</small></th>{phase_row}'
            f'<th rowspan="3" class="caps-h" scope="col">特殊能力</th></tr>'
            f'<tr>{"".join(hook_row)}</tr><tr class="cov-row">{"".join(cov_row)}</tr></thead>')
    return f'<table class="bp-matrix" aria-label="Hook 与接入入口能力矩阵">{head}<tbody>{"".join(body)}</tbody></table>'


def legend(data):
    fx = "".join(f'<li><span class="fx">{e(m["glyph"])}</span><b>{e(m["label"])}</b><code>{k}</code></li>' for k, m in data["effects"].items())
    st = "".join(f'<li><em class="st st-{k}">{v[0]}</em>{e(v[1])}</li>' for k, v in STATUS.items())
    return (f'<div class="bp-legend"><div><h3>效果</h3><ul>{fx}</ul></div>'
            f'<div><h3>单元格</h3><ul><li><span class="fx">观</span>默认 Profile 已声明，有契约测试</li>'
            f'<li><span class="fx optin">批</span>按需 Profile：固定版本，需显式选择</li>'
            f'<li><span class="nil">·</span>未声明</li><li><span class="cov-demo"><b>8</b>/10<i class="plus">+2</i></span>默认覆盖 / 另有按需</li></ul></div>'
            f'<div><h3>Hook 状态</h3><ul>{st}</ul></div></div>')


def kpis(data, order, cov, native, optins):
    core = ("session.start", "input.submit", "tool.before", "tool.after")
    full = all(cov[h][0] == len(native) for h in core)
    approvals = sorted({o["lane"] for o in optins if o["kind"] == "approval"})
    final_default, final_optin = cov["security.violation"]
    finals = range(final_default + final_optin)
    contract = [h for h in order if data["hooks"][h]["status"] == "contract"]
    planned = [h for h in order if data["hooks"][h]["status"] == "planned"] + [s["id"] for s in data["system_events"]]
    items = [
        (f'{len(native)}/{len(native)}' if full else "—", "主链四个 Hook", "会话开始、用户提交、工具前、工具后在全部原生框架默认可用。"),
        (str(len(approvals)), "框架支持单次审批", "选择审批 Profile 并注册一个回调，拒绝、取消或超时都不执行。"),
        (str(len(finals)), "入口提供最终结果门", "在全部原生改写之后、模型读取之前做最后一次检查。"),
        ("2", "种语言内置 MCP", "Python 与 Node.js 的现有 MCP 客户端无需改调用点。"),
        (f'{len(contract)} + {len(planned)}', "合同就绪 + 规划", "模型请求与压缩合同已定义；子 Agent 与系统事件规划中。"),
    ]
    return '<div class="bp-kpis">' + "".join(f'<div><b>{e(v)}</b><h3>{e(t)}</h3><p>{e(d)}</p></div>' for v, t, d in items) + "</div>"


def hook_cards(data, order, lanes, cells):
    base = data["doc_base"]
    names = {lane["id"]: lane["name"] for lane in lanes}
    cards = []
    for hook in order:
        meta = data["hooks"][hook]
        label, desc = STATUS[meta["status"]]
        default = [names[l["id"]] for l in lanes if cells.get((l["id"], hook), {}).get("default")]
        optin = [names[l["id"]] for l in lanes if cells.get((l["id"], hook), {}).get("optin")]
        effects = " ".join(f'<span class="fx">{e(data["effects"][fx]["glyph"])}</span>{e(data["effects"][fx]["label"])}' for fx in meta["effects"]) or "—"
        support = (f'<dt>默认</dt><dd>{"、".join(map(e, default)) or "—"}</dd>'
                   f'<dt>按需</dt><dd>{"、".join(map(e, optin)) or "—"}</dd>')
        yaml = f'<pre><code>{e(meta["yaml"])}</code></pre>' if meta["yaml"] else ""
        cards.append(f'''<article class="bp-card st-{meta["status"]}" id="{anchor(hook)}">
<header><code>{e(hook)}</code><em class="st st-{meta["status"]}" title="{e(desc)}">{label}</em></header>
<h3>{e(meta["title"])}</h3><p>{e(meta["semantics"])}</p>
<dl><dt>用途</dt><dd>{e(meta["use"])}</dd><dt>效果</dt><dd class="fx-line">{effects}</dd>
<dt>失败处理</dt><dd><code>on_error: {e(meta["on_error"])}</code>{" · 可用 <code>match.tools</code> 选择工具" if meta["tool_selector"] else ""}</dd>{support}</dl>
{yaml}<p class="note">{e(meta["notes"])} {ext(base + meta["doc"], "文档 ↗")}</p></article>''')
    return '<div class="bp-cards">' + "".join(cards) + "</div>"


def optin_table(data, lanes, optins):
    names = {lane["id"]: lane["name"] for lane in lanes}
    rows = []
    for kind, title in (("approval", "单次审批"), ("final", "最终结果门"), ("lifecycle", "生命周期补充")):
        for o in (x for x in optins if x["kind"] == kind):
            hooks = " ".join(f'<code>{e(h)}</code>' for h in o["hooks"])
            how = o.get("enable") or ("<code>--profile " + e(o["profile"]) + "</code> + <code>onApprovalRequested</code>")
            how = how if o.get("enable") is None else e(how)
            name = f'<code>{e(o["profile"])}</code>' if kind == "approval" else e(o["profile"])
            rows.append(f'<tr><td>{title}</td><th scope="row">{e(names[o["lane"]])}</th><td>{name}</td><td class="mono">{e(o["version"])}</td>'
                        f'<td>{e(o["scope"])}</td><td>{hooks}</td><td>{how}</td></tr>')
    for lane in lanes:
        if "events" in lane:
            rows.append(f'<tr><td>内置 MCP</td><th scope="row">{e(lane["name"])}</th><td><code>sdk.profiles: [{e(lane["id"])}]</code></td>'
                        f'<td class="mono">{e(lane["baseline"])}</td><td>{e(lane["entry"])}</td><td><code>tool.before</code> <code>tool.after</code></td>'
                        f'<td>在 <code>adapter: sdk</code> 目标中选择 Profile</td></tr>')
    return ('<div class="bp-scroll"><table class="bp-table"><thead><tr><th>能力</th><th>入口</th><th>Profile</th><th>已验证版本</th>'
            '<th>范围</th><th>Hook</th><th>启用方式</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>")


SKELETON = """apiVersion: aw/v1alpha1
kind: AWConfiguration
metadata: {name: my-policy}
spec:
  daemon: {startup: on_demand, endpoint: auto, state_dir: auto}
  execution: {guarantee: native_hook, default_event_budget_ms: 5000}
  audit: {enabled: true, payload: metadata_only}
  agents:                      # ① 泳道：选择接入入口
    app:
      adapter: qoder-sdk       #   或 sdk + sdk.profiles: [mcp.client.python]
      argv: [node, worker.mjs]
  providers:                   # ② 谁来判断：Tokenless、SecCore 或自定义脚本
    security: {...}
  events:                      # ③ 列：在哪个 Hook 上做什么
    tool.before:
      enabled: true
      required: true
      match: {tools: [bash]}
      steps:
        - {id: deny-risky, provider: security, effects: [block], on_error: block}"""


def page(build_link):
    data, manifest, order, lanes, cells, optins = load()
    native = data["lanes"][0]["items"]
    for lane in lanes:
        caps = list(data["special"]["lanes"].get(lane["id"], []))
        if any(o["lane"] == lane["id"] and o["kind"] == "approval" for o in optins):
            caps.insert(0, "approval")
        if cells.get((lane["id"], "security.violation"), {}).get("default") or cells.get((lane["id"], "security.violation"), {}).get("optin"):
            caps.insert(1 if "approval" in caps else 0, "final")
        lane["_special"] = caps
    cov = coverage(order, lanes, cells, native)
    src = data["source"]
    base = data["doc_base"]
    system = " · ".join(f'<code title="{e(s["semantics"])}">{e(s["id"])}</code>' for s in data["system_events"])
    modes = "".join(f'<div class="bp-node"><span class="step">{i:02}</span><h3>{e(m["title"])}</h3><small>{e(m["who"])}</small>'
                    f'<pre><code>{e(m["command"])}</code></pre><p>{e(m["fit"])}</p></div>' for i, m in enumerate(data["entry_modes"], 1))
    return f'''<div class="intro"><span class="eyebrow">能力矩阵</span><h1>Hook × 接入入口泳道图</h1>
<p>横轴沿一次 Agent 任务的生命周期排列统一 Hook，纵轴每条泳道是一种接入入口。格子里的字表示该入口在这个 Hook 上能做什么，实心为默认可用，空心为需要选择固定版本 Profile 的按需能力。</p></div>
<div class="bp-canvas">
<div class="bp-head"><div><h2>统一 Hook 能力全景</h2><p class="bp-sub">UNIFIED HOOK × ENTRY SWIMLANE · {e(src["repo"])} @ {e(src["commit"])} · v{e(src["version"])}</p></div>
<label class="bp-toggle"><input type="checkbox" id="show-optin" checked> 显示按需 Profile</label></div>
{kpis(data, order, cov, native, optins)}
<div class="bp-scroll" id="matrix">{grid(data, order, lanes, cells, cov, native)}</div>
<p class="bp-foot">AW 自身产生、不需要框架适配的系统事件：{system}（规划中）。默认单元格由 {ext(base + src["manifest"], "<code>regression-matrix.json</code>")} 生成，与 {ext(base + "docs/user-guide/zh/aw/capabilities.md", "官方能力矩阵")} 同源。</p>
{legend(data)}
</div>
<section class="bp-section" aria-labelledby="modes"><h2 id="modes">怎么接入：三种入口</h2><p class="bp-lead">同一份 <code>aw.yaml</code> 可同时声明多个目标。按应用由谁启动选择入口，策略写法不变。</p>
<div class="bp-flow">{modes}</div></section>
<section class="bp-section" aria-labelledby="configure"><h2 id="configure">怎么配置：一份 aw.yaml 对应三层</h2>
<div class="bp-split"><pre class="bp-yaml"><code>{e(SKELETON)}</code></pre><ol class="bp-steps">
<li><b>泳道</b>：<code>spec.agents.&lt;id&gt;.adapter</code> 选入口，对应矩阵中的一行。</li>
<li><b>判断方</b>：<code>spec.providers</code> 声明 Provider，名称自定。官方示例见 {build_link("user/scenarios-and-providers.html#用-tokenless-压缩长输出", "Tokenless")} 与 {build_link("user/scenarios-and-providers.html#用-seccore-遮盖敏感数据", "SecCore")}。</li>
<li><b>Hook 与效果</b>：<code>spec.events.&lt;hook&gt;.steps[].effects</code> 只能填写该格出现的字；超出能力的组合在 <code>aw config validate</code> 或启动准入时报错。</li>
<li><b>验证</b>：先 <code>aw config validate --config "$config"</code>，再按入口启动，用 <code>aw inspect --config "$config" --json</code> 查看步骤记录。</li></ol></div></section>
<section class="bp-section" aria-labelledby="optin"><h2 id="optin">按需 Profile 清单</h2><p class="bp-lead">以下能力绑定固定版本与入口，在默认矩阵之外显式选择。未匹配的版本或路径会拒绝必需策略，不会静默降级。</p>
{optin_table(data, lanes, optins)}</section>
<section class="bp-section" aria-labelledby="hooks"><h2 id="hooks">Hook 语义卡片</h2><p class="bp-lead">配置片段中的 Provider 名称为示例，替换为 <code>spec.providers</code> 中实际声明的 ID。</p>
{hook_cards(data, order, lanes, cells)}</section>'''
