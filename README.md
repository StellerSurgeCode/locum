# Locum

用一句话，操作自己的 Windows 电脑。

程序读取系统已经标出的窗口控件，把控件中心点交给模型，再点击、输入、滚动或执行命令。电脑只向外连接，不开放入站端口。网页内容以可见控件为准，不查看页面源代码。

这套逻辑同时做成三种插件，仓库地址：<https://github.com/StellerSurgeCode/locum>

## 运行前

在要被控制的那台 Windows 上安装 Python 3.11，然后：

```powershell
pip install -r requirements.txt
copy .env.example .env
```

`.env` 里填入自己的 `DEEPSEEK_API_KEY`、`ACCESS_PASSWORD` 和 `AGENT_TOKEN`。这个文件不会进入 Git。

- 手机和电脑走云端时，把 `MODE` 设为 `hub`，`PUBLIC_BASE` 和 `HUB_BASE` 写成你自己的服务地址。
- 只在本机试用时，把 `MODE` 设为 `local`。

电脑上运行 `连接云服务器.bat`。云端运行 `server.py`。

## WorkBuddy

```text
codebuddy plugin marketplace add StellerSurgeCode/locum
codebuddy plugin install locum@locum
```

插件启用后会在这台 Windows 上启动 `mcp_server.py`。需要本机 `python` 能导入 `desktop.py` 的依赖。

## DeepSeek Harness

```text
dsh plugin add github:StellerSurgeCode/locum
```

装好后重启 DeepSeek Harness。模型会得到 `inspect_ui`、`click`、`type_text`、`press_keys`、`scroll`、`screenshot`、`run_powershell` 和 `wait`。这些工具会调用本机的 `cli.py`，所以同样只在这台 Windows 上生效。

## Cursor

仓库根目录已带 `.cursor-plugin/plugin.json`。本地试用时，把本仓库放到：

```text
%USERPROFILE%\.cursor\plugins\local\locum
```

重新加载窗口后，在 Customize 里启用 Locum。正式上架需要把这个公开仓库提交到 <https://cursor.com/marketplace/publish>，由 Cursor 审核后才会出现在官方市场。

## 边界

只控制你自己的电脑。格式化磁盘、删除 Windows 目录、关闭安全软件，以及用 Ctrl+U 或脚本查看网页源代码，都会被拒绝。
