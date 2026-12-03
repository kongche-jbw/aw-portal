---json
{
  "slug": "service-peer-and-lifecycle",
  "title": "进程代次、TaskScope 与单次工具审批",
  "summary": "从 Unix 套接字对端到暂停中的工具调用，追踪 Service 如何核验所有者、维持 Task 有效性，并在审批后接着执行策略。",
  "order": 2,
  "tags": [
    "对端鉴权",
    "TaskScope",
    "单次审批"
  ],
  "reading_minutes": 7,
  "related_crates": [
    "aw-service",
    "aw-host",
    "aw-contracts"
  ],
  "diagrams": [
    "02-call-lifecycle.svg"
  ],
  "perspective": "dev"
}
---

同一个 Linux PID 先后可以属于两个进程，一个常驻进程也可以同时承载两个会话。Service 要分别回答“谁连进来”“它能操作哪个 Task”“此时批准的是哪一次调用”。对端进程、Scope 所有者和审批快照是三种不同寿命的记录，依次把这三个问题约束到具体对象。

![从实例注册、单次审批到原生派发的生命周期](../diagrams/02-call-lifecycle.svg)

## 在连接入口固定进程代次

服务接受 Unix 域套接字连接后取得内核对端凭据，读取 `peer.pid` 对应的 `Process`，然后才读取可能很慢的 RPC 帧。`Process::read` 从 `/proc/<pid>/stat` 最后一个 `") "` 后开始解析，避开进程名中的空格和括号。剩余字段从状态起算，下标 19 即 stat 第 22 字段 `starttime`。该值保存为 `start`，对外字段名是 `start_ticks`。僵死或已退出状态被拒绝，proc 目录的属主须等于服务的有效 UID，并记录 `ns/pid` 的链接目标。

这里有两次不同的核验。`registration_owner` 先确认存活，随后比较独立客户端提交的 PID 和启动刻度。`Process::watch` 用于需要跨 RPC 保存的生命周期，先尝试 `pidfd_open` 并打开对应 proc 目录，再对打开前的进程快照和两个句柄做复核。这样，即使进程在初读和打开句柄之间退出，也不会仅凭相同的 PID 继续接受请求。

后续 `Files::check` 对 pidfd 作零等待 `poll`，检查保存的 PID、启动刻度和目录 UID，并通过固定目录 FD 的 `readlinkat("ns/pid")` 读取命名空间。pidfd 给出原进程退出通知，目录 FD 将查询留在已打开的 proc 对象上。若系统无法取得整组句柄，`watch` 退回 `Process::check`，以后每次重读 procfs 并比较启动刻度、UID 和命名空间。两条路径的成本和持有的内核证据不同。

## 启动器所有权与 SDK 协作挂载

| 入口 | 如何建立所有权 | 后续请求如何约束 |
| --- | --- | --- |
| `aw run` | 启动器掌握它启动的进程，受管实例由服务关联；建立常驻根 Scope 时，`own_instance` 保存被观测进程。 | 服务按实例、绑定和 Scope 排程；`authorize_registration_peer` 对普通托管实例不套用独立注册专用分支，审批 presenter 与 poll 等有专门检查。 |
| `aw connect --sdk-pid` | CLI 根据目标进程身份找到已经轮询的 SDK 应用并提交有限时的连接意图。应用领取意图，完成自己的注册并确认 ready handle。 | `sdk_application_key` 要求轮询、确认、撤回来自登记的应用进程；Service 检查 handle、target、协议、可用性和注册状态。CLI 的请求不会把应用所有权转给 CLI。 |

独立注册操作还要经过 `authorize_registration_peer`。普通 SDK 请求可由登记进程直接发出，也可走它立即派生的 CLI 传输子进程；`Process::caller` 核验服务、所有者和对端的 PID 命名空间，取父 PID，并在读取前后复核存活。新开 Scope 时根所有者先用 `corroborate` 确认 worker 是自身或同命名空间内的后代，再核验对端与 worker 的关系。原生桥接的一些操作有专门的后代检查；独立的非原生根实例要先建立 Task 才能执行工作。领取和答复审批的 presenter 则必须与根进程的 PID、启动刻度、命名空间完全匹配。

## TaskScope 将安装、确认和回收连起来

`Runtime::open_scope` 检查未关闭的根实例、worker 进程与容量上限，将本次使用的配置和能力关联到子实例。父实例接受更新后，已创建 Task 继续使用其绑定的策略版本。SDK 的 `TaskScope.open` 通过 `Admission.prepare` 打开 Task，供原生桥接安装路由。服务端 `acknowledge_scope` 检查父子进程、策略确认、取消标记以及 ACK 截止时间，再记录 `scope_acknowledged`；持久记录失败会取消该 Task。

SDK 侧的 `TaskScope.acknowledge` 启用调用台账、获取并发额度、建立 scope watch，再检查 watch 报告的 revision 与安装路由一致。后续 `register`、`finish` 把工具调用的 sequence 和 call ID 关联起来，watch 失效触发 `invalidate`。关闭时 `Admission.close` 回收 Task。fork 继承的 Python 对象会在 `check` 遇到创建进程 PID 不符时拒绝使用。这样，进程仍存活、Scope 已确认、某个工具实际在途可各自查询。

## 一次允许只恢复被挂起的事件

单次审批会保留正在执行的事件。`settle_approval_step` 遇到 block 时优先记录拒绝；`tool.before` 中的 `ask` 交给 `begin_approval`，原生 `permission.request` 则先收集展示信息，等适用策略步骤完成后统一提示。[单次审批变更 #11142](https://github.com/agentic-os-org/ANOLISA/pull/11142)

`begin_approval` 保存当前实例及根所有者的配置版本、所属 session、调用 ID、工具名、cwd 和原始参数文本。已有合法改写时，展示的是替换后的精确 JSON，同时保留调用方原始文本供恢复时复验。服务检查原始文本和结构化参数一致，生成唯一 request ID，对审批请求计算单独的摘要并写入审计。Broker 以当前 event 为键保存 `PendingApproval`，其中还持有取消标记、过期时间、调用方租约和可选执行上下文。

```text
begin_approval    → {approval_pending, event_id}
approval_next     → 将请求交给所属根进程的 presenter
approval_reply    → 保存一次经校验的决定
resume_approval   → 消费挂起项，恢复原事件或返回 block
```

`approval_reply` 要求请求已交付、尚无决定，实例及根 revision 均匹配，并同时检查审批期限与调用者租约。调用方在 `resume_approval` 轮询中续租，源码的 `CALLER_LEASE` 为三秒；即使 presenter 仍在线，原调用消失也会使审批失效。恢复时会再次检查取消、到期、原参数文本和 cwd，取走挂起项并复验执行准入。只有 `allow_once` 能令 `host_event.resume_after_approval` 从原事件评估预算中扣除人工等待时间。

回归用例 `approval_is_scoped_single_use_and_resumes_the_same_tool_chain` 同时打开两个 Scope。另一根实例无法替它答复，重复答复被拒；正确答复后，原调用继续执行名为 `wrap` 的后续步骤，得到改写后的参数。再次使用原审批轮询会失败。该用例把“人已答复”“剩余步骤已执行”“原许可已消费”分成三个独立可观察的结果。

## 源码索引

- 连接时读取对端 · [src/aw/crates/aw-service/src/server.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-service/src/server.rs)
- 进程身份与父子关系 · [src/aw/crates/aw-service/src/runtime/process.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-service/src/runtime/process.rs)
- 稳定句柄检查 · [src/aw/crates/aw-service/src/runtime/process/files.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-service/src/runtime/process/files.rs)
- 逐操作授权 · [src/aw/crates/aw-service/src/runtime/registration/peer.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-service/src/runtime/registration/peer.rs)
- 协作连接意图 · [src/aw/crates/aw-service/src/runtime/sdk_control.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-service/src/runtime/sdk_control.rs)
- Scope 的所有者与确认 · [src/aw/crates/aw-service/src/runtime/scopes.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-service/src/runtime/scopes.rs)
- SDK 生命周期 · [src/aw/sdk/python/src/aw_sdk/task_scope.py](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/sdk/python/src/aw_sdk/task_scope.py)
- 审批 Broker · [src/aw/crates/aw-service/src/runtime/approval.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-service/src/runtime/approval.rs)
- 恢复与失效用例 · [src/aw/crates/aw-service/src/runtime/registration/tests/sdk/approval.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-service/src/runtime/registration/tests/sdk/approval.rs)
