# Hello 3DNeko (`hello-3dneko`) · v0.3.2

> **Independent Open-Source Project · Created & Maintained by [GuanXuanCS (@caishi490-pixel)](https://github.com/caishi490-pixel)**  
> **Official Site**: [helloneko.cn](https://helloneko.cn) ｜ **Hiring / Sponsorship / Contact**: `caishi490@gmail.com` ｜ **Attribution**: [`NOTICE`](NOTICE)

<p align="center">
  <b>📑 文档分页导航：</b>
  <b>🏠 首页总览（当前）</b> ｜
  <a href="docs/SHOWCASE_V03.md">🎨 v0.3.0 最新成品画廊</a> ｜
  <a href="docs/ROADMAP_V03.md">🗺️ 两条开源路线与 Studio 新特性</a> ｜
  <a href="docs/CAPABILITIES_AND_ENV.md">⚙️ 功能总览 · 环境 · BYOK</a> ｜
  <a href="docs/ARCHIVE_LEGACY.md">📜 v0.1–v0.2 历史成果归档</a> ｜
  <a href="docs/HAIR_TRIO.md">后颈三束</a> ｜
  <a href="docs/CLI_REFERENCE.md">⌨️ CLI 手册</a>
</p>

---

## 这是什么项目？（30 秒看懂）

**Hello 3DNeko** 是一套面向多模态 Agent（Antigravity / Codex / Claude Code 等）与创作者的 **开源 AI 3D 自动化生产与质检工作台**。

它通过跨进程无头 Blender + 原生 WebGL2 离线工作台 + 内置 `/mcp` JSON-RPC 2.0，让任意 Agent 直接跑通整条 3D 闭环：

```text
ImageGen 生 UV 刀版图 / 三视图 ──▶ 拆最小单元 100% 纯四边起模 ──▶ 默认开启 UV 高清反投 ──▶ 无头 Blender 10 视图 OPTIX 实拍 & WebGL2 验收 ──▶ 局部外科返修
```

- **核心 100% 免费离线**：只需本机 `Python >= 3.10` + `Blender 4.x/5.x`，无需任何第三方 Blender 插件、无需外链 CDN、零隐式 API 费用。
- **开箱即用的跨机器 Agent 规范**：内置 [AGENTS.md](AGENTS.md) 与 [hello-3dneko-pipeline Skill](skills/hello-3dneko-pipeline/SKILL.md)，默认开启 **UV 高清反投**、**自主调 ImageGen 生成 UV 展开/刀版图** 与 **Studio 实时可视化展示**。

---

## 后颈三束 · 可编辑的 Blender 发束练习

从空场景生成一束分出三个发尖的后发，观察共用分叉点、四边面布线和转头时的让领修正。无需下载角色模型或配置 API 密钥。安装[基础环境](docs/CLI_REFERENCE.md#环境安装与离线测试)后，在仓库根目录运行以下命令，输出目录需为新目录。

```shell
python run_pipeline.py hair-trio --out projects/hair_trio
```

打开 `projects/hair_trio/trio.blend`，在第 1 帧用 `Open A` 和 `Open B` 分别展开两支短束。归零后播放 193 帧动作。命令还会用另一个 Blender 进程重开工程，检查网格、UV、调形和测试领圈接触，结果写入 `audit.json`。

[查看 81 个预设的参数、操作步骤与实测范围](docs/HAIR_TRIO.md) · [命令行测试](tests/test_hair_trio.py)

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
  - 欢迎来 **[COMMUNITY_TASKS.md](COMMUNITY_TASKS.md)** 认领社区任务！如果这个项目帮到了你，欢迎点一颗 **Star** 支持持续开源！
