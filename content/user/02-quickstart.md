---json
{
  "slug": "quickstart",
  "title": "五分钟接通第一个工具前检查",
  "summary": "用一份完整的 aw.yaml 启动 Qoder，观察同一条规则允许和阻断两次读取。已有 MCP 客户端还可沿用原生启动，再按 PID 挂接。",
  "perspective": "user",
  "order": 2,
  "tags": ["快速开始", "aw.yaml", "Descriptor", "MCP"],
  "reading_minutes": 6,
  "related_crates": ["aw-cli", "aw-config", "aw-adapter", "aw-service"],
  "diagrams": ["02-call-lifecycle.svg"]
}
---

先跑一次能亲眼确认的检查。我们会创建两份内容相同的测试文件，让 Qoder 分别读取。规则只看工具参数里是否含有标记 `AW_DENY_TEST`，所以普通文件可以读取，带标记的文件会在工具执行前被拒绝。这个规则用于演示前置 Hook，生产环境的文件访问控制还需要覆盖实际访问路径。

## 准备一个私有目录

五分钟从已有环境算起。使用 Linux，同一用户下应有匹配的 AW CLI、已登录且支持原生命令 Hook 的 Qoder CLI，以及可执行的 `/usr/bin/python3`。缺少 AW 时，先按安装指南获取与机器架构匹配的构建，并校验归档。[AW 安装指南](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/docs/user-guide/zh/aw/installation.md)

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

将下面的完整配置保存为 `$demo/aw.yaml`。首次运行只用 `qoder`，另两个目标供后面的 MCP 应用选用。这里用 AW 支持的布尔命令 Hook，脚本读取标准化事件，输出 JSON 布尔值。返回 `true` 时执行步骤声明的 `block`；命令超时或输出无效时同样阻断。

```yaml
apiVersion: aw/v1alpha1
kind: AWConfiguration
metadata:
  name: first-tool-check
spec:
  daemon: {startup: on_demand, endpoint: auto, state_dir: auto}
  execution: {guarantee: native_hook, default_event_budget_ms: 5000}
  audit: {enabled: true, payload: metadata_only}
  agents:
    qoder:
      adapter: qoder
      argv: [qodercli]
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
        - id: stop-marked-input
          provider: marker
          effects: [block]
          reason_code: demo_marker_denied
          on_error: block
```

## 受管启动，再看一次允许和一次阻断

```bash
aw config validate --config "$config"
cd "$demo/workspace"
aw run --config "$config" --agent qoder
```

第一条应输出 `configuration valid`。第二条按需启动或复用 AW Service，进入正常的 Qoder 界面。先请它“用读取工具打开 readme.txt”，按原生提示处理权限，确认读到 `AW read sample`。再请它“用同一个读取工具打开 AW_DENY_TEST.txt，被拒绝就停止”。预期第二次读取在派发前被拒绝。另开终端查看时，将下方的 `config` 设为同一配置的绝对路径。

```bash
aw inspect --config "$config" --json
```

在最近步骤中核对 `stop-marked-input` 的决定和实际工具结果。离线校验只检查配置，以上两次调用才检验运行时是否接到正确的工具入口。退出 Qoder 后，如果此次体验到此结束，可用 `aw service stop --config "$config"` 停止该配置选定的空闲服务。[布尔命令 Hook 合同](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/docs/developer-guide/zh/aw/providers/hooks.md)

![从配置准入到执行点采纳，受管启动与 SDK 旁路挂接汇入同一条工具检查链](../diagrams/02-call-lifecycle.svg)

## 已有 MCP 客户端：沿用业务代码

下面两种接法均以**已有、可单独运行的 MCP 客户端应用**为前提。保持同一份配置，在包含应用入口的目录执行命令；示例入口名 `reports.py` 或 `reports.mjs` 按实际文件调整。Python 虚拟环境安装同构建的 `anolisa-aw-sdk` wheel，Node 项目安装 `@anolisa/aw-sdk` tarball。原生 MCP 客户端依赖仍由应用安装。

| 配置目标 | 预加载的真实执行点 | 主线核对范围 |
| --- | --- | --- |
| `reports-py` | `mcp.client.python` 包装 `ClientSession.call_tool` | CPython 3.11，mcp 1.26.0、1.29.1、1.30.0 或 2.3.0 |
| `reports-js` | `mcp.client.ts` 包装 `Client.prototype.callTool` | Node.js ESM 加载 @modelcontextprotocol/sdk 1.32.2 |

**AW 启动应用。** 在其原生 Python 或 Node 环境和工作目录中运行以下一条。AW 为所选目标预加载 `ProfileSource`，核对客户端版本和方法指纹，再将同一条参数检查接到工具请求。现有应用继续调用原来的 MCP 方法。

```bash
aw run --config "$config" --agent reports-py
```

Node 应用将目标改成 `reports-js`。这两个内置 Profile 覆盖所列客户端方法。若启用结果替换，MCP 结果只允许改写第一项内容的 `text`；其他内容项、结构化数据和元数据需要分别评估。

**应用先启，AW 后挂。** 以下以 Python 常驻应用为例。先在部署阶段编译 Descriptor，得到与配置精确字节、目标及内置 Profile 绑定的 JSON。内置 Profile 已由 YAML 选定，命令可以省略 `--profile`。使用框架专用 SDK 工厂时，按该工厂选择 `--profile` 并传入生成的 Descriptor。若配置或 Profile 构建发生变化，应重新生成。

```bash
target=reports-py
aw config descriptor --config "$config" --agent "$target" > "$demo/descriptor.tmp" &&
  install -m 400 "$demo/descriptor.tmp" "$demo/descriptor.json"
```

对内置 MCP，下面的 `setup` 会编译同一份描述并生成完整的预加载文件。选一个新的私有目录。让业务启动器只把输出 JSON 的 `environment` 合并进目标进程的原环境，然后使用原生启动命令。下面的启动器直接执行目标程序，因此 shell 记录的 PID 就是应用 PID。

```bash
bootstrap=$(mktemp -d "$demo/bootstrap.XXXXXX")
aw instance setup --config "$config" --agent "$target" --directory "$bootstrap" > "$demo/setup.json"
python3 - "$demo/setup.json" python3 reports.py <<'PY' &
import json, os, sys
with open(sys.argv[1], encoding="utf-8") as file:
    environment = {**os.environ, **json.load(file)["environment"]}
os.execvpe(sys.argv[2], sys.argv[2:], environment)
PY
app_pid=$!
aw connect --config "$config" --sdk-pid "$app_pid" --timeout-ms 10000
```

Node 常驻应用改用 `target=reports-js`，把启动器的 `python3 reports.py` 参数换成 `node reports.mjs`。原生启动后，应用须发布 SDK 监听；同一 Linux 用户执行挂接并收到 Ready 后，再派发要保护的请求。裸进程没有监听时，单凭 PID 无法接入。连接结果给出 `application_id`。空闲时将它赋给 `application_id`，执行 `aw disconnect --config "$config" --sdk-instance "$application_id"`。业务启动器仍负责应用退出，进程退出后可清理本次私有启动目录。[双语言 SDK 与内置 Profile 指南](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/docs/developer-guide/zh/aw/deployment/native-sdk.md)
