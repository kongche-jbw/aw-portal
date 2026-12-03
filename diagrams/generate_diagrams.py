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
    fig = Figure("01-positioning-arch", 875, "一次 Hook 的调用路径",
                 "用户配置策略，AW 核验实例并按顺序运行检查，框架在工具执行点应用检查结果。")
    card(fig, 48, 164, 400, 96, "用户与部署平台",
         ["选择目标、入口和 Provider，指定失败动作。"], BLUE)
    card(fig, 48, 294, 400, 126, "框架 Adapter 与双语言 SDK",
         ["覆盖 10 个框架入口和通用 sdk 入口。", "将原生会话和工具回调转为 AW Hook。"], BLUE)
    card(fig, 48, 454, 400, 100, "AW Service",
         ["核验进程身份，为任务固定策略版本。"], GREEN)
    card(fig, 492, 454, 308, 100, "Host",
         ["按策略顺序调用各步骤。"], GREEN)
    card(fig, 848, 454, 304, 100, "Exec",
         ["运行命令，限制耗时和输出大小。"], GREEN)
    for y1, y2 in [(260, 292), (420, 452)]:
        fig.arrow(f"M 184 {y1} V {y2}")
    fig.arrow("M 448 507 H 489")
    fig.arrow("M 800 507 H 845")
    card(fig, 492, 164, 660, 140, "Config、Core 与契约库",
         ["Config 校验配置引用，Core 根据入口和 Provider 能力生成任务策略。",
          "Service 通过 FileJournal 保存执行记录。"], PURPLE)
    fig.arrow("M 648 304 V 451", dashed=True)
    label(fig.root, 668, 385, "提供策略快照", 16, MUTED)
    card(fig, 848, 594, 304, 100, "Provider 进程协议",
         ["stdio · aw-provider/v1alpha1"], GOLD, 21)
    fig.arrow("M 1000 554 V 591")
    card(fig, 48, 594, 752, 100, "框架应用策略决定",
         ["Service 经 Adapter 或 SDK 返回决定。框架按最终参数执行工具，或按策略扣留结果。"], BLUE, 21)
    fig.arrow("M 848 645 H 803", GREEN[2])
    # Shared bus for the configured choice of independent processes.
    fig.arrow("M 1000 694 V 760")
    rule(fig.root, 235, 727, 999, 727, LINE)
    fig.arrow("M 235 727 V 760")
    fig.arrow("M 600 727 V 760")
    for x, name, desc in [(48, "SecCore", "安全检查与个人信息脱敏"),
                          (430, "Tokenless", "命令建议与文本压缩"),
                          (814, "自定义 Provider", "实现同一协议即可接入")]:
        card(fig, x, 763, 338, 88, name, [desc], GOLD, 20)
    fig.save()


def lifecycle():
    fig = Figure("02-call-lifecycle", 1138, "一次工具调用的策略执行流程",
                 "本例使用支持单次审批和结果替换的框架入口。一次调用的所有检查沿用同一任务策略版本。")
    card(fig, 48, 159, 530, 110, "离线配置与部署描述符",
         ["aw config descriptor 按目标入口的能力预检配置。", "生成的描述符包含挂载提示和配置版本。"], PURPLE, 20)
    card(fig, 622, 159, 530, 110, "运行时登记与准入",
         ["aw run 启动进程，aw connect --sdk-pid 挂载已有进程。", "Host 获取 Provider 能力，Core 据此决定策略能否启用。"], BLUE, 20)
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
    message(1, 2, 442, "查找任务策略和步骤")
    phase(470, "绑定请求摘要", ["Host 为本次 invoke 计算 input_digest。"])
    message(2, 3, 502, "invoke · input_digest")
    message(3, 2, 546, "回显摘要与请求 ID", True)
    phase(574, "按步骤处理调用", ["observe 记录，replace_input 改写参数。"], GREEN)
    message(2, 1, 607, "返回步骤结果", True)
    message(1, 0, 650, "block · 阻断调用", True)
    phase(678, "ask · 暂停调用并请求审批", ["批准仅对本次调用的参数快照有效。"], GOLD)
    message(1, 0, 710, "展示调用和参数", True)
    message(0, 1, 755, "提交本次审批决定")
    phase(782, "框架执行工具", ["检查通过后，框架按最终参数调用工具。"], BLUE)
    message(1, 0, 818, "放行或返回新参数", True)
    message(0, 1, 860, "tool.after · 工具结果")
    phase(886, "结果检查与交付", ["按策略对指定文本字段脱敏。"], GREEN)
    message(1, 2, 907, "结果检查")
    message(2, 3, 947, "请求处理工具结果")
    message(3, 2, 987, "replace_result", True)
    message(2, 1, 1027, "返回校验后的结果", True)
    message(1, 0, 1067, "框架交付最终结果", True)
    label(fig.root, 48, 1110, "审计记录各步骤的决定、审批和工具状态。执行点的记录说明框架最终交付了什么，以及哪些文本经过脱敏。", 18, MUTED)
    fig.save()


def dependencies(entries):
    fig = Figure("03-crate-dependency-map", 1156, "SDK 包与 Rust 组件依赖",
                 "五个框架适配包分别依赖对应语言的核心包。矩阵中的圆点表示行组件直接依赖列组件。")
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
    label(fig.root, 48, 336, "SDK 通过服务协议接入 AW。SecCore 和 Tokenless 各自构建，通过标准输入输出与 Host 通信。", 18, MUTED)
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
    groups = [("运行时服务与接入", GREEN, ["cli", "service", "adapter", "host"]),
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
    label(fig.root, 68, 1090, "列名省略 aw- 前缀。矩阵仅显示 Cargo 的普通直接依赖。", 16, MUTED)
    label(fig.root, 48, 1139, "源码入口    src/aw/Cargo.toml   ·   各组件 Cargo.toml   ·   distribution/packaging/aw/sdk_candidate.py", 16, MUTED)
    fig.save()


def trust():
    fig = Figure("04-trust-and-evolution", 930, "从工具线程归属到双容器部署",
                 "AW 将工具调用关联到会话、实例及其配置。可信宿主通过线程信标标记会话，跨容器部署由平台确认实例归属。")
    for n, (title, line1, line2, theme) in enumerate([
        ("配置归属", "服务及其配置所有者", "平台确认租户映射", PURPLE),
        ("Agent 实例", "受管进程及其启动代次", "AW 核验对端进程身份", BLUE),
        ("会话", "实例内的原生会话 ID", "关联当前任务", GREEN),
        ("工具调用", "调用 ID、工具与参数", "执行点记录可见的调用信息", GOLD),
    ]):
        x = 48 + n*282
        card(fig, x, 161, 254, 110, title, [line1, line2], theme)
        if n:
            fig.arrow(f"M {x-28} 215 H {x-3}")
    label(fig.root, 48, 309, "归属依据    平台确认  /  AW 核验对端  /  业务自报  /  来源未知", 18, MUTED)
    panel(fig, 48, 338, 534, 540)
    panel(fig, 610, 338, 542, 540)
    label(fig.root, 68, 379, "可信宿主内的工具归属", 22, GREEN[2], 700)
    label(fig.root, 630, 379, "跨容器旁路演进 · agent + osharness", 22, PURPLE[2], 700)
    card(fig, 68, 406, 494, 94, "SDK 为工具执行线程登记会话",
         ["SDK 核对当前任务和会话注册表，再写入工具角色。"], GREEN, 20)
    fig.arrow("M 308 500 V 535")
    card(fig, 68, 538, 494, 128, "Linux TID 与共享内存槽位",
         ["用 tid % 1024 定位槽位，用 pid_tgid 核对 owner。",
          "16 字节槽保存 owner、会话槽号与角色。"], BLUE, 20)
    fig.arrow("M 308 666 V 700")
    card(fig, 68, 703, 494, 102, "读取与释放槽位",
         ["读取方核对 owner。内核可在创建子进程时复制会话标记。", "工具调用结束时，SDK 先清 state，再释放 owner。"], GREEN, 20)
    label(fig.root, 68, 832, "槽位冲突时，SDK 阻止调用受保护工具。", 17, MUTED)
    label(fig.root, 68, 860, "支持 Python 协程/池线程与 Node 同步调用及子进程继承。", 17, MUTED)
    card(fig, 630, 406, 502, 94, "部署平台确认容器与代次",
         ["向可信侧传递目标进程引用，控制启动时机。"], PURPLE, 20)
    fig.arrow("M 1010 500 V 534")
    card(fig, 630, 538, 182, 146, "agent", ["业务进程", "上报 Hook 事件"], BLUE, 20)
    card(fig, 926, 538, 206, 146, "osharness", ["AW Service", "核验对端进程"], PURPLE, 20)
    label(fig.root, 868, 597, "事件套接字", 15, PURPLE[2], 700, "middle")
    fig.arrow("M 812 615 H 923")
    label(fig.root, 868, 648, "专用共享卷", 15, MUTED, 400, "middle")
    fig.arrow("M 1010 684 V 700")
    card(fig, 630, 703, 502, 102, "可信侧管理防护生命周期",
         ["通过 ensure、query 和 release 建立、查询和释放防护。"], PURPLE, 20)
    label(fig.root, 630, 832, "在共享 PID 空间核对对端进程、启动时间和 cgroup。", 17, MUTED)
    label(fig.root, 630, 860, "由可信侧独占管理端点、策略卷和后端凭据。", 17, MUTED)
    label(fig.root, 48, 910, "共享 PID 空间可定位进程。同一进程内的多个会话，由可信执行点或独立执行者区分工具归属。", 17, MUTED)
    fig.save()


if __name__ == "__main__":
    data = json.loads((HERE.parent / "content" / "crates.json").read_text(encoding="utf-8"))
    positioning()
    lifecycle()
    dependencies(data)
    trust()
