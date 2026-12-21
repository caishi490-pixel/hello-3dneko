# Hello 3DNeko (`hello-3dneko`) · v0.41

> [HelloNeko V0.41 · Windows x64](https://github.com/caishi490-pixel/hello-3dneko/releases/download/v0.41/HelloNeko-V0.41-Windows-x64.exe) · Windows 10/11 x64용 무설치 온라인 버전입니다. 로컬 메모리, 접이식 사이드바, GLB 미리보기, 온라인 커뮤니티 계정 및 채팅(api.helloneko.cn)을 제공합니다.


<p align="center">
  🌐 <a href="README.md">简体中文</a> ｜ <a href="README.en.md">English</a> ｜ <b>한국어</b>
</p>

<a name="qq-group"></a>

<div align="center">
  <img src="assets/community/qq_group_436039778.svg" alt="Hello 3DNeko QQ 커뮤니티 그룹 436039778" width="540" />
  <p><b>🐾 Hello 3DNeko 커뮤니티 QQ 그룹: <code>436039778</code></b> · AI 3D, Blender 지오메트리 엔지니어링, 셰이더(Shader) 및 멀티 에이전트 메모리 워크벤치를 함께 연구해 보세요</p>
</div>

> **Independent Open-Source Project · Created & Maintained by [GuanXuanCS (@caishi490-pixel)](https://github.com/caishi490-pixel)**  
> **Official Site**: [helloneko.cn](https://helloneko.cn) ｜ **QQ 그룹**: [`436039778`](#qq-group) ｜ **채용 / 후원 / 문의**: `caishi490@gmail.com` ｜ **저작권 표시**: [`NOTICE`](NOTICE)

## HelloNeko, 당신과 함께 성장하는 3D 창작 파트너

AI가 이미 3D 모델을 생성하고, 코드를 작성하며, Blender를 직접 조작해 모델링의 일부를 스스로 해낼 수 있게 된 지금 — 우리는 여전히 어떤 창작 도구를 필요로 할까요?

저희의 대답은 **HelloNeko**입니다.

모든 크리에이터가 자신을 잘 알고, 자신의 미감을 이해하며, 작품을 하나씩 만들어 갈수록 함께 성장하는 에이전트 워크벤치를 가질 수 있기를 바랍니다.

[v0.4 메모리 샌드박스 체험](neko_sandbox/README.md) · [현재 버전 알아보기](#current-version) · [빠른 시작](#quick-start) · [실제 구동 결과물 보기](docs/SHOWCASE_V03.md)

> **v0.4.0 · 메모리 샌드박스** — 저장소 루트에서 `python -m neko_sandbox.server --open`을 실행하세요. 「공정(工艺)」 탭에서 「시험 파라미터 채우기(填入试做参数)」를 눌러 저장한 뒤 「시험 제작(试做)」을 클릭하면 새 노드에서 머리카락 다발을 바로 비교할 수 있습니다. Studio 티켓과 로컬 GLB 파일로 4계층 메모리, 철회 및 체크포인트 이어하기를 직접 테스트해 볼 수 있습니다. [사용 및 검증 가이드](neko_sandbox/README.md) · [릴리스 노트](docs/RELEASE_v0.4.0.md)
>
> 아래 내용은 5계층 아키텍처 비전입니다. 현재 버전의 파라미터 기반 시험 제작은 절차적 예제 머리카락 다발에 한정되며, 전체 에이전트 스웜(Swarm), 임의 모델링 공정의 자동 학습 및 프로젝트 간 전이는 계속 설계·개발 중입니다.

### 1계층 · 최소화 모델링 유닛 (Atomic Modeling Units)

완성된 캐릭터 하나는 과연 무엇으로 이루어져 있을까요?

머리카락 한 가닥, 단추 하나, 옷깃 한 조각, 심지어 금속 표면의 미세한 긁힘이나 치맛단 끝의 주름까지 모두 그 일부입니다.

복잡한 모델링 작업을 독립적으로 생성·수정·검증·재사용할 수 있는 최소 모델링 단위로 분해하여, 에이전트가 공들일 가치가 있는 모든 디테일을 깊이 있게 다룰 수 있도록 합니다.

### 2계층 · 지능형 이해 및 시맨틱 주석 (Semantic Annotation)

캐릭터 원화를 마주하면 에이전트는 화면 속 공간 구조, 재질 특성, 파츠 간 관계와 디자인 의도를 파악하고 구조화된 주석을 남깁니다.

어디가 부드러운 직물이고 어디가 단단한 금속인지, 어디에 본(Bone) 리깅이 필요하고 어디에 물리 시뮬레이션이 필요한지 판단하며, 이 분석은 이후 모델링 공정의 기준이 됩니다.

### 3계층 · Agent Swarm (멀티 에이전트 군집)

모델링 유닛과 작업 주석이 준비되면 Swarm이 가동됩니다.

각기 다른 역할을 맡은 에이전트들이 지오메트리 구조, 사각면(Quad) 토폴로지, 재질·셰이딩, 본 웨이트, 물리 시뮬레이션, 품질 검수(QA)를 분담해 수행합니다. 서로 결과를 교환하며 문제가 발견되면 즉각 재작업을 요청합니다.

전문 모델링 팀의 협업 방식을 모든 개인 크리에이터의 워크벤치 안으로 가져오는 것이 목표입니다.

### 4계층 · 메모리와 지식 축적 (Memory & Knowledge Distillation)

HelloNeko의 가장 핵심적인 설계 중 하나로, 서로 연동되는 네 가지 메모리 시스템을 구축했습니다.

- **공정 메모리 (Craft Memory)**: 검증된 제작 기법과 워크플로를 축적합니다.
- **재작업 메모리 (Rework Memory)**: 과거에 겪었던 오류, 수정 과정과 해결책을 기록합니다.
- **미감 메모리 (Aesthetic Memory)**: 크리에이터 개인의 취향과 스타일 기준을 점차 이해합니다.
- **워크벤치 메모리 (Workbench Memory)**: 자주 쓰는 도구, 에셋, 노드와 작업 습관을 기억합니다.

예를 들어 예전에 앞머리 한 가닥에 선을 그으며 *"위쪽은 덩어리를 유지하고, 끝부분만 갈라지게 해 줘"*라고 수정한 적이 있다고 해 봅시다. 다음에 비슷한 스타일의 캐릭터를 만들 때, Neko가 지난번 수정 전후 비교를 먼저 펼쳐 보이며 *"이번에도 이 방식으로 해 볼까요?"*라고 물어봐 주길 바랍니다.

모든 수정과 반려, 승인 통과가 다음 창작의 소중한 경험으로 남습니다. **그리고 그 경험의 주권은 온전히 크리에이터 본인에게 있습니다.**

### 5계층 · 지속적으로 성장하는 워크플로

오늘 에이전트에게 머리카락 한 다발 만드는 법을 가르쳐 주면, 내일은 그 경험을 다른 캐릭터에 응용해 볼 수 있습니다.

더 뛰어난 생성 모델이나 새로운 렌더러, 오픈소스 모델링 알고리즘이 등장할 때마다 기존 파이프라인에 자연스럽게 연결해 워크벤치의 역량을 확장하고자 합니다.

기반 모델은 교체될 수 있고 도구는 업데이트될 수 있지만, 당신과 에이전트가 함께 쌓아 올린 경험은 그대로 남습니다.

---

저희는 미래의 창작 도구가 기억을 품고, 미감을 이해하며, 함께 협업하고, 언제든 피드백을 받아들일 수 있어야 한다고 믿습니다.

언젠가 완전히 새로운 프로젝트를 열었을 때, 그저 가볍게 한마디만 건네면 되는 날이 오기를 바랍니다.

> **「Neko, 우리 늘 하던 방식대로 가자.」**

그러면 어디서부터 시작해야 할지 이미 알고 있을 것입니다.

저희는 차갑고 건조한 일회성 유틸리티를 넘겨주고 싶지 않습니다.

수많은 작품을 크리에이터와 함께 걸어갈 수 있는 동반자를 만들고 싶습니다.

**함께 창작할수록, 당신을 더 잘 이해하는 워크벤치.**

**이것이 바로 HelloNeko입니다.**

---

<p align="center">
  <b>📑 문서 내비게이션:</b>
  <b>🏠 메인 개요 (현재)</b> ｜
  <a href="docs/SHOWCASE_V03.md">🎨 v0.3.0 최신 결과물 갤러리</a> ｜
  <a href="docs/ROADMAP_V03.md">🗺️ 두 가지 오픈소스 트랙 & Studio 신기능</a> ｜
  <a href="docs/CAPABILITIES_AND_ENV.md">⚙️ 기능 총람 · 환경 · BYOK</a> ｜
  <a href="docs/ARCHIVE_LEGACY.md">📜 v0.1–v0.2 이전 성과 아카이브</a> ｜
  <a href="docs/CLI_REFERENCE.md">⌨️ CLI 매뉴얼</a>
</p>

---

<a name="current-version"></a>

## 어떤 프로젝트인가요? (30초 요약)

**Hello 3DNeko**는 멀티모달 에이전트(Antigravity / Codex / Claude Code 등)와 크리에이터를 위한 **오픈소스 AI 3D 자동화 제작 및 품질 검수(QA) 워크벤치**입니다.

프로세스 분리형 헤드리스 Blender, 네이티브 WebGL2 오프라인 워크벤치, 내장 `/mcp` (JSON-RPC 2.0)를 통해 어떤 에이전트든 3D 제작 전 공정 폐루프를 직접 실행할 수 있습니다.

```text
ImageGen UV 전개도 / 삼면도 생성 ──▶ 최소 유닛 100% 순수 사각면 모델링 ──▶ 기본 HD UV 재투영 ──▶ 헤드리스 Blender 10뷰 OPTIX 렌더링 & WebGL2 검수 ──▶ 국소 정밀 수정
```

- **핵심 기능 100% 무료·오프라인**: 로컬 `Python >= 3.10` + `Blender 4.x / 5.x`만 있으면 충분합니다. 외부 Blender 애드온, 외부 CDN, 숨겨진 API 비용이 전혀 없습니다.
- **즉시 사용 가능한 크로스 머신 에이전트 규약**: [AGENTS.md](AGENTS.md) 및 [hello-3dneko-pipeline Skill](skills/hello-3dneko-pipeline/SKILL.md)을 기본 내장하여 **고해상도 UV 재투영**, **자율 ImageGen UV 전개도 생성**, **Studio 실시간 시각화**를 기본 활성화합니다.

---

## v0.3.0 실제 구동 결과물 미리보기

> 아래 결과물은 모두 멀티모달 에이전트가 본 저장소의 `에이전트 기초 모델링` + `ImageGen UV 전개도` + `HD UV 재투영` + 헤드리스 Blender 5.1.1 (OPTIX) 폐루프로 생성하고 Studio 10뷰 및 WebGL2 3D 뷰포트에서 실기 검증을 마친 에셋입니다. 👉 **[전체 고해상도 갤러리 및 실측 수치 보기 → docs/SHOWCASE_V03.md](docs/SHOWCASE_V03.md)**

| 1. ImageGen 직교 UV 전개도 | 2. 완다산 순우유 · 3D 완성본 (4K UV 재투영) | 3. 후지 사과 · 기초 모델링 메인 뷰 | 4. 100% 순수 사각면 · 비다양체 0개 |
| :---: | :---: | :---: | :---: |
| ![Wondersun DieCut](assets/showcase/v03/01_Wondersun_Milk_DieCut_UV.png) | ![Wondersun Milk Hero](assets/showcase/v03/02_Wondersun_Milk_Hero_Front.png) | ![Fuji Apple Hero](assets/showcase/v03/06_Fuji_Apple_Hero_Front.png) | ![Fuji Apple Wireframe](assets/showcase/v03/08_Fuji_Apple_Quad_Wireframe.png) |
| **Codex `image_gen` 오탈자 없는 전개도** | **2,106면 · 100% 사각면 · 비다양체 0개** | **4,236면 · 100% 사각면 · 비다양체 0개** | **Coons 패치 마감 · Studio 10뷰 직출** |

> 🔎 이전 **v0.1–v0.2 캐릭터 삼면도, 500k→15k 폐루프 리토폴로지, 4K 코르셋 고해상도 UV 재투영, GRE 하드서피스 평면 정밀 보정** 기록은 메인 화면을 깔끔하게 유지하기 위해 **[📜 이전 성과 아카이브 → docs/ARCHIVE_LEGACY.md](docs/ARCHIVE_LEGACY.md)**에 별도로 정리해 두었습니다.

---

## v0.3.0 두 가지 오픈소스 트랙 (커뮤니티 전면 공개)

`v0.3.0`은 **깔끔한 빈 캔버스**로 시작하며, 두 가지 미래 지향 오픈소스 워크플로 프리셋과 순수 WebGL2 3D 뷰포트(`.glb` 드래그 앤 드롭 즉시 확인)를 기본 제공합니다.

| 오픈소스 트랙 | 핵심 파이프라인 | 현재 상태 및 오픈소스 약속 |
| :--- | :--- | :--- |
| **트랙 1 · 클래식 브레드 (3DGS 가우시안 스플래팅)** | 다각도 촬영 → COLMAP/SfM 캘리브레이션 → 3DGS 학습·노이즈 제거 → 2DGS/SuGaR 메시 추출 및 홀 채우기 → 헤드리스 Blender 10뷰 검수 | 워크벤치 프리셋, BYOK/공식 MCP 연결 점검 모달 및 검증 링크 준비 완료; 전체 실사 스캔 파이프라인 지속 공개 |
| **트랙 2 · 에이전트 기초 모델링 (기본 HD UV 재투영)** | 삼면도 확정 → **ImageGen 숨은 구조 / UV 전개도** → 최소 모델링 유닛 → 네이티브 사각면 모델링 → 조립 → 히트맵 & 10뷰 검수 → 국소 수정 | **전 구간 실기 구동 검증 완료**(후지 사과 + 완다산 순우유 실기 산출물 전달); 모든 스크립트·Skill·MCP 루프 지속 공개 |

👉 자세한 내용은 **[🗺️ 두 가지 오픈소스 트랙 & Studio v0.3.0 10대 신기능 → docs/ROADMAP_V03.md](docs/ROADMAP_V03.md)**에서 확인하세요.

---

<a name="quick-start"></a>

## 3줄 명령으로 빠른 시작

**Python 3.10+** 및 **Blender 4.x / 5.x**가 설치된 환경에서 저장소 루트에서 아래 명령을 실행하세요.

```shell
python -m pip install -e .
python run_pipeline.py studio --open
```

- 주요 명령어, 헤드리스 테스트 및 환경 변수 설정: **[⌨️ CLI 명령 레퍼런스](docs/CLI_REFERENCE.md)** · **[⚙️ 기능 총람 · 환경 · BYOK](docs/CAPABILITIES_AND_ENV.md)**
- 에이전트에게 모델링 작업을 맡기기 전에 먼저 **[AGENTS.md](AGENTS.md)**와 **[skills/hello-3dneko-pipeline/SKILL.md](skills/hello-3dneko-pipeline/SKILL.md)**를 읽도록 안내하세요.
- 그래픽스 & AI 3D 용어 사전(Studio 내에서 `K` 키): **[125개 핵심 용어집](docs/GRAPHICS_AND_3D_GLOSSARY.md)** · 독립 하드서피스 정밀 보정 서브패키지: **[gre/README.md](gre/README.md)**

---

## 라이선스 경계, 협업·채용 문의 및 커뮤니티 감사 인사

- **듀얼 라이선스 및 저작권 표시 의무**: 메인 오케스트레이션 레이어, 프론트엔드, 순수 수학 커널 및 테스트(`run_pipeline.py`, `pipeline/`, `frontend/`, 순수 수학 `gre/` 등)는 **Apache-2.0**([`LICENSE`](LICENSE) / [`NOTICE`](NOTICE))을 따르며, Blender 및 PyMeshLab 프로세스 분리 실행 영역(`blender_scripts/`, `gpl_workers/` 등)은 **GNU GPL-3.0-or-later**을 따릅니다. Apache-2.0 제4조 (d)항에 따라 모든 포크, 재패키징 및 상업적 통합 시 **[`NOTICE`](NOTICE)에 명시된 원저작자 표시(GuanXuanCS / `@caishi490-pixel`)를 반드시 유지**해야 합니다.
- **채용 및 상업적 협력**: 원저작자는 **AI 3D 자동화 파이프라인, Blender/지오메트리 알고리즘 엔지니어링, 테크니컬 아트(TA), 멀티 에이전트 & MCP 시스템 엔지니어링** 분야의 정규직·자문·맞춤형 개발 기회에 열려 있습니다. 상업적 3D/AI 기업의 협력 또는 후원 문의는 먼저 `caishi490@gmail.com`으로 연락해 주세요([CONTRIBUTING.md](CONTRIBUTING.md) 참고).
- **커뮤니티 기여자 여러분께 깊이 감사드립니다**:
  - **[@Lynays](https://github.com/Lynays)** (PR #21 / #27 / #29 / #30 페이셜 표정 파이프라인 / #31 / #32 옵시디언 글래스 양문형 인트로 & 회전 WebGL2 Blender 로고)
  - **[@Cyrene-zhi](https://github.com/Cyrene-zhi)** (PR #28 커스텀 파이프라인 스테이지 및 동시성 락 강화)
  - **[@stoneforcolor-netizen](https://github.com/stoneforcolor-netizen)** (PR #22–#26 오프라인 CI, 아틀라스 스왑 버그 수정 및 모듈 분리)
  - **[@sanda-tt](https://github.com/sanda-tt)** (PR #2 / #3 / #20 메시 QA 개선 및 Linux 헤드리스 CPU 프리뷰)
  - **[COMMUNITY_TASKS.md](COMMUNITY_TASKS.md)**에서 참여할 수 있는 커뮤니티 과제를 확인해 보세요! 이 프로젝트가 도움이 되셨다면 지속적인 오픈소스 개발을 응원하는 마음으로 **Star**를 눌러 주세요! (상단 움직이는 픽셀 네코미미 피켓은 [Moe-Counter](https://github.com/journey-ad/Moe-Counter) 스타일을 기반으로 제작되었습니다)
