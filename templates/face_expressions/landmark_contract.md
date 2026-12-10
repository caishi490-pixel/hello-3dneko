# face_landmarks.json 标注契约 v1

直接编辑 prepare 生成的完整 JSON，或提供字段完全相同的外部检测结果。文件使用 UTF-8、标准 JSON，不含脚本或表达式。

外部标注工具可以先用 [JSON Schema](face_landmarks.schema.json) 检查字段，再用工作流检查坐标、标定和图像内容。

| 字段 | 单位与规则 |
| --- | --- |
| `version`、`calibration_id` | 沿用当前 prepare 的版本号和标定摘要 |
| `projection` | 复制当前标定里的两个 4×4 矩阵与 `resolution`。世界点用齐次列向量。矩阵输出前两维为左上原点的归一化横纵坐标；第三维沿面部朝前方向，以相机画幅边长为单位 |
| `coordinates` | `normalized_top_left_anatomical_L_is_screen_right`。L/R 总以角色本人为准。所有 2D 坐标都是 `[u,v]`，有效区间 0–1。采集图为正方形 |
| `eyes.L`、`eyes.R` | 各自包含 `upper`、`lower`、`brow` 折线。每条都从画面左向右排列。上下眼缘在眼角会合，在虹膜上方/下方分离。左右分别测量 |
| 旧 `eyes.*.cover_upper`、`cover_lower` | 已弃用。旧 JSON 可以保留，报告提示这些值已被忽略。请用 `cleanup_polygon` 标清理边界 |
| `eyes.*.cleanup_polygon`、`clear_samples` | 清理区必填，抽查点可选。用有序多边形圈住眼角之外也需要清理的旧睫毛。在旧睫毛末梢标出抽查点，避开新闭合线和保护区。合成后检查这些点是否恢复为附近肤色 |
| `eyes.*.closed_ink.trace` | 当前制作流程每眼必填。点是正交图上的归一化绝对坐标，顺序固定为角色耳侧到鼻侧，角色 L 的 x 递减，R 的 x 递增。首尾包含完整画稿的外内端。程序用保形三次插值过每个点 |
| `closed_ink.half_width` | `[t,半宽/眼裂宽]` 序列。t 为从耳侧到鼻侧的横向比例，两端为 0 和 1。分别标记起笔、最厚段、收细段；第二列为零表示尖端 |
| `closed_ink.lashes` | 每束一项。`root`、`tip` 是同一耳到鼻横轴上的根尖位置，`rise` 是相对主弧的纵向偏移，以该眼睁眼地标包围盒高度为单位，向上为负。`breadth` 为根宽占完整主线跨度的比例。允许空列表 |
| `closed_ink.length`、`pin_from`、`thickness` | 完整稿横向跨度的保留率、从耳侧起的固定区起点、笔触纵向倍率。例：`length=0.94, pin_from=0.5` 把外端沿弧内收 6%，靠鼻半段固定。避免过度缩短令外段折返，脚本会检查映射单调性 |
| `closed_ink.trace_note`、`reviewed` | 分别写这只眼的判断依据、遮挡推定和对打样的修订。看过本眼打样后标为 true。旧版地标可通过 `python run_pipeline.py face-expressions study sheet` 添加空画稿 |
| `mouth.upper`、`lower`、`seam` | 上唇外缘、下唇外缘、闭口时的唇缝；同向递增。在嘴角会合，缝线位于上下外缘之间 |
| `anchors.nose_tip`、`chin` | 该角色实际鼻尖、下巴最低点的二维位置，用于检查脸的朝向、上下层次与特写取景 |
| `protected` | 可为空。每项填写 `name`、至少三个有序点的 `polygon` 和 `geometry`（`paint_only` 或 `freeze`）。`freeze` 支持可选对象列表 `objects`。覆线图以紫色表示贴图保护、红色表示几何固定、灰色表示用途待补。旧稿须为每项明确补填用途。 |
| `samples` | `skin_L`、`skin_R`、`lash_L`、`lash_R`、`skin_mouth`、`lip` 均为采样点数组。肤色分散取点，睫毛采实色，嘴唇采原唇线 |
| `colors` | 与 samples 同名的 8 位 sRGB 三元组。build 从本次 neutral 图重采样，最终运行记录在结果目录的 `face_landmarks.json` 中 |
| `review` | `method` 写检测器、视觉 Agent 或人工来源，`notes` 记录遮挡与判断依据，`front_confirmed`、`accepted` 存布尔值 |
| `proposal_score` | 原始候选的图像对称色差分数，是排序依据，不是概率 |

## 施工测绘表 · 角色可选覆盖

逐眼 `lid_smoothing_xy_enabled`、`lid_smoothing_z_enabled` 接受 JSON 布尔值，默认均为 `true`。两者按单眼 geometry、角色 rig_overrides、profile rig 的优先级解析。XY 控制眼睑切向平滑，Z 控制压平和 C2 深度位移。例：`"geometry": {"lid_smoothing_xy_enabled": false, "lid_smoothing_z_enabled": true}`。额外纵移仍由 `lid_drop_eye_height` 独立控制。改轴后完整 build，按制作 SOP 对照眉、眼、接缝和睫毛再交付。

三维闭眼先验使用 19 模型拟合的五个常数和五次 smootherstep 包络。正面标定图中以单眼眼宽 W 为长度单位；残差到眼裂边缘时，高度、一阶导和二阶导一起归零。下表参数按 `eyes.*.geometry`、角色 `rig_overrides`、profile 的 `rig` 顺序取值。所有值均为非负有限数，滤波半径必须大于零。

| 参数 | 默认值 | 几何含义 |
| --- | ---: | --- |
| `lid_apron_eye_width` | 0.06 | 外侧过渡带最大宽度 / W，随实测边界收窄 |
| `lid_stiffness_eye_width` | 0.08 | 薄板弯曲项的长度尺度 / W |
| `lid_prior_scale` | 1.0 | 五项眼睑残差的整体倍率 |
| `lid_clean_relief_eye_width` | 0.009 | 上沿皮肤锚点可接受的局部高频高度 / W |
| `lid_clean_depth_eye_width` | 0.05 | 上沿锚点与首次薄板解的最大允许距离 / W |
| `lash_filter_eye_width` | 0.065 | 测量睫毛高频浮雕的中值窗口半径 / W |
| `lash_detection_eye_width` | 0.02 | 判定雕刻睫毛的最小高度 / W；皮肤噪声会提高实测门槛 |


先按默认值打样。只有看见下表所列偏差时才补对应项，左右眼可分别处理。多边形和唇缘使用本次标定图的坐标。保留既有的必填清理区、肤色采样区、材质绑定和逐眼全闭画稿。

| 何时补测 | 字段与测法 | 缺省行为与复核 |
| --- | --- | --- |
| 全闭上沿泛白，或原眼影被带得过重 | 核对本眼 `cleanup_polygon` 是否圈住旧眼线、`brow` 下方是否有干净暖色，以及 `samples.lash_L/R` 是否取在睫毛实色。可在角色 profile 调 `style.upper_lid_tint_strength`（0–1，默认 1，0 只做边界修补） | 颜色来自各眼自己的底图。proof 看 `skin_sampling.ring_anchors`、`upper_strip_pixels`、`upper_tint_columns`。看 `skin_boundary.upper/lower` 的 G/B 中位偏差；`gates.warn_skin_boundary_delta_srgb8` 默认 4，单位是 8 位 sRGB 色阶 |
| 平面泪痣、雀斑、纹身随皮肤移动 | 在原有 `name`、`polygon` 上填 `"geometry": "paint_only"` | 图集保留原色，肤色采样与眼窝深度拟合剔除该多边形；眉、嘴和眼睑形变穿过该区域时连续 |
| 钉住发片、镜框或局部装饰 | 填 `"geometry": "freeze"`。独立对象再填 `"objects": ["Bangs"]`，名称以本次 `calibration.json.objects` 为准；省略时对所有参与对象生效 | 内部权重为零，外沿平滑过渡。对象选择仅影响三维形变。全局过渡宽度为 `rig.protected_feather_eye_width` × 双眼宽度中位数，默认系数 0.12；单眼 `fixed_regions` 使用该眼宽度 |
| 导入网格有 UV 缝或自定义硬法线拆点 | 一般沿用 `rig.lid_seam_tolerance_eye_width`，默认 0.00001。若需修改，测同一条缝两侧的三维端点误差，除以双眼宽度中位数，核对附近两层皮肤的间距 | 每个对象独立配对。只认端点距离达标、唯一反向的两条单面半边，几何面法线点积低于 −0.5 时拒配。多义段及未配对的开放边界锁住平滑，继续使用解析压平。最终 Blink 位移按组回写，保留原 UV 和顶点 |
| 灰模斜侧仍看得见旧睫毛凸起，或眼窝被压平 | `eyes.*.geometry.depth_regions` 填可信皮肤多边形数组。`deform_polygon` 圈出准许移动的范围，`fixed_regions` 圈住必须固定的眼角或局部边界 | 正面中性深度和外侧皮肤锚定薄板，`skin_regions` 提供干净皮肤参考；手填 `depth_regions` 时其中可见皮肤也固定为深度锚点。默认在清理区外以窄环过渡，按眉脊、颊部高点、脸侧法线转折和斜侧皮肤轮廓裁切。手填形变区时向内羽化。底稿上浅蓝、黄、粉三种轮廓分别表示手填深度区、形变区、固定区 |
| 几何移动过强或过弱 | `geometry.max_depth_eye_width`、`max_lateral_eye_width` 分别限制深度位移和切向平滑，以眼宽为单位。`edge_feather_eye_width` 量边缘过渡宽度。`lid_drop_eye_height` 量额外纵移，以眼高为单位，向下为正。`flatten_strength` 是深度拟合权重 0–1 | 深度上限默认按本眼中性浮雕和目标曲面实测。已有 profile 的数值上限及单眼覆盖仍是硬上限。其余内置默认依次为 0.0075、0.12、0.065、0.85。复核同机位无光照、侧光灰模和最终材质三图 |
| A、O 或 E 的开口或唇突与参考不符 | 仅为偏差音形填写 `mouth.poses.A/O/E.upper` 与 `lower`。两条线从画面左至右，各至少 3 点，首尾共用两嘴角。可选 `forward` 为从侧面量出的前移量除以中性嘴宽，朝脸前为正 | 默认沿用配置的张口、圆口和浅开拉宽。目标线同时驱动形态键与绘色。正面复核板叠标目标，原尺寸正面及相同斜侧的预览保存在 `previews/` |
| 角色露齿、舌形、口腔颜色或可见范围不同 | `mouth.interior.cavity/teeth/tongue` 各可填 `visible`、8 位 sRGB `color` 或标定图上的 `samples`。两种颜色来源选一种。可用 `outline` 沿实际开口画多边形，横轴为嘴角间比例，纵轴从上唇 0 到下唇 1。牙、舌也可只填 `band`，为从上、下缘分别量出的开口高度占比 | 缺省以本角色唇色、肤色、睫毛色推算三种颜色。`style.mouth_inner_paint` 中 `cavity_lash_mix`、`tongue_lip_value`、`tooth_white_mix` 控制默认配色，依次为 0.63、0.82、0.45。默认上齿带 0.13、舌带 0.35。填轮廓时由轮廓决定边界，`visible: false` 隐藏该层。报告逐层记录来源、实用颜色和边界 |
| 眉、皱眉或嘴角位移不合适 | 顶层 `rig_overrides` 只填下一表需要修的非负有限标量。用局部动作位移除以指定长度，不需描动作影响区 | 优先级为角色覆盖、当前 profile 的独立参数、旧 profile 兼容值。嘴角与眉毛仍使用本角色原有地标 |
| 中央虹膜被刘海遮挡 | 通常由程序选列。需要指定测量部位时，只在该眼填 `audit_x_range: [t0,t1]`，从画面左眼角到右眼角量出归一化位置，满足 `0 ≤ t0 < t1 ≤ 1` | 默认中央 [0.38, 0.64]，遮挡导致缺列时到 [0.15, 0.85] 的可见列取样。手填后严格限制在该区间，有效列不足则标记不可测。两眼可以不同 |

| `rig_overrides` 可用键 | 默认 | 量什么 |
| --- | ---: | --- |
| `brow_up_eye_height` | 0.22 | 抬眉高度 / 本眼高，兼容旧键 `brow_shift_eye_height` |
| `brow_in_eye_height` | 0.154 | 皱眉时内眉下移 / 本眼高；旧 profile 取旧抬眉系数 × 0.7 |
| `brow_in_x_eye_width` | 0.032 | 皱眉时内眉向鼻侧移动 / 本眼宽 |
| `frown_drop_mouth_width` | 0.065 | 压嘴角下移 / 中性嘴宽；旧 profile 沿用其微笑抬升系数 |
| `lip_wide_stretch` | 0.075 | E 嘴角外展 / 中性嘴宽；旧 profile 沿用其圆唇内收系数 |
| `lip_round_forward` | 0.013 | O 嘴唇前移 / 中性嘴宽 |

眨眼目标仍由 `style.upper_share=0.90`、`contact_down=0.61`、`closed_transition` 和每眼 `closed_ink.trace` 决定。无需填写中间帧；动画时间轴独立给左右眼滑杆打关键帧。查看 `paint_gate.json` 每眼的 `motion` 与 `mask_observation`，其中 `source` 为 `central_default`、`unoccluded_fallback` 或 `manual_x_range`，并记录区间和有效列数。中间帧上睑实测接受 85%–90%，按 0.1 个百分点判读。报告同时保留更高精度的 `upper_share_raw`，便于核对 8 位边缘覆盖的量化影响。默认全闭墨线目标为原眼裂自上而下 61%，用实际墨线中心复核；图集像素量化容差由 `gates.max_contact_error_tile_px` 控制，内置配置为半个像素。

## 手动测绘皮肤与材质

以 `neutral_face.png` 的原始正交坐标填写 `eyes.L`、`eyes.R` 和 `mouth`，三处各有自己的测量值。

| 字段 | 填写方法 |
| --- | --- |
| `cleanup_polygon` | 有序多边形，包含睁眼眼裂及需要去除的旧睫毛，或静止唇线及旧唇色。保留的痣、发片和眼镜另描到 `protected` |
| `skin_regions` | 干净皮肤多边形数组，每段独立画。眼上眉下浅色和眼下腮红分别取样，嘴上、下和嘴角按该角色实际分布取样。避开眼妆、唇线、发丝和硬阴影。程序在原始分辨率使用多边形内的可见不透明像素，排除清理区与保护区 |
| `cleanup_feather` | 在原图量出清理边缘向干净皮肤过渡的宽度，除以标定图边长。需要硬边时明确填写 0 |

眼部会在清理区外侧 1–4 个原图像素寻找额外锚点。自动取样排除保护区、透明及半透明像素，并依据本眼实测睫毛色、肤色拟合残差和局部细暗线筛选。上睑的暖色另从眉线与清理区上沿之间逐列取样，只补修补肤色仍缺少的暖调，保留原有明暗。暖色覆盖上眼皮走过的区域，在眼角和接缝前渐退。某列没有干净上方来源时，该列沿用修补肤色。肤色区仍须手绘，无需另绘眼影色带。

在 `materials` 下以原材质名为键。先读 `calibration.json.material_sockets` 的节点名称和插口标识，再沿该角色实际 Surface 连线确定绑定。每种材质填写以下三项。

- `layers` 列出该材质参与的绘色层，取值为 `BlinkL`、`BlinkR`、`Mouth`、`Round`。定制 A 或 E 时自动生成的 Wide 绘色沿用 Mouth 绑定。仅承载角膜效果的材质填空数组。多个材质可共用一层。
- `albedo_inputs` 列出皮肤底色的目标输入，每个端点写为 `{"node":"实际节点名","socket":"实际插口标识"}`。标准 BSDF 可选 Base Color，三渲二材质可选进入光照前的组输入。同一底色链路只选一次。只在材质树顶层绑定，组内的目标需先引出到组接口。采集用的 `--color-node` 单独决定底稿颜色来源。
- `eye_effects` 列出角膜反光、眼区分支或法线等需要随遮挡变化的目标输入。每项写入目标 `node`、`socket`，另选 `skin_source` 或 `covered_value`。前者指向该材质内皮肤分支的同类型输出，写法同端点。后者只用于标量，逐材质记录覆盖后在皮肤上观察到的值，包括确实应关闭的高光强度。确认材质无独立眼球效果时填空数组。保护区、原眼裂外部和半闭时仍露出的虹膜继续使用原输入。

独立头贴图可以在皮肤材质登记四个绘色层。若反光来自独立眼球或角膜，先确保该对象参与标定，在它自己的材质上登记眼球效果。眼球与皮肤位于同一张图的角色，可把材质分区因子登记为目标，把覆盖后的值或皮肤着色分支登记为对应来源。不要根据节点名推定分区含义。

迁移旧稿时，sheet 会提示用途缺失，proof 和 build 要求补齐每个保护项的 `geometry`。修改保护用途或接缝设置后须完整 build。

旧绘稿保留已有眼缘和墨线。用新版 sheet 补上空的测绘字段，依据该角色补绘后做 proof。首次迁移到新的材质装配方式需要完整 build。之后单眼改稿会同时核对和替换该眼使用的绘色图及遮挡图。

**采样顺序。** 先确认方向，锁定标定 ID，再描两眼与唇缝，最后添加保护多边形和颜色点。更换相机方向或改变裁切后，旧图上的点需要重新投影或重描。图像里确实看不到的轮廓，记录遮挡和估计范围；缺乏可信依据时退回中性底稿。

**验收输出。** 每次 build 会先生成工作目录下的 `review_overlay.png` 与 `landmark_gate.json`。左右眼出现交换、眼缘相交、唇缝穿出嘴唇、颜色点落在透明背景、清理区缺失或标定过期时，修正对应字段再运行。
