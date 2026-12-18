# Spine Creator 同事端零依赖接入包（支持 Antigravity & Codex）

本包内置独立单文件 `bridge/spine-mcp-bridge.exe` 与 **`一键安装配置.bat`**：
- **零环境依赖**：不需要装 Python、不需要 `pip install`、不需要 Node/GPU/Spine CLI；
- **零内部资产**：不含参考角色库、模型权重或后端源码；
- **重复配置自动覆盖**：以后换服务器 IP 或更换新 Token，重新填一次点确定即可直接覆盖生效。

---

## 方式 A：双击 `一键安装配置.bat` 填写回车（推荐）

1. 将压缩包解压到任意固定目录（例如 `D:\spine-creator-client`）；
2. **双击根目录的 `一键安装配置.bat`**，按提示依次填好：
   - **内网服务器地址**（如 `http://192.168.233.48:8765`，回车保留默认值）；
   - **个人 Token**（粘贴管理员发的 `sc_...`）；
   - **本地保存目录**（直接回车用默认 `work/`）；
   → 回车确定即**自动覆盖** `config.json` 与 **Antigravity + Codex** 的 MCP 及全局 Skill（自动备份 `.bak`），并当场校验连通性；
3. 提示 `[成功]` 后，重启/刷新 Antigravity 或 Codex 即可使用！

---

## 方式 B：直接让 AI（Antigravity / Codex）一句命令行自动配置

同事也可以直接把管理员发来的服务器地址与 Token 粘贴给 Antigravity 或 Codex，说：
> “帮我配置一下 `D:\spine-creator-client`，服务器地址是 `http://192.168.233.48:8765`，Token 是 `sc_xxx`。”

AI 直接执行以下命令即可非交互覆盖完成配置并返回 JSON 结果（同样零 Python 依赖）：
```powershell
D:\spine-creator-client\bridge\spine-mcp-bridge.exe --setup --yes --server-url "http://192.168.233.48:8765" --token "sc_xxx" --json
```
*(可选参数：`--install-antigravity` / `--install-codex` / `--work-dir <本地目录>`)*

---

## 快速验证
重启或刷新客户端后，在对话中直接输入：
> “调用 `spine_server_health` 检查一下 Spine Creator 后端连接。”

返回 `ok: true` 即可直接发送本机角色立绘路径与拆件目录开始制作。

---

## 完整使用案例（Codex / Antigravity 实战示例）

下面以飞禽类角色 **「劫掠鹰（`jielueying`）」** 为例，展示从导入立绘与拆件，到完成骨架绑定、生成全套原生动作并导出 `.spine` 成品的完整对话流程。全程只需用自然语言沟通，**无需手写任何代码或 JSON**。

### 第 1 步：创建项目并匹配参考角色
同事直接把立绘和拆件目录路径发给 AI：
> **你**：“帮我做一个新角色 `jielueying`，立绘在 `D:\work\jielueying.png`，拆件在 `D:\work\Parts\`，先找合适的参考角色。”

AI 自动完成创建、查重与多维匹配，并拉回候选对比图 `preview/candidates_sheet.png`：
> **AI**：
> - 未发现重复角色；
> - 结合体型与结构（空中双翼、尾羽、无 IK），推荐主参考角色：**`结石翼龙`**（共 29 个原生动作，涵盖待机、飞行、受击、闪避、普攻、法术与连招）；
> - 回复“通过”锁定该参考，或告诉我换其他候选。

> **你**：“通过。”

---

### 第 2 步：部件审核与自动拼装（验收点①）
AI 自动归档、规范化命名（如 `wing_near` / `wing_far` / `body` / `head` / `tail` / `eye_*`）并执行自动拼装，拉回 `preview/comparison.png`（左立绘｜中拼装｜右叠图误差）和 `preview/部件表.html`：
> **AI**：
> - 已完成全部 26 个部件的层级、显隐与位置拼装（表情件已归入同一 `eye` 槽，默认显示 `eye_default`）；
> - 请查看 `comparison.png`，没问题回复“继续”进入搭骨阶段。

![部件自动拼装对比](docs/showcase/comparison.png)

> **你**：“继续。”

---

### 第 3 步：AI 生成初版骨架与可选手调（验收点②）
AI 自动量体、构建声明式骨架与权重，并拉回 `preview/rig_mesh_proof.png` 与 `preview/rig_pose_proof.png`：
> **AI**：
> 骨架初版已构建完成（共 **32 骨 / 26 槽 / 13 个 Mesh**，纯空中拍翼 0 IK）：
> | 部位 | 骨骼 | 绑定方式 |
> | --- | --- | --- |
> | 主干与头部 | `root → move → body → body_breath → head` | 躯干、头、头毛、胸毛为刚性 Region |
> | 双翼 | `wing_near_1~4`、`wing_far_1~4` | 各 4 段 Mesh 链（拍翼主骨） |
> | 尾羽 | `tail_1~4` | 4 段 Mesh 链，向后斜向拖尾 |
> | 腿爪与义肢 | `leg_near_*`、`leg_hook_far_*` | 共享世界空间权重场，弯折不撕裂 |
> | 三条编辫 | `braid_near/mid/far_1~3` | 挂在 `head` 下的 `ribbon` 摆锤链 |
> | 表情 | `eye` 槽 + `eye_glow` 槽 | 默认 `eye_default`，其余 6 种表情同槽切换 |

![骨架 Mesh 与测试姿势形变审核](docs/showcase/rig_pose_proof.png)
>
> 请选择：
> 1. 回复 **“通过”**，进入动作阶段并查看全部原生动作清单；
> 2. 让 AI 微调（例如调整尾巴方向、翼骨段数或把爪子改为刚性）；
> 3. **自己手调**：AI 会把 `.spine` 和 `images/` 拉到本地 `work/<project_id>/manual_rig/` 并告知精确文件路径；用 Spine 3.8 打开修改保存后回复 **“我修改好了”**，AI 默认自动同步同一文件并重新渲染证明图（如另存为其他路径请告知）。

> **你**：“通过。”

---

### 第 4 步：查看动作清单、首批验证与全量生成（验收点③）
AI 分类列出参考角色的全部 29 个原生动作，并主动推荐首批基础动作：
> **AI**：
> | 分类 | 动作名 | 用途 | 时长 | 循环 |
> | --- | --- | --- | --- | :---: |
> | 基础 | `idle` / `idle2` / `idle_ready` / `idle_weak` / `idle_reseive` / `run` | 待机悬停、战斗准备、虚弱、飞行移动 | 0.80–1.67s | ✅ |
> | 受击/闪避 | `hurt` / `hurt_1` / `hurt_2` / `miss` | 受击硬直与闪避 | 0.53–1.17s | — |
> | 普攻 | `attack_all` + `attack_1ready~4ending` | 普攻完整及 4 段拆分 | 0.27–1.90s | — |
> | 法术 | `magic_all` + `magic_1ready~4ending` | 法术完整及 4 段拆分 | 0.27–3.00s | — |
> | 连招/大招 | `combo_all` / `combo_1shoot` / `combo_2ending` / `combo_trick` | 连招与衔接花式 | 0.33–3.30s | — |
> | 特殊 | `transform_1` / `transform_2` / 活动专属 | 变身与参考专属动作（可按需跳过） | 0.67–6.67s | — |
>
> 建议首批先生成 **`idle`、`run`、`hurt`、`attack_all`** 验证拍翼、尾羽拖尾和辫子跟随。

> **你**：“先做 `idle`、`run`、`hurt`、`attack_all`。”

AI 生成后自动拉回单动作 GIF、**与参考角色并排同步的 `*_compare.gif`** 以及静态关键帧拼图 `*_compare_frames.png`，并汇报自检结果（例如确认 26–27 根运动骨与表情换图均已驱动，双翼拍动、飞行前倾与尾羽拖尾自然）。

**首批 4 个核心动作生成效果（左：参考角色｜右：新角色生成）：**

| `idle`（待机悬停 · 1.67s 循环） | `run`（飞行移动 · 0.80s 循环） |
| :---: | :---: |
| ![idle 对比](docs/showcase/idle_compare.gif) | ![run 对比](docs/showcase/run_compare.gif) |

| `hurt`（受击硬直 · 0.53s 单次） | `attack_all`（普攻完整 · 1.90s 单次） |
| :---: | :---: |
| ![hurt 对比](docs/showcase/hurt_compare.gif) | ![attack_all 对比](docs/showcase/attack_all_compare.gif) |

确认基础 4 个动作满意后，继续一键补齐其余动作：
> **你**：“基础效果不错，把剩下的动作也生成一下。”

---

### 第 5 步：导出本地 `.spine` 成品
每次动作生成后，AI 都会告知服务端 `jielueying.spine` 已同步更新，并询问是否打包拉取到本地：
> **你**：“把 `.spine` 成品拉到本地吧。”

AI 调用 `spine_export_deliverable` 将以下文件下载到 `work/<project_id>/final_export/`：
- `jielueying.spine`（可直接用 Spine 3.8 打开继续精修的完整工程）
- `images/`（全部部件散图）
- `export/jielueying.json`、`jielueying.atlas`、`jielueying.png`（可直接进游戏引擎的导出资产）
- 全部目标动作 GIF 预览
