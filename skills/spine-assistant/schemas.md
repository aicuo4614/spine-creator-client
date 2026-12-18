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
- **软链方向与锚点（`soft_chains`）**：斜向部件（如翅膀、后掠双耳、斜尾）优先显式填写 `points_uv: [[u0, v0], ..., [uN, vN]]`（从根部指向末端）；也可填 `direction`（支持 `up` / `down` / `left` / `right` / `up_left` / `up_right` / `down_left` / `down_right` / `auto`；**注意尾羽等宽大于高 `w > h * 1.15` 或斜向部件勿硬写 `down`，建议用 `auto` / `down_left` / `left` 或 `points_uv`**），后端会自动沿不透明像素端面质心吸附起止点，并按骨链起止方向自动推导 `anchor_axis` / `anchor_side`（将根部而非末端过渡焊到 `anchor_bone`）。`falloff` 未填写时按平均骨长自适应（`clamp(avg_seg * 0.55, 18, 64)`）。

## 3. `spine_motion_generate` 的 `retarget_map` 契约

以下名字只是示例，必须换成已审核目标骨架和选定参考角色中的真实名字。顶层未知字段、嵌套未知字段、错误类型、缺失必填项及不存在的目标骨骼/插槽均报错；不会自动忽略或猜测转换。

- `move_bone` 负责整体移动；`pelvis_bone` 负责骨盆；`torso_bone` 负责胸部/呼吸。未填写 `move_bone` / `torso_bone` 时分别默认 `move` / `body_breath`，目标骨架必须存在这些骨。
- 翼/臂写 `limbs`，短腿 FK 写 `legs`，IK 腿写 `ik_legs`，尾写 `tail_chain`，头写 `face_map`，软链写 `soft_chains`，换图写 `slot_maps`。不要提交旧式 `bones`、`breath_bone`、`head_bone`、`slots`、`attachments`。
- 所有链条使用 `target_bones`；`soft_chains[].bones` 是错误字段。`limbs` 只迁移一至两节，目标与参考数组等长，额外翼尖应放到 `soft_chains`（注意不要把参考骨架里挂在翼根下的侧枝翼膜折片骨误当成翼尖段，并填写 `ref_parent_bone`）。
- `limbs[].align_world_aim` 默认 `false`（且在 `idle` 中不生效），仅当参考与目标绑定角差异极大且需要在攻防动作中强行对齐世界朝向时才显式开启；翅膀等肩关节固定型肢体建议同时设 `transfer_rel_translate: false`。
- `face_map.scale` 为非待机头部旋转倍率，默认 `0.9`；待机头部跟随单独由呼吸逻辑生成。
- 参考骨名按整张卡的绑定信息及全部动作轨道校验；某个动作没有该参考骨的活动轨道可以合理静止。截断的参考卡可在本地通过 `--ref-tracks` 补齐全量采样轨道。

飞禽/FK 示例（按实际结构删去不需要的分组）：

```json
{
  "target_H": 120.0,
  "move_bone": "move",
  "pelvis_bone": "body",
  "torso_bone": "body_breath",
  "ref_body_bone": "move2",
  "ref_pelvis_bone": "body2",
  "ref_torso_bone": "body6",
  "face_map": {
    "target_bone": "head",
    "ref_bone": "head",
    "scale": 0.9
  },
  "limbs": [
    {
      "target_bones": [
        "wing_near_1",
        "wing_near_2"
      ],
      "ref_bones": [
        "wing1",
        "wing2"
      ]
    }
  ],
  "legs": [
    {
      "hip_bone": "leg_near",
      "foot_bone": "foot_near",
      "ref_bone": "foot2"
    }
  ],
  "tail_chain": {
    "target_bones": [
      "tail_1",
      "tail_2"
    ],
    "ref_bones": [
      "tail",
      "tail5"
    ],
    "material": "cloth"
  },
  "soft_chains": [
    {
      "name": "braid_near",
      "target_bones": [
        "braid_near_1",
        "braid_near_2"
      ],
      "parent_bone": "head",
      "mode": "pendulum",
      "material": "ribbon"
    }
  ],
  "slot_maps": {
    "eye": {
      "ref_slot": "eye",
      "default": "eye_open",
      "map": {
        "eye_open": "eye_open",
        "eye_closed": "eye_closed"
      }
    }
  }
}
```

四足/多足 IK 分组示例（替换 `legs`，不要把 `ref_ik` 当作字段）：

```json
{
  "ik_legs": [
    {
      "target_ik": "ik_target_f_near",
      "foot_bone": "foot_f_near",
      "ref_candidates": [
        {
          "bone": "ref_foot",
          "slot": "ref_foot_slot",
          "foot_rot_bone": "ref_foot_rot"
        }
      ],
      "stride_scale_x": 0.95,
      "stride_scale_y": 0.95
    }
  ]
}
```

`target_ik` 是目标 IK 控制骨；`ref_candidates` 是参考候选数组，其中 `bone` / `slot` / `foot_rot_bone` 均属于参考角色。`target_bone` 不能替代 `target_ik`。

### 字段全集

以下为后端共享校验器支持的完整字段。`!` 表示使用该分组时必填；`ref_candidates` 也必填。对象分组可省略；数组一旦提供必须非空。数值必须有限，`target_H > 0`；`int` 为非负整数。`strings` / `numbers` / `integers` 是对应类型的非空数组。

`material` 可选 `rigid` / `semi_rigid` / `plush` / `cloth` / `ribbon`；`mode` 可选 `follow`（默认）/ `pendulum` / `neural`。`attachment` 为字符串或 `null`（隐藏）。`slot_maps` 的键是目标插槽名，`map` 将参考附件名映射到目标附件名，未匹配项使用 `default`。

**顶层**

| 字段 | 类型 |
| --- | --- |
| `target_H` | num |
| `face_map` | 对象 |
| `crest_chain` | 对象 |
| `limbs` | 对象数组 |
| `legs` | 对象数组 |
| `ik_legs` | 对象数组 |
| `tail_chain` | 对象 |
| `soft_chains` | 对象数组 |
| `slot_maps` | 对象 |
| `fx` | 对象 |
| `move_bone` | str |
| `pelvis_bone` | str |
| `torso_bone` | str |
| `torso_top_bone` | str |
| `neck_bone` | str |
| `shadow_bone` | str |
| `ref_body_bone` | str |
| `ref_pelvis_bone` | str |
| `ref_torso_bone` | str |
| `ref_neck_bone` | str |
| `ref_torso_slot` | str |
| `ref_shadow_bone` | str |

**face_map**

| 字段 | 类型 |
| --- | --- |
| `target_bone` | str! |
| `ref_bone` | str! |
| `scale` | num |
| `beak_slot` | str |
| `target_mouth_bone` | str |
| `open_att` | str |
| `open_deg` | num |

**crest_chain**

| 字段 | 类型 |
| --- | --- |
| `target_bones` | strings! |
| `ref_bone` | str! |
| `scales` | numbers |
| `lags` | integers |

**limbs[]**

| 字段 | 类型 |
| --- | --- |
| `target_bones` | strings! |
| `ref_bones` | strings! |
| `occluded_far_limb` | bool |
| `reach_scale` | num |
| `forward_pop_H` | num |
| `transfer_rel_translate` | bool |
| `align_world_aim` | bool |
| `max_tether_H` | num |
| `slot` | str |
| `rest_att` | str |
| `active_att` | str |

**legs[]**

| 字段 | 类型 |
| --- | --- |
| `hip_bone` | str! |
| `foot_bone` | str! |
| `ref_bone` | str! |
| `ref_parent_bone` | str |
| `hip_rot_scale` | num |
| `foot_rot_scale` | num |
| `transfer_local_translate` | bool |
| `max_hip_shift_px` | num |

**ik_legs[]**

| 字段 | 类型 |
| --- | --- |
| `target_ik` | str! |
| `foot_bone` | str |
| `ref_candidates` | 对象数组（必填） |
| `stride_scale_x` | num |
| `stride_scale_y` | num |
| `max_reach_px` | num |
| `floor_min_y_px` | num |
| `foot_rot_gain` | num |

**ik_legs[].ref_candidates[]**

| 字段 | 类型 |
| --- | --- |
| `bone` | str! |
| `slot` | str |
| `foot_rot_bone` | str |

**tail_chain**

| 字段 | 类型 |
| --- | --- |
| `target_bones` | strings! |
| `ref_bones` | strings |
| `ref_parent_bone` | str |
| `material` | material |
| `gain` | num |
| `seg_weights` | numbers |
| `max_deg` | num |
| `slot` | str |
| `rest_att` | str |
| `active_att` | str |

**soft_chains[]**

| 字段 | 类型 |
| --- | --- |
| `target_bones` | strings! |
| `ref_bones` | strings |
| `ref_parent_bone` | str |
| `material` | material |
| `gain` | num |
| `seg_weights` | numbers |
| `max_deg` | num |
| `name` | str |
| `mode` | mode |
| `parent_bone` | str |
| `use_neural` | bool |
| `lag_steps` | int |
| `inertia_gain` | num |
| `wind_dir` | num |
| `run_wind_deg` | num |
| `gravity_factor` | num |
| `bounce_gain` | num |
| `bounce_cap_deg` | num |
| `idle_sway_deg` | num |
| `parent_whip_gain` | num |
| `phase_offset` | num |
| `lag_step_mul` | int |

**slot_maps.<目标插槽>**

| 字段 | 类型 |
| --- | --- |
| `ref_slot` | str! |
| `default` | attachment! |
| `map` | attachment_map |

**fx**

| 字段 | 类型 |
| --- | --- |
| `impact_slot` | str |
| `particle_slot` | str |
| `particle_bone` | str |
| `impact_att` | str |
| `particle_att` | str |

### 结果检查与预览

返回的 `coverage` 按动作列出 `bone_track_count`、`varying_bone_track_count`、`slot_attachment_track_count`、各映射组 `targets` / `tracked` 以及 `missing`。轨道存在不等于视觉上运动；数值变化骨数也不包含单纯继承父骨的运动。不得仅凭总数描述“双翼拍动/表情切换”，必须看实际预览。

参考驱动明显活动但整组目标轨道缺失或全部恒定时，生成会失败；配置中的 `slot_maps` 缺换图轨道也会失败。静态参考、待机静止腿和部分阈值过滤会在 `missing` 中列明，需结合画面检查，不要求所有骨头都有本地关键帧。已通过动作保留原数据，但本次请求仍需通过覆盖率检查，旧错误产物不能因已通过而绕过。

预览使用 `<动作>_compare.gif` 与 `<动作>_compare_frames.png`，以工具返回的 `preview_files` / 本机下载路径为准。服务端失败后修正配置重试，不得将失败任务称为已完成。
