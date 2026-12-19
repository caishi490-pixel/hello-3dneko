# Hello 3DNeko CLI 命令参考

从仓库根目录运行命令。示例中的 `"<…>"` 是占位符，执行前替换为本机路径并保留引号。首次使用看 [README 快速开始](../README.md#快速开始)。

## 环境安装与离线测试

1. **检查环境并安装底座（需 Python `>= 3.10` 与本地 Blender `4.x` / `5.x`）**
   ```powershell
   python -m pip install -e .
   ```
   - 若 Blender 不在 `PATH` 且未被自动发现（例如 Steam 安装），请在运行 CLI 的同一终端中设置 Blender 可执行文件的路径。`.env.example` 只是变量清单，CLI 不会自动加载 `.env`。

     PowerShell（Windows）：
     ```powershell
     $env:HELLO_3DNEKO_BLENDER_EXE = '<Blender 安装目录>\blender.exe'
     ```

     Bash（Linux / macOS）：
     ```bash
     export HELLO_3DNEKO_BLENDER_EXE='/path/to/blender'
     ```

     在仓库根目录可用下列命令验证 CLI 解析到的路径（不会启动 Blender）：
     ```shell
     python -c "from pipeline.config import DEFAULT_BLENDER_EXE, require_blender; print(require_blender(DEFAULT_BLENDER_EXE))"
     ```
2. **确认离线单测通过（零付费 API 调用）**
   ```powershell
   python -m unittest discover -s tests -p "test_*.py" -v
   ```

## 角色资产闭环

**初始化一个角色工作区**

```shell
python run_pipeline.py init --id neko_demo --name "Demo Character" --brief "Cel-shaded anime character in 40-deg open A-pose"
```

**逐件全息体检与本机可用后端探测（建议在重拓扑/烘焙前先运行）**

```shell
python run_pipeline.py triage --input "<raw_model.glb>" --out projects/triage_demo
```

**预演前置全链路状态机（Dry-Run 不产生任何付费调用）**

```shell
python run_pipeline.py run --project projects/neko_demo --dry-run
```

**闭环重拓扑 + 多件配额分摊 + 逐壳/间隙防丢门禁 + 法向守卫贴合 + 6 维验收**

```shell
python run_pipeline.py retopo --input "<raw_model.glb>" --out projects/retopo_demo --max-iters 5
```

**自主 UV 展开、共享图集按通道 PBR/AO 烘焙、交换图集修补与零切线修复**

```shell
python run_pipeline.py uv-bake --high "<high.glb>" --low "<low.blend>" --out projects/uv_bake_demo --max-iters 4
python run_pipeline.py uv-bake --repair-uv-exchange --low "<exchanged.glb>" --out projects/exchange_repair
python run_pipeline.py pack-glb --input "<in.glb>" --out "<packed.glb>"
```

**多视角高清贴图反投（保留原四边面低模，拍摄柔光底图 -> 锁轮廓透明重绘 -> 遮挡安全反投 + 16px 扩边 4K 烘焙）**

```shell
python -B run_pipeline.py uv-hd-retex prepare --input "<low.blend>" --out projects/retex_demo --size 4096
python -B run_pipeline.py uv-hd-retex align --out projects/retex_demo --views-dir projects/retex_demo/generated/selected
python -B run_pipeline.py uv-hd-retex bake --high "<high.glb>" --out projects/retex_demo
```

**通用视觉点选删面与外科平面直切（支持 10x10 网格采图、穿透选面、bisect_plane 直切与暗底线框复检）**

```shell
python run_pipeline.py visual-cull --input "<fitted.blend>" --out projects/vc_demo --mode capture
python run_pipeline.py visual-cull --input "<fitted.blend>" --out projects/vc_demo --mode bisect --bisect "front_skirt:0.39,0.38->0.39,0.65:drop=right" --bisect "front_skirt:0.61,0.38->0.61,0.65:drop=left" --bisect "front_skirt:0.35,0.385->0.65,0.385:drop=below" --exclude "back:0.0,0.0,1.0,1.0" --bisect-depth-m 0.22
```

**状态化 Agent 专用修模工作台（类 Blender Edit Mode：三联图 + 推近 + 框选/选连通壳/剥内壁/扩缩选/直切/撤回/清理）**

```shell
python run_pipeline.py surgeon --session projects/sg_demo --action open --input "<garment.blend>" --view front_skirt --zoom 1.25
```

**双科 Agent 练手场（纯程序化出题 + 100 分制自动阅卷，零外部模型依赖）**

```shell
python run_pipeline.py dojo --dojo-dir projects/dojo_surgery --exam surgery --action setup
python run_pipeline.py dojo --dojo-dir projects/dojo_retopo --exam retopo_500k --action setup
```

题目一用 `surgeon` 清理内囊与隐形环，保持外裙完整；题目二用 `retopo` 完成闭环重拓扑，保住非对称侧飘带。完成后分别使用原 `--dojo-dir` 和 `--exam`，将 `--action setup` 改为 `--action grade`。验收看 `dojo_scorecard.json`（`PASS >= 90/100`）和对应的三联图或四边面线框图。

**汇总 7 项统一实验指标并生成本地记分卡**

```shell
python run_pipeline.py experiments
```

## 头发与布料

**二次元 3D 头发工艺质检 & 发束控制点 JSON 四边面重构（去飞线 + 拱形饱满发片 + 锋利收尖 + Smooth Cage 蛋壳法线）**

```shell
python run_pipeline.py hair-craft --mode polish --input "<hair.glb>" --out projects/hair_craft_demo --strip-uv --toon-mat
python run_pipeline.py hair-rebuild --json "<strands.json>" --out projects/hair_rebuild_demo --head "<head.glb>"
```

**[后颈三束练习](HAIR_TRIO.md) · 从空场景生成并独立重开验收**

```shell
python run_pipeline.py hair-trio --out projects/hair_trio --preset 78
python run_pipeline.py hair-trio --out projects/hair_trio_alt --preset 0 --dry-run
```

`--out` 指向新目录。预设范围为 0–80，默认 78。可用 `--blender` 指定可执行文件。正常执行生成 `trio.blend` 和 `audit.json`，`--dry-run` 只打印两条计划命令。需要导入已有发束时，请使用上方的 `hair-rebuild`。

**服装拟合 + 谐波场权重求解 + 多层服装 BVH 穿透审计**

```shell
python run_pipeline.py cloth-rig --body "<rigged_body.glb>" --garment "<garment.glb>" --out projects/cloth_rig_demo --max-iters 3
python run_pipeline.py cloth-audit --asset "<layered.blend>" --layer-pair "Coat:Shirt" --layer-pair "Shirt:Body" --out-json projects/cloth_audit.json
```

## 面部表情系统 (`face-expressions`)

数据驱动的角色面部表情工作流（支持左右独立眨眼 `BlinkL/R`、立体睫毛自适应早期压平 `LashFlattenL/R`、抬眉/皱眉、微笑/压嘴角及 `A/O/E` 口型）。安装可选依赖：`python -m pip install -e ".[face]"`；完整制作规范见 [面部表情制作与验收 SOP](../skills/hello-3dneko-pipeline/references/face-expressions-sop.md) 与 [地标契约](../templates/face_expressions/landmark_contract.md)。

```shell
# 1. 多角度无光照采图、相机标定与初始地标草稿
python run_pipeline.py face-expressions prepare --input "<character.glb>" --work projects/face_demo

# 2. 导出逐眼参考图 / 离线二维眨眼图集打样（无需启动 Blender）
python run_pipeline.py face-expressions study sheet --prepared projects/face_demo/prepare_<id> --out projects/face_demo/draw01
python run_pipeline.py face-expressions study proof --prepared projects/face_demo/prepare_<id> --landmarks projects/face_demo/draw01/face_landmarks.json --out projects/face_demo/proof01

# 3. 烘焙 8x8 表情图集、薄板+19模型C2眼睑先验求解、装配相对形态键并跑完几何/像素/斜侧三图验收
python run_pipeline.py face-expressions build --input "<character.glb>" --work projects/face_demo --landmarks projects/face_demo/draw01/face_landmarks.json

# 4. 登记人工/视觉复核通过，或在不重建网格的前提下单独替换单眼闭眼画稿
python run_pipeline.py face-expressions build --input "<character.glb>" --work projects/face_demo --landmarks projects/face_demo/draw01/face_landmarks.json --visual-review projects/face_demo/visual_review.json
python run_pipeline.py face-expressions patch-eyes --input projects/face_demo/build_<id>/expressions.blend --previous projects/face_demo/proof01 --proof projects/face_demo/proof02 --side R --out projects/face_demo/expressions_v2.blend
```

## 硬表面 GRE

`gre/` 是与角色管线并列的独立硬表面精修子包。批跑入口是 `python -m gre.pipeline`，不通过 `run_pipeline.py` 调用。各阶段的验收与回滚见 [GRE 使用说明](../gre/README.md)。

**确定性几何精修与批跑（GRE P0–P5：平面/多平面关系/特征保护去噪 + 独立 QA 九项门禁与回滚）**

```shell
python gre_testdata/table/reproduce.py --blender "<blender.exe>" --output-dir gre_testdata/table
python tests/run_gre_p1.py --blender "<blender.exe>" --numpy-python "<blender_python.exe>" --data ./gre_testdata/table --output-dir ./outputs/p1_reproduced
python tests/run_gre_p3.py --blender "<blender.exe>" --numpy-python "<blender_python.exe>" --data ./gre_testdata/cabinet --output-dir ./outputs/p3_reproduced
python tests/run_gre_p4.py --blender "<blender.exe>" --numpy-python "<blender_python.exe>" --data ./gre_testdata/vase --output-dir ./outputs/p4_reproduced
python -m gre.pipeline batch --blender "<blender.exe>" --output-dir ./outputs/gre_p5_reproduced
```

## Studio 与 MCP

**启动全生命周期节点化本地图形工作台（节点流画布 + 2D 三视图工坊 + 开放 AI 3D 接口监控 + 125 项术语库 `K` + 无头 Blender 实拍 + 中英双语）**

```shell
python run_pipeline.py studio --open
```

**可选：以 Stdio MCP Server 桥接运行中的 Studio（暴露 17 个 JSON-RPC 2.0 工具：术语检索、三视图注册、AI 3D 建模、实时活动观测、异步重拓扑/体检与视觉工单闭环）**

```shell
python run_pipeline.py studio-mcp --studio-url http://127.0.0.1:8765
```

完整 125 项渲染与 3D 拓扑术语速查见 [GRAPHICS_AND_3D_GLOSSARY.md](GRAPHICS_AND_3D_GLOSSARY.md)；可选 BYOK 2D/3D API 环境变量见 [.env.example](../.env.example)。

## 给 Agent 的入口

先读 [协作规则](../AGENTS.md) 和 [管线 Skill](../skills/hello-3dneko-pipeline/SKILL.md)，再选择上面的命令。
