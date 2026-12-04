---json
{
  "slug": "scenarios-and-providers",
  "title": "为工具选择压缩、脱敏、Skill 校验或审批",
  "summary": "按工具执行前后的处理时机选择策略，查看具体配置、模型收到的结果，以及挂接和检查失败时的处理方法。",
  "perspective": "user",
  "order": 3,
  "tags": ["Tokenless", "SecCore", "Skill", "单次审批"],
  "reading_minutes": 5,
  "related_crates": ["aw-provider", "aw-adapter", "aw-host", "aw-service"],
  "diagrams": ["02-call-lifecycle.svg"]
}
---

要决定一次调用能否执行，在 `tool.before` 检查参数、校验 Skill 或请求批准。要改变模型读到的内容，在 `tool.after` 处理工具已经返回的结果。

![前置检查控制工具派发，后置检查处理模型将收到的结果](../diagrams/02-call-lifecycle.svg)

## 用 Tokenless 压缩长输出

适合处理构建日志、测试输出等长文本。以 Qoder 为例，安装 Tokenless CLI 和 `aw-provider-tokenless`，按指南用 `tokenless.json` 模板生成配置。已有配置可从完整示例复制 `spec.providers.tokenless` 和 `tool.after`，把桥接程序、后端 CLI 和可写数据目录换成实际绝对路径。[安装与模板命令](https://github.com/agentic-os-org/ANOLISA/blob/main/docs/user-guide/zh/aw/tokenless.md) · [Tokenless 完整配置](https://github.com/agentic-os-org/ANOLISA/blob/main/providers/tokenless/examples/aw.yaml)

保留后置步骤的 `operation: post_tool`、`effects: [replace_result]` 和 `on_error: report`。成功的文本结果有压缩收益时，框架把精简文本交给模型。失败结果、没有收益的文本，以及压缩超时的结果均按原样交付。每条后置链只允许一个结果替换步骤，把它放在最后。需要强制脱敏的工具，把该步骤留给 SecCore。

将 `config` 设为生成的配置绝对路径。执行下列命令后，让 Qoder 用配置覆盖的工具读取一份可公开的长日志。

```bash
aw config validate --config "$config"
aw run --config "$config" --agent qoder
```

在另一个终端用同一绝对路径运行 `aw inspect --config "$config" --json`，查看最近的压缩步骤。用原始日志对照下一次模型请求中的工具文本，核对压缩后的正文和工具原生退出状态。若显示 `no_data`，先确认工具成功返回了文本，再检查 Tokenless 统计是否开启。

## 用 SecCore 遮盖敏感数据

Qoder SDK 受管 worker 和 QwenPaw 受管 App 可以在向模型交付工具结果前检查整份报告。安装 SecCore 桥接程序和 CLI，连接已启动的 V2 后端。打开完整 PII 配置，替换 `transport.argv` 中的桥接程序、CLI 和 socket 路径，并填写应用启动命令。[SecCore 完整 PII 配置](https://github.com/agentic-os-org/ANOLISA/blob/main/providers/agent-sec-core/examples/aw.tool-pii.yaml) · [安全后端安装与启动](https://github.com/agentic-os-org/ANOLISA/blob/main/docs/user-guide/zh/aw/security.md)

| 在示例配置中选择 | 处理方式 |
| --- | --- |
| `config.pii.input_mode: block`，`tool.before` 使用 `scan_tool_input` | 参数命中规则时阻断工具。若还要检查命令正文，示例的 `scan_code` 用工具选择器和 `input_pointer` 指定命令字段。 |
| `config.pii.output_mode: mask`，`tool.after` 使用 `scan_tool_output` 与 `effects: [observe, replace_result]` | SecCore 检查完整结果。风险位于可替换文本中时，保留上下文并遮盖敏感片段。局部遮盖后仍有风险时，整个文本槽替换成扣留提示。 |
| `on_error: withhold_result` | 扫描超时、缺少 `summary.ruleset_id`，或其他字段中仍有无法安全交付的内容时，框架扣留整份结果，当前请求停止。 |

从原生业务入口读取一份包含合成卡号的测试报告。在下一次模型请求中找到该工具的完整结果，确认上下文保留、卡号已遮盖。再把合成值放入工具返回的不可替换字段，确认调用方收到扣留错误，原始结果没有发给模型。如果你看不到测试请求体，记下工具名、会话和调用时间，请能查看请求的集成人员核对。[扣留错误排查](#准入与运行故障排查)

## 在加载前校验 Skill

Qoder SDK、QwenPaw 和 AgentScope 选择原生 `Skill` 工具，Hermes 本地聊天选择 `skill_view`。请 SecCore 管理员授权实际 Skill 目录，在 Skill Ledger 中完成内容评审和签名。使用 V2 后端和配套 CLI，直连 daemon 时也要把 CLI 的绝对路径传给桥接程序。[Skill Ledger 操作指南](https://github.com/agentic-os-org/ANOLISA/blob/main/docs/user-guide/zh/agent-sec-core/skill-ledger.md)

在 SecCore 的 Provider 配置中设置 `skill: true` 与 `mode: block`。在 `tool.before.steps` 加入 `operation: check_skill`，使用 `effects: [observe, block]` 和 `on_error: block`。在 `match.tools` 填写目标工具标识，例如 Qoder SDK 的 `native:qoder-sdk:Skill` 或 Hermes 的 `native:hermes:skill_view`。[可复制的 Skill 步骤](https://github.com/agentic-os-org/ANOLISA/blob/main/docs/user-guide/zh/aw/security.md#加载前校验-skill)

先加载已签名的测试 Skill，确认工具返回其指令。再修改测试副本中的指令，保留原签名并重新加载。第二次应在指令进入模型前被拒绝。若两次都失败，查看步骤记录中的 `failure`，检查目录权限、后端连接和签名。

## 为单次工具调用请求审批

八个框架的固定版本入口支持 AW 单次审批，入口与版本见[按需 Profile 清单](../matrix.html#optin)。下文以 Codex 为例：协作式 Codex stdio worker 支持 AW 单次审批，普通 Codex TUI 使用原生审批。独立 Qoder CLI 的命令 Hook 不支持单次审批策略，启动时会拒绝要求 `ask` 的配置。

在 Codex 0.166.0 的协作式 worker 上选择 `codex-gateway-approvals` Profile，使用已认证的 Responses 网关和固定工作目录。该入口覆盖 `exec_command` 和 `apply_patch`。把声明支持 `ask` 的 Provider 配到 `tool.before`，步骤使用 `effects: [ask]`，事件的 `approval_timeout_ms` 指定答复期限。应用通过 `onApprovalRequested` 展示工具名、完整参数和实际工作目录，网关在发布这次调用前等待 `gateToolCall` 返回。[Codex 审批接线示例](https://github.com/agentic-os-org/ANOLISA/blob/main/docs/developer-guide/zh/aw/agents/codex.md#单次工具审批)

用 `exec_command` 请求一次只读操作。先选“拒绝”，确认命令未执行。重新发起同一命令并选“仅允许这次”，按原生提示处理权限后查看结果。拒绝、取消和超时都会终止对应调用，再次请求会收到新的审批。

## 十个原生适配目标的选择表

十个目标的默认 Profile 都支持工具前阻断和工具后文本替换。表中列出差异，“—”表示默认 Profile 未声明该能力。严格扣留可从上方的 SecCore 受管入口接入。单次审批、最终结果门与内置 MCP 的入口和版本见[能力矩阵的按需 Profile 清单](../matrix.html#optin)。[官方完整矩阵](https://github.com/agentic-os-org/ANOLISA/blob/main/docs/user-guide/zh/aw/capabilities.md)

| 目标 | 工具前改参 | 观察轮次停止 | 观察会话结束 |
| --- | --- | --- | --- |
| AgentScope | 支持 | 支持 | — |
| Claude SDK | 支持 | 支持，也可阻断 | 支持 |
| Codex | — | 支持 | 限 `exec --ephemeral` 入口 |
| DeepSeek Harness | — | 支持 | — |
| Hermes | 支持 | 支持 | 支持 |
| OpenClaw | — | 支持 | 支持 |
| Pi | 支持 | 支持 | 支持 |
| Qoder CLI | 支持 | — | 支持 |
| Qoder SDK | 支持 | — | 支持 |
| QwenPaw | 支持 | 支持 | — |

## 准入与运行故障排查

| 看到的现象 | 处理方法 |
| --- | --- |
| 配置通过校验，启动时拒绝某个效果 | 对照目标、启动方式和 Profile，再检查 Provider 的 `describe` 是否声明该事件、操作和效果。选择同时满足要求的入口与 Provider 后重新启动。 |
| Qoder 已运行，找不到最近步骤 | 查看 `service.state`。显示 `offline` 时，核对两个终端是否同一用户、同一配置，并保持 Qoder 运行。服务在线时，确认 Qoder 实际使用了读取工具，再连续读取两个文件并立即查看记录。 |
| 按 PID 挂接超时，或发现多个 SDK 实例 | 在应用所属用户下运行 `aw instance list --config "$config"`。没有监听时，用 setup 返回的环境重启应用。已有监听时查看连接状态，同一 PID 有多个实例时，以列表中的 ID 运行 `aw connect --config "$config" --sdk-instance "$application_id"`。 |
| MCP 应用在首次调用前报版本或方法指纹不匹配 | 对照[客户端版本和加载方式](02-quickstart.md#接入已有-mcp-客户端)。恢复匹配的解释器或 Node.js ESM 入口。配置或内置 Profile 变化后，换一个私有目录重新 setup 并启动应用。 |
| 工具已经执行，调用方收到结果扣留错误 | 查看 `scan_tool_output` 步骤的故障、后端响应和返回结构。遇到 `missing_ruleset_id`，使用返回 `summary.ruleset_id` 的 V2 后端，再用只读操作复查。若原工具会写入数据，先查业务记录确定写入状态，再决定是否重试。 |
