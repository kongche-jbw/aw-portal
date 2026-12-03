---json
{
  "slug": "service-peer-and-lifecycle",
  "title": "从套接字对端到一次工具审批",
  "summary": "Service 用进程启动刻度核验所有者，用 TaskScope 固定策略版本，再将一次人工决定交还给暂停中的工具调用。",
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

一个常驻 Agent 可以同时处理多条会话。用户在其中一条会话里点了“允许一次”，Service 要让那次工具调用继续执行，即使同一进程里还有一个同名工具也在等候。这里有三层归属关系。Unix 套接字标识发起请求的进程，TaskScope 把一次任务绑定到进程和策略版本，审批记录再把人的决定绑定到一个暂停中的事件。

![从进程注册到工具派发的生命周期](../diagrams/02-call-lifecycle.svg)

## 用启动刻度和内核句柄识别进程

Service 接受 Unix 域套接字连接时，先用 `getsockopt(SO_PEERCRED)` 取得内核记录的对端凭据，再用其中的 PID 建立 `Process` 快照，随后才开始读取 RPC 帧。独立客户端提交注册时，报文里的 PID 和 `start_ticks` 必须与这个对端相符。

`start_ticks` 来自 `/proc/<pid>/stat` 的第 22 个字段，即从系统启动到进程创建所经过的时钟滴答数。进程名可以包含空格和括号，`Process::read` 从最后一个右括号及其后的空格定位后续字段。它检查状态，排除僵死或已退出进程，核对 proc 目录属主与服务的有效 UID 相同，并保存 PID 命名空间标识。

需要跨请求跟踪进程时，`Process::watch` 为该 PID 打开 pidfd 和 proc 目录 FD，再重读一次身份并核对句柄。这个顺序能发现读取快照后、打开句柄前发生的 PID 复用。此后，`Files::check` 对 pidfd 做零等待 `poll`，原进程退出就会被发现。它还检查固定目录 FD 的属主，通过该 FD 相对读取 `ns/pid`。即使相同数字分给了新进程，原 pidfd 仍报告原进程的退出。如果内核无法提供这组句柄，Service 每次检查就重读 procfs，比对启动刻度、UID 和命名空间。

## 启动器与应用分别怎样建立根实例

`aw run` 创建并管理 Agent 进程。当受管入口需要常驻根 Scope 时，`own_instance` 将这个进程的身份和监视句柄记到已有实例上。工作进程随后在该根下打开 Task，Service 可以从 Task 找到启动时确定的根所有者。

`aw connect --sdk-pid` 面向已经运行、已启用协作轮询的应用。CLI 根据目标进程选中应用，提交带期限的挂载意图。SDK 在下一次轮询中领取请求，在应用进程内完成注册，回传 ready handle。Service 将 handle 与登记的目标、可用性模式和注册状态核对之后，才将挂载记为完成。轮询、确认和撤回都要通过 `sdk_application_key` 核对应用进程，因此发起连接的 CLI 退出后，实例依旧由应用持有。

独立注册的应用创建 Task 时，Service 沿父进程链确认指定 worker 属于根进程或其同一命名空间内的后代，再检查请求对端。普通 SDK 调用可以来自所有者，也可以来自它直接派生的 CLI 传输进程。领取和答复审批则要求对端精确匹配根所有者的 PID、启动刻度和命名空间。

## TaskScope 从预留到可执行

`Runtime::open_scope` 确认根实例仍可用，为 worker 保存进程身份，在容量限制内预留子实例。子实例取得此刻的配置字节、目标和入口能力，并持有自己的取消标记与确认期限。这个快照决定了 Task 的策略版本，根实例以后的配置更新作用于新任务。

| 阶段 | 状态怎样改变 |
| --- | --- |
| 安装 | SDK 的 `TaskScope.open` 经 `Admission.prepare` 打开 Task，将策略路由交给框架安装回调。服务端的子实例等待确认。 |
| 确认 | `acknowledge_scope` 复核根进程与 worker、策略确认标志、取消状态和期限，然后清除等待标志，写入 `scope_acknowledged`。记录失败会取消该 Task。 |
| 执行 | SDK 的 `TaskScope.acknowledge` 开启调用登记、取得并发上限，建立 scope watch，并比对监视到的策略版本与已安装路由。每次工具调用用序号和调用 ID 登记在途状态，完成后从台账移除。 |
| 失效与关闭 | watch 失效时，`invalidate` 标记 Task，后续执行检查会拒绝新调用。关闭时 SDK 释放 Task。根实例关闭时，Service 先取消其子任务，再逐个回收。 |

## 单次审批怎样恢复原来的策略步骤

`tool.before` 的一个策略步骤返回 `ask` 时，Service 将当前事件挂起。若同一步已经触发阻断，阻断优先。对于框架自身的 `permission.request`，Service 先收集展示信息，执行适用的策略步骤后再统一请求用户决定。

1. **`begin_approval` 保存调用现场。** 它按事件 ID 存入 `PendingApproval`，记录实例与根的策略版本、会话、调用 ID、工具名、工作目录和审批期限，并保留事件取消标记。若先前步骤已改参，界面展示改写后的精确 JSON。记录另存调用方的原始参数文本，用于恢复时比对。请求 ID 和审批请求摘要把此次展示与审计记录关联起来。
2. **`approval_next` 把请求交给根进程。** 展示审批的进程领取属于这个根、仍在期限与调用方租约内的请求。Broker 将请求标记为已交付。
3. **`approval_reply` 记录一次决定。** Service 按根实例与请求 ID 查找挂起项。只有已交付、尚无决定、实例版本仍匹配且调用仍有效的请求可以写入答复。此时原事件还在等待。
4. **`resume_approval` 由原调用方推进。** 调用方用事件 ID 和请求 ID 轮询，同时提交原始参数文本与工作目录。等待中的有效轮询会续租。收到决定或检测到失效后，Service 从表中取走挂起项，再检查执行准入。`allow_once` 让同一个 Host 事件扣除人工等待时间，从暂停处继续处理后面的步骤。拒绝、过期或快照改变则终止这次工具调用。

若审批之后还有一步改参，用户同意后该步骤仍会执行，框架拿到的是整条策略完成后的参数。下一个同名工具调用有自己的事件 ID，也会独立经过这套检查。

## 源码索引

- [SO_PEERCRED 凭据读取](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-service/src/endpoint.rs)
- [连接接收与授权入口](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-service/src/server.rs)
- [进程快照与父子关系](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-service/src/runtime/process.rs)
- [pidfd 与 proc 目录句柄](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-service/src/runtime/process/files.rs)
- [逐操作核对调用进程](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-service/src/runtime/registration/peer.rs)
- [SDK 协作挂载](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-service/src/runtime/sdk_control.rs)
- [根所有者与 TaskScope 状态](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-service/src/runtime/scopes.rs)
- [Python TaskScope](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/sdk/python/src/aw_sdk/task_scope.py)
- [审批请求的交付、答复与消费](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-service/src/runtime/approval.rs)
