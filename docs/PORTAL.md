# 归音桌面版与网页版

两个入口使用同一套 HTML、CSS 和 JavaScript。桌面端通过 pywebview 在 Windows 上打开 WebView2 窗口，网页版用默认浏览器。移动端 Flutter 项目仍在 [apps/mobile](../apps/mobile/) 下独立构建。

## Windows 本地运行

1. 在装有 Python 3.12 或更高版本的电脑上下载源码，解压到可写目录。先在终端运行 `python --version` 检查版本。
2. 在项目根目录双击 `一键部署.bat`。脚本创建虚拟环境，安装 API 和桌面依赖。在没有配置文件和本地数据库的新目录里，脚本会生成本机的 `.env`。请妥善保存此文件，恢复旧数据时保留对应的原始密钥。
3. 双击 `归音桌面版.cmd` 或 `归音网页版.cmd`。第一次启动可能需要几秒。桌面窗口不可用时会尝试默认浏览器。两个入口都访问 [本机服务](http://127.0.0.1:8018)。
4. 仅使用虚构测试资料。本地模式会直接显示测试验证码。没有配置模型密钥时，聊天使用内置演示回复。点“历史记录”可以重新打开已保存的对话。

关闭窗口后后台服务仍可供另一入口使用。需要手动管理进程时，先在项目根目录用以下命令以前台方式运行，结束时按 Ctrl+C。

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir services/api --host 127.0.0.1 --port 8018
```

## 功能与数据

- [启动器](../scripts/launch_desktop.pyw) 同时检查 `/health` 和 `/api/v1/portal/status`。检测到本机已运行匹配版本时直接复用。两个入口共享项目根目录的 SQLite 文件，登录状态由各自的浏览器环境保存。
- [前端](../apps/portal/) 包括首页、长辈模式、短信登录、个人资料、对话和历史回看。[后端](../services/api/app/portal.py) 复用家庭关系、会话归属检查和消息存储。管理接口提供账号启停、助手配置和本地数据库备份，管理中心图形界面仍在开发。
- 模型和语音联网功能为可选项。调用远程模型时会向配置的服务发送对话上下文，选择在线朗读时会把朗读文本发往语音服务。无网络时可尝试浏览器自带语音。请勿使用真实家庭隐私资料做演示。
- 入口限本机使用。请勿将本地演示服务转发到公网。运行数据、配置密钥、浏览器资料和备份不随源码发布。
- 可在根目录用 `.\.venv\Scripts\python.exe -m pip install -e "services/api[dev]"` 安装测试依赖，再执行 `.\.venv\Scripts\python.exe -m pytest services/api/tests`。测试会重建当前目录的 `test_guiyin.db`，请使用单独开发目录。
