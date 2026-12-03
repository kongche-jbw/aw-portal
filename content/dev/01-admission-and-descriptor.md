---json
{
  "slug": "admission-and-descriptor",
  "title": "目标策略的能力准入与离线描述符编译",
  "summary": "沿一次工具改参追踪目标投影、入口能力和 Provider 声明，了解部署描述符如何改变应用启动时要做的工作。",
  "order": 1,
  "tags": [
    "能力准入",
    "离线部署",
    "冷启动"
  ],
  "reading_minutes": 6,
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

一条 `tool.before` 策略要求 Provider 在工具派发前改写参数。它能在某个入口生效，需要三个条件同时成立。配置为当前目标选中了这一步，Adapter 有机会把新参数传给工具，Provider 也声明支持这项操作。AW 在准入时逐项核对这些条件。部署描述符复用其中的静态检查，让 SDK 在启动时直接读到当前目标的连接方式和等待条件。

![配置解析、能力准入与执行分别位于哪些 crate](../diagrams/03-crate-dependency-map.svg)

## 从整份配置取出当前目标的步骤

`aw_config::Validator::parse` 从 YAML 或 JSON 字节构造 `Configuration`，检查文档大小、嵌套深度、重复键、公共字段和引用关系。配置可以同时描述多个 Agent。为了启动其中一个，`requirements::project` 先按目标名称取出它的 adapter，再遍历启用的事件，把事件和步骤两层的 `match.agents`、工具选择器一起纳入判断。每个留下的 `HookRequirement` 包含事件名、`required`、预算，以及按配置顺序排列的步骤。

假设事件选择标准工具 `read`，某一步只匹配 `native:sdk:ReadFile`。对于 SDK 目标，两个名字可能指向同一工具，投影会保留该步骤。运行时拿到 `tool.name` 和 `tool.native_name` 后，再分别匹配两层选择器。对于其他 adapter 的目标，原生选择器中的 `sdk` 已足以排除该步骤。

“启用了一个空事件”也有明确含义。配置显式给出空步骤列表时，目标仍然需要这个事件入口。若配置列出了启用的步骤，但它们全部被目标或工具选择器排除，整个事件随之移除。两种写法会影响后续的服务等待条件。

## preflight 核对执行点能够兑现的动作

`AdmissionEngine::preflight` 解析原始配置，并接收集成代码提供的 `AdapterCapabilities`。它先比对目标的 adapter，检查版本与入口标识，再按事件查询公共 `EventGate` 和入口的能力表。对于开头的改参步骤，`tool.before` 必须允许 `replace_input`，入口也要明确支持写回。若整条策略安排在原生权限确认后交接新参数，入口还要声明 `post_permission`。

正常结果与故障动作分开核对。例如，`tool.after` 可以允许 `replace_result`，而配置若要求 Provider 故障时扣留结果，入口还须在该事件的 `failure_actions` 中声明 `withhold_result`。步骤顺序同样影响准入。用于改写结果的步骤要排在该事件最后一个适用的非 shadow 步骤，框架由此拿到最终替换值。

静态检查成功后，`PolicyCandidate` 持有解析后的配置、目标、入口能力和候选步骤。`revision` 是原始配置字节的 SHA-256，连空白或换行的变化也会产生不同的版本标识。Host 从这个对象开始探测，后续检查沿用同一份快照。

## admit 核对 Provider 实际声明的操作

`Host::discover` 为候选步骤需要的结构化 Provider 发送 `describe` 和 `validate_config`。前者取得操作、事件和效果清单，后者把配置中的私有 `config` 交给对应程序校验。协议层检查回包，将操作声明与已校验的私有配置封装为 `ProviderEvidence`。

`AdmissionEngine::admit` 消费候选对象。针对每个结构化步骤，它按配置中的 Provider 名找到证据，比较送验的私有配置，再按操作名核对事件、效果和 `decision` 约定。下面这段操作声明将改参能力限定在 SDK 的工具调用前。

```json
{
  "name": "rewrite",
  "events": ["tool.before"],
  "effects": ["replace_input"],
  "event_adapters": {"tool.before": ["sdk"]}
}
```

即使另一个 Adapter 也能改参，`event_adapters` 仍会把它排除在这项操作之外。所有步骤通过后，Core 才构造 `AdmittedPolicy`。Host 在 `from_admitted` 中将准备好的资源与策略的 revision、目标、入口能力和 Provider 证据配对，随后可以按原顺序执行步骤。

## 把 SDK 的启动决策写入 DeploymentDescriptor

部署时已经知道配置文件、目标名和安装的集成入口。以使用公共 SDK 回调的 `sdk` 目标 `app` 为例，可以在部署阶段生成描述符。

```sh
aw config descriptor --config aw.yaml --agent app --profile application-hooks > deployment.json
```

编译器复用 `preflight` 检查目标与入口的契合程度，解析服务套接字，并将启动所需的几个决定写入 `aw-deployment/v1alpha1`。

| 字段 | SDK 取得的信息 |
| --- | --- |
| `configuration_sha256`、`target`、`profile` | 这份描述符适用的配置字节、目标、Adapter 版本和入口。 |
| `endpoint` | 已解析的服务套接字地址。 |
| `wait_for_input_submit` | 投影保留了 `input.submit` 时，提交输入要等待 AW。 |
| `availability` | 安装入口要求服务，或目标存在必需事件时，取 `required`。 |
| `instrumentation_profiles` | 配置了内置插桩时，记录 Profile 的规范化摘要和逐事件能力上限。 |

SDK 读取描述符，核对配置摘要、目标和入口后，即可使用这些字段。YAML 解析、选择器投影和端点解析已经在部署时完成。原生先启的应用可先开放自身入口，再由 `aw connect --sdk-pid` 发起挂载。此时 Service 才核对在线进程，Host 探测实际 Provider，SDK 安装并确认 Hook。选择 `required` 的目标会在首个受保护工作开始前等待准入。这一安排把静态编译移到部署阶段，把动态探测留在实际挂载时。

## 源码索引

- [目标与工具选择器的投影](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-config/src/requirements.rs)
- [PolicyCandidate 与 AdmittedPolicy](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-core/src/admission.rs)
- [事件门与 Provider 准入规则](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-core/src/admission/rules.rs)
- [Host 的探测与策略组装](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-host/src/lib.rs)
- [描述符编译与复核](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-core/src/descriptor.rs)
- [DeploymentDescriptor 字段定义](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-contracts/src/deployment.rs)
- [CLI 的 Profile 选择与可用性判定](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-cli/src/command/descriptor.rs)
