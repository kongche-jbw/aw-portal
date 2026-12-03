---json
{
  "slug": "scenarios-and-providers",
  "title": "按工具调用选择压缩、脱敏与审批策略",
  "summary": "从长日志、敏感报告和受限工具三个场景选择 Provider，对照十个原生适配目标，定位准入失败与结果未被采纳的原因。",
  "perspective": "user",
  "order": 3,
  "tags": ["Tokenless", "SecCore", "单次审批", "能力矩阵"],
  "reading_minutes": 7,
  "related_crates": ["aw-provider", "aw-adapter", "aw-host", "aw-service"],
  "diagrams": ["02-call-lifecycle.svg"]
}
---

压缩、脱敏和审批发生在不同的时刻。压缩要看模型最终读到了多长的文本，脱敏要看每个获准交付的位置里还剩什么，审批要看用户确认的那次操作是否按原参数执行。选择 Provider 时，先确定自己想控制哪个时刻，以及检查失败后业务该不该继续。

![工具前可改参、阻断或发起审批，工具后在获准文本槽替换结果](../diagrams/02-call-lifecycle.svg)

## 长日志与敏感报告

| 需求 | 配置与预期结果 | 用户如何确认 |
| --- | --- | --- |
| 构建日志太长 | 安装 Tokenless 桥接程序和匹配的 Tokenless CLI。用 `tool.after` 的 `post_tool` 请求 `replace_result`。受支持的成功文本有收益时才压缩，`on_error: report` 允许压缩失败时沿用原结果。 | 让同一工具读取一份可公开的长日志，核对模型收到的正文与原生退出状态，再用 `aw inspect --config "$config" --json` 查看 Tokenless 统计（`config` 为配置绝对路径）。 |
| 工具参数可能含敏感信息 | 在所选工具的 `tool.before` 用 SecCore 的 `scan_tool_input` 检查参数，选用 `block` 效果及相应失败动作。扫描命令代码时，用 `scan_code` 指定语言和原生参数中的代码位置。 | 用合成样本分别触发允许和拒绝，核对拒绝调用对应的工具副作用为零。 |
| 模型可读报告，但其中的敏感字段必须遮盖 | 对支持严格结果处理的入口配置 `scan_tool_output`、`pii.output_mode: mask`、`replace_result` 和 `on_error: withhold_result`。SecCore 扫描完整结果，检查其余字段后在可替换文本槽保留上下文、遮盖敏感片段。 | 在测试报告里放入合成敏感值，让模型读取；核对实际请求体。若无法安全交付整个结果，应观察到扣留错误。 |

Tokenless 负责精简文本；敏感数据识别与掩码由 SecCore 后端提供。一次 `tool.after` 只接受一个产生 `replace_result` 的结构化步骤，且它必须是最后一个启用步骤。需要强制脱敏的结果应把该槽留给 SecCore。希望同时减少成本时，可在支持改参的工具前用 Tokenless 精简命令，再对工具输出走 SecCore 检查。Tokenless 自己的数据目录可能保存压缩前后的文本，配置 AW 元数据审计时也要单独核对后端留存。[Tokenless 配置与数据范围](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/docs/user-guide/zh/aw/tokenless.md) · [SecCore 完整 PII 示例](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/providers/agent-sec-core/examples/aw.tool-pii.yaml)

## Skill 加载与会话归属

在 Qoder SDK、QwenPaw 或 AgentScope 的原生 `Skill` 工具上，可在 `tool.before` 调用 SecCore 的 `check_skill`；Hermes 可选择 `skill_view`。让后端管理员先授权真实 Skill 目录并完成内容评审与签名，再对已签名和修改过的测试 Skill 各调用一次。被拒绝的对象应在指令加载前停下。目录扫描与签名检查需要 V2 后端及匹配的 CLI；使用直连 daemon 模式却没有提供 CLI 时，桥接程序会从能力描述中省略 `check_skill`。[Skill 接入范围与配置](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/docs/user-guide/zh/aw/security.md)

多个会话共享一个进程时，SecCore 的 `bind_session` 可在 `session.start` 为当前绑定登记槽号。接入支持 `session.end` 的关闭边界时，同一操作可以停用对应记录。注册表检查工作目录、实例及绑定代次，防止恢复的会话沿用已失效的身份。工具线程发布槽号后，内核端还需安装并实际采用相应规则。会话创建记录、线程标记与文件防护结果应分别核对。[会话注册与执行线程归属](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/docs/developer-guide/zh/aw/providers/sec-core.md)

## 同一次调用的改写与审批

**改参。** 支持 `replace_input` 的入口可在 `tool.before` 的第一个逻辑改写步骤为当前调用提供候选参数。后续安全步骤检查改写后的参数，框架随后按原生权限执行。每条前置链只允许一个改参步骤，参与执行策略的步骤使用 `on_error: block`。OpenClaw 的既有审批插件可能已经冻结原始参数，官方模板在该入口采用阻断并建议重试；Qoder 的对应模板可在同一次调用内改写。[Tokenless 前置改写与原生权限](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/docs/developer-guide/zh/aw/providers/tokenless.md)

**审批。** 对声明支持 `ask` 且能暂停派发的入口，Provider 可以在 `tool.before` 或适用的 `permission.request` 请求一次人工决定。界面应展示这次调用的工具名、完整参数和实际工作目录。AW 将请求绑定到实例、会话、调用 ID、配置版本和到期时间，应用返回 `allow_once`、`reject_once` 或 `cancelled`。单次同意仅适用于已展示的调用，改参后的请求需要重新满足许可；原生拒绝仍然生效。未准入的 `ask` 会阻断，普通 `block` 能力不能代替审批接线。[审批请求合同](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-contracts/schemas/approval-request-v1alpha1.schema.json) · [Provider 效果准入](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/docs/developer-guide/zh/aw/providers/protocol.md)

在 Codex 0.166.0 上，配套构建的 `codex-gateway-approvals` Profile 只覆盖协作式 stdio worker 的 `exec_command` 和 `apply_patch`。应用持有已认证的 Responses 网关、固定工作目录和审批界面。普通 TUI 继续使用原生审批。独立 Qoder CLI 的命令 Hook 缺少精确绑定调用所需的信息，会拒绝需要 AW 单次审批的策略。[Codex 审批入口](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/docs/developer-guide/zh/aw/agents/codex.md#单次工具审批) · [Qoder CLI 接入边界](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/docs/developer-guide/zh/aw/agents/qoder.md#单次工具审批)

## 十个原生适配目标的选择表

下表按**默认 Profile** 列出能力。十个目标都声明了工具前阻断和工具后文本替换。原生入口、版本与结果类型仍须匹配；例如 Codex 的替换只覆盖规定入口里交给普通模型请求的文本，通知可能仍带原文。最后两列指 `turn.stop` 和 `session.end` 的观察能力。

| 目标 | 工具前改参 | 轮次停止 | 会话结束 |
| --- | --- | --- | --- |
| AgentScope | 支持 | 支持 | — |
| Claude SDK | 支持 | 支持，可阻断 | 支持 |
| Codex | — | 支持 | 特定临时会话入口 |
| DeepSeek Harness | — | 支持 | — |
| Hermes | 支持 | 支持 | 支持 |
| OpenClaw | — | 支持 | 支持 |
| Pi | 支持 | 支持 | 支持 |
| Qoder CLI | 支持 | — | 支持 |
| Qoder SDK | 支持 | — | 支持 |
| QwenPaw | 支持 | 支持 | — |

破折号表示默认 Profile 未声明。Codex 的临时会话结束观察限于已验证的 `exec --ephemeral` 入口。两种语言的通用 `sdk` 应用单独声明其实际调用点。选择框架时，先查具体入口能否改写、扣留或展示审批，再把对应效果写成必需策略。[完整框架与入口矩阵](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/docs/user-guide/zh/aw/capabilities.md)

## 准入与运行故障排查

| 现象 | 优先核查 | 处理动作 |
| --- | --- | --- |
| 配置校验通过，启动时拒绝某个效果 | 对照目标、Profile 和版本，再看 Provider 的 `describe` 是否声明了该事件、操作与效果。 | 选择能兑现要求的入口；若效果仍为业务必需，应保留准入失败。将已启用步骤改为 `required: false` 不能补上能力。 |
| 按 PID 连接超时，或同一 PID 对应多个监听 | 检查应用与 AW 是否同一 Linux 用户、SDK 是否已预加载，以及 PID 是否属于 SDK 宿主。 | 用 `aw instance list --config aw.yaml` 查已发布监听；存在多个时通过 `aw connect --config aw.yaml --sdk-instance ID` 选中准确实例。 |
| MCP 预加载在发出请求前中止 | 对照 SDK 与客户端版本、解释器、ESM 加载方式和方法指纹；确认部署使用同一份配置。 | 恢复到已验证的客户端组合，配置变化后重新编译 Descriptor，并在新的私有目录重新 setup。 |
| 工具已执行，但调用方只收到扣留错误 | 检查严格输出步骤的后端响应、结果结构和执行时限。例如掩码所需的 `summary.ruleset_id` 缺失会导致检查失败。 | 修复后端或支持的文本映射，用只读工具复验。原调用已发生的副作用要单独核对，避免直接重试写操作。 |
