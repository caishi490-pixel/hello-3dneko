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

v0.41 新增了本地创作记忆系统，可以让 Agent 记住你在修模时提过的审美偏好和工艺要求，下次做同风格模型时不用从头再教一遍。

Hello 3DNeko 是一个配合多模态 Agent（Antigravity、Codex、Claude Code 等）使用的本地 3D 建模与质检工作台。它通过跨进程无头 Blender、内置 WebGL2 离线视口和 `/mcp`（JSON-RPC 2.0）把流程串起来：既可以自己操作，也可以让 Agent 按步骤生成三视图或 UV 刀版图、按部件起模、把高清贴图反投回模型表面、自动出 10 视图检查问题，再针对出错的局部返修。

核心功能只要本机装好 `Python >= 3.10` 和 `Blender 4.x / 5.x` 就能免费离线跑通，不需要第三方 Blender 插件，不依赖外链 CDN，也不会在后台悄悄触发付费 API。

[试用 v0.4 记忆沙盒](neko_sandbox/README.md) | [当前进度与局限](#current-version) | [实机成品](#showcase) | [从源码启动](#quick-start)

## v0.4 记忆系统能帮你做什么

用 Agent 辅助做 3D 时，经常换一个角色就得把修模要求重讲一遍。v0.4 把这些经验分成四类存在本机：

- 工艺记忆：记录验证过的制作方法和参数。
- 返工记忆：记录之前犯过的错、修改过程和最终解法。
- 审美记忆：记录你偏好的造型、风格和细节取向。
- 工作台记忆：记录你常用的工具、资产、节点和视图习惯。

举个具体的例子。如果你曾在一束刘海上画过一道线，写明「上面留整，只在发梢分叉」，下次做同风格角色时，Neko 可以把上次修改前后的对照调出来，问你要不要照着试一次。所有记录都保存在本地目录里，随时可以撤销、忽略或回退版本。

想直接体验，可以在仓库根目录运行 `python -m neko_sandbox.server --open`。打开工艺页，点「填入试做参数」并保存，再点「试做」，就能在新节点里对比发束变化；也可以用 Studio 工单和本地 GLB 测试四层记忆、撤销与断点续接。具体操作看 [使用与验收](neko_sandbox/README.md) 和 [v0.4.0 更新记录](docs/RELEASE_v0.4.0.md)。

<a name="current-version"></a>

## 当前做到哪一步，以及目前还做不到什么

为了方便判断这个项目是不是你需要的工具，这里把现在已经跑通的部分和还在开发中的部分分开列出来。

已经跑通的功能：

- 3D 生产与质检闭环：支持调图像工具生成正交 UV 刀版图或三视图、按独立部件做纯四边面起模、默认开启 UV 高清反投、无头 Blender 渲染 10 视图（OPTIX）并在 WebGL2 视口检查与局部返修。
- 跨机器 Agent 接入规范：仓库自带 [AGENTS.md](AGENTS.md) 和 [hello-3dneko-pipeline Skill](skills/hello-3dneko-pipeline/SKILL.md)，外部 Agent 读完就能按统一流程调用图像生成、UV 反投和 Studio 实时预览。
- 本地记忆沙盒：支持四层记忆存储、工单同步、撤销与断点续接，以及示例发束的实时参数试做。

目前的不足与仍在开发的部分：

- 记忆沙盒里的参数试做目前只支持示例发束，还不能自动学习任意类型的建模工艺，也还做不到跨项目直接迁移。
- 多 Agent 分工协作（分别负责几何、拓扑、材质、骨骼权重、物理模拟与验收返工）仍在设计中，现阶段仍以单 Agent 按管线调用工具为主。
- 3DGS（高斯泼溅）实景扫模路线目前完成了工作台预设、联通检测和验收链路，完整扫模管线还在陆续补齐。
- 目前 v0.3 首页放出的完整实机交付案例以规则物体（牛奶盒、苹果）为主，早期角色处理流程整理在历史归档页中，复杂二次元角色的批量实测对比样本还在继续补齐。

<a name="showcase"></a>

## v0.3 实机成品

下面几组模型由多模态 Agent 通过仓库内的建模流程（图像生成 UV 刀版图、独立部件纯四边面起模、UV 高清反投）完成，并经无头 Blender 5.1.1（OPTIX）出 10 视图与 WebGL2 视口实测。完整高清图和实测参数见 [docs/SHOWCASE_V03.md](docs/SHOWCASE_V03.md)。

| 1. 正交 UV 刀版图 | 2. 完达山纯牛奶（4K UV 反投） | 3. 红富士苹果主视角 | 4. 纯四边面线框（0 非流形） |
| :---: | :---: | :---: | :---: |
| ![Wondersun DieCut](assets/showcase/v03/01_Wondersun_Milk_DieCut_UV.png) | ![Wondersun Milk Hero](assets/showcase/v03/02_Wondersun_Milk_Hero_Front.png) | ![Fuji Apple Hero](assets/showcase/v03/06_Fuji_Apple_Hero_Front.png) | ![Fuji Apple Wireframe](assets/showcase/v03/08_Fuji_Apple_Quad_Wireframe.png) |
| Codex `image_gen` 零错字刀图 | 2,106 面，100% 纯四边，0 非流形 | 4,236 面，100% 纯四边，0 非流形 | Coons 封口，Studio 10 视图直出 |

早期 v0.1 到 v0.2 的角色三视图、500k 到 15k 闭环重拓扑、4K 束腰高清反投和 GRE 硬表面平面精修记录，统一放在 [历史成果归档](docs/ARCHIVE_LEGACY.md)。

## 两条开发路线

v0.3 启动时默认打开空白画布和 WebGL2 3D 视口（拖放 `.glb` 文件就能直接预览），工作流围绕两条路线推进，相关脚本、Skill 和 MCP 接口都在本仓库内：

| 路线 | 核心流程 | 当前进度 |
| :--- | :--- | :--- |
| 路线 1：老式小面包（3DGS 高斯泼溅） | 多视角采集 → COLMAP/SfM 标定 → 3DGS 训练去噪 → 2DGS/SuGaR 网格提取与补洞 → 无头 Blender 10 视图复核 | 工作台预设、BYOK/官方 MCP 联通检测弹窗与验收链路已就绪，完整实景扫模管线仍在补全 |
| 路线 2：Agent 平地起模（默认 UV 高清反投） | 三视图定型 → 图像生成隐藏结构与 UV 刀版图 → 拆分为独立部件 → 原生四边面起模与拼接 → 热力图与 10 视图验收 → 局部返修 | 全链路已实机跑通（红富士苹果与完达山纯牛奶实机交付），持续补充更多题材的实测样本 |

详细特性清单见 [docs/ROADMAP_V03.md](docs/ROADMAP_V03.md)。

## 长期设计思路

除了已经落地的部分，项目后续围绕五个方向逐步补完：

1. 按部件拆解模型。把完整角色拆成头发束、纽扣、衣领、裙摆褶皱这类可以单独生成、修改和复用的零件（项目内部称为最小建模单元），方便 Agent 逐块处理细节。
2. 先读懂立绘再动刀。让 Agent 先分析立绘的空间结构、布料和金属等材质差异，以及哪些部位需要骨骼驱动或物理模拟，把判断标出来作为建模依据。
3. 多 Agent 分工协作。计划让不同 Agent 各自负责几何、拓扑布线、材质着色、骨骼权重、物理模拟和质量验收，查出问题时互相发起返工。
4. 本地记忆沉淀。通过工艺、返工、审美和工作台四层记忆，把每次修改和验收结论留在本机，方便后续同风格项目复用。
5. 可替换的底层工具。以后出现新的生图模型、渲染器或开源建模算法，可以直接接入同一套流水线，换底层工具不用丢掉之前积累的经验。

<a name="quick-start"></a>

## 从源码启动

准备 Python 3.10+ 和 Blender 4.x / 5.x，在仓库根目录运行：

```shell
python -m pip install -e .
python run_pipeline.py studio --open
```

- 常用命令、无头测试与环境变量配置见 [CLI 手册](docs/CLI_REFERENCE.md) 和 [功能总览、环境与 BYOK](docs/CAPABILITIES_AND_ENV.md)。
- 让 Agent 接手建模前，先让它阅读 [AGENTS.md](AGENTS.md) 与 [skills/hello-3dneko-pipeline/SKILL.md](skills/hello-3dneko-pipeline/SKILL.md)。
- 图形学与 AI 3D 术语速查（工作台内按 `K` 打开）见 [125 项术语总表](docs/GRAPHICS_AND_3D_GLOSSARY.md)；独立硬表面精修子包见 [gre/README.md](gre/README.md)。

文档索引：[实机成品画廊](docs/SHOWCASE_V03.md) | [两条路线与 Studio 特性](docs/ROADMAP_V03.md) | [历史成果归档](docs/ARCHIVE_LEGACY.md) | [v0.4 记忆沙盒说明](neko_sandbox/README.md)

## 许可协议、联系与致谢

- 许可边界与署名：主控编排层、前端、纯数学核与测试（`run_pipeline.py`、`pipeline/`、`frontend/`、`gre/` 纯数学核等）采用 Apache-2.0（[`LICENSE`](LICENSE) / [`NOTICE`](NOTICE)）；Blender 与 PyMeshLab 隔离执行面（`blender_scripts/`、`gpl_workers/` 等）采用 GNU GPL-3.0-or-later。依据 Apache-2.0 第 4(d) 条，任何 Fork、二次封装与商业集成必须保留 [`NOTICE`](NOTICE) 中的原作者署名（GuanXuanCS / `@caishi490-pixel`）。
- 求职与合作：作者开放 AI 3D 自动化管线、Blender/几何算法工程、技术美术（TA）、多 Agent 与 MCP 系统工程的全职、顾问或定制合作。商业 3D/AI 厂商合作或赞助请先邮件联系 `caishi490@gmail.com`（详见 [CONTRIBUTING.md](CONTRIBUTING.md)）。
- 感谢社区贡献者：
  - [@Lynays](https://github.com/Lynays)（PR #21、#27、#29、#30 面部表情系统，以及 #31、#32 曜石玻璃双门入场与旋转 WebGL2 Blender 标志）
  - [@Cyrene-zhi](https://github.com/Cyrene-zhi)（PR #28 自定义管线阶段与并发锁加固）
  - [@stoneforcolor-netizen](https://github.com/stoneforcolor-netizen)（PR #22 到 #26 离线 CI、交换图集修补与模块拆分）
  - [@sanda-tt](https://github.com/sanda-tt)（PR #2、#3、#20 网格质检优化与 Linux 无头 CPU 预览）

想认领任务或一起完善项目，可以看看 [COMMUNITY_TASKS.md](COMMUNITY_TASKS.md)。顶部原生多帧像素猫娘举牌源自 [Moe-Counter](https://github.com/journey-ad/Moe-Counter)。
