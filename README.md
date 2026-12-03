# AW 技术手册与工程专栏

[阅读线上专栏](https://kongche-jbw.github.io/aw-portal/) · [GitHub 源码仓库](https://github.com/kongche-jbw/aw-portal)

用户专栏从启动第一个工具前检查讲到策略配置，开发者专栏沿运行时调用追踪准入、身份、协议与 SDK。页面的导航、样式、交互脚本和架构图随目录分发，离线即可阅读。

## 构建、验收与部署

在本目录使用 Python 3.9 或更高版本运行以下命令。构建与验收脚本均使用 Python 标准库。

```sh
python3 build.py
python3 check_site.py
```

只运行静态校验时，构建后执行 `python3 check_site.py --static-only`，检查全部站内链接、锚点和敏感模式。

构建会完整替换 `site/`。验收在本机 Linux 运行，需要已安装的 Chromium Headless Shell 和中文字体。脚本从 Playwright 浏览器缓存发现可执行文件，也可通过 `CHROMIUM_BIN` 指定已安装的浏览器。浏览器使用临时配置目录。在限制非特权用户命名空间且未配置沙箱助手的主机上，验收以无沙箱模式打开本地生成的页面。

两个命令成功时均返回 0。验收覆盖站内链接、跨页与页内锚点、样式和矢量图引用、源码与产物的敏感模式、浏览器脚本与资源错误。Chromium 在 1440 × 900 与 390 × 844 下分别通过本地文件和临时 HTTP 子目录加载全部页面，检查页面宽度与图片解码，操作首页角色选择、目录筛选和文章关联模块。页面清单、计数和八张截图的文件名见本地生成的 `validation/report.json`。

向 `main` 推送或手动运行部署工作流后，GitHub Actions 会构建、执行静态校验，并将通过校验的站点发布到 GitHub Pages。

自行部署时把整个 `site/` 目录的内容复制到静态服务器的发布目录，保留子目录结构。服务器可使用域名根目录或任意前缀。分发离线副本时打包同一目录，解压后打开 `index.html`。

## 目录与输入

| 位置 | 用途 |
| --- | --- |
| `SPEC.json` | 站名、源码版本、公开材料规则与内容规划 |
| `content/overview.json` | 首页标题、角色说明、能力卡片和两条阅读路线 |
| `content/user/`、`content/dev/` | 两个读者视角的 Markdown 文章 |
| `content/crates.json` | 工程模块、源码路径、依赖关系与读者接触点 |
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

正文支持标题、段落、强调、平铺列表、管道表格、行内代码、围栏代码、相对链接和独立成行的图片。给代码围栏标注 `bash`、`yaml`、`json`、`c` 等语言。引用另一篇文章时使用相对 Markdown 文件名，构建时会换成该文的发布地址。公开网页引用在正文中链接至本页的来源条目，可复制完整地址。选择文章配图可打开原始 SVG。

## 修改模块与图稿

在 `content/crates.json` 编辑模块对象。`id` 是关联徽章和依赖跳转使用的稳定锚点。`group` 可选 `rust_crates`、`sdk_packages`、`providers` 或 `packaging_and_docs`。以仓库相对路径填写 `repo_path`，在 `key_types_or_files` 中列出关键文件或类型；`internal_deps` 填其他模块的 ID。`user_touchpoint` 和 `dev_touchpoint` 分别说明用户何时遇到该模块、开发者通常何时需要修改它。

修改架构、依赖或图中文字后，更新图源并重建。依赖矩阵从模块目录读取直接依赖，图中组件的布局与分层在脚本中维护。

```sh
python3 diagrams/generate_diagrams.py
python3 build.py
python3 check_site.py
```

新增独立图稿时将带有 `viewBox`、`title` 和 `desc` 的 SVG 放入 `diagrams/`。构建器自动收录至架构图集。文章元数据的 `diagrams` 使用文件名，正文用相对图片链接控制位置；只在元数据列出的图会附在正文之后。
