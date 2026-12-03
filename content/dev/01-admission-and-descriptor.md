---json
{
  "slug": "admission-and-descriptor",
  "title": "配置编译、能力准入与离线 DeploymentDescriptor",
  "summary": "沿一条 tool.before 策略，追踪配置快照、执行点能力与 Provider 证据怎样形成可执行策略，以及原生应用启动时可以省去哪一步。",
  "order": 1,
  "tags": [
    "能力准入",
    "离线部署",
    "冷启动"
  ],
  "reading_minutes": 7,
  "related_crates": [
    "aw-config",
    "aw-provider",
    "aw-core",
    "aw-contracts",
    "aw-host"
  ],
  "diagrams": [
    "03-crate-dependency-map.svg"
  ],
  "perspective": "dev"
}
---

同一份配置要求在工具执行前改写参数，命令行入口能兑现，另一个只上报日志的 SDK 入口就必须拒绝。AW 把“能否执行整份策略”放在受保护工作开始之前判断。配置、执行点与 Provider 各自说明一件事，三方证据都满足，Host 才会得到可执行的 `AdmittedPolicy`。部署阶段还可以提前完成其中的静态检查，让原生应用先启动。

![配置解析、能力准入、协议和执行层所在的 crate](../diagrams/03-crate-dependency-map.svg)

## 从配置字节得到目标的策略需求

`aw_config::Validator::parse` 接受一份有界 YAML 或 JSON，检查重复键、嵌套深度、配置 schema、引用关系及原生 Hook 约束。公共配置在此处确定形状。每个 Provider 的私有 `config` 保留为 JSON 对象，由理解其含义的程序在 `validate_config` 时校验。

`requirements::project` 只为指定目标生成 `HookRequirement`。事件与步骤的 `match.agents`、工具选择器共同决定该步骤是否可能命中，保留事件内的原始顺序。可以证明互斥的选择器在此排除，标准工具名与原生别名的关系尚未确定时则保留，等真实事件提供 `name` 和 `native_name` 后匹配。显式启用且步骤为空的事件仍要求入口支持它；所有启用步骤都只面向别的目标时，该事件会被投影掉。这会直接影响一个目标是否必须等待服务。

## 先确认入口能力，再运行 Provider

`AdmissionEngine::preflight` 接收原始字节、目标名及可信集成提供的 `AdapterCapabilities`。它核对 `adapter` 与目标一致、`version` 和 `entrypoint` 有值，并在每个事件的 `EventGate` 内检查该入口声称支持的 `events` 和 `failure_actions`。配置选择了 `native_hook` 保证时，具体入口还必须支持该目标的所有适用事件和效果。`required: false` 控制服务可用性处理，启用的可选事件同样要经过能力检查。

以 `tool.before` 的改写步骤为例，框架需要在派发前取得参数并实际接纳 `replace_input`。布尔 Hook 只能返回匹配与否，无法产生替换对象；需要在原生权限确认之后交接新参数的计划，还要求入口提供 `post_permission`。类似地，`tool.after` 的 `replace_result` 必须位于最后一个适用的强制步骤，这样后续步骤看到的结果与最终交付的结果才有明确顺序。

| 步骤配置 | 静态检查的落点 |
| --- | --- |
| `on_error: report` | 事件门允许报告故障。显式 shadow 步骤投影为 `observe` 和 `report`。 |
| `on_error: block` | 事件允许这个失败动作，且入口能在此事件兑现 `block`。只有观察能力的入口会被拒绝。 |
| `on_error: withhold_result` | 结果返回点必须显式声明相应 `failure_actions`，以便发生故障时扣留结果。仅能改写成功结果不足以通过。 |

此阶段不启动外部程序。产物 `PolicyCandidate` 保存配置、按原始字节计算的 SHA-256、目标、入口证据及候选步骤。换行和空格变化也会产生新的 revision。这让后面的发现过程能够回答“证据属于哪份输入”。

## 使用同一份快照完成交集

`Host::discover` 按候选步骤找出要运行的结构化 Provider，对每个所需程序发送 `describe` 和 `validate_config`。`aw_provider::Protocol` 校验返回的形状、方法语义与请求关联，形成 `ProviderEvidence`。协议校验留在 `aw-provider`，准入规则集中在 `aw-core::admission`。

`AdmissionEngine::admit` 消费候选对象。`check_provider` 逐步比较私有配置、操作名、事件、效果以及 decision 合同。以下是一个合法 `describe` 回包中的操作项，它把本操作对 `tool.before` 的支持限定在 `sdk` 入口。

```json
{"name":"review","events":["tool.before"],"effects":["block"],
 "event_adapters":{"tool.before":["sdk"]}}
```

`events` 包含事件仍不足以允许其他 adapter。给定事件有 `event_adapters` 条目时，当前 adapter 必须在其列表内；省略此项时仍需满足配置、公共事件门和实际入口能力。只有经协议核验的私有配置与候选快照相等，Core 才构造字段私有的 `AdmittedPolicy`。`Host::from_admitted` 还会匹配准备资源和策略的 revision、目标、能力及证据，避免把一次探测结果装进另一条执行链。

## 把启动决策编译为 DeploymentDescriptor

`aw config descriptor` 在部署侧调用 `compile_with_options` 等入口，复用 `preflight`、目标投影和端点解析，输出 `aw-deployment/v1alpha1`。例如配置中有名为 `app` 的 Qoder SDK 目标且实际安装入口为公共 Hook，可以这样编译：

```sh
aw config descriptor --config aw.yaml --agent app --profile qoder-public-hooks > deployment.json
```

产物的 `configuration_sha256` 对应整份配置的原始字节，`profile` 记录 adapter、版本和入口，`endpoint` 指向服务套接字。`wait_for_input_submit` 取决于目标是否有适用的输入提交事件。`availability` 取决于 profile 是否强制依赖服务以及投影中是否存在必需事件。带内置插桩的 SDK 还会取得规范化 profile 摘要和逐事件能力上限。

SDK 启动时可从已部署的可信文件读取提示，检查格式、配置摘要与预期目标和 profile，省去为计算这些提示而解析 YAML、调用 CLI 或现场寻找端点的开销。发布侧的 `verify_with_options` 可重新编译并逐字段比对。摘要关联配置与描述符，描述符本身的投递和写权限由部署侧控制。

原生先启模式由应用先达到 HTTP、Query 或框架自己的就绪点，随后通过 `aw connect --sdk-pid` 请求协作挂载。在线 Service 仍要核验对端、准入实际 Provider、确认 Hook 安装并开放 Task。`required` 路径在执行对应受保护工作前等待。测冷启动应分别记原生就绪、挂载完成和首个受保护调用的时间，才能看清哪些成本移出了应用启动路径。

## 源码索引

- 配置边界 · [src/aw/crates/aw-config/src/lib.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-config/src/lib.rs)
- 需求投影 · [src/aw/crates/aw-config/src/requirements.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-config/src/requirements.rs)
- 候选对象与已准入策略 · [src/aw/crates/aw-core/src/admission.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-core/src/admission.rs)
- 事件、效果与失败动作 · [src/aw/crates/aw-core/src/admission/rules.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-core/src/admission/rules.rs)
- 协议证据 · [src/aw/crates/aw-provider/src/protocol.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-provider/src/protocol.rs)
- 探测与组装 · [src/aw/crates/aw-host/src/lib.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-host/src/lib.rs)
- 编译与复核 · [src/aw/crates/aw-core/src/descriptor.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-core/src/descriptor.rs)
- 描述符字段 · [src/aw/crates/aw-contracts/src/deployment.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-contracts/src/deployment.rs)
- CLI 参数 · [src/aw/crates/aw-cli/src/command/descriptor.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-cli/src/command/descriptor.rs)
