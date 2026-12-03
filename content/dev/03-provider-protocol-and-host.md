---json
{
  "slug": "provider-protocol-and-host",
  "title": "用标准流实现 AW Provider",
  "summary": "一个可运行的工具策略串起三种协议方法、输入摘要和进程组清理，并说明跨容器持续规则需要怎样的生命周期。",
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

在 AW 中，拒绝一次工具调用可以是 Provider 的正常返回。Host 收到退出码 0 和经过校验的 `block` 效果后，框架在派发前拦下工具。如果 Provider 写完同一段 JSON 随后崩溃，Host 会记录执行错误，交给该步骤的 `on_error` 处理。进程是否完成协议交换，与工具是否获准执行，分别由退出状态和协议内容表达。

![Host 如何将策略结果送回框架执行点](../diagrams/02-call-lifecycle.svg)

## 标准流上的一次交换

对于 `aw-provider/v1alpha1`，Host 从 `transport.argv` 取出可执行文件和参数，按数组项直接启动命令。每个进程处理一个方法。Host 向 stdin 写入完整请求并关闭写端，同时读取 stdout 和 stderr。Provider 在 stdout 写一个 JSON 对象，日志写 stderr。两个输出流分别计量，协议消息本身也有大小和嵌套深度上限。

Host 为事件选择调用方截止时间和事件预算中较早的一个，每次调用 Provider 又受其 `timeout_ms` 限制。Linux 执行层通过非阻塞管道推进读写，检查取消状态，并将子进程置于独立进程组。管道交换因超时、取消等原因中断时，结构化 Provider 先收到 `SIGTERM`，可在短暂宽限期内收尾。最后执行层向组发送 `SIGKILL` 清理组内剩余进程，确认组内执行已停止，再回收直接子进程。这样，即使一个包装程序派生了子进程，Host 也有明确的清理对象。

## 用 Python 写一个工具策略

下面的程序只依赖 Python 标准库。它暴露一个 `check` 操作，在 `tool.before` 按工具的标准名匹配私有配置 `blocked_tool`。将代码保存为 `policy.py`，Host 即可分别启动它来发现能力、校验配置和执行策略。

```python
import json
import sys

VERSION = "aw-provider/v1alpha1"
OPERATION = {"name": "check", "events": ["tool.before"], "effects": ["block"]}


def handle(request):
    if request["api_version"] != VERSION:
        raise ValueError("unsupported API version")
    method = request["method"]
    if method == "describe":
        return {"status": "ok", "operations": [OPERATION]}

    config = request["config"]
    if not isinstance(config, dict) or set(config) != {"blocked_tool"}:
        return {"status": "error", "error_code": "invalid_config"}
    tool = config["blocked_tool"]
    if not isinstance(tool, str) or not tool:
        return {"status": "error", "error_code": "invalid_config"}
    if method == "validate_config":
        return {"status": "ok"}

    if method != "invoke" or request["operation"] != "check":
        return {"status": "error", "error_code": "unsupported_operation"}
    if request["event"]["name"] != "tool.before":
        return {"status": "error", "error_code": "unsupported_operation"}
    effects = []
    if request["event"]["tool"]["name"] == tool:
        if "block" not in request["allowed_effects"]:
            return {"status": "error", "error_code": "block_not_admitted"}
        effects.append({"type": "block", "reason_code": "tool_policy"})
    return {"status": "ok", "input_digest": request["input_digest"], "effects": effects}


def main():
    limit = 1 << 20
    data = sys.stdin.buffer.read(limit + 1)
    if len(data) > limit:
        raise ValueError("request too large")
    request = json.loads(data)
    response = handle(request)
    response.update(api_version=VERSION, request_id=request["request_id"])
    print(json.dumps(response))


if __name__ == "__main__":
    main()
```

可以先从标准输入发一个发现请求。stdout 中应有相同的 `request_id`，以及声明支持 `tool.before` 和 `block` 的 `check` 操作。

```sh
printf '%s\n' '{"api_version":"aw-provider/v1alpha1","request_id":"r1","method":"describe"}' |
  python3 policy.py
```

部署时把 Python 解释器与脚本的实际路径分别填入 `transport.argv`，选择 `stdio`、位置 `agent` 和协议 `aw-provider/v1alpha1`。例如私有配置取 `{"blocked_tool":"write"}`，在 `tool.before` 的步骤中选用 `check` 并声明效果 `block`。`validate_config` 接受这个字符串配置。正式调用时，工具名为 `write` 就返回一个阻断效果，其他工具返回空效果数组。两种结果的退出码都是 0。显式的 `status: error` 表示方法失败，非零退出、超时、响应不完整或协议校验失败则使这次交换失败。

## 改参之后重新计算 input_digest

`request_id` 关联一次交换，`input_digest` 进一步绑定该交换的输入。`Protocol::bind_invocation` 接收尚无摘要的 `invoke` 对象。如果工具带有 `raw_input_json`，协议层先解析这段文本，与结构化的 `tool.input` 比对，并按线上接收端会读到的值投影参数。

随后，协议层对去除顶层 `input_digest` 的整个请求做 `serde_json::to_vec` 编码，计算 SHA-256，将带 `sha256:` 前缀的十六进制结果写回。操作名、请求 ID、配置版本、预算、获准效果、私有配置和事件都在摘要范围内。发送的事件含原始参数文本时，该文本也在范围内。

成功的 `invoke` 回包回显原请求的摘要。Host 先比对请求 ID 和摘要，再检查效果是否适用于事件、是否经过准入。若唯一效果是 `replace_input`，Host 保留替换值及其精确 JSON，供 Adapter 交接新参数。后续步骤基于更新后的参数构造自己的请求，重新计算摘要。于是先前的响应只会匹配改写前那次调用。

## 跨容器的持续绑定

![业务容器与服务端的身份及持续绑定设计](../diagrams/04-trust-and-evolution.svg)

跨容器时，一条持续生效的规则可能覆盖进程树，也可能覆盖整个容器。单次 Hook 的处理结果只对应一个事件。面向这类场景，`v1alpha2` 的演进设计把配置归属、实例及启动代次、会话和工具调用分层放入请求，同时记录身份的来源，例如平台确认、AW 对端核验或业务自报。这样服务端可以按某一层身份安装规则，并保留更细的调用信息供审计。

这一设计让业务容器经 Unix 套接字提交语义请求，配置通过符号 ID 选择操作。服务端按自己的 Provider 清单解析实际程序、参数和环境。对于寿命超出一次调用的规则，协议用三个操作管理绑定。

| 操作 | 状态变化 |
| --- | --- |
| `ensure` | 用实例、启动代次和幂等键请求绑定，列出期望保护的对象、操作和范围。重试指向同一绑定。 |
| `query` | 查询绑定标识、后端代次及实际覆盖范围。例如，期望覆盖整个容器时，服务端可以据回执识别只覆盖进程树的情况。 |
| `release` | 按绑定的所有者和代次撤销规则，旧实例关闭时只清理自己的绑定。 |

安装请求超时后，可先按同一标识查询后端状态。进程换代时，则先确认新绑定已经覆盖预期对象，再释放旧绑定。

## 源码索引

- [请求 schema](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-provider/schemas/request-v1alpha1.schema.json)
- [响应 schema](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-provider/schemas/response-v1alpha1.schema.json)
- [使用 Rust 协议解析器的策略示例](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-provider/examples/policy.rs)
- [请求绑定与响应校验](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-provider/src/protocol.rs)
- [精确 JSON 参数的解析与发送](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-provider/src/exact_input.rs)
- [事件预算与替换参数](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-host/src/event.rs)
- [Host 的交换与错误处理](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-host/src/transport.rs)
- [非阻塞管道与清理顺序](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-exec/src/linux.rs)
- [进程组的创建与回收](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-exec/src/linux/child.rs)
