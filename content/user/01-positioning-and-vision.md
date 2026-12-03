---json
{
  "slug": "positioning-and-vision",
  "title": "一次文件读取中的用户、AW 与 Provider",
  "summary": "以读取报告为例，了解谁选择规则、谁检查参数，以及谁把处理后的结果交给模型。",
  "perspective": "user",
  "order": 1,
  "tags": ["工具调用", "运行时身份", "Provider"],
  "reading_minutes": 2,
  "related_crates": ["aw-adapter", "aw-service", "aw-core", "aw-host", "aw-exec"],
  "diagrams": ["01-positioning-arch.svg", "04-trust-and-evolution.svg"]
}
---

假设你要让 Agent 阅读一份报告，模型可以看到正文，其中的卡号需要遮盖。你可以继续使用原来的模型、账号和读取工具，在 AW 中为这次读取配置敏感数据检查。

## 一次文件读取中的三方分工

| 角色 | 在这次读取中做什么 |
| --- | --- |
| 用户（User） | 选择读取报告的应用，指定 SecCore 检查工具输出，在配置里要求扫描失败时扣留结果。 |
| AW | 检查入口能否替换文本、能否在故障时停止交付。收到读取工具的回调后，核验调用进程，找到所属任务，把工具结果交给 SecCore。 |
| Provider | SecCore 按规则扫描结果。发现卡号时返回遮盖后的文本，保留前后的报告内容。 |

原生权限决定工具能否读文件。读取完成后，框架的适配器或 SDK 按 AW 返回的决定交付文本或停止当前结果交付。需要在文件打开前就拒绝读取时，把检查放到 `tool.before`，让它检查这次读取的参数。[试用工具前阻断](02-quickstart.md#首次体验-qoder) · [配置结果脱敏](03-scenarios-and-providers.md#用-seccore-遮盖敏感数据)

![从框架工具回调到策略 Provider 的调用路径](../diagrams/01-positioning-arch.svg)

## 为已有应用选择入口

- **使用现成的 Agent。** 用 `aw run` 启动支持的目标。适配器接入原生 Hook，具体入口决定能否改写参数、扣留结果或展示审批。[十个框架的能力速查](03-scenarios-and-providers.md#十个原生适配目标的选择表)
- **已有 Python 或 Node.js MCP 应用。** 安装同版本 AW SDK，在应用启动时预加载内置 Profile。业务继续使用原来的 MCP 客户端方法，常驻进程发布监听后可以按 PID 挂接。[接入已有 MCP 客户端](02-quickstart.md#接入已有-mcp-客户端)
- **选择检查规则。** Tokenless 处理长文本，SecCore 执行敏感数据和 Skill 检查。自有规则可接为命令 Hook，或实现 `aw-provider/v1alpha1` 协议。[场景与 Provider](03-scenarios-and-providers.md)

在 Linux 上，AW 核对同一用户的对端进程，用 PID、启动时间和 PID 命名空间识别实例。一个进程服务多个会话时，AW 按活跃任务和会话绑定关联每次工具调用。

## 演进路线

跨容器身份将把实例与所属部署、租户关联。持续绑定计划让 Provider 报告防护覆盖哪些进程、绑定何时释放。跨进程委托计划把最终参数和执行者写入单次许可，由实际运行工具的进程核验许可并回传执行结果。

![从单进程中的工具线程归属到跨容器部署的身份绑定](../diagrams/04-trust-and-evolution.svg)
