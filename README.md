# Locum

用一句话，操作自己的 Windows 电脑。

Locum reads the controls Windows already exposes, then clicks, types, scrolls, or runs a command on that same PC. The computer polls outward. It does not open an inbound port.

手机打开页面，写下要做的事。云端的模型决定下一步，这台 Windows 自己来领取并执行。Edge 和 Chrome 里的按钮、链接、输入框走系统的 UI Automation，包括没有名字的控件。游戏和画布仍用截图。

| | |
| --- | --- |
| 语言 | Python 3.11，DeepSeek Harness 插件另需 Node.js 22+ |
| 模型 | DeepSeek，默认 `deepseek-flash` |
| 系统 | 被控制的电脑必须是 Windows |
| 许可 | [MIT](LICENSE) |

## 它解决什么

人离开座位以后，仍然要用自己的电脑完成一件具体的事：打开软件、搜索、整理结果、写进文档、发到已经打开的微信。专门为每一个软件写接口，成本很高；只看截图去猜坐标，又会点错，尤其是网页上没有名字的图标。

Locum 把这三件事分开：

1. 手机或编辑器只负责把话说清楚。
2. 模型只决定下一步。
3. Windows 上的程序读取系统已经标出的控件，用真实坐标执行。

电脑不对外开放端口。云端也碰不到键盘，它只能把一条操作放进队列，等电脑来取。

## 怎么工作

手机走云端时：

```mermaid
flowchart LR
  phone["手机页面"] --> hub["云端 server.py"]
  hub --> model["DeepSeek"]
  agent["Windows agent.py"] -->|向外轮询| hub
  hub -->|一次一条操作| agent
  agent --> desktop["desktop.py"]
```

只在这台电脑上试用时，浏览器、模型和桌面执行都在本机，`启动本机服务.bat` 会这样启动。

WorkBuddy、Cursor 和 DeepSeek Harness 不经过手机页面。它们在这台 Windows 上直接调用同一套 `desktop.py`。三种接法见 [插件](docs/plugins.md)。

一次任务里，模型先看 `inspect_ui` 返回的软件名、窗口名和 `center`，再点击或输入。网页一次看不完，就滚动后再读。`screenshot` 用来确认结果，或者对付列不出控件的界面。完整回合、坐标和上下文裁剪见 [架构](docs/architecture.md)。

## 能做的事

| 工具 | 作用 |
| --- | --- |
| `inspect_ui` | 读一个窗口的可见控件，给出可直接点击的中心点 |
| `click` | 按真实屏幕坐标点击、右击或双击 |
| `type_text` | 向当前焦点输入文字，包括中文 |
| `press_keys` | 按组合键 |
| `scroll` | 滚动滚轮 |
| `screenshot` | 截取全屏，长边不超过 1280 |
| `run_powershell` | 在当前登录用户的会话里执行脚本 |
| `wait` | 等待界面变化，最多 5 秒 |

参数、浏览器控件怎么筛选、哪些命令会被拒绝，写在 [工具说明](docs/tools.md)。

## 快速开始

被控制的电脑安装 Python 3.11，进入仓库目录：

```powershell
python -m pip install -r requirements.txt
copy .env.example .env
```

打开 `.env`，填入三样只属于你的值：`DEEPSEEK_API_KEY`、`ACCESS_PASSWORD`、`AGENT_TOKEN`。`.env` 被 Git 忽略，不会出现在仓库里。

**只操作这台电脑。** 双击 `启动本机服务.bat`。窗口里会打印本机地址，用浏览器打开，输入 `ACCESS_PASSWORD`。

**手机操作家里或办公室的电脑。** 云端机器把 `MODE` 设为 `hub` 并运行 `server.py`；Windows 上的 `.env` 把 `HUB_BASE` 写成那个地址，再双击 `连接云服务器.bat`。这个窗口要保持开着。部署步骤、systemd 单元和防火墙放在 [部署](docs/deploy.md)。

## 配置

| 变量 | 作用 |
| --- | --- |
| `DEEPSEEK_API_KEY` | DeepSeek 密钥。程序启动时必须有 |
| `DEEPSEEK_MODEL` | 模型名，默认 `deepseek-flash` |
| `ACCESS_PASSWORD` | 手机页面的登录口令 |
| `AGENT_TOKEN` | 电脑向云端领取任务时的口令，和登录口令分开 |
| `MODE` | `local` 本机执行；`hub` 只排队、等电脑来取；`auto` 在 Windows 上等于本机执行，在其他系统上等于云端 |
| `HOST` / `PORT` | 页面监听地址，默认 `0.0.0.0:8787` |
| `PUBLIC_BASE` | 打印给手机打开的地址 |
| `HUB_BASE` | Windows 代理要连接的云端地址 |

带注释的模板是 [`.env.example`](.env.example)。

## 插件

同一套桌面能力可以装进三个宿主。插件在被控制的那台 Windows 上运行，使用本机的 `python`。

```text
codebuddy plugin marketplace add StellerSurgeCode/locum
codebuddy plugin install locum@locum
```

```text
dsh plugin add github:StellerSurgeCode/locum
```

Cursor 把本仓库放到 `%USERPROFILE%\.cursor\plugins\local\locum`，重新加载窗口后在 Customize 里启用。官方市场上架仍要到 [Cursor Marketplace](https://cursor.com/marketplace/publish) 提交这个仓库，审核通过后才会出现在商店里。

细节、每个宿主读哪一份清单、工具实际由谁执行，见 [插件](docs/plugins.md)。

## 安全边界

Locum 控制的是正在运行它的那台电脑，权限等于当前登录的 Windows 用户。拿到页面口令的人，就能让这台电脑做事。

程序会拒绝格式化磁盘、清空磁盘、`diskpart`、动态拼出来的脚本、删除 Windows 目录，以及查看网页源代码。手机上可以随时停止当前任务。它不会在执行前再向你弹一次确认；口令、密钥和停止按钮就是边界。说明见 [安全](docs/security.md)。

## 目录

```text
server.py                 手机页面、模型回合、任务队列
agent.py                  Windows 上的轮询代理
desktop.py                读控件、点击、输入、截图、PowerShell
mcp_server.py             WorkBuddy 和 Cursor 使用的标准输入输出服务
cli.py                    DeepSeek Harness 的单次调用入口
static/index.html         手机页面
skills/locum/SKILL.md     给模型的操作规则
.codebuddy-plugin/        WorkBuddy 插件清单
.cursor-plugin/           Cursor 插件清单
dsh/                      DeepSeek Harness 插件
deploy/phone-control.service
docs/                     架构、工具、部署、插件、安全
```

## 文档

- [架构](docs/architecture.md)：两条链路、一轮对话、上下文如何变短
- [工具](docs/tools.md)：八个工具的参数和拒绝规则
- [部署](docs/deploy.md)：本机、云端和 systemd
- [插件](docs/plugins.md)：WorkBuddy、DeepSeek Harness、Cursor
- [安全](docs/security.md)：口令、登录锁定、命令拒绝和密钥存放
