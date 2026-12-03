---json
{
  "slug": "sdk-profile-and-tid-abi",
  "title": "双语言 ProfileSource 插桩与 Linux TID 会话信标",
  "summary": "从函数指纹和参数副本走到真实执行线程，解释同进程两条会话如何取得不同文件访问结果，以及 Python、Node 和内核各自承担的职责。",
  "order": 4,
  "tags": [
    "Python",
    "Node.js",
    "ProfileSource",
    "Linux TID",
    "BPF"
  ],
  "reading_minutes": 9,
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

在一个进程内交错执行两次工具调用，PID、有效 UID 甚至执行线程都可能相同。框架层可以区分两条会话，文件访问发生时内核却只能看到当前任务。AW 有两个可分别采用的接口：`ProfileSource` 把框架调用接到语义 Hook，Linux TID carrier 把经确认的会话槽号短暂发布在执行线程上。文件是否允许访问，取决于消费该信标的内核策略。

![应用会话、线程信标和执行对象之间的关系](../diagrams/04-trust-and-evolution.svg)

## 按需加载和指纹核验

Python 的 `import aw_sdk` 导出 `Instance`、`Task`、`Admission` 等基础类型。`ProfileSource` 要从 `aw_sdk.profile_source` 单独导入；框架 adapter 和 TID 支持也有各自的入口。TypeScript 包把根导出指向 `client.mjs`，并公开 `@anolisa/aw-sdk/profile-source` 与 `@anolisa/aw-sdk/tid-carrier` 两个子路径。普通 SDK 调用无需加载目标框架、安装模块补丁或打开 BPF map。

Profile 声明目标包版本、模块、函数入口、调用形态、Hook、字段映射及适用的指纹。生命周期为 `probe → install → verify → activate`，退出时 `teardown` 先排空在途请求并恢复安装点。Python `probe` 使用包元数据核对版本，对尚未加载的目标可通过 `ProfileFinder` 在实际导入时绑定，对已加载模块则检查现有对象。Node 对 CommonJS 和 ESM 的可替换入口分别处理；其验证带指纹的目标可能使用隔离的 loader worker。按需加载的承诺针对 SDK 的顶层入口，主动验证会进行实际的包解析。

| 指纹 | 绑定的内容 | 适用条件 |
| --- | --- | --- |
| Python `function_code_sha256` | 解包后的函数代码对象，包括字节码、参数个数、标志、异常表、常量和名字，带 `aw-python-code/v1` 格式标记。 | 在部署解释器和优化级别下取值。默认参数、闭包值及全局对象另有生命周期。 |
| JS `functionCodeSha256` | 用 `Function.prototype.toString` 取原生实现对应的 JS 源文本，统一 CRLF、去首尾空白后计算 SHA-256。 | 遇到原生函数占位文本会拒绝。按版本使用的指纹表必须含实际包版本。 |

目标声明了指纹而函数实现不匹配时，验证失败。函数指纹绑定代码位置上的实现，离线描述符中的 profile 摘要则绑定整份映射声明。两个摘要各自解决一类升级问题：依赖升级可能换掉函数体，部署改动也可能把 `input` 指向另一个参数。

## 改参时从叶子向上重建

一次 `replace_input` 要把新值交给即将运行的框架函数。Python 的 `CallFields.write_input` 解出位置参数或关键字参数及字段路径，按 codec 编码替换值，调用 `_write` 从叶子向上复制路径，最后更新本次调用的参数槽。字典生成新字典，列表或元组按原类型重建。输入是 `json_string` 且已有精确 JSON 文本时，直接使用保留文本。

对 Pydantic v2 模型，`_write` 只处理已声明字段，通过已加载的 `BaseModel.model_copy(value, update={first: updated})` 得到同类新对象，并核对新对象和新字段。若模型自定义了参与复制的钩子，或拟写字段无法静态读取，则拒绝这次写回。原调用方即使复用冻结模型，也保留原来的值。JS 的 `wireCapabilities` 同样根据可执行的写回来收窄能力：若输入来自 receiver 等不能重建的对象，入口会移除 `replace_input`，原生方法继续持有自身 receiver。

## 注册表给会话分配槽号，map 给线程分配位置

SecCore Provider 的 `bind_session` 处理会话生命周期。私有注册表版本为 `aw-sec-session-registry/v1alpha1`。`private_file` 以 `O_NOFOLLOW` 打开文件并核对普通文件、有效 UID 和精确的 `0600` 模式；写方在锁保护下写临时文件，再用 rename 原子发布。记录包含 session ID 对应的 `slot`、`cwd`、adapter、binding、instance 和 session epoch。新会话单调分配非零槽号；重复开始只接受同一活跃身份；结束后停用，旧槽号不会重新分配。需要通知后端时，处于 `pending` 的记录须待确认后才可使用。

SDK 在调用工具前检查 Task 已确认、仍有效，且注册表中的身份字段与本次 Task 相符。若传入另一条 Task 或过时代次，工具回调不会开始。通过检查后，SDK 取得的是**会话槽号**。ABI 中另有一个**线程索引**，由 `tid % 1024` 得到，供内核定位该线程当前发布的会话。两者混用会让线程复用时的归属判断出错。

```c
struct aw_tid_entry {
    __u64 owner;
    __u64 state;
};
```

ABI v1 使用原生端序、`BPF_F_MMAPABLE` 的 ARRAY map、32 位键和 16 字节值。`owner` 存 `tgid << 32 | tid`，`state` 原子保存 `session_slot << 32 | role`。工具进入时先取得对应 owner，再发布 `AW_ROLE_AGENT_TOOL`；槽位冲突会阻止进入。消费者先查派生任务已继承的身份，直接读取线程条目时必须核对完整 owner。工具离开要恢复先前状态，释放 owner 前先清零 state。零状态代表框架自身的非工具上下文。ABI 假定宿主 PID 命名空间和可信发布方，拥有 map 写权限的同进程代码处于同一信任域。

## 真实执行线程决定会话归属

**Python。** `ContextVar` 保存逻辑请求，线程局部状态跟踪当前执行的工具槽号。`TidCarrier._scope` 的 `finally` 恢复旧槽；`GeneratorSteps` 在协程或生成器每一次推进时进入，挂起时交还线程。`install_executor` 在工具内部创建子 `asyncio.Task` 时捕获当前槽和所有者，在每一步执行前临时绑定，结束后复原。即使两个 Task 使用显式共享的 Context，线程也只发布当前正在推进的那一步。线程池提交时，SDK 先临时清零创建池线程，新工作在 worker 内单独绑定并恢复，下一次复用同一 TID 时可以切到另一会话。

**Node。** `runToolSync` 要求真实同步回调，验证注册表后进入可选 N-API 扩展。C 函数核验 map 形状、执行 `mmap`、设置 `MADV_DONTFORK`、取得 Linux TID、以原子比较交换登记 owner。发布 state 后才调用 JS，返回或抛异常时清空 state 和 owner。受控回调内同步创建子进程，只要内核消费者在派生时复制父任务身份，子进程便可在回调结束后继续携带原槽。`spawn` 的创建动作可以在回调内完成，等待退出可放在回调外。异步文件操作转到 libuv 工作线程后，主线程的标记无法直接说明该工作线程属于哪个会话。

## 已测的文件隔离与时间口径

2026 年 12 月 2 日的实机功能验收使用 AW 0.2.3、双语言 SDK、真实注册表和测试版 BPF-LSM。每种语言的同一进程保持 A、B 两个活跃 Task。64 次文件访问中，24 次预期允许、40 次预期拒绝，均与实际访问和内核计数吻合；另有四次身份冲突在回调前被拒绝。覆盖 Python 同步、协程提交池任务、Shell 派生，以及 Node 同步文件操作和同步创建的子进程。该批未计时，正式 SecCore 策略与 Node 异步文件 I/O 仍需独立验收。

“微秒级”有单独的测量口径。11 月 28 日的 Python 原型使用已热的 13 字节文件，每组预热 300 次、采样 2,000 次。仅进入和退出 mmap 角色的 P50 为 3.33 µs，带 BPF-LSM 的完整 `open + read + close` 及角色切换 P50 为 14.22 µs，前后两个原生读取组分别为 8.95 和 9.26 µs。这些数值度量固定夹具的热路径；Provider 调用、Task 准入和 Agent 首次响应有各自的计时起止点。

## 增加新的框架 Adapter

先选出框架中能真正暂停派发、改参或替换返回值的入口，按目标版本和入口列出能力。已有 SDK 字段映射能表达的函数可新增 Profile；需安装框架原生桥接时，实现 Rust `Adapter::prepare`、`normalize` 和 `reply`，由 `PreparedLaunch::capabilities` 提供入口证据，`validate_steps` 核验具体步骤，`configure` 生成实际启动计划。把方言注册进 catalog，并同步配置 schema、能力矩阵及部署 profile 中适用的部分。

验收从一次工具调用贯穿到最终副作用：记录命中时函数是否进入、改写后函数实收的参数、返回值及异常有没有按原语义传回。对常驻宿主，再用两个并发 Task 核对等待、取消与关闭后的归属。只有需要把工具会话传给内核且掌握真实执行线程时，才需要接 TID ABI。

## 源码索引

- Python 公共导出 · [src/aw/sdk/python/src/aw_sdk/__init__.py](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/sdk/python/src/aw_sdk/__init__.py)
- Node 子路径导出 · [src/aw/sdk/typescript/package.json](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/sdk/typescript/package.json)
- Python 生命周期 · [src/aw/sdk/python/src/aw_sdk/profile_source.py](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/sdk/python/src/aw_sdk/profile_source.py)
- Python 函数指纹 · [src/aw/sdk/python/src/aw_sdk/_profile_patch.py](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/sdk/python/src/aw_sdk/_profile_patch.py)
- 受限字段读写 · [src/aw/sdk/python/src/aw_sdk/_profile_eval.py](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/sdk/python/src/aw_sdk/_profile_eval.py)
- JS 能力投影 · [src/aw/sdk/typescript/src/profile-source.mjs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/sdk/typescript/src/profile-source.mjs)
- JS 指纹与补丁 · [src/aw/sdk/typescript/src/profile-patch.mjs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/sdk/typescript/src/profile-patch.mjs)
- 注册表生命周期 · [providers/agent-sec-core/src/session.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/providers/agent-sec-core/src/session.rs)
- ABI v1 · [providers/agent-sec-core/include/tid_session_abi.h](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/providers/agent-sec-core/include/tid_session_abi.h)
- 协程与线程池单步绑定 · [src/aw/sdk/python/src/aw_sdk/tid_carrier.py](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/sdk/python/src/aw_sdk/tid_carrier.py)
- Node 同步入口 · [src/aw/sdk/typescript/src/tid-carrier.mjs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/sdk/typescript/src/tid-carrier.mjs)
- N-API 身份发布 · [src/aw/sdk/typescript/src/tid-carrier.c](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/sdk/typescript/src/tid-carrier.c)
- Adapter 与启动合同 · [src/aw/crates/aw-adapter/src/adapter.rs](https://github.com/agentic-os-org/ANOLISA/blob/c5d921760/src/aw/crates/aw-adapter/src/adapter.rs)
