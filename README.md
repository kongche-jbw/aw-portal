# AW 技术手册与工程专栏

[阅读线上专栏](https://kongche-jbw.github.io/aw-portal/) · [GitHub 源码仓库](https://github.com/kongche-jbw/aw-portal)

从首页选择任务，可直接进入 Qoder 首次体验、MCP 应用接入、Tokenless 压缩、SecCore 脱敏或故障排查。开发者专栏介绍配置准入、进程身份、Provider 协议和 SDK 接口。

## 本地阅读与构建

使用 Python 3.9 或更高版本，在仓库根目录运行以下命令。

```sh
python3 build.py
python3 check_site.py --static-only
```

构建会替换 `site/`。打开 `site/index.html` 即可离线阅读，正文中的公开链接会在新标签页打开原网页。静态检查覆盖站内链接、页面锚点、资源引用、公开文风和敏感信息。

在装有 Chromium Headless Shell 和中文字体的 Linux 主机上运行 `python3 check_site.py`，可检查全部页面的桌面和移动端布局及交互。脚本从 Playwright 缓存查找浏览器，也可用 `CHROMIUM_BIN` 指定可执行文件。结果写入 `validation/report.json`，截图位于同一目录。

推送到 `main` 后，GitHub Actions 会构建并检查站点，再发布到 GitHub Pages。自行部署时，将 `site/` 的内容连同子目录复制到静态服务器。

## 目录与输入

| 位置 | 用途 |
| --- | --- |
| `SPEC.json` | 站名、源码版本、图稿与专栏目录 |
| `content/overview.json` | 首页标题、任务入口、角色说明与阅读路线 |
| `content/user/`、`content/dev/` | 两个读者视角的 Markdown 文章 |
| `content/crates.json` | 工程模块、源码路径、依赖关系与读者接触点 |
| `content/matrix/` | 能力矩阵数据：`hook-manifest.json` 由上游回归清单生成，`capability.json` 维护 Hook 语义、泳道、按需 Profile 与特殊能力 |
| `diagrams/` | SVG 图稿及其 Python 生成脚本 |
| `build.py`、`markup.py`、`assets/` | 页面生成、Markdown 排版、公共样式与交互 |
| `site/`、`validation/` | 可独立分发的网站、最近一次通过验收的截图与记录 |

## 新增专栏文章

在对应专栏目录创建 Markdown 文件，例如 `content/user/04-read-audit.md`。文件首行使用 `---json`，元数据结尾独占一行写 `---`。

````markdown
---json
{
  "slug": "read-audit",
  "title": "读取一次工具调用的审计记录",
  "summary": "从任务记录定位调用及其策略决定。",
  "perspective": "user",
  "order": 4,
  "tags": ["审计"],
  "reading_minutes": 4,
  "related_crates": ["aw-service"],
  "diagrams": ["02-call-lifecycle.svg"]
}
---

## 定位调用

在任务记录中找到这次工具调用，再核对对应的步骤结果。

![工具调用生命周期](../diagrams/02-call-lifecycle.svg)
````

`slug` 使用小写英文字母、数字和短横线。发布后保留该值可维持引用地址。示例会生成 `site/user/read-audit.html`。生成器扫描两个专栏目录，按 `order` 排列文章并更新首页路线、专栏索引与上一篇／下一篇。章节标题生成目录和锚点。

正文支持标题、段落、强调、平铺列表、管道表格、行内代码、围栏代码、相对链接和独立成行的图片。给代码围栏标注 `bash`、`yaml`、`json`、`c` 等语言。引用另一篇文章时使用相对 Markdown 文件名，构建时会换成该文的发布地址。引用公开网页时使用完整 HTTPS 地址。选择文章配图可打开原始 SVG。

## 修改模块与图稿

在 `content/crates.json` 编辑模块对象。`id` 是关联徽章和依赖跳转使用的稳定锚点。`group` 可选 `rust_crates`、`sdk_packages`、`providers` 或 `packaging_and_docs`。以仓库相对路径填写 `repo_path`，在 `key_types_or_files` 中列出关键文件或类型；`internal_deps` 填其他模块的 ID。`user_touchpoint` 和 `dev_touchpoint` 分别说明用户何时遇到该模块、开发者通常何时需要修改它。

修改架构、依赖或图中文字后，更新图源并重建。依赖矩阵从模块目录读取直接依赖，图中组件的布局与分层在脚本中维护。

```sh
python3 diagrams/generate_diagrams.py
python3 build.py
python3 check_site.py
```

新增独立图稿时将带有 `viewBox`、`title` 和 `desc` 的 SVG 放入 `diagrams/`。构建器自动收录至架构图集。文章元数据的 `diagrams` 使用文件名，正文用相对图片链接控制位置；只在元数据列出的图会附在正文之后。

## 更新能力矩阵

`matrix.html` 的默认单元格和审批 Profile 来自上游 `src/aw/tests/regression-matrix.json`，与官方能力矩阵同源。上游合入新的 Hook 能力后，在 ANOLISA 检出中导出该文件，再生成精简清单：

```sh
git -C /path/to/ANOLISA show <commit>:src/aw/tests/regression-matrix.json > /tmp/regression-matrix.json
python3 sync_matrix.py /tmp/regression-matrix.json <commit>
```

同时把 `content/matrix/capability.json` 的 `source.commit` 改为同一提交，构建会检查两者一致。最终结果门、生命周期补充、内置 MCP Profile 和特殊能力不在回归清单中，按同一提交的官方能力矩阵核对后写入 `capability.json` 的 `optin`、`lanes` 与 `special`。新增 Hook 时在 `hooks` 中补充语义和示例，并放入 `phases` 中对应的生命周期阶段。

