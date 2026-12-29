# 在同一台电脑运行家庭资料检索和本地文字模型

本机模式支持归音的文字对话及资料回看。验证使用 Qwen2.5-7B-Instruct，PyTorch 2.6.0、Transformers 5.8.1 和支持 BF16 的 NVIDIA GPU。仓库不包含模型权重。使用你已有的可信 Hugging Face 模型目录，其中应有聊天模板、配置、分词器和完整的 safetensors 文件。模型名取目录名，请使用公开的简短模型名，避免含有个人信息。

## 模型进程

用独立环境安装与硬件兼容的 torch、transformers 和 accelerate。在仓库根目录运行以下命令，把最后的路径换成实际模型目录。

```sh
python scripts/local_model.py /path/to/Qwen2.5-7B-Instruct
```

看到 Model ready 后，用浏览器访问 <http://127.0.0.1:18647/v1/models> 查看模型名称。如改端口，启动参数使用 `--port`，后端同步设置 `LOCAL_MODEL_PORT`。无 CUDA 时可用 `--device cpu`，需足够的内存和更长的推理时间。

## 归音后端

在另一个 PowerShell 窗口，进入已按主文档安装的 API 环境，使用单独的演示数据库。

```powershell
Set-Location services/api
$env:APP_ENV="local"
$env:DATABASE_URL="sqlite:///./local-model-demo.db"
$env:AI_PROVIDER="local_transformers"
$env:AI_API_KEY=""
$env:AI_TIMEOUT_SECONDS="90"
$env:SMS_PROVIDER="console"
$env:BACKGROUND_JOBS_ENABLED="false"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

用本地演示账号登录，给同一家庭添加共享资料，按正常流程授权。在门户提问后查看消息下方标记。“本机推理”表示后端拿到了模型输出，“服务不可用”表示仅显示了本地提示，不能计为推理成功。重新打开历史会话可再次核对资料。旧版对话不补写引用。

## 一次可复现的功能检查

虚构日程分别写明周日中午十二点包饺子、女儿十点接妈妈买菜、两种馅料和餐后散步。提问“周日聚餐几点开始？谁来接我，几点来接？”本次实机返回 Qwen2.5-7B-Instruct，提到了十二点、女儿和十点；界面能打开四条原资料。该例只验证端到端功能，回答文字可以有差异。

## 运行限制

- 服务只监听 IPv4 回环，接受本机无浏览器 Origin 的非流式文本请求，别名为 local-writer。没有多用户认证，勿公开端口或代理到外网。
- 单请求上限 256 KiB，输入和输出合计最多 8192 tokens，输出最多 1536 tokens。使用贪心解码。忙碌时返回 429，消息不会被转给其他服务。
- 本地模式忽略已保存的云端对话配置，文本检索使用本地哈希向量，网页停用联网朗读和听写。此选项仅控制文字对话路径，其他独立功能如短信、推送、设备辅助服务仍需分别配置。请使用独立的测试账号和数据库。
- 服务只加载本地权重，禁止远程自定义代码和 pickle。按 Ctrl+C 分别关闭两个进程。
