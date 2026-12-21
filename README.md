# Hello 3DNeko (`hello-3dneko`) · v0.41

> [HelloNeko V0.41 · Windows x64](https://github.com/caishi490-pixel/hello-3dneko/releases/download/v0.41/HelloNeko-V0.41-Windows-x64.exe) · Windows 10/11 x64 免安装在线版，下载后双击运行。内含本地创作记忆、可折叠侧栏、GLB 预览、在线社区账号与好友私聊服务（加密连接 api.helloneko.cn）。


<p align="center">
  🌐 <b>简体中文</b> ｜ <a href="README.en.md">English</a> ｜ <a href="README.ko.md">한국어</a>
</p>

<a name="qq-group"></a>

<div align="center">
  <img src="assets/community/qq_group_436039778.svg" alt="Hello 3DNeko QQ 交流群 436039778" width="540" />
  <p><b>🐾 Hello 3DNeko 社区 QQ 交流群：<code>436039778</code></b> · 欢迎一起折腾 AI 3D、Blender 几何工程、Shader 着色与多 Agent 记忆工作台</p>
</div>

> **Independent Open-Source Project · Created & Maintained by [GuanXuanCS (@caishi490-pixel)](https://github.com/caishi490-pixel)**  
> **Official Site**: [helloneko.cn](https://helloneko.cn) ｜ **QQ 交流群**: [`436039778`](#qq-group) ｜ **Hiring / Sponsorship / Contact**: `caishi490@gmail.com` ｜ **Attribution**: [`NOTICE`](NOTICE)

## HelloNeko，与你一同成长的 3D 创作伙伴

当人工智能已经能够生成模型、编写代码、操作 Blender，甚至独立完成部分建模工作时，我们究竟还需要一套怎样的创作工具？

我们的答案，是 **HelloNeko**。

我们希望，每一位创作者都能拥有一个熟悉自己、理解自己，并且能够随着一次次创作不断成长的 Agent 工作台。

[试用 v0.4 记忆沙盒](neko_sandbox/README.md) · [了解当前版本](#current-version) · [快速启动](#quick-start) · [查看实机作品](docs/SHOWCASE_V03.md)

> **v0.4.0 · 记忆沙盒**　从仓库根目录运行 `python -m neko_sandbox.server --open`。打开工艺页，点「填入试做参数」并保存，再点「试做」，就能在新节点对照发束。可用 Studio 工单和本地 GLB 练习四层记忆、撤销与断点续接。[使用与验收](neko_sandbox/README.md) · [更新记录](docs/RELEASE_v0.4.0.md)
>
> 下文是五层架构愿景。当前参数试做限于示例发束。完整智能体集群、自动学习任意建模工艺和跨项目迁移仍在设计中。

### 第一层 · 最小化建模单元

一个完整的角色，究竟由什么组成？

一束头发、一枚纽扣、一片衣领，甚至是金属表面的划痕、裙摆边缘的褶皱。

我们尝试将复杂的建模任务拆解成能够独立生成、修改、验证与复用的最小建模单元，让 Agent 有机会深入处理每一个值得雕琢的细节。

### 第二层 · 智能理解与语义标注

面对一张角色立绘，Agent 将尝试理解画面中的空间结构、材质属性、部件关系与设计意图，并进行标注。

它需要判断哪里是柔软的织物，哪里是坚硬的金属，哪里需要骨骼驱动，哪里需要物理模拟。这些判断将成为后续建模工作的依据。

### 第三层 · Agent Swarm 智能体集群

当建模单元与任务标注准备完成，Swarm 启动。

不同的 Agent 根据各自的职责，分别处理几何结构、拓扑布线、材质着色、骨骼权重、物理模拟与质量验收。它们分工协作、交换结果，并在发现问题时发起返工。

我们希望将一支专业建模团队的协作方式，带进每个人的工作台。

### 第四层 · 记忆与知识沉淀

这是 HelloNeko 最核心的设计之一。我们为 Agent 设计了四套相互协作的记忆系统。

- **工艺记忆**，积累经过验证的制作方法。
- **返工记忆**，记录曾经犯过的错误、修改过程与解决方案。
- **审美记忆**，逐渐理解创作者的个人偏好与艺术风格。
- **工作台记忆**，熟悉创作者的工具、资产、节点与工作习惯。

比如，你曾在一束刘海上画了一道线，说「上面留整，只在发梢分叉」。我们希望，下一次做同风格的角色时，Neko 能把上次的修改前后对照摆到你面前，问一句「这次也试试看吗？」

每一次修改、每一次否决、每一次验收通过，都有机会成为下一次创作的宝贵经验。**而这些经验，由创作者自己掌握。**

### 第五层 · 持续成长的工作流

今天，你教会 Agent 制作一束头发。明天，它可以尝试将这份经验应用到另一个角色身上。

当新的生成模型出现，当更优秀的渲染器诞生，当新的建模算法被开源，我们希望能够将它们接入已有的流水线，继续拓展工作台的能力。

底层模型可以更换，制作工具可以更新，而你与 Agent 共同积累的经验，可以一直保留下去。

---

我们相信，未来的创作工具应该拥有记忆，能够理解审美，懂得协作，也愿意接受纠正。

我们希望有一天，当你打开一个全新的工程，只需要轻轻说一句。

> **「Neko，按照我们以前的习惯来。」**

它便知道该从哪里开始。

我们不想交付给大众一套干巴巴的工具。

我们想交付的，是一个能够陪伴创作者走过无数个作品的伙伴。

**越是共同创作，越懂你的工作台。**

**这就是 HelloNeko。**

---

<p align="center">
  <b>📑 文档分页导航：</b>
  <b>🏠 首页总览（当前）</b> ｜
  <a href="docs/SHOWCASE_V03.md">🎨 v0.3.0 最新成品画廊</a> ｜
  <a href="docs/ROADMAP_V03.md">🗺️ 两条开源路线与 Studio 新特性</a> ｜
  <a href="docs/CAPABILITIES_AND_ENV.md">⚙️ 功能总览 · 环境 · BYOK</a> ｜
  <a href="docs/ARCHIVE_LEGACY.md">📜 v0.1–v0.2 历史成果归档</a> ｜
  <a href="docs/CLI_REFERENCE.md">⌨️ CLI 手册</a>
</p>

---

<a name="current-version"></a>

## 这是什么项目？（30 秒看懂）

**Hello 3DNeko** 是一套面向多模态 Agent（Antigravity / Codex / Claude Code 等）与创作者的 **开源 AI 3D 自动化生产与质检工作台**。

它通过跨进程无头 Blender + 原生 WebGL2 离线工作台 + 内置 `/mcp` JSON-RPC 2.0，让任意 Agent 直接跑通整条 3D 闭环：

```text
ImageGen 生 UV 刀版图 / 三视图 ──▶ 拆最小单元 100% 纯四边起模 ──▶ 默认开启 UV 高清反投 ──▶ 无头 Blender 10 视图 OPTIX 实拍 & WebGL2 验收 ──▶ 局部外科返修
```

- **核心 100% 免费离线**：只需本机 `Python >= 3.10` + `Blender 4.x/5.x`，无需任何第三方 Blender 插件、无需外链 CDN、零隐式 API 费用。
- **开箱即用的跨机器 Agent 规范**：内置 [AGENTS.md](AGENTS.md) 与 [hello-3dneko-pipeline Skill](skills/hello-3dneko-pipeline/SKILL.md)，默认开启 **UV 高清反投**、**自主调 ImageGen 生成 UV 展开/刀版图** 与 **Studio 实时可视化展示**。

---

## v0.3.0 最新实机成品速览

> 以下成品全部由多模态 Agent 通过本仓 `Agent 平地起模` + `ImageGen UV 刀版图` + `UV 高清反投` + 无头 Blender 5.1.1（OPTIX）闭环生成，并已在 Studio 10 视图与 WebGL2 3D 视口实机验真。👉 **[查看完整高清画廊与实测参数 → docs/SHOWCASE_V03.md](docs/SHOWCASE_V03.md)**

| 1. ImageGen 正交 UV 刀版图 | 2. 完达山纯牛奶 · 3D 成片（4K UV 反投） | 3. 红富士苹果 · 平地起模主视角 | 4. 100% 纯四边 · 0 非流形线框 |
| :---: | :---: | :---: | :---: |
| ![Wondersun DieCut](assets/showcase/v03/01_Wondersun_Milk_DieCut_UV.png) | ![Wondersun Milk Hero](assets/showcase/v03/02_Wondersun_Milk_Hero_Front.png) | ![Fuji Apple Hero](assets/showcase/v03/06_Fuji_Apple_Hero_Front.png) | ![Fuji Apple Wireframe](assets/showcase/v03/08_Fuji_Apple_Quad_Wireframe.png) |
| **Codex `image_gen` 零错字刀图** | **2,106 面 · 100% 纯四边 · 0 非流形** | **4,236 面 · 100% 纯四边 · 0 非流形** | **Coons 封口 · Studio 10 视图直出** |

> 🔎 想看之前的 **v0.1–v0.2 角色三视图、500k→15k 闭环重拓扑、4K 束腰高清反投、GRE 硬表面平面精修** 等全部历史成果？已单独整理到 **[📜 历史成果归档页 → docs/ARCHIVE_LEGACY.md](docs/ARCHIVE_LEGACY.md)**，让首页不再拥挤！

---

## v0.3.0 两条开源主线（全部开源供给社区）

`v0.3.0` 默认以**纯净空白画布**启动，内置两套面向未来的开源预设工作流与纯净空 WebGL2 3D 视口（拖放 `.glb` 即看）：

| 开源主线 | 核心链路 | 当前状态与开源承诺 |
| :--- | :--- | :--- |
| **路线 1 · 老式小面包（3DGS 高斯泼溅）** | 多视角采集 → COLMAP/SfM 标定 → 3DGS 训练去噪 → 2DGS/SuGaR 网格提取与补洞 → 无头 Blender 10 视图复核 | 工作台预设、BYOK/官方 MCP 联通检测弹窗与验收链路已就绪；全流程实景扫模管线持续开源 |
| **路线 2 · Agent 平地起模（默认 UV 高清反投）** | 三视图定型 → **ImageGen 隐藏结构 / UV 刀版图** → 最小建模单元 → 原生四边面起模 → 拼接 → 热力图 & 10 视图验收 → 局部返修 | **已全链路真机跑通**（红富士苹果 + 完达山纯牛奶实机交付），全部脚本、Skill 与 MCP 闭环持续开源 |

👉 详见 **[🗺️ 两条开源路线与 Studio v0.3.0 十大新特性 → docs/ROADMAP_V03.md](docs/ROADMAP_V03.md)**

---

<a name="quick-start"></a>

## 3 行命令快速启动

准备 **Python 3.10+** 和 **Blender 4.x / 5.x**，在仓库根目录运行：

```shell
python -m pip install -e .
python run_pipeline.py studio --open
```

- 常用命令、无头测试与环境变量配置：见 **[⌨️ CLI 命令参考](docs/CLI_REFERENCE.md)** 与 **[⚙️ 功能总览 · 环境 · BYOK](docs/CAPABILITIES_AND_ENV.md)**。
- 让你的 Agent 接手建模前，先让它阅读 **[AGENTS.md](AGENTS.md)** 与 **[skills/hello-3dneko-pipeline/SKILL.md](skills/hello-3dneko-pipeline/SKILL.md)**。
- 图形学与 AI 3D 术语速查（工作台内按 `K`）：见 **[125 项术语总表](docs/GRAPHICS_AND_3D_GLOSSARY.md)**；独立硬表面精修子包见 **[gre/README.md](gre/README.md)**。

---

## 许可边界、求职合作与社区致谢

- **双许可与强制署名**：主控编排层、前端、纯数学核与测试（`run_pipeline.py`、`pipeline/`、`frontend/`、`gre/` 纯数学核等）采用 **Apache-2.0**（[`LICENSE`](LICENSE) / [`NOTICE`](NOTICE)）；Blender 与 PyMeshLab 隔离执行面（`blender_scripts/`、`gpl_workers/` 等）采用 **GNU GPL-3.0-or-later**。依据 Apache-2.0 第 4(d) 条，任何 Fork、二次封装与商业集成**必须保留 [`NOTICE`](NOTICE) 中的原作者署名（GuanXuanCS / `@caishi490-pixel`）**。
- **求职与商业集成**：作者开放 **AI 3D 自动化管线、Blender/几何算法工程、技术美术（TA）、多 Agent & MCP 系统工程** 全职/顾问/定制机会；商业 3D/AI 厂商合作或赞助请先邮件联系 `caishi490@gmail.com`（详见 [CONTRIBUTING.md](CONTRIBUTING.md)）。
- **诚挚致谢社区贡献者**：
  - **[@Lynays](https://github.com/Lynays)**（PR #21 / #27 / #29 / #30 面部表情系统 / #31 / #32 曜石玻璃双门入场与旋转 WebGL2 Blender 标志）
  - **[@Cyrene-zhi](https://github.com/Cyrene-zhi)**（PR #28 自定义管线阶段与并发锁加固）
  - **[@stoneforcolor-netizen](https://github.com/stoneforcolor-netizen)**（PR #22–#26 离线 CI、交换图集修补与模块拆分）
  - **[@sanda-tt](https://github.com/sanda-tt)**（PR #2 / #3 / #20 网格质检优化与 Linux 无头 CPU 预览）
  - 欢迎来 **[COMMUNITY_TASKS.md](COMMUNITY_TASKS.md)** 认领社区任务！如果这个项目帮到了你，欢迎点一颗 **Star** 支持持续开源！（顶部原生多帧像素猫娘举牌源自 [Moe-Counter](https://github.com/journey-ad/Moe-Counter)）
