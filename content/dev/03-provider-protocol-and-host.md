---json
{
  "slug": "provider-protocol-and-host",
  "title": "Provider 协议、输入摘要与有界执行",
  "summary": "以仓内工具策略示例为线索，实现三种 stdio 方法，分清策略阻断与程序故障，并理解持续防护为什么需要独立的回执。",
  "order": 3,
  "tags": [
    "Provider",
    "协议",
    "执行预算",
    "持续防护"
  ],
  "reading_minutes": 8,
  "related_crates": [
    "aw-provider",
    "aw-host",
    "aw-exec"
  ],
  "diagrams": [
    "02-call-lifecycle.svg",
    "04-trust-and-evolution.svg"
  ],
  "perspective": "dev"
}
---

一个 Provider 判断工具必须停止，正确结果是正常退出并返回一条 `block` 效果。如果它崩溃，即使 stdout 留着同样的 JSON，Host 也会把这一步记为执行故障。区分这两种情况，是理解 `aw-provider/v1alpha1` 的起点。

![从事件进入 Host 到执行点采纳决定](../diagrams/02-call-lifecycle.svg)

## 一次进程调用交换一个 JSON 对象

`aw-host` 从配置的 `transport.argv` 拆出首项程序和剩余参数，生成 `CommandSpec`。Linux 执行层用 `Command::new`、`args`、`current_dir`、`env_clear` 和 `envs` 建立明确的运行环境。参数按数组项传递，Host 不做 shell 的变量替换、通配或管道展开。当前结构化 Provider 的准入传输为 `stdio`、位置为 `agent`。

Host 每次启动一个进程，向 stdin 写入一个请求后关闭写端，同时读取 stdout 和 stderr。stdout 只容纳一个 JSON 回包，尾随换行可用，日志走有独立限额的 stderr。`aw_provider::Protocol` 在边界检查消息大小（最多 1 MiB）、深度（最多 32）、重复键、未知公共字段和方法约束。退出成功、完整写入、响应关联和效果检查均成立，才会产生候选结果。

## 从零实现普通 Hook Provider

实现者可以选择任何能处理标准流与 JSON 的语言。仓内 `policy.rs` 是可运行的参考：私有配置只接受 `blocked_tools` 字符串数组，对匹配的原生工具名返回阻断。三个方法使用相同的公共字段，每次进程启动只处理一个方法。

1. **声明能力。** 读到 `describe`，返回实际实现的操作、事件和效果。以下是仓内示例使用的操作，配上可直接送入 stdin 的请求。

```json
{"api_version":"aw-provider/v1alpha1","request_id":"r1","method":"describe"}
```

```json
{"api_version":"aw-provider/v1alpha1","request_id":"r1","status":"ok",
 "operations":[{"name":"check","events":["tool.before","tool.after"],"effects":["observe","block"]}]}
```

2. **校验私有配置。** 对下面的请求核对字段、类型和数组元素。成功回包只需要 `api_version`、原 `request_id` 和 `status:"ok"`。失败返回 `status:"error"` 和稳定的 `error_code`，例如 `invalid_config`。Host 保存它实际送验的配置，供本次准入比对。

```json
{"api_version":"aw-provider/v1alpha1","request_id":"r2","method":"validate_config",
 "config":{"blocked_tools":["FileDelete"]}}
```

3. **评估一次调用。** `invoke` 同时给出 `operation`、当前 `config`、`event`、`config_revision`、剩余 `budget_ms`、`allowed_effects` 及 `input_digest`。示例在 `tool.before` 比较 `event.tool.native_name`，命中且允许阻断时返回下面的 `effects` 值，未命中则返回空数组。成功回包还需原样复制该请求的 `input_digest` 和 `request_id`。若操作确需阻断却未获该效果，示例返回方法错误 `block_not_admitted`。

```json
[{"type":"block","reason_code":"tool_policy"}]
```

用任意语言移植时，可以先对照两份 schema，实现一个有界输入读取器、拒绝重复键的解码器和三个方法分支。将可执行程序与参数逐项写入 `transport.argv`，配置明确选择 `aw-provider/v1alpha1` 和操作 `check`。联调先检验合法、非法配置，再分别用命中和未命中的工具走真实执行点。观察命中项未派发、未命中项正常返回，可区分“Provider 回了 block”和“框架采纳了 block”。在仓库根目录可先用以下命令核对参考实现的第一个回包：

```sh
printf '%s\n' '{"api_version":"aw-provider/v1alpha1","request_id":"r1","method":"describe"}' |
  cargo run --quiet --manifest-path src/aw/Cargo.toml -p aw-provider --example policy
```

## input_digest 绑定哪一份输入

`Protocol::bind_invocation` 只接受无摘要的本地 `invoke` 对象。它先校验并投影保留的工具原始 JSON，`binding` 再移除顶层 `input_digest`，对整个请求值的 `serde_json::to_vec` 编码计算 SHA-256，以 `sha256:` 加小写十六进制写回。最后再走 `parse_request` 校验形状及绑定。哈希覆盖操作、请求 ID、配置版本、预算、获准效果、私有配置、事件，以及实际随请求发送的可选身份 `binding`。`raw_input_json` 存在时也在该域内，`wire_bytes` 可用已检查的原始 JSON token 发送参数，保留数值表达。

Provider 在回包中原样回显摘要，Host 将它和请求 ID 与自己保存的请求比较。回显只证明结果对应这份请求，不能充当签名或跨执行者许可。`replace_input` 必须是该回包唯一的效果；提交了新参数，后续针对新参数的步骤会构建新的请求并重新绑定。旧响应不能作为新请求的回包，单次人工审批还要遵循 Service 保存的调用快照和改写交接顺序。签发并跨进程核销通用执行许可属于后续设计。

## 两套时限与三种结果

Host 取调用方截止时间和事件预算的较早者作为整个事件的期限，每次 Provider 交换再与该 Provider 的 `timeout_ms` 取较早者。构造请求、读写管道及验证响应都会消耗时间。`aw-exec` 以非阻塞管道分批推进读写，分别限制 stdout 和 stderr，检查取消标记。它为子进程建立独立进程组，结构化协议失败时 `run_cooperative` 给包装程序最多 250 ms 处理终止通知，随后强制清理并用单独的一秒预算核验进程组。这个清理时间要计入调用方观测到的总耗时。

| 子进程与协议结果 | Host 解释 |
| --- | --- |
| 退出 0，`status: ok`，关联和效果合法 | 接收策略结果。有效 `block` 可终止派发；空效果表示该步骤未请求动作。 |
| 退出 0，`status: error`，关联及错误码合法 | 方法失败，按配置处理故障。 |
| 非零退出、超时、取消、输出超限、输入未写完或协议校验失败 | 无可采纳的策略回包。执行层保存相应失败原因，由上层走对应故障或取消路径。 |

## v1alpha2 与持续防护的设计边界

![规划中的分层身份、信任域与持续防护](../diagrams/04-trust-and-evolution.svg)

本节是架构评审方案。上述主线 Hook Provider 仍使用 `v1alpha1`。方案拟一次切换到 `aw-provider/v1alpha2`，将配置归属、实例与启动代次、会话、工具调用放入同一信封，并标记平台确认、AW 对端核验、业务自报或未知。业务容器只访问窄语义 UDS，管理端点、管理凭据与特权 Provider 注册表留在服务域。部署配置按符号 ID 引用获准操作；特权程序的路径、参数和环境由服务侧只读清单决定。

持续规则比单次 Hook 活得更久。拟议的 `ensure` 按实例、代次和幂等键建立绑定，请求指定覆盖对象、受控操作和边界；`query` 核验实际覆盖、绑定标识与后端代次；`release` 只释放所属代次和责任方的绑定。如果业务要求整个容器，Provider 只确认进程树，范围比较就会暴露缺口。超时后先查询同一绑定，切换时先确认新绑定已接管，再释放旧绑定。这样才能回答“规则此刻覆盖哪里”；一次 `session.start` 的成功回包只记录那次事件处理。

## 源码索引

- 请求 schema · [src/aw/crates/aw-provider/schemas/request-v1alpha1.schema.json](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-provider/schemas/request-v1alpha1.schema.json)
- 响应 schema · [src/aw/crates/aw-provider/schemas/response-v1alpha1.schema.json](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-provider/schemas/response-v1alpha1.schema.json)
- 可运行的阻断策略 · [src/aw/crates/aw-provider/examples/policy.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-provider/examples/policy.rs)
- 协议校验与摘要 · [src/aw/crates/aw-provider/src/protocol.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-provider/src/protocol.rs)
- 参数 token 投影 · [src/aw/crates/aw-provider/src/exact_input.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-provider/src/exact_input.rs)
- 事件与步骤预算 · [src/aw/crates/aw-host/src/event.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-host/src/event.rs)
- 交换及失败分类 · [src/aw/crates/aw-host/src/transport.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-host/src/transport.rs)
- 清理合同 · [src/aw/crates/aw-exec/src/lib.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-exec/src/lib.rs)
- 非阻塞管道 · [src/aw/crates/aw-exec/src/linux.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-exec/src/linux.rs)
- 启动参数与进程组 · [src/aw/crates/aw-exec/src/linux/child.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-exec/src/linux/child.rs)
