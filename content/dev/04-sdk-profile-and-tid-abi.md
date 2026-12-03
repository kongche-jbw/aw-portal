---json
{
  "slug": "sdk-profile-and-tid-abi",
  "title": "ProfileSource 插桩与执行线程的会话归属",
  "summary": "从函数指纹、参数副本和会话槽号出发，看 CPython 协程与 Node 同步回调如何在实际执行线程上发布工具身份。",
  "order": 4,
  "tags": [
    "Python",
    "Node.js",
    "ProfileSource",
    "Linux TID",
    "BPF"
  ],
  "reading_minutes": 8,
  "related_crates": [
    "aw-adapter",
    "aw-core",
    "aw-contracts"
  ],
  "diagrams": [
    "04-trust-and-evolution.svg"
  ],
  "perspective": "dev"
}
---

两个会话可以在同一个事件循环线程上轮流读文件。框架知道当前在执行哪个工具，内核处理文件访问时看到的却是同一个线程。AW 在两个位置传递不同的信息。`ProfileSource` 在框架函数入口取得工具名和参数，让策略能在调用前改参。需要让内核策略识别会话时，TID carrier 再把会话槽号写到实际执行工具的线程上。

![应用会话、执行线程与内核访问控制的关系](../diagrams/04-trust-and-evolution.svg)

## 按需加载插桩，核对目标函数

Python 应用按需从 `aw_sdk.profile_source` 导入 `ProfileSource`。仅使用基础客户端时，`import aw_sdk` 提供 `Instance`、`Task` 和 `Admission` 等类型。Node 包同样把公共客户端放在根入口，把插桩与线程绑定分别放在 `@anolisa/aw-sdk/profile-source` 和 `@anolisa/aw-sdk/tid-carrier` 子路径。安装框架补丁和打开共享内存都有各自的调用时机。

Profile 给出目标包版本、模块、函数、调用形态、Hook 和字段映射，也可以为函数指定指纹。Python 的 `probe` 检查包元数据和声明，`install` 包装已加载的函数，对尚未加载的模块登记导入钩子，在模块实际导入时绑定。Node 根据 CommonJS 或 ESM 的加载方式定位目标，带指纹的目标可在独立的加载器 worker 中核验。`verify` 检查安装点，`activate` 将回调接入 SDK。关闭时，`teardown` 停止接收新调用，排空在途请求，再还原函数。

两种语言取得函数指纹的方式取决于各自能读取的运行时表示。

| 运行时 | SHA-256 的输入 |
| --- | --- |
| CPython | `function_code_sha256` 解开包装，读取代码对象。字节码、参数个数、标志、异常表、常量和变量名等字段与格式标记 `aw-python-code/v1` 一起编码成紧凑 JSON。嵌套代码对象递归编码。 |
| Node.js | `functionCodeSha256` 对底层函数调用 `Function.prototype.toString`，将 CRLF 换行转成 LF、去除首尾空白，再计算源文本摘要。原生函数占位文本无法用于固定实现，按版本提供的摘要表要包含实际包版本。 |

声明了指纹的函数只有在摘要相符时才会绑定。另一个摘要出现在部署描述符里，取自规范化的 Profile 文档。升级依赖可能改变函数指纹，把输入映射从一个参数移到另一个参数则会改变 Profile 摘要。

## 只复制从被改字段到参数根的路径

假设工具函数的一个参数是请求对象，其中一个字段持有工具参数。Provider 返回 `replace_input` 后，Python 的 `CallFields.write_input` 先定位位置参数或关键字参数，再沿 Profile 指定的字段路径找到叶子。它按 codec 编码替换值。如果字段要求 `json_string`，并且响应保留了精确 JSON 文本，就直接使用这段文本。

`_write` 从叶子逐层返回新对象。遇到字典就复制字典并更新一个键，遇到列表或元组就替换相应下标并保留容器类型，最后才更新即将传给函数的参数槽。沿途以外的字段仍可共享，调用方保留的原对象仍指向原值。

对于 Pydantic v2 模型，SDK 先确认字段已声明、模型沿用受支持的复制方法，再调用基类的 `model_copy(value, update={first: updated})`。它检查返回对象是同类型的新实例，所改字段正好指向重建后的值。因此即使请求对象被冻结，工具也能收到一份包含新参数的模型。Node 的 `writeField` 对参数中的普通对象和数组执行类似的路径复制。如果 Profile 从方法接收者读取输入，`wireCapabilities` 会从入口能力中去掉 `replace_input`，让原生方法继续使用同一个接收者。

## 从会话注册表找到线程条目

SecCore Provider 通过 `bind_session` 管理会话注册表。`session.start` 用会话 ID 建立记录，保存工作目录、adapter、绑定 ID、实例 ID 及可选的会话代次，为新会话分配单调递增的非零整数槽号。同一身份重试沿用已分配槽号。需要通知后端时，槽号先登记为 `pending`，收到确认才设为 `active`。写方在锁内写临时文件并原子重命名，读方按一份完整快照查询。`session.end` 停用对应记录，旧槽号不会分配给新的会话。

工具入口用已确认的 Task 身份和当前会话核对活跃记录，得到 `session_slot`。线程另有一个位置，按 Linux TID 对 1024 取模计算。前者回答“正在执行哪个会话”，后者定位当前线程应当更新的 map 条目。ABI v1 将可用 `mmap` 共享的 BPF ARRAY map 设置为 `BPF_F_MMAPABLE`，以 32 位整数为键，每个值为原生端序的 16 字节。

```c
struct aw_tid_entry {
    __u64 owner;
    __u64 state;
};
```

条目前 8 字节的 `owner` 高位存线程组 ID，低位存线程 ID。两个线程可能得到相同的数组下标，因此发布方先取得条目的所有权，冲突就终止本次工具入口。后 8 字节的 `state` 将会话槽号和角色编码为 `(session_slot << 32) | role`，以一次原子写入发布。`AW_ROLE_AGENT_TOOL` 表示正在执行工具，零状态表示线程回到框架上下文。

ABI 约定内核消费者优先读取任务已经继承的身份，直接读 map 时则核对 `owner` 中完整的线程组 ID 和线程 ID。外层工具调用结束时，执行线程恢复先前状态。释放条目所有权之前先清零 `state`。

## 把身份写到实际执行工具的线程

**CPython 按协程的一步绑定。** `ContextVar` 记录逻辑会话，线程局部变量记录当前真正执行的槽号。包装器推进协程或生成器时，先在 `_scope` 中发布工具槽号，再推进一次迭代。遇到挂起、返回或异常，`finally` 恢复原值。这样会话 A 等待 I/O 时，会话 B 可以在同一个 TID 的条目上发布自己的身份。

安装 `install_executor` 后，工具内新建的 `asyncio.Task` 捕获创建时的槽号与所有者，每次被调度再临时绑定。通过 `run_in_executor` 提交线程池任务时，提交端在零状态下调用原提交方法，允许池以框架身份创建线程。真正取到任务的 worker 在自己的 TID 上发布槽号，执行结束后复原，因此同一池线程可以先后处理不同会话。

**Node 按同步回调绑定。** `runToolSync` 校验 Task、会话代次和注册表记录，再进入 N-API 扩展。扩展核对 map 形状、映射内存并设置 `MADV_DONTFORK`，以原子比较交换取得当前线程的条目。它先写 `state`，再通过 `napi_call_function` 调用 JavaScript。回调返回或抛出异常时，扩展依次清零 `state` 和 `owner` 并解除映射。

同步文件操作就在这段绑定期间执行。`spawn` 创建子进程时，支持派生继承的内核消费者可以将当时的身份复制给子任务，父进程可在作用域外等待它结束。`fs.promises` 提交给 libuv 线程池的文件操作在其他 TID 上执行，事件循环线程的这次写入只覆盖同步回调。

## 新框架 Adapter 的三个接口

先找到框架真正派发工具和接收结果的位置。如果包版本、函数入口和字段路径就能表达需要的 Hook，可以用 Profile 接入。需要安装原生桥接的框架则实现 Rust 的 `Adapter` 接口。

| 方法 | 框架集成提供什么 |
| --- | --- |
| `prepare` | 检查原生配置和选中的运行时，响应取消，返回一个 `PreparedLaunch`。其 `capabilities` 描述这个入口的能力，`validate_steps` 检查已准入步骤的原生约束，`configure` 生成桥接配置与启动计划。 |
| `normalize` | 用已准入的上下文将原生回调转换为 AW 事件，保留工具身份和后续写回所需的字段。 |
| `reply` | 把阻断与否编码为框架认识的 Hook 返回值，交由框架原有的权限检查与派发逻辑处理。 |

将 Adapter 注册到 catalog 后，按它实际支持的入口更新配置和部署 Profile。能否声明 `replace_input`，取决于工具函数最终收到的参数。需要向内核传递会话身份时，再在执行这些参数的线程上进入 TID 作用域。

## 源码索引

- [Python Profile 生命周期](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/sdk/python/src/aw_sdk/profile_source.py)
- [Python 函数指纹](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/sdk/python/src/aw_sdk/_profile_patch.py)
- [Python 字段映射与模型复制](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/sdk/python/src/aw_sdk/_profile_eval.py)
- [Node 包的按需导出](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/sdk/typescript/package.json)
- [Node Profile 与入口能力](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/sdk/typescript/src/profile-source.mjs)
- [JavaScript 函数指纹与加载](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/sdk/typescript/src/profile-patch.mjs)
- [JavaScript 字段路径重建](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/sdk/typescript/src/profile-eval.mjs)
- [会话注册表](https://github.com/agentic-os-org/ANOLISA/blob/main/providers/agent-sec-core/src/session.rs)
- [共享内存 ABI](https://github.com/agentic-os-org/ANOLISA/blob/main/providers/agent-sec-core/include/tid_session_abi.h)
- [Python 协程与线程池绑定](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/sdk/python/src/aw_sdk/tid_carrier.py)
- [Node 同步作用域](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/sdk/typescript/src/tid-carrier.mjs)
- [N-API 线程身份发布](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/sdk/typescript/src/tid-carrier.c)
- [Adapter 与 PreparedLaunch 接口](https://github.com/agentic-os-org/ANOLISA/blob/main/src/aw/crates/aw-adapter/src/adapter.rs)
