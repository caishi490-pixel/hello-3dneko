# Hello 3DNeko (`hello-3dneko`) · v0.41

> [HelloNeko V0.41 · Windows x64](https://github.com/caishi490-pixel/hello-3dneko/releases/download/v0.41/HelloNeko-V0.41-Windows-x64.exe) · Portable Windows 10/11 x64 build with local memory, a collapsible sidebar, GLB preview and offline marketplace UI. Online accounts and chat are not connected.


<p align="center">
  🌐 <a href="README.md">简体中文</a> ｜ <b>English</b> ｜ <a href="README.ko.md">한국어</a>
</p>

<a name="qq-group"></a>

<div align="center">
  <img src="assets/community/qq_group_436039778.svg" alt="Hello 3DNeko QQ Community Group 436039778" width="540" />
  <p><b>🐾 Hello 3DNeko Community QQ Group: <code>436039778</code></b> · Join us to explore AI 3D, Blender geometry engineering, shader craft, and multi-agent memory workbenches</p>
</div>

> **Independent Open-Source Project · Created & Maintained by [GuanXuanCS (@caishi490-pixel)](https://github.com/caishi490-pixel)**  
> **Official Site**: [helloneko.cn](https://helloneko.cn) ｜ **QQ Group**: [`436039778`](#qq-group) ｜ **Hiring / Sponsorship / Contact**: `caishi490@gmail.com` ｜ **Attribution**: [`NOTICE`](NOTICE)

## HelloNeko — A 3D Creative Partner That Grows With You

When AI can already generate meshes, write code, drive Blender, and complete parts of modeling work on its own, what kind of creative tool do we still truly need?

Our answer is **HelloNeko**.

We want every creator to have an Agent workbench that knows them, understands their taste, and grows alongside every piece they create.

[Try the v0.4 Memory Sandbox](neko_sandbox/README.md) · [What Is This Project?](#current-version) · [Quick Start](#quick-start) · [Showcase Gallery](docs/SHOWCASE_V03.md)

> **v0.4.0 · Memory Sandbox** — Run `python -m neko_sandbox.server --open` from the repository root. Open the **Craft** tab, click **"Fill Trial Params"** and save, then click **"Try"** to compare generated hair strands in a new node. Practice four-layer memory, revocation, and checkpoint resumption with Studio tickets and local GLB files. [Usage & Verification](neko_sandbox/README.md) · [Release Notes](docs/RELEASE_v0.4.0.md)
>
> Below is our five-layer architecture vision. Parameter-driven trial generation in this release is currently limited to procedural sample hair strands; full agent swarms, automatic learning of arbitrary modeling crafts, and cross-project transfer remain in active design.

### Layer 1 · Atomic Modeling Units

What is a complete 3D character truly made of?

A lock of hair, a single button, a shirt collar — even fine scratches on metal or subtle pleats along a skirt hem.

We break complex modeling tasks down into minimal, self-contained units that can be generated, refined, verified, and reused independently, giving Agents the focus needed to craft every detail that matters.

### Layer 2 · Semantic Understanding & Annotation

Given a character concept illustration, the Agent analyzes spatial structure, material properties, part relationships, and design intent, turning them into explicit annotations.

It distinguishes soft fabric from rigid metal, rigged regions from physics-driven secondary motion — forming a structured blueprint for downstream modeling.

### Layer 3 · Agent Swarm

Once atomic units and semantic annotations are ready, the Swarm goes to work.

Specialized Agents collaborate across geometry, quad topology, shading and materials, rigging and skin weights, physics simulation, and QA verification — exchanging outputs and triggering targeted rework whenever issues surface.

Our goal is to bring the collaborative workflow of a seasoned 3D studio onto every individual creator's desk.

### Layer 4 · Memory & Knowledge Distillation

This is one of HelloNeko's core design pillars: four cooperating memory systems built specifically for creative Agents.

- **Craft Memory** — accumulates verified, repeatable modeling techniques.
- **Rework Memory** — records past mistakes, revision steps, and root-cause fixes.
- **Aesthetic Memory** — gradually learns the creator's personal taste and stylistic boundaries.
- **Workbench Memory** — remembers local tools, assets, nodes, and habitual inspection workflows.

For example, suppose you once drew a line across a bang strand and said: *"Keep the top solid; only split near the tips."* Next time you work on a character in a similar style, we want Neko to place your previous before/after comparison beside you and ask: *"Shall we try that again this time?"*

Every revision, rejection, and sign-off becomes lasting creative knowledge — **and that knowledge stays entirely under the creator's own control.**

### Layer 5 · A Continuously Evolving Workflow

Today, you teach your Agent how to sculpt one lock of hair. Tomorrow, it can adapt that lesson to a brand-new character.

As stronger generative models, better renderers, and new open-source geometry algorithms arrive, we want them to plug seamlessly into the same pipeline and extend the workbench.

Underlying models can be swapped and tools can be upgraded — while the craft and shared experience built between you and your Agent endure.

---

We believe the creative tools of the future should remember, understand aesthetics, collaborate naturally, and welcome correction.

We hope that one day, when you open a brand-new project, all you need to say is:

> **"Neko, let's do it the way we usually do."**

And it will know exactly where to begin.

We don't want to ship another cold, forgetful utility.

We want to build a companion that walks with creators across countless works.

**The more you create together, the better your workbench understands you.**

**This is HelloNeko.**

---

<p align="center">
  <b>📑 Documentation Index:</b>
  <b>🏠 Overview (Current)</b> ｜
  <a href="docs/SHOWCASE_V03.md">🎨 v0.3.0 Showcase Gallery</a> ｜
  <a href="docs/ROADMAP_V03.md">🗺️ Two Open-Source Tracks & Studio Features</a> ｜
  <a href="docs/CAPABILITIES_AND_ENV.md">⚙️ Capabilities · Env · BYOK</a> ｜
  <a href="docs/ARCHIVE_LEGACY.md">📜 v0.1–v0.2 Legacy Archive</a> ｜
  <a href="docs/CLI_REFERENCE.md">⌨️ CLI Reference</a>
</p>

---

<a name="current-version"></a>

## What Is This Project? (30-Second Overview)

**Hello 3DNeko** is an **open-source AI 3D automated production and QA workbench** built for multimodal Agents (Antigravity / Codex / Claude Code, etc.) and human creators.

Combining cross-process headless Blender, a zero-build native WebGL2 offline Studio, and built-in `/mcp` (JSON-RPC 2.0), it enables any Agent to run a full closed-loop 3D production pipeline:

```text
ImageGen UV Die-Cut / Turnaround ──▶ Atomic 100% Pure-Quad Sculpting ──▶ Default HD UV Reprojection ──▶ Headless Blender 10-View OPTIX Render & WebGL2 QA ──▶ Surgical Local Repair
```

- **100% Free & Offline Core**: Requires only local `Python >= 3.10` and `Blender 4.x / 5.x` — no third-party Blender add-ons, no external CDNs, and zero hidden API costs.
- **Cross-Machine Agent Contract Out of the Box**: Ships with [AGENTS.md](AGENTS.md) and [hello-3dneko-pipeline Skill](skills/hello-3dneko-pipeline/SKILL.md), enabling **HD UV Reprojection**, **autonomous ImageGen UV die-cut generation**, and **real-time Studio visualization** by default.

---

## v0.3.0 Real-Machine Showcase

> All assets below were generated end-to-end by multimodal Agents via this repository's `Agent Scratch Modeling` + `ImageGen UV Die-Cut` + `HD UV Reprojection` + headless Blender 5.1.1 (OPTIX) pipeline, and verified inside Studio's 10-view inspector and WebGL2 viewport. 👉 **[Full HD Gallery & Measured Metrics → docs/SHOWCASE_V03.md](docs/SHOWCASE_V03.md)**

| 1. ImageGen Ortho UV Die-Cut | 2. Wondersun Milk · 3D Asset (4K UV Reproj) | 3. Fuji Apple · Scratch-Modeled Hero | 4. 100% Pure Quads · 0 Non-Manifold |
| :---: | :---: | :---: | :---: |
| ![Wondersun DieCut](assets/showcase/v03/01_Wondersun_Milk_DieCut_UV.png) | ![Wondersun Milk Hero](assets/showcase/v03/02_Wondersun_Milk_Hero_Front.png) | ![Fuji Apple Hero](assets/showcase/v03/06_Fuji_Apple_Hero_Front.png) | ![Fuji Apple Wireframe](assets/showcase/v03/08_Fuji_Apple_Quad_Wireframe.png) |
| **Zero-Typo Codex `image_gen` Die-Cut** | **2,106 Quads · 100% Pure · 0 Non-Manifold** | **4,236 Quads · 100% Pure · 0 Non-Manifold** | **Coons Patch Cap · Studio 10-View Output** |

> 🔎 Looking for earlier **v0.1–v0.2 character turnarounds, 500k→15k closed-loop quad retopology, 4K corset HD UV reprojection, and GRE hard-surface plane repair** results? Everything is archived in **[📜 Legacy Showcase Archive → docs/ARCHIVE_LEGACY.md](docs/ARCHIVE_LEGACY.md)** to keep the homepage crisp!

---

## v0.3.0 Two Open-Source Tracks (100% Open to the Community)

`v0.3.0` launches on a **clean blank canvas**, bundling two forward-looking open-source workflow presets and a clean WebGL2 3D viewport (drag-and-drop any `.glb` to inspect):

| Open-Source Track | Core Pipeline | Status & Open-Source Commitment |
| :--- | :--- | :--- |
| **Track 1 · Classic Bread (3DGS Photogrammetry)** | Multi-view Capture → COLMAP/SfM Calibration → 3DGS Training & Denoising → 2DGS/SuGaR Mesh Extraction & Hole-Filling → Headless Blender 10-View QA | Workbench presets, BYOK/official MCP connectivity modal, and verification links ready; full real-world scanning pipeline continuously open-sourced |
| **Track 2 · Agent Scratch Modeling (Default HD UV Reprojection)** | Turnaround Lock → **ImageGen Hidden Structure / UV Die-Cut** → Atomic Units → Native Quad Modeling → Assembly → Heatmap & 10-View QA → Surgical Repair | **End-to-end verified on real machines** (Fuji Apple + Wondersun Milk delivered); all scripts, Skills, and MCP loops continuously open-sourced |

👉 See full details in **[🗺️ Two Open-Source Tracks & Studio v0.3.0 Top 10 Features → docs/ROADMAP_V03.md](docs/ROADMAP_V03.md)**

---

<a name="quick-start"></a>

## 3-Line Quick Start

With **Python 3.10+** and **Blender 4.x / 5.x** installed, run from the repository root:

```shell
python -m pip install -e .
python run_pipeline.py studio --open
```

- Common commands, headless tests, and environment variables: **[⌨️ CLI Reference](docs/CLI_REFERENCE.md)** and **[⚙️ Capabilities · Env · BYOK](docs/CAPABILITIES_AND_ENV.md)**.
- Before handing modeling tasks to your Agent, have it read **[AGENTS.md](AGENTS.md)** and **[skills/hello-3dneko-pipeline/SKILL.md](skills/hello-3dneko-pipeline/SKILL.md)**.
- Graphics & AI 3D glossary (press `K` inside Studio): **[125-Term Glossary](docs/GRAPHICS_AND_3D_GLOSSARY.md)**; standalone hard-surface repair package: **[gre/README.md](gre/README.md)**.

---

## Licensing, Collaboration & Community Credits

- **Dual Licensing & Mandatory Attribution**: The orchestration host, frontend, pure-math kernel, and test suite (`run_pipeline.py`, `pipeline/`, `frontend/`, pure-math `gre/`, etc.) are licensed under **Apache-2.0** ([`LICENSE`](LICENSE) / [`NOTICE`](NOTICE)); isolated Blender and PyMeshLab subprocess workers (`blender_scripts/`, `gpl_workers/`, etc.) are licensed under **GNU GPL-3.0-or-later**. Pursuant to Apache-2.0 Section 4(d), any fork, repackaging, or commercial integration **must retain the original author attribution in [`NOTICE`](NOTICE) (GuanXuanCS / `@caishi490-pixel`)**.
- **Hiring & Commercial Partnerships**: The author is open to full-time, advisory, and custom engineering opportunities in **AI 3D automation pipelines, Blender/geometry algorithms, Technical Art (TA), and multi-Agent & MCP systems**. Commercial 3D/AI vendors interested in partnerships or sponsorship please contact `caishi490@gmail.com` first (see [CONTRIBUTING.md](CONTRIBUTING.md)).
- **Heartfelt Thanks to Community Contributors**:
  - **[@Lynays](https://github.com/Lynays)** (PR #21 / #27 / #29 / #30 Facial Expression Pipeline / #31 / #32 Obsidian Glass Double-Door Entrance & Rotating WebGL2 Blender Emblem)
  - **[@Cyrene-zhi](https://github.com/Cyrene-zhi)** (PR #28 Custom Pipeline Stages & Concurrency Lock Hardening)
  - **[@stoneforcolor-netizen](https://github.com/stoneforcolor-netizen)** (PR #22–#26 Offline CI, Swapped Atlas Fix & Module Decomposition)
  - **[@sanda-tt](https://github.com/sanda-tt)** (PR #2 / #3 / #20 Mesh QA Improvements & Linux Headless CPU Preview)
  - Pick up an open community task in **[COMMUNITY_TASKS.md](COMMUNITY_TASKS.md)**! If this project helped you, please leave a **Star** to support ongoing open-source development. (Top animated pixel catgirl signboard courtesy of [Moe-Counter](https://github.com/journey-ad/Moe-Counter))
