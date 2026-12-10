# Hello 3DNeko (`hello-3dneko`) · v0.2.1 · Created by GuanXuanCS

> **Independent Open-Source Project · Created & Maintained by [GuanXuanCS (@caishi490-pixel)](https://github.com/caishi490-pixel)**  
> **Official Site**: [helloneko.cn](https://helloneko.cn) ｜ **Contact / Hiring / Sponsorship**: `caishi490@gmail.com` ｜ **Attribution**: [`NOTICE`](NOTICE)
>
> - **Open to Work / 寻求工作与技术机会**：作者目前开放 **AI 3D 自动化管线、Blender / 几何算法工程、技术美术（TA / 3D Pipeline Engineer）、多 Agent & MCP 系统工程** 方向的全职岗位、技术顾问与定制合作机会，欢迎 HR、团队负责人与技术伙伴直接邮件联系。
> - **关注度、商业合作与厂商集成**：核心离线 3D 工具链面向创作者与开发者免费开源，但**本项目不是商业平台的免费广告位**。若商业 3D / AI 厂商希望合作官方推荐集成、联合案例署名曝光、赞助（Sponsor）或企业定制，请先邮件联系作者沟通（详见 [商业厂商集成政策](CONTRIBUTING.md#commercial-vendor--api-integration-policy--商业厂商与付费-api-集成政策)）。
> - **社区共建与快速导航**：如果这个项目帮到了你，欢迎点一颗 **Star** 支持作者持续维护！  
>   👉 **[官网 (helloneko.cn)](https://helloneko.cn)** ｜ **[贡献指南与厂商政策 (CONTRIBUTING.md)](CONTRIBUTING.md)** ｜ **[社区可认领 PR 任务清单 (COMMUNITY_TASKS.md)](COMMUNITY_TASKS.md)** ｜ **[125 项图形学与 AI 3D 术语表](docs/GRAPHICS_AND_3D_GLOSSARY.md)**

> **2026-12-08 · v0.2.1 更新亮点与社区致谢**：
> - **9 大已打通能力全部升级为「Skill 驱动修复节点」**：在 Studio 节点画布中点击 **`+ 能力节点 (Skill)`** 即可一键拖入并自动连线 **资产分诊 (`S-TRI`)、闭环四边面重拓扑 (`S-RET`)、视觉假腿袋外科切除 (`S-CUL`)、UV 烘焙与重叠清零 (`S-UVB`)、UV 高清重绘反投 (`S-RTX`)、二次元头发重建 (`S-HAR`)、服装绑定与多层审计 (`S-CLT`)、硬表面 GRE 精修 (`S-GRE`)、SpringBone 物理骨 & GLB 审计 (`S-VRM`)**；支持在画布内直接预览对应 `SKILL.md` / `references/*.md` 原文，并一键派发给选定模型（Claude Code / Codex / Gemini / 自定义 Agent / MCP）先读 Skill 再按 SOP 修复模型；同步新增 `studio_list_skill_nodes` 与 `studio_read_skill_node`（共 **19 个 MCP JSON-RPC 2.0 工具**）。
> - **多厂商 AI 3D 建模 API + 本机 BYOK 密钥库**：原生内置 **5 大纯标准库 BYOK 3D 建模通道**——**腾讯混元 3D (`hunyuan3d`，TC3-HMAC-SHA256 签名，Pro/Rapid)**、**Tripo3D OpenAPI v3 (`tripo3d`)**、**Meshy OpenAPI v2 (`meshy`)**、**Hyper3D Rodin CLI (`rodin_cli`)** 与 **自建/开放 HTTP 3D (`generic_http`)**，支持在 Studio 界面直接填写并仅保存在本机工作区 `.studio_secrets.json`（脱敏显示、绝不回显明文、绝不入库）。
> - **社区重大共建与致谢**：
>   - 特别感谢 **`@Lynays`** 贡献 **PR #27**（将 Studio 彻底重构为 1:1 模块化零构建 `frontend/` 架构并修复多项样式/状态缺陷）与 **PR #29**（五幕电影级 `Hello Neko` 开屏动画、离线 OFL Orbitron 字体与自定义猫铃铛音效）！
>   - 特别感谢 **`@Cyrene-zhi`** 贡献 **PR #28**（完成社区 Task-01 / Closes #5：自定义管线阶段创建、重命名编辑、空阶段安全删除与并发锁加固）！
>   - 同样感谢一路共建的社区伙伴 **`@stoneforcolor-netizen`**（PR #22–#26）与 **`@sanda-tt`**（PR #2/#3/#20）！
>
> **v0.2.0 基础底座**：
> - **Hello 3DNeko Studio 全生命周期节点化工作台（`python run_pipeline.py studio --open`）**：默认首屏交互式节点画布（`N1`–`N6` 自由拖拽、滚轮缩放平移、端口自由连线、「经典 3 步 / 全流程 5 步」切换、零构建离线可用、中英双语 + 深浅双主题）、内置 **2D 三视图制造工坊** 与 **125 项图形学及 AI 3D 术语知识库（快捷键 `K`）**。

**确定性 3D 质检自愈闭环引擎 + 供外部多模态 Agent（Antigravity / Codex / Claude Code）编排的跨品类 3D 角色、服装、头发与硬表面几何开源工具链**。通过跨进程无头 Blender 调度与可选 MIT/GPL 隔离外核，将 **逐件全息体检与能力探测 (`triage`)**、**多件配额分摊与闭环自动重拓扑 (`retopo`)**、**共享图集自主 UV 与 PBR/AO 烘焙 (`uv-bake` / `pack-glb`)**、**多视角高清贴图安全反投 (`uv-hd-retex`)**、**二次元头发工艺与控制点四边面重构 (`hair-craft` / `hair-rebuild`)**、**确定性几何平面/多平面关系/特征保护去噪与独立 QA 回滚 (`gre` P0–P5)**、**服装拟合与谐波权重修复 (`cloth-rig`)**、**视觉标红预览智能删面 (`visual-cull` / `surgeon`)** 与 **标签化跨任务经验回读 (`knowledge_recall`)** 串联为可审计、可回滚、可复现的工程底座。

> [!IMPORTANT]
> **关于架构定位与开源范围声明（务实说明）**
>
> 1. **确定性闭环 + 外部多模态 Agent 分工**：仓内闭环脚本（`retopo` / `uv-bake` / `cloth-rig`）采用**确定性几何检测 + 跨任务历史经验回读（`knowledge_recall.py` 读取 `learned_recipes.jsonl` / `failure_lessons.jsonl`）**驱动策略排序与失败回滚，本地运行零隐式 LLM 费用；视觉看图审阅与新算法迭代由外部多模态 Agent 负责。
> 2. **费用与零成本白嫖说明（防扫兴必读）**：
>    - **全套核心 3D 闭环能力 100% 免费离线运行**：`retopo`（重拓扑）、`uv-bake`（自主 UV 与烘焙）、`cloth-rig`（服装拟合与绑骨）、`visual-cull` / `surgeon`（视觉外科修模工作台）以及 `dojo`（双科 Agent 练手场）**全部仅需本地 Python + Blender，不花一分钱、不需要任何 API Key**。你可以直接用自己手里的 `.glb`/`.blend`、免费开源模型（如 Tripo / Hunyuan3D 等任意渠道导出）或仓内自带练手考题直接跑。
>    - **Hyper3D Rodin API Key 为可选付费项（需官方订阅）**：只有在使用可选的 `Stage 2` 商业 3D 生成命令（`@hyper3d/cli` / Hyper3D API）时，才需要向 Hyper3D 官方**付费订阅**获取 API Key；不想花钱完全可以跳过 `Stage 2`，不影响本仓库所有核心几何、拓扑、UV 与修模功能！
>    - **Codex CLI 也完全非必需（无需同时订阅多个 AI！）**：`init` 默认已设为 `--codex-mode manual`——**不需要订阅 Codex**，直接用你手头单个 Agent（例如反重力 Antigravity 自带生图模型）、本地 ComfyUI 或自己画好/生好 2D 图放进目录即可无缝衔接后续 3D 流程！
> 3. **当前开源范围**：已完整开源至 **逐件全息体检与能力探测 (`triage`)**、**多部件预算分摊、逐壳覆盖与分离间隙门禁、短路径沙盒与双交换契约 (`retopo`)**、**共享图集按通道烘焙、四项法线诊断与零切线修补 (`uv-bake` / `pack-glb`)**、**可选 MIT `AutoRemesher` 适配器与 GPL 隔离 `PyMeshLab` Worker (`gpl_workers/pymeshlab_worker.py`)**、**多视角高清贴图反投 (`uv-hd-retex` + `--region-profile`)**、**二次元头发工艺与发束控制点四边面重构 (`hair-craft` / `hair-rebuild`)**、**确定性几何精修、特征保护去噪与批跑审核 (`gre` P0–P5)**、**服装拟合与谐波权重 (`cloth-rig`)**、**视觉外科修模工作台 (`visual-cull` / `surgeon`)**、**双科练手场 (`dojo`)**、**标签化跨任务经验回读 (`knowledge_recall.py`)** 与 **自适应 `Skill v2.1`**。
> 4. **后续演进方向**：更高阶的 AI 贴图高清化多视角反投、整套角色多部件装配、表情 BlendShape 与游戏引擎直出等大头能力仍在持续研发中。

---

## 快速开始

准备 Python 3.10+ 和 Blender 4.x 或 5.x，然后在仓库根目录运行：

```shell
python -m pip install -e .
python run_pipeline.py studio --open
```

Blender 不在 `PATH` 时，见 [路径设置和离线测试](docs/CLI_REFERENCE.md#环境安装与离线测试)。角色、发束、布料、GRE 和 MCP 的用法见 [CLI 命令参考](docs/CLI_REFERENCE.md)；图形学与 AI 3D 术语速查见 [125 项术语总表](docs/GRAPHICS_AND_3D_GLOSSARY.md)；让 Agent 接手前，先给它 [协作规则](AGENTS.md) 和 [管线 Skill](skills/hello-3dneko-pipeline/SKILL.md)。

`gre/` 是与角色管线并列的独立硬表面精修子包，批跑入口为 `python -m gre.pipeline`。各阶段的用法见 [GRE 使用说明](gre/README.md)。

---

## 效果展示（纯原创成果与闭环重拓扑/UV 预览）

> 以下展示图来自项目发起人的原创设计和管线实测。所用自主 UV 与烘焙流程已包含在公开代码中。

### 1. 2D 三视图 / 刀版拆分与 3D 分件及动作验收

| 2D `40°` A-Pose 三视图 | 2D 服饰模块化刀版拆分 | 3D BANG 部件拆分 |
| :---: | :---: | :---: |
| ![2D Turnaround](assets/showcase/01_2D_Character_Turnaround_Apose.png) | ![2D Breakdown](assets/showcase/02_2D_Outfit_Breakdown_Sheet.png) | ![3D BANG](assets/showcase/03_3D_BANG_Exploded_Parts.png) |

| 3D 高精分件检查 | 全角色四视角与特写验收 | 多姿态动作验收 |
| :---: | :---: | :---: |
| ![3D HighPoly Parts](assets/showcase/04_3D_Parts_HighPoly_QC.png) | ![3D Four View](assets/showcase/05_3D_Character_Four_View_QC.png) | ![3D Action Poses](assets/showcase/06_3D_Character_Action_Pose_QC.png) |

### 2. 高难配饰与多层百褶裙闭环重拓扑（约 500k 面 → 15k–17k 四边面）

| 束腰 · 烘焙正面 | 束腰 · 四边面线框（正面） | 束腰 · 四边面线框（3/4 视角） | 束腰 · UV 排布图 |
| :---: | :---: | :---: | :---: |
| ![Corset Shaded](assets/showcase/07_Corset_Retopo_UV_Shaded_Front.png) | ![Corset Wire Front](assets/showcase/09_Corset_Quad_Wireframe_Front.png) | ![Corset Wire 3/4](assets/showcase/10_Corset_Quad_Wireframe_34.png) | ![Corset UV](assets/showcase/11_Corset_UV_Layout.png) |

| 多层交领内裙 · 烘焙正面 | 多层交领内裙 · 四边面线框（正面） | 多层交领内裙 · 四边面线框（3/4 视角） | 多层交领内裙 · UV 排布图 |
| :---: | :---: | :---: | :---: |
| ![Dress Shaded](assets/showcase/12_Dress_Pleated_Retopo_UV_Shaded_Front.png) | ![Dress Wire Front](assets/showcase/14_Dress_Pleated_Quad_Wireframe_Front.png) | ![Dress Wire 3/4](assets/showcase/15_Dress_Pleated_Quad_Wireframe_34.png) | ![Dress UV](assets/showcase/16_Dress_Pleated_UV_Layout.png) |

> 补充 3/4 视角材质渲染：[束腰 3/4 视角渲染](assets/showcase/08_Corset_Retopo_UV_Shaded_34.png) · [多层交领内裙 3/4 视角渲染](assets/showcase/13_Dress_Pleated_Retopo_UV_Shaded_34.png)

### 3. 多视角高清贴图安全反投（`uv-hd-retex` · 保留原 99.9% 四边面低模，4K 重绘反投前后对比）

> 通过固定机位柔光拍摄 → 锁轮廓透明重绘 → 法线角度与视线遮挡安全像素反投 + 原高模死角补齐 + 16 px 扩边烘焙，在不改动原四边面网格的前提下，将模糊贴图升级为高清织物布纹、清晰金饰包边与丝缕分明的流苏细节。

![Corset UV HD Retexture Before After](assets/showcase/17_Corset_UV_HD_Retexture_Before_After.png)

### 4. 确定性几何平面与多平面关系精修（`gre` P0–P3 · 独立 QA 九项门禁 + SHA-256 快照回滚）

> 面向 AI 生成或扫描硬表面资产的局部曲面波浪与倾斜偏差，在不改动拓扑、UV 与材质哈希的前提下，通过稳定 `gre_vid` / `gre_fid` 指纹、面积加权 SVD + 锁定边缘锚定（P1）、九项独立几何/UV/碰撞门禁与原生快照回滚（P2），以及多平面族平行/垂直/有符号间距联合 LM 求解（P3），实现零保护区漂移的确定性几何修复（详见 [gre/README.md](gre/README.md)）。

![GRE P1 P2 Table Plane Repair Showcase](assets/showcase/18_GRE_P1_P2_Table_Plane_Repair_Showcase.png)

![GRE P3 Cabinet MultiPlane Relations Showcase](assets/showcase/19_GRE_P3_Cabinet_MultiPlane_Relations_Showcase.png)

---

## 开源功能范围与实测状态

| 模块 / 能力 | CLI 命令 | 当前开源与验证状态 |
| :--- | :--- | :--- |
| **Hello 3DNeko Studio 全生命周期节点化工作台与 MCP Hub** | `studio` / `studio-mcp` | **已开源 · 已实机验证**（1:1 模块化零构建 `frontend/`、零外链 CDN、五幕电影级开屏与离线字体音效；含可拖拽/自由连线节点画布、**9 大 Skill 驱动修复能力节点**（内置阅读 `SKILL.md` 原文并派发模型按 SOP 修复）、**5 大原生 AI 3D 厂商 + 本机 BYOK 密钥库**、2D 三视图上传直切与体检、自定义阶段增删改、统一任务进度与 MCP 实时监控 + Dispatch Hold、125 项术语知识库、**19 个 MCP JSON-RPC 2.0 工具**、BYOA 与中英双语/深浅双主题） |
| **Studio Skill 驱动修复能力节点库** | `N/A`（画布 `+ 能力节点 (Skill)` / `/api/skills`） | **已开源 · 已实机验证**（9 大能力：`S-TRI` 资产分诊、`S-RET` 闭环重拓扑、`S-CUL` 视觉外科切除、`S-UVB` UV 烘焙重叠清零、`S-RTX` UV 高清重绘反投、`S-HAR` 二次元头发重建、`S-CLT` 服装绑定与多层审计、`S-GRE` 硬表面精修、`S-VRM` SpringBone 物理骨 & GLB 审计；支持一键铺全套修复链、在线读 Skill 原文并直接派发给选定模型执行） |
| **项目初始化、密钥熔断守护、逐件体检与 UV 审计** | `init` / `status` / `triage` / `inspect-uv` | **已开源 · 已实机验证**（含 `guards.py` 熔断锁、`asset_triage.py` 逐件体征与 `available_backends` 实时探测） |
| **闭环重拓扑、多件配额分摊与防丢壳/间隙门禁** | `python run_pipeline.py retopo` | **已开源 · 已实机验证**（短路径沙盒 + 预焊接交换契约 + 小件保形兜底 + `gap_coverage_validator.py` 逐壳局部覆盖/分离间隙射线门禁；可选对接 MIT `AutoRemesher` 与 GPL 隔离 `PyMeshLab` Worker） |
| **自主 UV 展开、交换图集修补、烘焙与 GLB 零切线修补** | `uv-bake` / `pack-glb` | **已开源 · 已实机验证**（Smart/Hybrid/Conformal 切缝、多件共享图集按通道烘焙、`--repair-uv-exchange` 保贴图零重叠修补、四项拆分法线诊断、`OPTIX->CUDA->HIP->ONEAPI->CPU` 自动回退与 `pack-glb` 二进制零切线修复） |
| **GLB 弹簧骨注入与检查** | `pack-spring-bone` | **已开源**（注入或只读检查 VRMC_springBone 1.0 链条与碰撞体；纯 Python，无需 Blender。用 `python run_pipeline.py pack-spring-bone --help` 查看参数） |
| **多视角高清贴图安全反投（保留原低模）** | `python -B run_pipeline.py uv-hd-retex` | **已开源 · 已实机验证**（支持 `--region-profile` 配置化区域权重模板、新 UV 零重叠重展 + 固定机位柔光拍摄 + 遮挡安全反投 + 16px 扩边 4K 烘焙） |
| **二次元 3D 头发工艺与发束四边面重构** | `hair-craft` / `hair-rebuild` | **已开源 · 已实机验证**（6 维头发质检、竖条 UV、三层 8 点弯月拱形发片重构、Smooth Cage 蛋壳法线转移与 1024×2048 双天使光环贴图） |
| **确定性几何精修、特征保护去噪与批跑审核（`gre` P0–P5）** | `gre/cli.py` / `qa_cli.py` / `p3_cli.py` / `p4_cli.py` / `gre.pipeline` | **已开源 · 已实机验证**（P1/P2 平面精修与九项硬门禁回滚、P3 多平面关系联合求解偏差 `<= 0.005°` 且零漂移、P4 特征保护双边去噪、P5 批跑与人工审核流） |
| **服装拟合、谐波权重求解、极限压测与多层穿透审计** | `cloth-rig` / `cloth-audit` | **已开源 · 已实机验证**（拉普拉斯谐波场 + Lipschitz 梯度松弛 + 5 点跨膜弦细分 + `cloth-audit` 多层 BVH 穿模量化审计） |
| **视觉点选删面、外科直切与状态化修模工作台** | `visual-cull` / `surgeon` | **已开源 · 已实机验证**（10×10 网格 Face-ID 射线 + 亚像素清扫 + `bisect_plane` 笔直外科直切 + 三联图白模红警内壁/暗底线框 + 快照 `undo`） |
| **双科 Agent 练手场与自动阅卷器** | `python run_pipeline.py dojo` | **已开源 · 双科 `100/100` 通关验证**（`--exam surgery` 外科删面 + `--exam retopo_500k` 高模四边面重拓扑，纯程序化 0 版权依赖） |
| **数据驱动面部表情系统（眨眼/眉嘴/A-O-E）** | `python run_pipeline.py face-expressions` | **已开源 · 已实机验证**（`prepare -> study -> build -> patch-eyes`；主进程 8×8=64 格 RGBA 绘色与眼睑遮挡图集 + 外圈肤色锚定与上睑暖色传递 + 中性薄板去睫毛与 19 模型 C2 五次光滑穹顶先验；Blender 独立子进程虚拟焊合装配 12 个形态键与可选 `LashFlatten` + 眉/颊/颞/±29° 剪影/睫毛残高/虚焊裂隙全自动验收） |
| **跨任务经验回读与 7 项实验账本** | `knowledge_recall.py` / `experiments` | **已开源 · 读写闭环验证**（启动时回读 `learned_recipes.jsonl` 与 `failure_lessons.jsonl` 动态重排策略先验） |
| **Stage 0~5 端到端角色编排骨架** | `python run_pipeline.py run --dry-run` | **已开源 · 仅完成 Dry-Run 离线烟测**（各核心 3D 子闭环已真机跑通；全自动串联付费外部 CLI 需用户按 BYOK 自配） |
| **后续大头演进（全角色装配、深度物理骨骼与引擎直出）** | *(后续路线图)* | **持续研发中** |

---

## 已验证本地参考环境配置（作者实机清单）

以下为项目发起人本机完整跑通 `retopo`、`uv-bake`、`cloth-rig`、`smart_face_culler`、`studio` 与全部 **105 项离线单元测试**（GitHub Actions Python 3.10 / 3.12 CI 同步守护）的实际软件环境（均无第三方闭源 Blender 插件依赖）：

| 类别 | 组件 / 型号 | 实测版本 | 说明 |
| :--- | :--- | :--- | :--- |
| **系统与显卡** | Windows 11 + `NVIDIA GeForce RTX 5070 Ti` | `10.0.26200` | Cycles 烘焙与质检渲染自动优先使用 `OPTIX` GPU；无独显环境会自动降级为 `CPU` |
| **3D 引擎** | **Blender**（官方原生版） | `5.1.1` | 内置 Python `3.13.9` 与 `numpy 2.3.4`；脚本仅依赖原生 `bpy` / `bmesh` / `mathutils` / Cycles，**无需安装任何外部 Blender 插件** |
| **宿主 Python** | **Python**（主控 CLI 与编排层） | `3.14.7`（兼容 `>= 3.10`） | 极简依赖：`Pillow 12.3.0`、`requests 2.34.2`（`pip install -e .` 即可） |
| **Node.js 运行时** | **Node.js**（仅外部 CLI 需要） | `v24.19.0` | 用于安装和运行可选的 npm 全局命令行工具 |
| **可选 3D 生成 CLI** | **Hyper3D Rodin CLI** (`@hyper3d/cli`) | `0.4.1` (`hyper3d`) | **⚠️ 需官方付费订阅获取 API Key**（仅可选 `Stage 2` 云端生模需要；不想花钱可跳过，使用任意本地/免费 `.glb` 跑 `retopo` / `uv-bake` / `cloth-rig` / `surgeon` / `dojo` 完全免费离线！） |
| **可选协同 CLI** | **Codex CLI** (`@openai/codex`) | `0.161.0` (`codex-cli`) | **完全非必需**（`init` 默认 `--codex-mode manual`；只用反重力自带生图模型或自己生图后放进目录即可，无需额外订阅 Codex） |
| **可选生图后端** | **ComfyUI / ComfyUI Cloud API** | `https://cloud.comfy.org` | 可选 2D 设定图/贴图重绘后端（通过 `X-API-Key` 或本地 ComfyUI 服务接入） |

> **最小运行门槛**：如果你只使用核心 3D 闭环能力（`retopo`、`uv-bake`、`cloth-rig`、`smart_face_culler`、`experiments`），本机只需要安装 **Python `>= 3.10`（含 `Pillow`、`requests`） + Blender `4.x/5.x`** 即可 100% 离线运行，无需任何 Node.js 或付费 API 账号。

可选的 UV 重叠裁剪和服装谐波加速库位于 Blender worker 内。Windows 在仓库根目录执行：

```powershell
New-Item -ItemType Directory -Force blender_scripts/build | Out-Null
rustc --crate-type cdylib -O blender_scripts/hotloop_kernels.rs -o blender_scripts/build/hotloop_kernels.dll
```

Linux 和 macOS 将同一编译命令的输出文件分别设为 `blender_scripts/build/libhotloop_kernels.so` 和 `blender_scripts/build/libhotloop_kernels.dylib`。使用与 Blender 一致的 CPU 架构。Blender worker 在首次使用时加载该库，缺少库时使用内置的 NumPy 裁剪与 Python 谐波求解。

### 作者的多 Agent 协同与 MCP 工具栈（可选外挂）

本项目的研发与日常生产并非单一脚本裸跑，而是由 **多模态 AI Agent + 一组本地 MCP Server** 协同完成的（**主仓库代码与以下外挂完全解耦、零强依赖**，社区用户可按需挑选同生态工具自行组装）：

| 角色 / 工具 | 实际使用的软件 / MCP | 在工作流中的作用 |
| :--- | :--- | :--- |
| **主控多模态 Agent** | **Google Antigravity**（配 `browser` / `research` / `image-generator` 子代理） | 负责整体架构规划、手写 Blender 几何/权重算法、**直接看图验收渲染图与线框图**、发现穿模/细飘带断碎并迭代修复 |
| **并行协同 Agent** | **OpenAI Codex CLI** (`codex-cli`) | 负责并行开发独立子模块（如贴图高清重绘与多视角反投）、执行独立代码任务与审查 |
| **跨 Agent 协同桥** | **本地 Bridge MCP**（`codex-bridge` 等） | 打通主控 Agent 与本地 Codex 之间的受控任务委派与结果回传（内置零自动重试与熔断规则） |
| **长期记忆 MCP** | **Basic Memory MCP**（本地 Markdown 知识库检索） | 提供跨会话的语义/全文记忆检索（`bm_search` / `bm_read` / `bm_write`），用于持久记录审美偏好、踩坑教训与项目决策；*注：公开仓本体不内置也不强绑定外部记忆服务端，仓内自带独立轻量化 JSONL + `knowledge_recall.py`* |
| **Blender 实时 MCP** | **Blender MCP** | 用于交互式探查场景信息、快速预览与调试；正式大批量重拓扑、烘焙与动作压测仍通过无头 `blender -b` 子进程隔离执行以确保稳定可复现 |
| **上下文压缩 MCP** | **Context-Mode MCP** | 对长日志、代码库与技术文档做本地索引与按需检索，减少长工程会话的上下文膨胀 |
| **其他按需辅助 MCP** | **Chrome DevTools MCP** / **Adobe Illustrator MCP** | 按需用于前端/网页调试或 2D 矢量素材辅助 |
| **领域规范 Skill** | 仓内内置 [hello-3dneko-pipeline Skill](skills/hello-3dneko-pipeline/SKILL.md) | 沉淀了角色比例蓝图、Blender/Rodin 常见陷阱、贴图优化与 6 维重拓扑配方，任意支持 Skill 的 Agent 加载后即可直接按规范干活 |

---

## BYOK（用户自配 Key）与本机密钥库说明

Hello 3DNeko 开源版严格采用 **100% BYOK（Bring Your Own Key）** 模式：本仓不托管、不代充、也不转售任何付费 AI 服务账号，所有 API 请求均由用户在本地直接配置并调用，`guards.py` 会持久化 `generation_id` / `external_id` 并在连续失败时自动熔断以保护用户余额。

- **Studio 网页端内置本机密钥库（推荐）**：在 `N3 AI 3D 建模控制台` 点击 **「配置密钥」**（或在 `N2 2D 三视图制造工坊` 切换至 `BYOK 图像 API`）即可直接填入 **腾讯混元 3D (`SecretId`/`SecretKey`)、Tripo3D (`TRIPO3D_API_KEY`)、Meshy (`MESHY_API_KEY`)、Hyper3D Rodin CLI、自建 HTTP 3D 或 OpenAI 兼容图像 API** 凭证；密钥仅保存在当前本机工作区 `.studio_secrets.json`（已被 `.gitignore` 忽略、POSIX `0600` 权限、接口仅返回脱敏尾号，绝不回显明文、绝不上传）。
- **环境变量配置**：亦可参考根目录 [.env.example](.env.example) 通过本机环境变量配置，供命令行无头批跑使用。

> **小贴士（有羊毛呢）**：部分第三方 3D / 生图服务曾为新用户提供过约 **1 美元体验一个月 / 30 个积分** 的入门体验活动，非常适合独立开发者与学生低成本试跑首批模型；具体价格、积分额度与使用条款请以各第三方官网实时活动页为准，请勿批量注册小号以免触发风控。

---

## 许可边界、强制署名与商业厂商规范

本项目采用**双许可跨进程解耦架构**，保障社区自由使用与下游合规开发，同时明确原作者署名与商业集成边界：

- **主编排器、CLI、模块化离线前端、纯数学精修核心、安全熔断与测试 (`run_pipeline.py`, `pipeline/`, `frontend/`, `gre/` 纯数学核, `workflows/`, `templates/`, `tests/`)**：采用 **Apache License 2.0**（详见根目录 [`LICENSE`](LICENSE) 与 [`NOTICE`](NOTICE)；`frontend/fonts/orbitron-600.woff2` 遵循随附的 SIL OFL 1.1 协议 [frontend/fonts/OFL.txt](frontend/fonts/OFL.txt)）。主协调层与 `gre/` 纯数学核心**严禁导入 `bpy` / `bmesh` / `mathutils` / `pymeshlab` / `curiomesh`**（由 `test_pipeline_smoke.py` 递归 AST 扫描门禁强制守护）。
- **强制署名与下游衍生合规 (`NOTICE`)**：依据 **Apache License 2.0 第 4(d) 条**，任何企业、组织或个人在 Fork 分发、二次封装、商业产品集成或衍生项目中，**必须保留根目录 [`NOTICE`](NOTICE) 文件中的原作者署名（GuanXuanCS / `@caishi490-pixel`）及上游仓库/官网出处**，不得隐匿原作者身份或暗示原作者背书。
- **商业厂商集成与推广边界**：欢迎独立开发者与社区提交中立技术 PR；**不接受商业 API 厂商或自动化 Bot 未经沟通提交的导流式/推广型 PR**。如需官方推荐位、联合署名曝光、赞助（Sponsor）或定制接入，请阅读 [CONTRIBUTING.md](CONTRIBUTING.md#commercial-vendor--api-integration-policy--商业厂商与付费-api-集成政策) 并直接邮件联系 `caishi490@gmail.com`。
- **Blender 与 PyMeshLab 隔离执行工人面 (`blender_scripts/`, `gpl_workers/`, `gre/blender_io.py`, `gre/pipeline_worker.py`, `gre/*_cli.py`)**：遵循 **GNU GPL-3.0-or-later**（详见 [blender_scripts/LICENSE-GPL-3.0-NOTICE.md](blender_scripts/LICENSE-GPL-3.0-NOTICE.md) 与 [gpl_workers/README.md](gpl_workers/README.md)），由外部主进程通过 `subprocess` 与短路径 JSON/OBJ/GLB 标准文件隔离调用。
- **可选 MIT 外核适配器 (`pipeline/retopo_backends.py`)**：支持按需探测并调用独立 MIT 协议 CLI（如 `AutoRemesher`）。
- **零 AGPL 记忆组件绑定**：本仓不依赖也不包含任何 `AGPL` 协议外部记忆服务端；本地经验记录采用独立轻量化 JSONL 账本结构。

---

## Creator, Collaboration & Contributors / 原创作者、求职合作与社区致谢

Hello 3DNeko is created and maintained by **GuanXuanCS** (`@caishi490-pixel`) through independent engineering and open-source community collaboration.

- **Creator & Maintainer / 原创作者与主维护者**: **GuanXuanCS** ([`@caishi490-pixel`](https://github.com/caishi490-pixel))
  - **Official Website**: [https://helloneko.cn](https://helloneko.cn)
  - **Hiring / Sponsorship / Commercial & Vendor Inquiries**: `caishi490@gmail.com`
  - **Focus Areas / 寻求机会方向**: AI 3D Pipeline Engineering, Blender / Geometry Automation, Technical Artist (TA), Multi-Agent & MCP Systems
- **Community Contributors / 社区贡献者（诚挚致谢）**:
  - **[@Lynays](https://github.com/Lynays)** — [PR #21](https://github.com/caishi490-pixel/hello-3dneko/pull/21)（Studio MCP 工具集与工单生命周期扩展）、[PR #27](https://github.com/caishi490-pixel/hello-3dneko/pull/27)（1:1 模块化零构建 `frontend/` 前端架构彻底重构）、[PR #29](https://github.com/caishi490-pixel/hello-3dneko/pull/29)（五幕电影级 `Hello Neko` 开屏动画、离线 OFL Orbitron 字体与自定义猫铃铛音效）
  - **[@Cyrene-zhi](https://github.com/Cyrene-zhi)** — [PR #28](https://github.com/caishi490-pixel/hello-3dneko/pull/28)（Closes #5 / Task-01：自定义管线阶段创建、重命名编辑、空阶段安全删除与并发锁加固）
  - **[@stoneforcolor-netizen](https://github.com/stoneforcolor-netizen)** — [PR #22](https://github.com/caishi490-pixel/hello-3dneko/pull/22)–[PR #26](https://github.com/caishi490-pixel/hello-3dneko/pull/26)（Python 3.10/3.12 离线 CI、`uv-bake --repair-uv-exchange` 与 `cloth-audit` 接入、`studio_server` 模块拆分与文档精简）
  - **[@sanda-tt](https://github.com/sanda-tt)** — [PR #2](https://github.com/caishi490-pixel/hello-3dneko/pull/2)、[PR #3](https://github.com/caishi490-pixel/hello-3dneko/pull/3)、[PR #20](https://github.com/caishi490-pixel/hello-3dneko/pull/20)（Blender 快速启动文档、网格质检性能优化、Linux 无头 Blender CPU 预览与 CLI 解析修复）
  - 欢迎更多开发者来 [COMMUNITY_TASKS.md](COMMUNITY_TASKS.md) 认领任务、一起共建！
- **AI Engineering Co-Authors**:
  - **Google Gemini / Antigravity** (`gemini-code-assist[bot]`) — architecture orchestration, Studio workbench, visual QA & Blender geometry scripting
  - **OpenAI Codex** (`chatgpt-codex-connector[bot]`) — parallel module engineering, UV/retopology & cloth-rigging iterations
  - **Anthropic Claude** (`claude`) — code review, edge-case hardening & documentation refinement
