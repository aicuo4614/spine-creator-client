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
1. 对照立绘和 `contact-sheet.png`，为每个散件填写规范化新名（`_near`/`_far`）、侧别、连接点、显隐与默认层级，调用 `spine_parts_update`。
2. 调用 `spine_parts_align(project_id)` 跑后端自动拼装，查看拉回的 `comparison.png`（左立绘｜中拼装｜右叠图误差）自检，必要时微调并最多迭代数轮。
3. 把 `comparison.png` 与 `部件表.html` 路径交给同事审核；**收到同事明确通过后**调用 `spine_parts_approve(project_id)`。

### 3. 验收点②：共用骨架与 Mesh 权重
1. 先调用 `spine_rig_ruler(project_id)` 获取 `part_ruler_sheet.png`（带后端小模型 #1 洋红参考落骨线）、`rig_landmarks.json` 与参考绑定结构摘要。
2. 两种方式完成底绑：
   - **声明式提交**：按 [schemas.md](schemas.md) 填写 `rig_spec.json` 调用 `spine_rig_build`；
   - **动画师手调闭环**：调用 `spine_rig_pull_bundle` 把目标角色的 `.spine` + `images/` 拉到本地 `manual_rig/`，动画师在 Spine 3.8 修改保存后，调用 `spine_rig_sync(project_id, spine_file_path)` 回传后端自动回导并渲染 `rig_mesh_proof.png` / `rig_pose_proof.png`。
3. 骨架与权重图经同事确认无误后，调用 `spine_rig_approve(project_id)` 解锁动作阶段。

### 4. 验收点③：按人工点名逐批出动作 & 下载成品
1. 调用 `spine_motion_list_actions(project_id)`，把参考角色的**全部原生动作清单、白话用途说明、时长与当前状态**列给同事，请同事点名本批要做的动作。
2. 调用 `spine_motion_brief(project_id, actions=[...])` 读取精炼摘要，按 [schemas.md](schemas.md) 的真实字段契约编写 `retarget_map.json`，先核对参考与目标骨名，不使用旧式 `bones` / `slots` 或 `soft_chains[].bones`。
3. 调用 `spine_motion_generate(project_id, retarget_map, actions=[...])`：
   - 模型先检查返回的 `coverage`（缺失组与数值变化骨数），再看 `<动作>_compare_frames.png` 与质检报告排查明显穿帮/漂移；轨道数不能替代视觉验货；
   - 把 `<动作>_compare.gif`（及静态帧图）路径交给同事验收。
4. 同事通过后调用 `spine_motion_approve(project_id, actions=[...])`，再列出剩余未做动作询问是否继续。
5. 全部完成后调用 `spine_export_deliverable(project_id)`，把目标角色的最终 `.spine`、`images/`、导出 JSON/atlas 和预览 GIF 拉回同事本机 `final_export/` 目录。
