---json
{
  "slug": "quickstart",
  "title": "从 Qoder 的第一次拦截到接入 MCP 应用",
  "summary": "用五分钟在 Qoder 里验证一次放行、一次阻断。已有 Python 或 Node.js MCP 客户端可直接跳到第二部分，按 PID 挂接受保护的调用。",
  "perspective": "user",
  "order": 2,
  "tags": ["快速开始", "aw.yaml", "Qoder", "MCP"],
  "reading_minutes": 6,
  "related_crates": ["aw-cli", "aw-config", "aw-adapter", "aw-service"],
  "diagrams": ["02-call-lifecycle.svg"]
}
---

## 首次体验 Qoder

用同一个工具读取内容相同、文件名不同的两份文件。读普通文件时，Qoder 会显示文件内容。读文件名含 `AW_DENY_TEST` 的文件时，策略会在工具执行前拒绝这次调用。

### 在终端一准备文件和规则

准备一台 Linux 机器，安装 AW、已登录且支持命令 Hook 的 Qoder CLI，以及 `/usr/bin/python3`。用同一用户打开两个终端。缺少 AW 时，按安装指南选择适合本机的归档或源码构建方式。[AW 安装指南](https://github.com/agentic-os-org/ANOLISA/blob/main/docs/user-guide/zh/aw/installation.md)

```bash
aw --version
qodercli --version
umask 077
demo=$(mktemp -d "$HOME/aw-demo.XXXXXX")
mkdir "$demo/workspace"
printf '%s\n' 'AW read sample' > "$demo/workspace/readme.txt"
cp "$demo/workspace/readme.txt" "$demo/workspace/AW_DENY_TEST.txt"
config="$demo/aw.yaml"
```

把下面的完整配置保存到 `$config`。Python 命令从标准输入读取工具参数，输出 JSON 布尔值。参数中含有标记时，`true` 触发 `block`。脚本出错时，`on_error` 决定如何处理这次读取。

```yaml
apiVersion: aw/v1alpha1
kind: AWConfiguration
metadata: {name: first-tool-check}
spec:
  daemon: {startup: on_demand, endpoint: auto, state_dir: auto}
  execution: {guarantee: native_hook, default_event_budget_ms: 5000}
  audit: {enabled: true, payload: metadata_only}
  agents:
    qoder:
      adapter: qoder
      argv: [qodercli]
  providers:
    marker:
      transport:
        type: stdio
        location: agent
        argv:
          - /usr/bin/python3
          - '-c'
          - |
            import json, sys
            args = json.load(sys.stdin)["tool"]["input"]
            print(json.dumps("AW_DENY_TEST" in json.dumps(args)))
      timeout_ms: 1000
      max_output_bytes: 32
  events:
    tool.before:
      enabled: true
      required: true
      steps:
        - id: stop-marked-input
          provider: marker
          effects: [block]
          reason_code: demo_marker_denied
          on_error: block
```

### 在终端一校验配置并启动 Qoder

```bash
aw config validate --config "$config"
```

看到 `configuration valid` 后，打印配置的绝对路径，复制到终端二备用。进入示例目录，用 AW 启动 Qoder。

```bash
printf '%s\n' "$config"
cd "$demo/workspace"
aw run --config "$config" --agent qoder
```

1. 在 Qoder 中输入“用读取工具打开 readme.txt”。按原生提示授权，确认工具结果显示 `AW read sample`。
2. 输入“用同一个读取工具打开 AW_DENY_TEST.txt，被拒绝就停止”。查看这次工具调用的拒绝提示，保持 Qoder 运行。

### 在终端二区分规则命中和脚本故障

把第一行引号中的文字替换为终端一打印的绝对路径。

```bash
config='终端一打印的绝对路径'
aw inspect --config "$config" --json
```

在 `recent_execution.data.items` 中找到 `step_id` 为 `stop-marked-input` 的两条记录，最近完成的排在前面。

| 工具结果 | `status` | `policy_block` | `failure_action` | 判断与操作 |
| --- | --- | --- | --- | --- |
| 普通文件返回正文 | `ok` | `false` | `null` | 规则运行成功，允许这次读取。 |
| 带标记文件被拒绝 | `ok` | `true` | `null` | 规则命中。与上一行对照，即可确认同一工具按参数放行和阻断。 |
| 读取被拒，脚本报错 | `error` | `false` | `block` | 查看同条记录的 `failure`，检查 Python 路径、脚本输出或时限，修复后重做两次读取。 |

找不到步骤时，查看 `service.state` 和 Qoder 的工具调用记录。[准入与运行故障排查](03-scenarios-and-providers.md#准入与运行故障排查)

检查完毕后，在终端一退出 Qoder。若要停止本次体验的空闲服务，可在终端二运行 `aw service stop --config "$config"`。

## 接入已有 MCP 客户端

从已有应用的工作目录开始。以下流程适用于能从业务入口接收请求的常驻 MCP 客户端。准备应用原来的依赖，在它使用的环境中安装与 AW 匹配的核心 SDK。两种语言都沿用原生 MCP 调用方法。

| 应用 | AW 核心包与运行环境 | 内置 Profile 接入的方法 |
| --- | --- | --- |
| Python | `anolisa-aw-sdk` wheel，CPython 3.11，`mcp` 1.26.0、1.29.1、1.30.0 或 2.3.0 | `mcp.client.python` 接入 `ClientSession.call_tool` |
| Node.js | `@anolisa/aw-sdk` npm 包，ESM 加载 `@modelcontextprotocol/sdk` 1.32.2 | `mcp.client.ts` 接入 `Client.prototype.callTool` |

### 准备 MCP 配置

在应用环境中执行下列命令。默认目标对应 `reports.py`。Node.js 应用改用 `target=reports-js` 和 `app=(node reports.mjs)`。将配置和启动命令中的入口文件名换成自己的文件名。示例的启动器及检查命令都使用 Python 3。

```bash
umask 077
demo=$(mktemp -d "$HOME/aw-mcp.XXXXXX")
config="$demo/aw.yaml"
target=reports-py
app=(python3 reports.py)
```

把下面的完整配置保存到 `$config`。两个目标共用一条参数检查规则，后续命令只为所选语言生成启动文件。

```yaml
apiVersion: aw/v1alpha1
kind: AWConfiguration
metadata: {name: reports-client}
spec:
  daemon: {startup: on_demand, endpoint: auto, state_dir: auto}
  execution: {guarantee: native_hook, default_event_budget_ms: 5000}
  audit: {enabled: true, payload: metadata_only}
  agents:
    reports-py:
      adapter: sdk
      argv: [python3, reports.py]
      sdk: {profiles: [mcp.client.python]}
    reports-js:
      adapter: sdk
      argv: [node, reports.mjs]
      sdk: {profiles: [mcp.client.ts]}
  providers:
    marker:
      transport:
        type: stdio
        location: agent
        argv:
          - /usr/bin/python3
          - '-c'
          - |
            import json, sys
            args = json.load(sys.stdin)["tool"]["input"]
            print(json.dumps("AW_DENY_TEST" in json.dumps(args)))
      timeout_ms: 1000
      max_output_bytes: 32
  events:
    tool.before:
      enabled: true
      required: true
      steps:
        - id: check-mcp-input
          provider: marker
          effects: [block]
          reason_code: demo_marker_denied
          on_error: block
```

### 生成预加载文件，按原生方式启动应用

创建私有目录，用 `aw instance setup` 写入预加载文件及 `deployment.json`，将返回的启动参数保存到 `setup.json`。

```bash
bootstrap=$(mktemp -d "$demo/bootstrap.XXXXXX")
aw instance setup --config "$config" --agent "$target" --directory "$bootstrap" > "$demo/setup.json"
```

业务启动器把 `environment` 合并到原有环境，再运行应用命令。下面的启动器用应用替换自身，因此 `app_pid` 就是发布 SDK 监听的进程 PID。

```bash
python3 -c '
import json, os, sys
with open(sys.argv[1], encoding="utf-8") as file:
    env = {**os.environ, **json.load(file)["environment"]}
os.execvpe(sys.argv[2], sys.argv[2:], env)
' "$demo/setup.json" "${app[@]}" &
app_pid=$!
```

### 挂接应用，发起调用，空闲时断开

使用启动应用的同一 Linux 用户连接该进程。应用确认 Ready 后，命令返回 `completed`。记下结果中的 `application_id`。若连接超时，先查这个进程是否已发布监听。[挂接故障排查](03-scenarios-and-providers.md#准入与运行故障排查)

```bash
aw connect --config "$config" --sdk-pid "$app_pid" --timeout-ms 10000
```

从应用原有的业务入口调用一个只读 MCP 工具，例如按报告名查询。先传入正常参数，确认收到原生结果。再在同一参数里加入 `AW_DENY_TEST`，确认客户端收到拒绝、服务端只收到第一次查询。运行下列命令，在 `recent_execution.data.items` 找到 `check-mcp-input`。两条记录的 `status` 都应为 `ok`，`policy_block` 应分别为 `false` 和 `true`。

```bash
aw inspect --config "$config" --json
```

等业务请求结束，将第一行引号中的文字换成挂接时返回的实例 ID，断开连接。若返回 `sdk_control_busy`，等活动任务结束后重试。应用进程继续由业务启动器管理。

```bash
application_id='挂接结果中的 application_id'
aw disconnect --config "$config" --sdk-instance "$application_id"
```

**让 AW 管理进程。** 若希望由 AW 启动应用，准备好同一份 MCP 配置后，直接运行 `aw run --config "$config" --agent "$target"`。AW 负责预加载和进程生命周期，可从业务入口使用同一个只读工具检查策略效果。

**显式接收描述符的框架。** 框架 SDK 工厂若要求传入 DeploymentDescriptor 文件，用 `aw config descriptor` 指定配置、目标和工厂对应的 Profile 单独编译。将输出文件安装为 `0400`，再把文件路径传给工厂。[SDK 工厂与 Profile 指南](https://github.com/agentic-os-org/ANOLISA/blob/main/docs/developer-guide/zh/aw/deployment/native-sdk.md)

![受管启动与 SDK 挂接进入同一条工具检查链](../diagrams/02-call-lifecycle.svg)
