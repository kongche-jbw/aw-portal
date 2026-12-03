---json
{
  "slug": "positioning-and-vision",
  "title": "AW 的位置：在现有 Agent 上接入统一策略",
  "summary": "沿一次文件读取看用户、AW 和 Provider 的分工，区分当前进程核验与规划中的跨部署身份和持续防护。",
  "perspective": "user",
  "order": 1,
  "tags": ["核心定位", "运行时身份", "Provider"],
  "reading_minutes": 5,
  "related_crates": ["aw-adapter", "aw-service", "aw-core", "aw-host", "aw-exec"],
  "diagrams": ["01-positioning-arch.svg", "04-trust-and-evolution.svg"]
}
---

一个团队用 Qoder 查代码，另一个团队用 Python 应用通过 MCP 读取报告。两边都希望在模型看到工具结果之前遮住敏感字段。AW 把同一个策略 Provider 接到两个应用各自的工具回调上。团队仍用熟悉的 Agent 登录、选模型、批准原生权限；平台可以单独更换扫描器，前提是新的 Provider 满足这些调用点所需的合同。

## 一次文件读取中的三方分工

**用户**决定检查哪个工具、谁来检查、故障时能否继续。例如，压缩报告失败时可以交付原文，但必需的敏感信息检查失败时要扣留结果。**AW**核验回调的进程和任务归属，检查该入口能否兑现这些要求，再按配置的步骤调用 Provider。**Provider**解释自己的策略，检查实际参数或结果，返回风险、阻断决定或候选替换文本。

![一次性挂载到原生框架或 SDK，策略经 Service 和 Host 分发给选定的 Provider](../diagrams/01-positioning-arch.svg)

读文件前，Adapter 或 SDK 捕获工具名和参数。AW Service 将事件关联到实例与 Task，Host 核对操作、输入摘要、允许的效果和剩余预算。获准的参数回到原生执行点，框架执行权限检查后才读文件。读完后，输出检查可以替换获准文本槽，或在该入口支持时扣留结果。工具已经产生的副作用仍然存在。判断脱敏是否生效，要看模型收到的文本；Provider 返回一段掩码，只能证明它做出了这个建议。

## 0.2.3+ 主线能兑现的范围

| 能力 | 采用时看什么 |
| --- | --- |
| 统一 Hook | 十个原生框架适配目标，加上独立的通用 SDK 入口。配置使用 16 个标准事件名，能力落到具体框架版本、启动方式、事件和效果的交集。 |
| 两种语言的应用接入 | 七个离线 SDK 包含两个核心包和五个可选适配包。已有 Python 或 Node.js MCP 客户端在版本和方法指纹匹配时可预加载内置 Profile，复用原来的调用代码。 |
| 运行时身份核验 | Linux 上核对同一用户的对端，绑定 PID、进程启动时间和 PID 命名空间以识别进程重用。原生先启的应用须先发布 SDK 监听，再由控制器挂接。 |
| 可替换的策略实现 | Tokenless 和 SecCore 与自定义 Provider 同用 `aw-provider/v1alpha1`。AW 管理调用、超时和可采纳效果，策略内容及后端仍由各 Provider 维护。 |

两个会话可以共用一个 Python 进程。进程核验能确定谁发来了回调；具体是哪一次会话在使用工具，还要关联活跃 Task、会话标识和绑定代次。在受信应用里，SecCore 可登记会话槽位，双语言 SDK 可在受支持的 Linux 执行线程上发布标记。此时仍须由部署方确认内核消费端与对应规则已生效，异步线程池和远端执行要按各自的实际执行位置验证。[进程核验实现](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-service/src/runtime/process.rs) · [SecCore 会话与线程归属](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/docs/developer-guide/zh/aw/providers/sec-core.md)

## 演进方向：跨部署身份、持续防护和工具委托

![身份从部署归属细化至实例、会话和调用，持续防护与跨进程委托属于后续设计](../diagrams/04-trust-and-evolution.svg)

当两个容器里的 Agent 都以同一 UID 运行时，共有的 UID 无法说明这份配置属于哪个租户。当模型把工作交给远端 Worker 时，发起请求的进程也无法证明谁最终执行了工具。路线图把这两个缺口与长期生效的防护分别处理。

| 规划中的合同 | 要解决的问题 | 采用前应得到的证据 |
| --- | --- | --- |
| `aw-provider/v1alpha2` 可信身份 | 将配置归属、实例、会话和工具调用分层，标记平台确认、AW 核验、业务自报或未知。 | 同 UID、同名会话仍能区分部署，业务回调无法覆盖可信字段。 |
| 持续防护回执 | Provider 用 `ensure`、`query`、`release` 管理一个实例代次的绑定，向 AW 报告实际范围。 | 业务要求整个容器，而回执仅覆盖根进程树时，系统能指出缺口；超时后可查询原绑定状态。 |
| 手脑分离委托 | 规划方提交工具意图，受限执行者核验绑定最终参数、执行者代次和有效期的单次许可，再返回执行回执。 | 参数变化、执行者不符和许可重放均被拒绝，响应丢失时可查原调用是否执行。 |

当前部署使用第一张表里的 v1alpha1 能力。已有的单次交互审批和线程标记为后续设计提供基础；跨租户归属、持续覆盖回执和远端执行许可仍是路线图中的交付项。
