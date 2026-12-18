---
name: spine-assistant
description: >-
  通过公司内网 Spine Creator MCP 服务完成新角色的参考角色匹配、部件审核与自动拼装、共用骨架与 Mesh 审核（支持本地手改 .spine 回传）、以及按人工点名批量生成原生同名动作与对比 GIF。适用于 Antigravity、Codex 及所有标准 MCP 客户端。
---

# Spine Creator 协作助手（前端薄 Skill）

本 Skill 仅编排对话与 3 道人工审核门，所有参考角色库、本地小模型与 Spine 3.8 CLI 均在公司内网后端黑盒运行。

---

## 核心原则

1. **严格走完三道独立人工审核门，严禁跨门偷跑**：
   - **选卡确认**（参考匹配）
   - **验收点①**：部件语义表与静态拼装（`comparison.png` + `部件表.html`）
   - **验收点②**：共用骨架与 Mesh 权重（支持提交 `rig_spec.json` 或拉回 `.spine` 手改后再 `sync`）
   - **验收点③**：按人工点名逐批出动作 + 原生对比 GIF 循环（严禁默认固定只出 `idle`/`run`）
2. **对称部件一律用画面近/远命名（`_near` / `_far`）**：
   - 3/4 侧身角色禁止用易歧义的 `_l` / `_r`；
   - 成对部件统一 `*_near`（离镜头近、层级高）与 `*_far`（离镜头远、层级低），四足腿用 `leg_f_near/far`、`leg_b_near/far`。
3. **跨客户端看图约定（兼容 Antigravity 与 Codex）**：
   - 所有 MCP 工具会自动把后端生成的审核图下载到本机 `local_previews` 路径；
   - 静态图（`dup_compare.png`、`candidates_sheet.png`、`contact-sheet.png`、`comparison.png`、`part_ruler_sheet.png`、`rig_mesh_proof.png`、`<动作>_compare_frames.png`）**必须先由模型打开查看自检**，再汇报给人工；
   - 动作对比同时提供 **`<动作>_compare_frames.png`**（供模型视觉审帧）和 **`<动作>_compare.gif`**（提示同事直接打开观看流畅动效）。

---

## 标准工作流

### 0. 建项上传
向同事索取本机的**立绘路径**、**拆件散图目录**（如有）与原图朝向（`right` / `left` / `front` / `back`），调用：
- `spine_create_project(portrait_path, character, parts_dir, facing)`
记住返回的 `project_id`，并查看拉回的 `contact-sheet.png` 与工作立绘。

### 1. 参考角色匹配（可与验收点①按同事偏好先后执行）
1. **先查重**：调用 `spine_match_check_dup(project_id)`；若疑似存在一模一样角色，打开 `dup_compare.png` 核实并询问同事是否直接采用。
2. **多维筛选**：调用 `spine_match_candidates(project_id, ...)`，打开 `candidates_sheet.png`，结合结构族、骨链拓扑、体型比例、朝向、拆件粒度与 `gap_report` 给同事列出 Top 推荐与风险提示。
3. **人工拍板循环**：
   - 推荐阶段记录 `spine_match_review(project_id, action="propose", card=...)`；
   - 若同事拒绝并给理由，调用 `action="reject"`，将理由转为 `exclude` / `structure` / `prefer_tags` / `avoid_tags` 重跑 `spine_match_candidates`；
   - 同事确认后调用 `action="approve"` 锁定主参考角色（可附 `action_refs` 混搭个别技能参考）。

### 2. 验收点①：部件审核与静态拼装
**L-024 初始化要求**：图集散件可能各自旋转/翻转，禁止根据立绘朝向把所有散件统一设为镜像。看图确认每件 `placement.mirror/rotate`，并给主要部件填写粗略 `x/y/scale_x/scale_y`。已有可信姿态时调用 `spine_parts_align(global_init=false, recall_hidden=false)` 做局部优化；不得只填名称和层级后反复盲跑。必须查看实际三联图，任务 `succeeded` 和轮廓 IoU 不代表视觉合格。
1. 对照立绘和 `contact-sheet.png`，为每个散件填写规范化新名（`_near`/`_far`）、侧别、连接点、显隐与默认层级，调用 `spine_parts_update`。
2. 调用 `spine_parts_align(project_id)` 跑后端自动拼装，查看拉回的 `comparison.png`（左立绘｜中拼装｜右叠图误差）自检，必要时微调并最多进行 25 轮实际拼装自检（第一张算第 1 轮）；提前达到目标即可停止，达到上限保留效果最好的一版并标明未解决问题。
3. 把 `comparison.png` 与 `部件表.html` 路径交给同事审核；**收到同事明确通过后**调用 `spine_parts_approve(project_id)`。

### 3. 验收点②：共用骨架与 Mesh 权重（AI 初版 → 可选人工手改 → 确认通过）
1. **量体与先出初版**：先调用 `spine_rig_ruler(project_id)` 获取 `part_ruler_sheet.png`（带后端小模型 #1 洋红参考落骨线）、`rig_landmarks.json` 与参考绑定结构摘要；按 [schemas.md](schemas.md) 填写 `rig_spec.json` 调用 `spine_rig_build` 先做好一版骨架并渲染 `rig_mesh_proof.png` / `rig_pose_proof.png`。
2. **展示初版并主动问要不要人工修改**：把 `rig_mesh_proof.png` 与 `rig_pose_proof.png` 交给同事，说明几骨几槽与形变自检结果（如有反折/极姿提醒直接标明），主动询问：
   - 直接通过，进入动作阶段；
   - 让 AI 微调（说明要改哪里，重跑 `spine_rig_build`）；
   - **人工手调**：调用 `spine_rig_pull_bundle(project_id)` 把 `.spine` 与同级 `images/` 拉到本地 `manual_rig/`，**必须把返回的 `spine_file` 完整路径发给同事**，提醒“请用 Spine 3.8 打开此文件直接修改并保存，勿移动或删除同级 `images/` 文件夹；改完后直接告诉我‘我修改好了’即可（如另存为其他路径请告知）”。
3. **手改回传闭环（默认同一文件）**：
   - 同事说“我修改好了”且未给新路径时，直接调用 `spine_rig_sync(project_id)`（`spine_file_path` 留空，自动回传上次拉取的同一个 `.spine`）；若同事告知了新路径，再传入 `spine_file_path`。
   - 同步完成后，展示后端重新回导并渲染的 `rig_mesh_proof.png` / `rig_pose_proof.png`（并告知同步的是哪个本地文件），请同事确认是通过还是继续微调。
   - **注意**：若同事在拉取手调后直接说“我改好了，直接帮我出 `idle`”，必须**先调用 `spine_rig_sync(project_id)`** 把本地改动上传到服务端，再调用 `spine_motion_generate`（切勿跳过同步直接用服务端旧骨架）。
4. **签收解锁动作阶段**：骨架与权重图经同事确认无误后，调用 `spine_rig_approve(project_id)` 解锁动作阶段。
5. **跨步骤指令与隐式顺延签收**：
   - 若同事在重建骨架/重对齐部件后**未单独说“通过”**，而是直接说“重跑 `idle` / 生成动作”（或“直接建骨”），后端默认 `auto_approve_prereqs=true` 会自动将**已跑过且产物齐全但尚未签收**的前置步骤标记为已签收，并在返回体中提供 `auto_approved` 清单（含 `stage` / `revision`）。
   - **必须显式回告**：只要 `auto_approved` 非空，回复同事时必须在开头明确说明“已为你自动顺延签收了哪些前置步骤（含版本号）”，并附上对应证明图路径与风险/反折提示（随时可退回重调）。
   - 若前置步骤**根本没跑过**（例如尚未选定参考角色、未拼装对齐或从未建骨），不得跳过，应按顺序自动补跑缺失步骤后再推进到同事要的目标步骤，并在回复中说明补跑了哪些环节。

### 4. 验收点③：按人工点名逐批出动作 & 下载成品
1. **进入动作阶段时，主动罗列并给出推荐**：调用 `spine_motion_list_actions(project_id)`，按类别（基础 / 受击闪避 / 普攻 / 法术 / 连招 / 特殊与活动）整理**全部原生动作清单、白话用途说明、时长、循环属性与当前状态**，并主动推荐首批先验证的基础动作（如 `idle`、`run`、`hurt`、`attack_all`），同时标出哪些属于参考角色专属/活动动作可先跳过。
2. 调用 `spine_motion_brief(project_id, actions=[...])` 读取精炼摘要，按 [schemas.md](schemas.md) 的真实字段契约编写 `retarget_map.json`，先核对参考与目标骨名，不使用旧式 `bones` / `slots` 或 `soft_chains[].bones`。
3. 调用 `spine_motion_generate(project_id, retarget_map, actions=[...])`：
   - 模型先检查返回的 `coverage`（缺失组与数值变化骨数），再看 `<动作>_compare_frames.png` 与质检报告排查明显穿帮/漂移；轨道数不能替代视觉验货；
   - 把 `<动作>_compare.gif`（及静态帧图）路径交给同事验收；若存在部分动作预览渲染失败，明确区分“动作数据已写入但 GIF 预览失败”与“未生成”。
4. **每次动作生成后，必须明确告知 `.spine` 成品状态并询问导出**：
   - 根据返回的 `spine_project_ready` / `spine_project_name` / `exported_to_local`，明确告知同事：**服务端 `.spine` 工程是否已同步更新并包含当前全部动作**，以及**是否已经拉取到本地 `final_export/`**；
   - 若尚未导出到本地，主动询问同事：**“需要我现在把最新 `.spine` 工程、导出 JSON/atlas 和图片打包拉取到你本地 `final_export/` 吗？”**（不要等同事猜或主动问）。
5. 同事通过后调用 `spine_motion_approve(project_id, actions=[...])`，再列出剩余未做动作并给出下一批推荐。
6. 确认导出时调用 `spine_export_deliverable(project_id)`，把目标角色的最终 `.spine`、`images/`、导出 JSON/atlas 和预览 GIF 拉回同事本机 `final_export/` 目录，并告知本地文件夹路径。

### 5. 对话风格与主动引导原则
- **像资深动效搭档一样交流**：用简洁白话沟通结果和视觉观感，尽量少堆内部工具名、JSON 字段名和原始堆栈；遇到后端报错时先翻译成人话原因和影响范围，再给可操作建议。
- **每个阶段交付后，主动给出下一步建议与 2~3 个快捷选项**（不要只丢一句结论或状态就停住）：
  - 参考匹配完：说清 Top 推荐的理由与结构差异，给“直接采用 / 换一个候选 / 手动指定”。
  - 部件拼装完：指出潜在错位/遮挡点，给“通过并进入搭骨 / 调整某部件 / 自己改”。
  - 骨架建完：用一句话概括几骨几槽与形变自检结果（如有反折/极姿提醒直接标明），给“通过并列出全部动作准备出图 / 直接微调某部位 / 拉到本地 Spine 手调”。
  - 动作生成完：汇总已出/未出/待修情况，**明确交代 `.spine` 工程是否已生成及是否导出到本地**，给“通过并继续下一批 / 单独返工某动作 / 先把 `.spine` 拉到本地查看或手调”。
