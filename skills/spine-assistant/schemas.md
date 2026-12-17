# 声明式配置字段速查（`parts.json` / `rig_spec.json` / `retarget_map.json`）

## 1. `spine_parts_update` 的 `updates` 示例
按原始不可变 `id` 增量更新语义字段（禁止修改 `file` 路径）：
```json
{
  "body_structure": "quadruped",
  "parts": [
    {
      "id": "p01",
      "new": "body",
      "side": "中",
      "parent": "root",
      "visible": true,
      "placement": { "order": 10 }
    },
    {
      "id": "p02",
      "new": "leg_f_near",
      "side": "近侧（角色右）",
      "parent": "body",
      "visible": true,
      "placement": { "order": 20 }
    }
  ]
}
```

## 2. `spine_rig_build` 的 `rig_spec` 完整声明式契约
查看 `part_ruler_sheet.png` 与 `rig_landmarks.json` 后提交以下结构（未提及的可见部件会自动按 `placement.order` 绑定为刚性 Region）：
```json
{
  "facing": "right",
  "use_neural_skinning": true,
  "torso": {
    "root_bone": "root",
    "move_bone": "move",
    "body_bone": "body",
    "breath_bone": "body_breath",
    "head_bone": "head",
    "body_part": "body",
    "head_part": "head"
  },
  "limbs": [
    {
      "name": "leg_f_near",
      "parent": "body",
      "role": "front",
      "anatomy": "ungulate",
      "parts": ["leg_f_near"],
      "ik": true,
      "knee_frac": 0.44,
      "ankle_frac": 0.78
    }
  ],
  "soft_chains": [
    {
      "name": "tail",
      "parent": "body",
      "part": "tail",
      "segments": 3,
      "direction": "left",
      "material": "plush",
      "motion_role": "free_trail"
    },
    {
      "name": "mantle",
      "parent": "body_breath",
      "parts": ["mantle", "collar_fur"],
      "sub_chains": [
        { "name": "mantle_back", "points_uv": [[0.45, 0.12], [0.25, 0.55], [0.15, 0.92]] },
        { "name": "mantle_front", "points_uv": [[0.55, 0.12], [0.72, 0.55], [0.80, 0.90]] }
      ],
      "material": "cloth",
      "motion_role": "drape_surface"
    }
  ],
  "pendants": [
    {
      "name": "tassel_near",
      "part": "tassel_near",
      "attach_host": "mantle",
      "segments": 3,
      "material": "ribbon",
      "pin_band": 0.08,
      "transition_band": 0.12
    }
  ],
  "parts": [
    {
      "part_id": "eye_happy",
      "motion_role": "expression_swap",
      "bone": "head",
      "slot": "eye_near",
      "default_visible": false
    }
  ]
}
```
- **多段分腿零撕裂**：`limbs[].parts` 传 `["thigh_f_near", "shin_f_near", "hoof_f_near"]` 时，后端自动用同一套共享世界空间权重场绑定全部子段。
- **双层同场零滑动**：`soft_chains[].parts` 传 `["mantle", "collar_fur"]` 时，两层共享完全同一权重场（`0.00px` 相对滑动）。
- **合法 `motion_role`**：`core_rig`、`rigid_attach`、`drape_surface`、`pinned_pendulum`、`free_trail`、`expression_swap`。

## 3. `spine_motion_generate` 的 `retarget_map` 示例
```json
{
  "torso_bone": "body",
  "move_bone": "move",
  "breath_bone": "body_breath",
  "head_bone": "head",
  "bones": {
    "ref_body": "body",
    "ref_head": "head"
  },
  "ik_legs": [
    { "ref_ik": "ref_leg_f_near_ik", "target_ik": "leg_f_near_ik", "foot_bone": "leg_f_near_foot" }
  ],
  "soft_chains": [
    { "name": "mantle", "bones": ["mantle_back_1", "mantle_back_2"], "material": "cloth" },
    { "name": "tassel_near", "bones": ["tassel_near_1", "tassel_near_2", "tassel_near_3"], "mode": "pendulum", "material": "ribbon" }
  ]
}
```
常用 `material` 档位：`rigid` / `semi_rigid` / `plush` / `cloth` / `ribbon`。
