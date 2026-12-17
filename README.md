# Spine Creator 同事端零依赖接入包（支持 Antigravity & Codex）

本包内置独立单文件 `bridge/spine-mcp-bridge.exe` 与 **`一键安装配置.bat`**：
- **零环境依赖**：不需要装 Python、不需要 `pip install`、不需要 Node/GPU/Spine CLI；
- **零内部资产**：不含参考角色库、模型权重或后端源码；
- **重复配置自动覆盖**：以后换服务器 IP 或更换新 Token，重新填一次点确定即可直接覆盖生效。

---

## 方式 A：双击 `一键安装配置.bat` 填写回车（推荐）

1. 将压缩包解压到任意固定目录（例如 `D:\spine-creator-client`）；
2. **双击根目录的 `一键安装配置.bat`**，按提示依次填好：
   - **内网服务器地址**（如 `http://192.168.1.100:8765`，回车保留默认值）；
   - **个人 Token**（粘贴管理员发的 `sc_...`）；
   - **本地保存目录**（直接回车用默认 `work/`）；
   → 回车确定即**自动覆盖** `config.json` 与 **Antigravity + Codex** 的 MCP 及全局 Skill（自动备份 `.bak`），并当场校验连通性；
3. 提示 `[成功]` 后，重启/刷新 Antigravity 或 Codex 即可使用！

---

## 方式 B：直接让 AI（Antigravity / Codex）一句命令行自动配置

同事也可以直接把管理员发来的服务器地址与 Token 粘贴给 Antigravity 或 Codex，说：
> “帮我配置一下 `D:\spine-creator-client`，服务器地址是 `http://192.168.1.100:8765`，Token 是 `sc_xxx`。”

AI 直接执行以下命令即可非交互覆盖完成配置并返回 JSON 结果（同样零 Python 依赖）：
```powershell
D:\spine-creator-client\bridge\spine-mcp-bridge.exe --setup --yes --server-url "http://192.168.1.100:8765" --token "sc_xxx" --json
```
*(可选参数：`--install-antigravity` / `--install-codex` / `--work-dir <本地目录>`)*

---

## 快速验证
重启或刷新客户端后，在对话中直接输入：
> “调用 `spine_server_health` 检查一下 Spine Creator 后端连接。”

返回 `ok: true` 即可直接发送本机角色立绘路径与拆件目录开始制作。
