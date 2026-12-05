# 插件

插件把 `desktop.py` 交给已经在用的编辑器。它们不打开手机页面，也不代替云端部署。三个插件都必须在被控制的那台 Windows 上运行，并且本机 `python` 能执行下面的安装：

```powershell
python -m pip install -r requirements.txt
```

`python` 不在 PATH 里时，先把它加进 PATH，或在 DeepSeek Harness 里设置 `LOCUM_PYTHON` 为解释器的完整路径。

## WorkBuddy

清单在 `.codebuddy-plugin/plugin.json`，市场入口在 `.codebuddy-plugin/marketplace.json`。

```text
codebuddy plugin marketplace add StellerSurgeCode/locum
codebuddy plugin install locum@locum
```

启用后，WorkBuddy 按 `workbuddy.mcp.json` 在插件目录里启动：

```text
python -u mcp_server.py
```

工作目录是插件根目录。服务使用标准输入输出上的 Model Context Protocol。工具出现在 WorkBuddy 的工具列表里，名称仍是 `inspect_ui`、`click` 等。操作规则在 `skills/locum/SKILL.md`。

可以用调试模式查看插件有没有加载：

```text
codebuddy --debug
```

## DeepSeek Harness

`package.json` 声明组合包 `dsh-locum`。`dsh/cordis.patch.yml` 把插件插进配置，`dsh/index.js` 注册八个工具。

```text
dsh plugin add github:StellerSurgeCode/locum
```

装完后重启 DeepSeek Harness。每个工具在执行时启动一次 `python -u cli.py <工具名> <JSON参数>`，工作目录是仓库根目录。标准输出是一行 JSON，插件把其中的文字交给模型。

这个包依赖宿主提供的 `@deepseek-ai/dsh-tools` 和 `@deepseek-ai/cordis`，不需要单独 `npm install` 一份拷贝。Node.js 需要 22 或更高版本。

## Cursor

清单在 `.cursor-plugin/plugin.json`，它指向 `cursor.mcp.json`。Cursor 会把 `${CURSOR_PLUGIN_ROOT}` 展开成插件安装目录，再在那里启动 `mcp_server.py`。

本地试用：

1. 安装 Python 依赖。
2. 把本仓库放到 `%USERPROFILE%\.cursor\plugins\local\locum`。
3. 重新加载窗口。
4. 打开 Customize，确认 Locum 和它的 MCP 工具已经出现。

企业环境如果关闭了本地插件导入，这一步不会生效，需要由管理员打开对应设置。

把仓库提交到 <https://cursor.com/marketplace/publish> 之后，Cursor 会审核。审核通过前，它不会出现在官方市场。社区目录是另一条独立的提交通道，地址是 <https://cursor.directory/plugins/new>。

## 三个入口的差别

| | 手机云端 | WorkBuddy / Cursor | DeepSeek Harness |
| --- | --- | --- | --- |
| 入口 | `server.py` 与 `agent.py` | `mcp_server.py` | `cli.py` |
| 模型由谁调用 | Locum 自己调用 DeepSeek | 宿主里的模型 | 宿主里的模型 |
| 是否需要 `.env` 里的三个口令 | 需要 | 不需要 | 不需要 |
| 电脑是否要开着代理窗口 | 云端模式需要 | 不需要 | 不需要 |
| 执行位置 | 运行代理的 Windows | 运行插件的 Windows | 运行插件的 Windows |

MCP 自检时，可以只请求工具列表，不必真的点击桌面。服务名是 `locum`，协议版本 `2024-11-05`。
