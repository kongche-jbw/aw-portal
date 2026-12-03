"""Regenerate the portal's four standalone SVG figures with Python 3."""

import json
from pathlib import Path
import xml.etree.ElementTree as ET


HERE = Path(__file__).resolve().parent
WIDTH = 1200
INK = "#152a3e"
MUTED = "#43596c"
LINE = "#526d82"
PAPER = "#f8fafb"
WHITE = "#ffffff"
# Each palette provides a fill, a border, and a high-contrast label.
BLUE = ("#eaf2fc", "#bed2ec", "#284d83")
GREEN = ("#e4f4ed", "#b2d8c8", "#155d4e")
GOLD = ("#fcf2dd", "#e7d0a2", "#77531c")
PURPLE = ("#f0edf9", "#cec6e6", "#58427e")
GRAY = ("#f0f4f6", "#c6d2d9", "#3c566a")
ROSE = ("#faeae6", "#ebc7be", "#894532")
THEMES = (BLUE, GREEN, GOLD, PURPLE, GRAY, ROSE)


def element(parent, tag, **attrs):
    return ET.SubElement(parent, tag, {key.replace("_", "-"): str(value)
                                       for key, value in attrs.items()})


def rect(parent, x, y, w, h, fill, stroke="none", radius=0, **attrs):
    return element(parent, "rect", x=x, y=y, width=w, height=h, rx=radius,
                   fill=fill, stroke=stroke, **attrs)


def label(parent, x, y, value, size=18, color=INK, weight=400, anchor="start"):
    node = element(parent, "text", x=x, y=y, fill=color, font_size=size,
                   font_weight=weight, text_anchor=anchor)
    node.text = value
    return node


def rule(parent, x1, y1, x2, y2, color="#d5dfe4", dashed=False):
    line = element(parent, "line", x1=x1, y1=y1, x2=x2, y2=y2, stroke=color)
    if dashed:
        line.set("stroke-dasharray", "4 6")
    return line


class Figure:
    def __init__(self, slug, height, title, subtitle):
        self.slug = slug
        self.root = ET.Element("svg", {
            "xmlns": "http://www.w3.org/2000/svg", "viewBox": f"0 0 {WIDTH} {height}",
            "role": "img", "aria-labelledby": f"{slug}-title {slug}-desc", "lang": "zh-CN",
            "font-family": "'Noto Sans CJK SC', 'Source Han Sans SC', 'Microsoft YaHei', sans-serif",
        })
        element(self.root, "title", id=f"{slug}-title").text = title
        element(self.root, "desc", id=f"{slug}-desc").text = subtitle
        defs = element(self.root, "defs")
        for color in (LINE, GREEN[2]):
            marker = element(defs, "marker", id=self.marker(color), viewBox="0 0 10 10",
                             markerWidth=10, markerHeight=10, refX=9, refY=5,
                             orient="auto", markerUnits="userSpaceOnUse")
            element(marker, "path", d="M 1 1 L 9 5 L 1 9", fill="none",
                    stroke=color, stroke_width=1.8, stroke_linejoin="round")
        rect(self.root, 0, 0, WIDTH, height, PAPER)
        rect(self.root, 40, 38, 6, 40, GREEN[2], radius=3)
        label(self.root, 64, 70, title, 34, weight=700)
        label(self.root, 64, 110, subtitle, 19, MUTED)
        rule(self.root, 40, 138, WIDTH - 40, 138)

    def marker(self, color):
        return self.slug + "-tip-" + color[1:]

    def arrow(self, path, color=LINE, dashed=False):
        line = element(self.root, "path", d=path, fill="none", stroke=color,
                       stroke_width=2, stroke_linejoin="round", stroke_linecap="round",
                       marker_end=f"url(#{self.marker(color)})")
        if dashed:
            line.set("stroke-dasharray", "6 5")

    def save(self):
        ET.indent(self.root, "  ")
        ET.ElementTree(self.root).write(HERE / (self.slug + ".svg"), encoding="utf-8",
                                       xml_declaration=True)


def card(fig, x, y, w, h, title, lines=(), theme=GRAY, title_size=22):
    group = element(fig.root, "g", data_role="card")
    fill, border, accent = theme
    rect(group, x, y, w, h, fill, border, 12)
    label(group, x + 20, y + 32, title, title_size, accent, 700)
    for index, line in enumerate(lines):
        label(group, x + 20, y + 64 + 26 * index, line, 17, INK)
    return group


def panel(fig, x, y, w, h):
    return rect(fig.root, x, y, w, h, WHITE, "#cfdae1", 16)


def positioning():
    fig = Figure("01-positioning-arch", 875, "一次 Hook 如何穿过 AW",
                 "用户选择策略，AW 核验实例并组装步骤，框架在工具执行点采纳结果。")
    card(fig, 48, 164, 400, 96, "用户与部署平台",
         ["配置目标、入口、Provider 与失败动作。"], BLUE)
    card(fig, 48, 294, 400, 126, "框架 Adapter 与双语言 SDK",
         ["10 个框架入口，加上通用 sdk profile。", "把原生会话与工具回调映射为语义 Hook。"], BLUE)
    card(fig, 48, 454, 400, 100, "AW Service",
         ["核验进程与绑定，固定任务策略版本。"], GREEN)
    card(fig, 492, 454, 308, 100, "Host",
         ["按已准入的顺序调度步骤。"], GREEN)
    card(fig, 848, 454, 304, 100, "Exec",
         ["以期限和输出限额运行命令。"], GREEN)
    for y1, y2 in [(260, 292), (420, 452)]:
        fig.arrow(f"M 184 {y1} V {y2}")
    fig.arrow("M 448 507 H 489")
    fig.arrow("M 800 507 H 845")
    card(fig, 492, 164, 660, 140, "Config、Core 与契约库",
         ["Config 校验静态引用，Core 将配置与能力证据编译为准入策略。",
          "Service 使用 FileJournal 记录运行事实。"], PURPLE)
    fig.arrow("M 648 304 V 451", dashed=True)
    label(fig.root, 668, 385, "提供策略快照", 16, MUTED)
    card(fig, 848, 594, 304, 100, "Provider 进程协议",
         ["stdio · aw-provider/v1alpha1"], GOLD, 21)
    fig.arrow("M 1000 554 V 591")
    card(fig, 48, 594, 752, 100, "原生执行点采纳结果",
         ["Service 经 Adapter / SDK 交回决定，框架负责实际派发、改参或扣留结果。"], BLUE, 21)
    fig.arrow("M 848 645 H 803", GREEN[2])
    # Shared bus for the configured choice of independent processes.
    fig.arrow("M 1000 694 V 760")
    rule(fig.root, 235, 727, 999, 727, LINE)
    fig.arrow("M 235 727 V 760")
    fig.arrow("M 600 727 V 760")
    for x, name, desc in [(48, "SecCore", "安全检查与 PII 处理"),
                          (430, "Tokenless", "命令建议与文本压缩"),
                          (814, "自定义 Provider", "实现同一协议即可接入")]:
        card(fig, x, 763, 338, 88, name, [desc], GOLD, 20)
    fig.save()


def lifecycle():
    fig = Figure("02-call-lifecycle", 1138, "一次工具调用的门禁与采纳",
                 "示例采用已支持单次审批与结果替换的入口，每个步骤都受当前 Task 的策略版本约束。")
    card(fig, 48, 159, 530, 110, "离线配置与 Descriptor",
         ["aw config descriptor 按目标和能力上限预检配置。", "离线描述符携带挂载提示与配置版本。"], PURPLE, 20)
    card(fig, 622, 159, 530, 110, "运行时登记与准入",
         ["aw run 受管启动，或用 aw connect --sdk-pid 协作挂载。", "Host 发现 Provider，Core 凭证据执行纯函数 admit。"], BLUE, 20)
    fig.arrow("M 578 215 H 619")
    actors = [(473, "框架执行点", BLUE), (678, "AW Service", GREEN),
              (883, "Host / Exec", GREEN), (1088, "Provider", GOLD)]
    for x, name, theme in actors:
        g = element(fig.root, "g", data_role="card")
        rect(g, x - 74, 298, 148, 46, theme[0], theme[1], 9)
        label(g, x, 328, name, 18, theme[2], 700, "middle")
        rule(fig.root, x, 346, x, 1061, "#b9c8d2", True)

    def message(start, end, y, caption, returning=False):
        x1, x2 = actors[start][0], actors[end][0]
        color = GREEN[2] if returning else LINE
        # The label is centered between its adjacent participants.
        label(fig.root, (x1+x2)//2, y-12, caption, 15, color, 500, "middle")
        fig.arrow(f"M {x1} {y} H {x2}", color)

    def phase(y, title, details, tone=GRAY):
        card(fig, 48, y, 363, 96, title, details, tone, 19)

    phase(366, "捕获 tool.before", ["记录会话、调用 ID 和待执行参数。"])
    message(0, 1, 398, "tool.before")
    message(1, 2, 442, "定位绑定与步骤")
    phase(470, "绑定请求摘要", ["Host 绑定本次 invoke 的 input_digest。"])
    message(2, 3, 502, "invoke · input_digest")
    message(3, 2, 546, "回显摘要与请求 ID", True)
    phase(574, "逐步裁决", ["observe 记录，replace_input 更新候选。"], GREEN)
    message(2, 1, 607, "返回步骤结果", True)
    message(1, 0, 650, "block 分支 · 到此终止", True)
    phase(678, "ask 分支 · 暂停并等待审批", ["绑定参数快照，快照变化使原批准失效。"], GOLD)
    message(1, 0, 710, "呈现已绑定的调用", True)
    message(0, 1, 755, "提交单次决定")
    phase(782, "执行点采用最终参数", ["批准后继续检查，由框架派发工具。"], BLUE)
    message(1, 0, 818, "允许继续 / 返回改参", True)
    message(0, 1, 860, "tool.after · 候选结果")
    phase(886, "结果检查与交付", ["按步骤对可修改的文本槽执行掩码。"], GREEN)
    message(1, 2, 907, "结果检查")
    message(2, 3, 947, "调用结果处理步骤")
    message(3, 2, 987, "replace_result", True)
    message(2, 1, 1027, "已校验的候选结果", True)
    message(1, 0, 1067, "采用后交付", True)
    label(fig.root, 48, 1110, "审计按证据记录步骤结论、审批与工具状态，最终交付和实际掩码以执行点可核验的采纳为准。", 18, MUTED)
    fig.save()


def dependencies(entries):
    fig = Figure("03-crate-dependency-map", 1156, "从 SDK 包定位到 Rust 依赖",
                 "五个框架适配包复用两个语言核心包。下表按源码职责分层，每个实心点表示一项直接 Cargo 依赖。")
    for x, lang, adapters, core in [
        (48, "Python · 3 个 wheel", "Claude、QwenPaw", "anolisa-aw-sdk"),
        (618, "TypeScript · 4 个 npm 包", "Qoder、DeepSeek Harness、Pi", "@anolisa/aw-sdk"),
    ]:
        g = card(fig, x, 160, 534, 136, lang, theme=BLUE)
        label(g, x+20, 229, adapters, 17, INK)
        label(g, x+20, 263, "适配包", 15, MUTED)
        fig.arrow(f"M {x+284} 227 H {x+308}")
        label(g, x+320, 233, core, 19, BLUE[2], 700)
        label(g, x+320, 263, "公共客户端", 15, MUTED)
    label(fig.root, 48, 336, "SDK 经服务协议接入 AW。两个具体 Provider 各自构建，通过 stdio 接收请求。", 18, MUTED)
    panel(fig, 48, 364, 1104, 742)
    order = ["cli", "service", "adapter", "host", "core", "config",
             "contracts", "package", "exec", "provider"]
    colors = {**dict.fromkeys(["cli", "service", "adapter", "host"], GREEN),
              **dict.fromkeys(["core", "config", "contracts"], PURPLE),
              "package": GRAY, "exec": GOLD, "provider": GOLD}
    centers = [369 + i*80 for i in range(len(order))]
    label(fig.root, 68, 403, "依赖方 ↓", 18, INK, 700)
    label(fig.root, 209, 403, "被依赖项 →", 16, MUTED)
    for x, name in zip(centers, order):
        label(fig.root, x, 403, name, 15, colors[name][2], 700, "middle")
    groups = [("运行态服务与接入", GREEN, ["cli", "service", "adapter", "host"]),
              ("离线契约与准入", PURPLE, ["core", "config", "contracts"]),
              ("本地扩展管理", GRAY, ["package"]),
              ("执行与协议", GOLD, ["exec", "provider"]),
              ("独立 Provider", BLUE, ["provider-sec-core", "provider-tokenless"])]
    index = {r["id"]: r for r in entries}
    y = 420
    for heading, theme, rows in groups:
        rect(fig.root, 60, y, 1080, 32, theme[0], radius=5)
        label(fig.root, 72, y+22, heading, 15, theme[2], 700)
        y += 32
        for item in rows:
            entry = index[item if item.startswith("provider-") else "aw-"+item]
            label(fig.root, 76, y+26, entry["name"], 18, weight=500)
            for x, name in zip(centers, order):
                if "aw-"+name in entry["internal_deps"]:
                    element(fig.root, "circle", cx=x, cy=y+19, r=6, fill=theme[2])
            rule(fig.root, 68, y+38, 1132, y+38, "#e3e9ed")
            y += 40
    label(fig.root, 68, 1090, "列名省略 aw- 前缀。空白表示无直接普通依赖，测试依赖和进程间调用均单独核对。", 16, MUTED)
    label(fig.root, 48, 1139, "源码入口    src/aw/Cargo.toml   ·   各组件 Cargo.toml   ·   distribution/packaging/aw/sdk_candidate.py", 16, MUTED)
    fig.save()


def trust():
    fig = Figure("04-trust-and-evolution", 930, "从工具线程归属到双容器部署",
                 "身份由配置、实例、会话和调用逐层关联。线程信标适用于可信宿主，跨容器归属需平台提供证据。")
    for n, (title, line1, line2, theme) in enumerate([
        ("配置归属", "服务 / 配置所有者", "多租户映射由平台确认", PURPLE),
        ("Agent 实例", "受管对象与启动代次", "AW 核验对端进程身份", BLUE),
        ("会话", "实例内的原生会话 ID", "与活跃 Task 关联", GREEN),
        ("工具调用", "调用 ID、工具与参数", "证据以执行点可见范围为限", GOLD),
    ]):
        x = 48 + n*282
        card(fig, x, 161, 254, 110, title, [line1, line2], theme)
        if n:
            fig.arrow(f"M {x-28} 215 H {x-3}")
    label(fig.root, 48, 309, "证据来源    平台确认  /  AW 对端核验  /  业务自报  /  未知", 18, MUTED)
    panel(fig, 48, 338, 534, 540)
    panel(fig, 610, 338, 542, 540)
    label(fig.root, 68, 379, "主线实现 · 可信宿主内的工具归属", 22, GREEN[2], 700)
    label(fig.root, 630, 379, "评审方案 · agent + osharness", 22, PURPLE[2], 700)
    card(fig, 68, 406, 494, 94, "SDK 在实际执行线程入槽",
         ["活跃 Task 与会话注册表匹配后，设置工具角色。"], GREEN, 20)
    fig.arrow("M 308 500 V 535")
    card(fig, 68, 538, 494, 128, "Linux TID · 可 mmap 的共享槽位",
         ["按 tid % 1024 定位，以 pid_tgid 核对 owner。",
          "16 字节槽保存 owner、会话槽号与角色。"], BLUE, 20)
    fig.arrow("M 308 666 V 700")
    card(fig, 68, 703, 494, 102, "消费与退出",
         ["消费者核对 owner，退出时先清 state，再释放 owner。"], GREEN, 20)
    label(fig.root, 68, 832, "线程入槽冲突时拒绝进入受保护工具。", 17, MUTED)
    label(fig.root, 68, 860, "Node 同步工具可用，libuv 异步文件 I/O 需另验。", 17, MUTED)
    card(fig, 630, 406, 502, 94, "部署平台确认容器与代次",
         ["向受信侧交付目标引用并管理启动门控。"], PURPLE, 20)
    fig.arrow("M 1010 500 V 534")
    card(fig, 630, 538, 182, 146, "agent", ["业务进程", "回调上报语义"], BLUE, 20)
    card(fig, 926, 538, 206, 146, "osharness", ["AW Service", "核验真实对端"], PURPLE, 20)
    label(fig.root, 868, 597, "窄语义 UDS", 15, PURPLE[2], 700, "middle")
    fig.arrow("M 812 615 H 923")
    label(fig.root, 868, 648, "专用共享卷", 15, MUTED, 400, "middle")
    fig.arrow("M 1010 684 V 700")
    card(fig, 630, 703, 502, 102, "可信侧编排持续防护",
         ["以 ensure / query / release 核对覆盖范围与代次。"], PURPLE, 20)
    label(fig.root, 630, 832, "共享 PID 空间下核验 peer、启动时间与 cgroup。", 17, MUTED)
    label(fig.root, 630, 860, "管理端点、策略卷和后端凭据只暴露给可信侧。", 17, MUTED)
    label(fig.root, 48, 910, "信任边界    共享 PID 可定位进程。同进程多会话的工具归属还需要可信的执行点或独立执行者。", 17, MUTED)
    fig.save()


if __name__ == "__main__":
    data = json.loads((HERE.parent / "content" / "crates.json").read_text(encoding="utf-8"))
    positioning()
    lifecycle()
    dependencies(data)
    trust()
