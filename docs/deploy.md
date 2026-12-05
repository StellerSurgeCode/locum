# 部署

先分清两台机器。云端运行 `server.py`，只保存队列和调用模型。被控制的 Windows 运行 `agent.py`，主动向外连接。不要在 Windows 上为 Locum 开放入站端口。

## 本机试用

在要操作的 Windows 上：

```powershell
python -m pip install -r requirements.txt
copy .env.example .env
```

编辑 `.env`，填入 `DEEPSEEK_API_KEY`、`ACCESS_PASSWORD` 和 `AGENT_TOKEN`。然后双击 `启动本机服务.bat`。

窗口会打印：

- 本机地址，形如 `http://127.0.0.1:8787`
- 局域网地址
- `执行方式: 本机直接执行`

用电脑或同一局域网里的手机打开这个地址，输入 `ACCESS_PASSWORD`。`启动本机服务.bat` 强制 `MODE=local`，所以不会等待另一台代理。

端口已被占用时，程序会退出并写明端口号。换掉 `.env` 里的 `PORT`，或停下已经在听这个端口的进程。

## 手机走云端

云端系统安装 Python 3.11，把仓库放到固定目录，例如 `/opt/phone-control`。创建虚拟环境并安装依赖：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
```

`.env` 至少写成：

```text
MODE=hub
HOST=0.0.0.0
PORT=8787
PUBLIC_BASE=http://你的云端地址:8787
HUB_BASE=http://你的云端地址:8787
```

三个密钥都要换成你自己的值。`PUBLIC_BASE` 是手机打开的地址，`HUB_BASE` 是 Windows 代理连接的地址，两者指向同一个服务。

仓库里的 `deploy/phone-control.service` 假定目录是 `/opt/phone-control`，解释器是 `/opt/phone-control/.venv/bin/python`，环境文件是同一目录下的 `.env`，运行用户是 `ubuntu`。路径或用户不同时，先改这个单元再安装：

```bash
sudo cp deploy/phone-control.service /etc/systemd/system/phone-control.service
sudo systemctl daemon-reload
sudo systemctl enable --now phone-control
```

检查：

```bash
systemctl is-active phone-control
curl -sS http://127.0.0.1:8787/api/health
```

健康检查返回 `{"ok":true}`。云端防火墙只放行你打算给手机使用的端口。Windows 电脑不需要对应的入站规则。

在 Windows 上把 `.env` 的 `HUB_BASE` 写成同一个云端地址，`AGENT_TOKEN` 与云端一致，然后双击 `连接云服务器.bat`。窗口会打印正在连接的地址。保持它开着。关掉以后，手机就无法操作这台电脑。

手机打开 `PUBLIC_BASE`，用 `ACCESS_PASSWORD` 登录。页面顶部的状态应显示这台电脑的主机名。

## 升级

云端替换 `server.py` 和其他程序文件后重启服务。Windows 替换 `desktop.py` 或 `agent.py` 后，关掉代理窗口再重新打开 `连接云服务器.bat`，旧进程不会自动加载新代码。

插件路径同样要重启宿主，WorkBuddy、Cursor 或 DeepSeek Harness 才会重新拉起新的 `mcp_server.py` 或 `cli.py`。

## 日志

云端和本机都会在程序目录追加 `activity.log`，同时把同一行打到标准输出。systemd 的日志可以用：

```bash
journalctl -u phone-control -n 100 --no-pager
```

日志里可能出现窗口标题和工具参数。不要把 `activity.log` 或 `.env` 提交进 Git，仓库已经忽略这两个文件。
