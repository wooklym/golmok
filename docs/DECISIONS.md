# 결정 기록 (Decision Log)

형식: `D-번호 | 상태 | 날짜`. 상태는 **승인**, **제안**(승인 대기), **확인 요청**, **보류**, **폐기** 중 하나다.
근거는 `docs/research/`와 `docs/ARCHITECTURE.md`에 있다.

## 최우선 원칙 (2026-09-24 승인)

> **게임 퀄리티가 최우선이다.** 개발 난이도와 비용보다 퀄리티를 우선한다.
> 선택지가 갈리면 "최종 화면 품질이 더 높은 쪽"을 기본값으로 삼는다.

---

### D-001 | 승인 | 2026-09-24 — Google Photorealistic 3D Tiles를 쓰지 않는다
- 서울에는 3D 메시가 없다. 약관상 캐싱, 추출, 파생, 오프라인 사용, Google 외 지도와의 혼용이 모두 금지된다(01 문서).

### D-002 | 승인 | 2026-09-24 — 비상업 라이선스 코드와 가중치는 제품 파이프라인에 넣지 않는다
- 제외 대상: Inria 3DGS 계열, CityGaussian, PGSR, MASt3R/DUSt3R, Pi3, SuperPoint/SuperGlue, InsightFace 가중치.
- AGPL 도구(Ultralytics, OpenMVS, OpenSplat)는 서버 파이프라인에서 쓰지 않는다.
- 새 의존성을 추가할 때는 LICENSE 원문을 확인하고 이 문서에 기록한다.
- 상용 툴(RealityScan, Postshot, 서드파티 UE 플러그인)은 **EULA와 배포 조건**을 확인하고 기록한다.
- 촬영·베이스맵 도구 공통 의존성(`tools/pyproject.toml` 기본·`basemap` extra, 게임 패키지에는 들어가지 않음): **opencv-python** 5.0 — 래퍼 MIT + OpenCV 바이너리 Apache-2.0(동봉 서드파티 중 LGPL 항목은 macOS 휠의 libgnutls 등에만 해당; Windows/Linux 휠은 libvpx·libpng·zlib 등 BSD/zlib 계열) [확인: wheel 동봉 LICENSE.txt·LICENSE-3RD-PARTY.txt 원문, https://github.com/opencv/opencv/blob/4.x/LICENSE], **numpy** 2.4 — BSD-3-Clause(+0BSD/MIT/Zlib/CC0 부속) [확인: wheel `License-Expression`, https://github.com/numpy/numpy/blob/main/LICENSE.txt], **Pillow** 12 — MIT-CMU(HPND) [확인: wheel `License-Expression`, https://github.com/python-pillow/Pillow/blob/main/LICENSE], **exifread** 3.5 — BSD-3-Clause, **rasterio** 1.4 — BSD-3-Clause, **pyshp** 3.1 — MIT, **mapbox-earcut** 2.1 — ISC, **piexif** 1.1 — MIT, **pygltflib** 1.16 — MIT(개발 전용) [확인: 각 wheel `*.dist-info/licenses/` 원문]. 2026-09-25 확인(V-02에서 `basemap/ngii.py`가 OpenCV 템플릿 매칭을 새로 쓰면서 기록).
- 로컬 데이터 도구 `golmok-zone`(WP-02, `zone` extra — 게임 패키지에는 들어가지 않음): **jsonschema** 4.26 — MIT, 의존 **referencing**·**jsonschema-specifications**·**rpds-py** — MIT(모두 Julian Berman), **attrs** — MIT [확인: 각 wheel의 `*.dist-info/licenses/` 원문, https://github.com/python-jsonschema/jsonschema/blob/main/COPYING]. `basemap`과 같이 쓰는 **pyproj** 3.7 — MIT(동봉 PROJ — MIT/X 계열), **shapely** 2.1 — BSD-3-Clause(동봉 GEOS — **LGPL-2.1**, 동적 라이브러리로 링크돼 도구로 쓰는 데 제약 없음. 게임에 동봉하지 않는다) [확인: wheel 동봉 LICENSE·LICENSE_proj·LICENSE_GEOS 원문]. 2026-09-24 확인.
- 재구성 후처리 `golmok-mesh`/`golmok-splat`(WP-03, `mesh`·`splat` extra, 로컬 도구): **trimesh** 4.x — MIT, **fast-simplification** 0.2 — MIT(PyVista; 내장 Fast-Quadric-Mesh-Simplification도 MIT), **scipy** 1.x — BSD-3-Clause [확인: 각 wheel `*.dist-info` 라이선스 원문, 2026-09-24]. **open3d(MIT)는 쓰지 않기로 판단**: Linux 휠이 시스템 libEGL을 요구해 CI·헤드리스에서 import가 실패했고 dash/flask 등 웹 스택을 끌고 온다. 필요한 기능(바닥 평면 RANSAC)은 numpy로 구현. pymeshlab(GPL)은 WP 스펙대로 제외. 3D Tiles 출력의 splat 인코딩은 Khronos `KHR_gaussian_splatting` README(Ratified) 원문을 따른다.
- 로컬 정합 도구 `golmok-align`(WP-07, `align` extra — 게임 패키지에는 들어가지 않음): **trimesh** 5.1 — MIT [확인: wheel 동봉 LICENSE.md 원문, https://github.com/mikedh/trimesh/blob/main/LICENSE.md], **scipy** 1.17 — BSD-3-Clause [확인: wheel 동봉 LICENSE.txt, https://github.com/scipy/scipy/blob/main/LICENSE.txt]. **open3d(MIT)는 쓰지 않는다**: 리눅스 CI 러너에 libEGL이 없어 import가 실패하므로 ICP를 numpy/scipy로 직접 구현했다. 2026-09-24 확인.
- WP-13 사운드 출처 조사(2026-09-27, Astra [#28](https://github.com/wooklym/golmok/pull/28)): Freesound CC0 1.0 7항목과 CC-BY 4.0 예비 항목의 개별 페이지 및 라이선스 법문을 확인했다(`research/10-ambience-sources.md`). **아직 소스 채택·파일 반입 없음**, 새 런타임/도구 의존성도 없음. 채택 후 실제 파일별 저자·URL·라이선스/버전·확인일·수정 내역을 `Content/Golmok/Audio/ATTRIBUTION.md`와 배포 크레딧에 남긴다. CC0는 법문상 표기 의무가 없지만 제3자 권리 확인을 대체하지 않는다. 유료 BOOM 음원은 완성 게임 사용권과 원본/가공 파일 공유 금지가 구분되고 EULA §3 'Real-time Exploitation' 조항이 있어 공개 저장소에 넣지 않으며 구매 전 적용 범위를 확인한다. 구매·계정·약관 동의는 실행하지 않았다.
- WP-13 13b(2026-09-28, Astra [#34](https://github.com/wooklym/golmok/pull/34)): 현재 `Content/Golmok/Audio/src/` WAV 7개는 프로젝트의 **결정적 합성 플레이스홀더**(`tools/scripts/make_placeholder_audio.py`, 기존 numpy 의존성, 48 kHz PCM16 mono, 합계 1,280,308바이트, LFS). 출처 표기 `project-generated`는 외부 라이선스 채택이나 CC0 권리 포기 선언이 아니다. Freesound CC0 청취 후보 7개의 조사·채택 기록은 13a 그대로이고 원본 다운로드·계정 약정은 하지 않았다(소유자 결정 대기). 출처·저자·라이선스 URL·수정 내역은 `Config/Golmok/audio.json` → `ATTRIBUTION.md`/`Credits/audio-credits.txt` 파이프라인으로 보존한다. 새 런타임/도구 의존성 없음. 패키징은 `DefaultGame.ini` `+DirectoriesToAlwaysCook=(Path="/Game/Golmok/Audio")` 훅(`[WP-13 hook]`).
- 베이스맵 `golmok-basemap contour-dem`(2026-09-25, `basemap` extra)도 위의 **scipy**(BSD-3-Clause)를 쓴다(TIN 보간·가우시안 필터). 게임 패키지에는 들어가지 않는다.
- 캐릭터 애니메이션 에셋(V-08, 2026-09-26 PC 세션이 브라우저로 원문 확인 — **사용자 재확인 필요**, 인용 전문은 `runbooks/pc-verify-animation.md` §8 표 1): **Game Animation Sample(GASP, Epic Games)** — Fab **Standard License**, 무료 [확인: Fab 리스팅 https://www.fab.com/listings/880e319a-a59e-4ed2-b268-b32dac7fa016 "License terms: Standard License", Fab EULA https://www.fab.com/eula (영문 지배)]. 허용: 사용·복제·수정(§3(a) "privately use, reproduce, display, perform, and modify"), 프로젝트에 통합한 배포 — 비디오 게임 등 일반 공개 배포 포함(§4(c)). 조건·금지: **독자 재배포 금지**(§5(a) — 협업자·비공개 저장소만; 이 저장소는 공개라 **원본 에셋을 커밋하지 않는다**), GPL/LGPL(동적 링크 제외)/CC-BY-SA 콘텐츠와 결합 금지(§6(a)), 리스팅 표기 "언리얼 엔진 전용 콘텐츠", "AI 사용 허용: 아니요"(NoAI, §6(b)(vii)). **템플릿 마네킹**(`SKM_Manny_Simple`·`ABP_Unarmed`, 엔진 `Templates/` 동봉) — UE EULA의 **Examples**(§1)로 §5(b) "You may Distribute Examples (including as modified by you) in Source Code or object code to any third party." [확인: https://www.unrealengine.com/eula/unreal]. Fab 에셋은 UE EULA 대상이 아님(§1). 어느 안을 채택하든 GPL/CC-BY-SA 콘텐츠·코드와의 결합 금지는 두 EULA 공통(§6).
- 개발·CI 전용 도구(제품에 포함되지 않음, WP-01): **ruff** — MIT [확인: https://github.com/astral-sh/ruff/blob/main/LICENSE], **3d-tiles-validator**(CesiumGS, `npx`로 CI에서만 실행) — Apache-2.0 [확인: https://github.com/CesiumGS/3d-tiles-validator/blob/main/LICENSE.md]. 2026-09-24 원문 확인.

- WP-18 컨셉 자료(2026-09-27 병합 기록): **OpenAI 내장 image_gen** 출력은 공개 컨셉 JPG7장에만 사용한다. [약관·저작물성·표시 확인과 한계](design/character-concept.md#a5-권리-점검)를 따르며 최종 에셋/비침해 보증으로 취급하지 않는다. UE 템플릿 Manny/Quinn은 기존 설치에서 로컬 복사하고 원본을 커밋하지 않는다. Meshy/VRoid/VRM4U/MetaHuman/Fab 구매·신규 라이선스 의존성은 채택하지 않았다. 외주 계약과 비공개 에셋 보관은 D-018 ② 이후 항목별로 기록한다.

### D-003 | 승인 | 2026-09-24 — 엔진: **Unreal Engine 5 + Cesium for Unreal**
- **이유**: Lumen, Nanite, 캐릭터 애니메이션, 포스트프로세스 덕분에 비주얼 상한이 웹 스택보다 압도적이다(퀄리티 최우선 원칙).
- **타깃 플랫폼**: 1차는 **고사양 PC(Windows)**다. 모바일은 Phase 2 이후에 재평가한다.
- **버전 고정**: **UE 5.8.3(Launcher 바이너리) + Cesium for Unreal 2.29.x**(07 문서).
  - 5.8은 UE5의 마지막 예정 메이저다.
  - XGRIDS 플러그인이 바이너리라서 엔진 소스는 수정하지 않는다.
  - 버전 업그레이드는 별도 결정으로 다룬다.
- **개발 방식**
  - 게임 로직은 **C++**(프로젝트 모듈)로 쓴다.
  - 에디터 자동화(임포트, 배치, 머티리얼 설정, 빌드)는 **Unreal Python**으로 쓴다.
  - **Blueprint는 최소화**한다. 애니메이션 BP나 UI 바인딩처럼 불가피한 곳에만 쓰고, 로직은 C++로 올린다.
  - 바이너리 에셋은 **Git LFS**로 관리한다. `.uasset`과 `.umap`은 lockable로 지정하고, UEGitPlugin을 쓴다.
  - 원본 사진·영상, RealityScan 프로젝트, .ply 원본은 git에 넣지 않는다.
- **스파이크 1.0(환경 표현 방식 확정)**: 같은 골목 데이터로 아래 세 방식을 비교한다.
  - (a) RealityScan 메시 → Nanite + Lumen
  - (b) Gaussian splat → Cesium for Unreal splat LOD
  - (c) splat → 서드파티 UE 플러그인(1순위 XGRIDS LCC4Unreal, 2순위 Volinga)
  - 평가 기준: 시각 품질, 캐릭터 그림자·조명 통합, 이음새, fps. 상세 기준은 ROADMAP 1.0.
  - 사전 조사로 예상되는 결과(07 문서):
    - (b)는 Cesium splat 머티리얼이 **Unlit/Translucent**라서 캐릭터 그림자를 받지 못한다. 근경에는 불리할 것이다.
    - (c)의 XGRIDS는 **Lit + ProxyMesh**로 그림자를 받는다.
    - (a)는 출시된 스캔 기반 게임들이 쓰는 검증된 기준선이다.
    - 따라서 **"(a) 메시 기본 + (c) splat 부분 보강" 하이브리드**가 유력하다. 최종 판단은 측정 후에 한다.
- **웹 스택(Three.js/CesiumJS)은 내부 검수 뷰어 용도로만 쓴다.**
- 03 문서의 웹 추천안은 이 결정으로 대체됐다.

### D-004 | 승인 | 2026-09-24 — 베이스맵: GIS건물통합정보 LOD1 + NGII DEM·정사영상, S-Map 병행
> D-031(2026-12-02, 소유자 지시): 아래 "플레이 구역은 전부 실촬영으로 채운다"와 S-Map 병행은 보류한다. Phase 1 플레이 구역은 공공데이터 + 절차적 메시 + CC0 재질로 짓는다. 본문은 이력으로 둔다.
- **역할 한정**: LOD1 박스는 **파일럿 지역 "바깥 배경"으로만** 쓴다. **플레이 구역은 전부 실촬영으로 채운다.**
- **박스 느낌 숨기기**
  - 층수와 용도에 따른 **절차적 파사드**(창, 층 띠, 1층 상가 패턴)를 Unreal 머티리얼로 만든다. World-aligned이고 층고를 기준으로 한다.
  - 원경 안개(Exponential Height Fog), 대기 산란, 조명(역광·실루엣 위주 구도)을 쓴다.
  - 플레이 구역 경계에서 시선 방향으로 보이는 배경 블록은 우선순위를 높여 디테일을 올린다.
- **B안(S-Map)**: 병행한다. 문의 초안은 `docs/outreach/smap-inquiry-draft.md`에 있고 **사용자가 직접 발송**한다. 협의가 진행되면 계약 검토는 D-009에 따라 그 시점에 자문한다.
- 출처 표시(공공누리 1유형)는 크레딧에 넣는다.

### D-005 | 승인(수정) | 2026-09-24 — 재구성 파이프라인
> D-023(2026-11-27): Mac에서는 무료 대체 도구(COLMAP·Brush·Object Capture·Cesium)를 스파이크 후보로 쓴다. 아래 본문은 Windows 경로·이력으로 둔다.
- **MVP(Phase 1, 사용자가 직접 처리)**
  - 메시: **RealityScan 2.x**. 연매출 $1M 미만 무료이며, 약관 원문은 설치 시 확인한다.
  - splat 학습: **Postshot**. 상업 사용과 PLY 내보내기에는 Indie 이상, 4K 초과 이미지와 CLI에는 **Studio**가 필요하다. **최고 품질 설정을 위해 Studio**로 한다.
  - Postshot UE 플러그인은 게임 배포가 불가하므로 **쓰지 않는다.** Postshot은 학습과 내보내기 전용이다.
  - 카메라 포즈는 RealityScan 정렬 결과를 COLMAP/XMP로 내보내 Postshot에 넣는다. 이렇게 하면 **메시와 splat이 같은 좌표계**를 공유한다.
- **Phase 2**: 서버 자동화 파이프라인(COLMAP + gsplat, D-002 기준 준수)을 구축한다.
- **보관**: 원본 사진(RAW + JPG), 원본 영상, RealityScan 프로젝트, **학습 결과 .ply 원본**을 모두 보관한다. 외장 디스크 2곳과 비공개 버킷에 두고, git에는 넣지 않는다.
- **개인정보 처리**: RealityScan/Postshot에 넣기 전에 얼굴·번호판 블러를 적용한다(05 문서). MVP에서는 로컬 스크립트로 처리한다(EgoBlur, Apache 2.0).

### D-006 | 승인(수정 2) | 2026-09-24 — 연산 환경: **사용자의 Windows PC를 주 처리 머신으로 쓴다**
> D-022로 대체(2026-11-27). 아래 본문은 이력으로 둔다. 재구성 도구의 Mac 대체는 D-022 ④에서 소유자 결정을 기다린다.
> D-023(2026-11-27): 재구성 도구의 무료 Mac 대체는 소유자 지시로 스파이크 후보로 들였다. V-05 뒤 최종 스택 변경과 지출·약관·사실 확인 항목은 소유자에게 남는다.
- **원칙**: 학습 해상도와 반복 수를 줄이지 않는다.
  - Postshot: `max-image-size 0`(원본), SH 3, AA 켬, 수렴할 때까지 스텝을 늘린다.
  - RealityScan: High detail, 원본 해상도.
- **결정(2026-09-24)**: RealityScan, Postshot, UE 개발을 **사용자의 Windows PC**에서 돌린다.
  - Postshot은 Windows + NVIDIA 전용이다. 로컬 GUI 실시간 프리뷰가 품질 조정에 가장 유리하다.
  - **사양 확인 대기**: CPU, RAM, GPU(모델·VRAM), 저장공간. 권장 사양은 07 문서 §2이며, Ryzen 9 9950X / 128GB / RTX 5090 32GB다.
    - Postshot은 **NVIDIA RTX 2060 이상**(CC 7.5)이 필수다.
    - 사양이 권장보다 낮으면 병목에 따라 결정한다. 부품 업그레이드(GPU나 RAM)와 클라우드 보조 중에서 고른다.
- **사용자 PC 현재 사양(2026-09-24 확인)**
  - CPU: Ryzen 5 7500F(6코어)
  - RAM: 32GB DDR5-5200
  - GPU: **RTX 5060 8GB**
  - 저장공간: SSD 1TB(약 740GB 여유)
  - OS: Windows 11 Home
  - 메인보드: A620 계열로 보임(사진에서 잘림, 확인 필요)

  | 작업 | 현재 사양으로 | 판단 |
  |---|---|---|
  | UE 5.8 개발(C++, 에디터) | Epic 최소 요구(32GB, DX12, RTX)를 충족한다. 셰이더·C++ 컴파일은 6코어라 느리다 | **가능** |
  | UE 고품질 골목(Nanite + Lumen + 8K VT) | VRAM 8GB가 병목이다. 편집과 1080p~1440p 확인은 가능하지만, 4K Lumen 품질 검증은 어렵다 | **제한적** |
  | RealityScan(사진 약 1,300장) | CUDA 사용 가능. RAM 32GB는 약 4,000장까지 권장 범위다[2차]. CPU 6코어라 느리다 | **가능(느림)** |
  | **Postshot 최고 품질**(원본 해상도, 큰 splat 예산) | 8GB VRAM으로는 이미지 크기나 splat 수를 줄여야 한다 → **품질 원칙과 충돌** | **부족** |
  | 원본 보관 | 촬영 1회에 100~150GB, RealityScan 캐시와 UE DDC까지 더하면 1TB로는 몇 번 못 버틴다 | **부족** |

  - **업그레이드 우선순위**(퀄리티 기준):
    1. **GPU**: RTX 5090 32GB. 차선은 16GB급(5080/5070 Ti). 5090은 대용량 파워와 케이스 공간이 필요하므로 **파워 용량과 케이스 길이를 먼저 확인**한다.
    2. **저장장치**: NVMe 2TB 이상 추가 + 백업용 외장 디스크.
    3. **RAM**: 64GB 이상. A620 보드는 슬롯이 2개인 경우가 많아 **2×32GB 이상 키트로 교체**하게 된다.
    4. CPU: 가장 후순위다. AM5라서 소켓은 같지만 A620 보드의 전원부 한계 때문에 고성능 CPU는 보드 확인이 먼저다.
  - **업그레이드 전 운영안**:
    - RealityScan, UE 개발, Postshot 미리보기는 **로컬**에서 한다.
    - **Postshot 최종 학습(원본 해상도)은 AWS g6e Windows(L40S 48GB, 서울)**에서 한다.
    - RTX 5060 PC는 **저사양 기준 측정기**로 활용한다(스파이크 fps 측정에서 하한선 역할).
- **클라우드는 보조**로 쓴다(대량·병렬 처리, 또는 로컬 VRAM 부족 시).
  - Windows가 필요한 작업(Postshot, RealityScan): **AWS g6e Windows, 서울 리전**
  - Linux 작업(Phase 2 gsplat, 변환): **RunPod**. RunPod은 Linux 컨테이너만 제공하므로 Postshot은 돌릴 수 없다.
- **작업 방식**: 이 클라우드 세션은 사용자 PC에 접근할 수 없다. UE 빌드, RealityScan/Postshot 실행, 로컬 스크립트 작업은 **사용자 PC에서 도는 Claude Code 세션**(Claude Desktop 앱, 또는 프로젝트 폴더에서 `claude remote-control`)으로 진행한다. 문서와 설계 작업은 어느 세션에서 해도 된다.

### D-007 | 승인 | 2026-09-24 — 호스팅
- MVP는 비공개로 운영하고, 공개할 때는 국내 리전을 쓴다.
- 비공개 원칙에 따라, 원본(얼굴·번호판 포함)이나 블러 처리 전 데이터를 **외부 서비스(Cesium ion 등)에 올리지 않는다.** 스파이크 (b)는 블러 처리한 결과 또는 로컬 변환기로만 진행한다.

### D-008 | 승인(수정) | 2026-09-24 — 지역: **"가는 곳마다 찍어 올리는" Zone 누적 방식 + MVP 홈 Zone 1곳**
> D-031(2026-12-02, 소유자 지시): Phase 1 홈 Zone은 연남동이고, 골목 구역은 촬영물이 아니라 공공데이터로 Opus가 고른다. 촬영 누적(Zone 백로그)은 "실촬영 트랙"으로 보류한다. 본문은 이력으로 둔다.
- **사용자 방침**: 한 동네로 고정하지 않고 **사용자가 가는 곳마다 골목을 찍어 올린다.** 후보는 연남동, 한남동, 신사동 등이다.
- **설계상 문제 없음**: ARCHITECTURE의 Zone 모델은 원래 Zone을 서로 독립된 단위(각자 좌표와 매니페스트를 가짐)로 설계했다. 흩어진 골목들이 서울 지도 위에 하나씩 쌓이는 구조가 곧 최종 비전(크라우드소싱)의 축소판이다.
- **MVP 목표를 위해 "홈 Zone" 1곳은 정한다.** 조건은 다음과 같다.
  - 골목 + **실내 동의 가능한 가게** + 주변 배경(LOD1)이 한곳에 모여 있어야 한다.
  - 스파이크(1.1)와 MVP 완성도 작업은 홈 Zone에 집중한다.
  - 다른 곳에서 찍은 골목은 **Zone 백로그**로 쌓는다. 원본을 보관하고 처리 대기열에 넣었다가, 파이프라인이 안정되면 차례로 처리한다.
- **홈 Zone 후보 평가**(06 문서 §추가 후보):
  - **연남동**: 추천 유지.
  - **신사동**: 가로수길 본선은 성수와 같은 브랜드·변화 리스크가 있다. 이면(세로수길 등)은 가능하다.
  - **한남동**: 대통령 관저(2026-09 현재 임시 사용 중 [2차]), 공관촌, 대사관이 밀집해 있다. → **홈 Zone으로는 비추천.** 관저·공관 일대를 벗어난 골목은 촬영 전 체크(가이드 §0)를 거쳐 백로그로 넣는 것은 가능하다.
- **모든 촬영**은 가이드 #1 §0의 "촬영 전 30초 체크"를 거친다.
- 홈 Zone은 첫 촬영물 중에서 사용자와 함께 고른다.

### D-009 | 승인 | 2026-09-24 — 법률 자문
- 비공개 MVP까지는 자문 없이 진행한다. 외부 공개 전에 05 문서의 자문 항목 6개를 일괄로 자문받는다.
- **S-Map 협의가 진행되면 계약 검토는 그 시점에 자문받는다.**
- 추가 항목: **XGRIDS LCC 플러그인 등 서드파티 런타임 플러그인의 게임 배포 라이선스**를 확인한다(스파이크 채택 후).

### D-010 | 예약 | — 환경 표현 방식 (스파이크 1.1 결과로 결정)
> D-031(2026-12-02): Phase 1 플레이 구역의 표현 방식은 D-031 ②("(a') 절차적 메시 + CC0 PBR")로 정했다. D-010은 실촬영 트랙 전용 예약으로 남는다.

### D-011 | 승인 | 2026-09-24 — 촬영 장비: **iPhone 17 Pro**
- **사진**: 기본 카메라 앱, **메인 1x(24mm), 48MP ProRAW Max, ProRAW 형식 JPEG 무손실**, AE/AF 잠금, 매크로 자동 전환 끔. 수동 셔터 앱은 RAW 해상도가 12MP로 제한되는 경우가 있어 해상도를 우선했다 [2차].
- **영상**: Blackmagic Camera 앱, 4K60, 셔터 1/250~1/500, ISO·WB·초점 고정, HEVC 10-bit.
- 초광각과 망원은 쓰지 않는다.
- **첫 촬영 전 리허설**(가이드 §4-C)로 셔터 속도를 확인한다. 흐린 아침에 셔터가 느리게 잡히면 설정을 다시 정한다.
- PC 전송 시 "원본 유지" 설정을 확인한다.
- (D-022, 2026-11-27) Mac으로 옮길 때도 같은 "원본 유지" 설정을 확인한다. 전송 방법(케이블·AirDrop 등)에 따라 형식이 바뀌는지는 [미확인]이라 첫 리허설(V-01 §3)에서 확인한다.
- **추가(승인, 2026-09-24)**: ProRAW 형식(설정 > 카메라 > 포맷 > ProRAW 형식)을 **JPEG 무손실**로 고정한다. 가이드 #1 v3에 반영.
  - 이유: iPhone 16 Pro/17 Pro의 JPEG-XL ProRAW(무손실·손실)는 DNG 1.7이다. LibRaw 0.22는 이것을 **Adobe DNG SDK와 함께 빌드했을 때만** 현상한다([LibRaw 0.22 릴리스 노트](https://www.libraw.org/news/libraw-0-22-0-release)). 우리 `golmok-blur`가 쓰는 rawpy 0.27.1 휠은 SDK 없이 빌드됐다(PC에서 `rawpy.flags` 확인). JPEG 무손실은 기존 ProRAW 형식이라 현상된다.
  - 대가: 48MP 장당 약 75MB(JPEG-XL 무손실은 약 46MB, 손실은 약 20MB) [2차]. 1,300장이면 약 100GB로, 저장공간 계획(D-006)과 맞는다. 화질은 JPEG 무손실과 JPEG-XL 무손실이 같다(둘 다 무손실).
  - 채택하지 않은 대안: JPEG-XL 무손실로 찍고 현상 경로를 추가한다(예: tifffile + imagecodecs로 JPEG-XL 타일 디코드 후 선형 DNG 현상, 또는 Adobe DNG Converter로 DNG 1.4 변환 — 약관 동의 필요). 저장공간이 병목이 되면 다시 검토한다.

### D-012 | 승인(기술 결정, 원칙 적용) | 2026-09-24 — 배경 베이스맵을 **UE 정적 메시(Nanite)로 임포트**한다
- **내용**: `golmok-basemap`이 만든 GLB 타일을 UE 정적 메시로 임포트한다. 건물은 Nanite + 절차적 파사드 머티리얼, 지형은 정사영상 텍스처를 쓴다. Cesium3DTileset 런타임 스트리밍은 쓰지 않는다. 같은 출력에 `tileset.json`(3D Tiles 1.1)도 함께 만들어 두어, 웹 검수 뷰어와 Cesium에서도 쓸 수 있게 한다.
- **이유(퀄리티 우선)**:
  - 런타임에 생성되는 타일셋 메시에는 Nanite와 메시 디스턴스 필드가 없어 Lumen 소프트웨어 GI 품질이 떨어진다[추정, UE 일반 동작].
  - 커스텀 머티리얼을 붙이려면 Cesium 머티리얼 레이어 구조를 따라야 한다.
  - 파일럿 반경 1~2km 정도의 한정된 배경은 정적 임포트가 품질과 제어 면에서 낫다.
- **ARCHITECTURE 반영**: §4의 "베이스맵 건물 숨김"은 빌드 단계의 `--exclude`(플레이 구역 GeoJSON)로 처리한다.
- **지형 타일은 Nanite를 끈다**(2026-09-25): Nanite 메시의 복합 충돌은 단순화된 fallback 메시로 만들어진다. 5 m DEM으로 지형에 기복이 생기자 타일 경계에 충돌 틈이 생겼다(13×13 격자 추적 169점 중 19점이 통과, 모두 경계선 위). 지형 타일(250 m, 5 m 격자)은 작아서 Nanite 이득이 없으므로 일반 정적 메시로 두고(169/169, 경계 3 cm 옆 597/597 명중), 건물은 Nanite를 유지하되 fallback을 단순화하지 않는다(`fallback_relative_error` 0) — 충돌이 보이는 형상과 같다.
- **남은 확인** (2026-09-24 PC 세션에서 실데이터로 확인한 것 포함):
  - ✅ **실제 SHP 컬럼 매핑** — 서울 `AL_D010_11_20260909.shp`(V-World, 기준일 2026-09-09, 695,754건, 필드 29개 A0~A28, `.prj` = EPSG:5186):

    | 용도 | 컬럼 | 컬럼정의서 항목명 | 연남동 2×2 km 표본(9,393동) |
    |---|---|---|---|
    | 높이(m) `--height-field` | **A16** | 높이(m) | 값 있음 54.7%, 중앙 12.2 m, 5~95% 6.7~23.7 m, 최대 87.7 m. 0 = 결측 |
    | 지상층수 `--floors-field` | **A26** | 지상층_수 | 값 있음 90.7%, 중앙 3층, 최대 25층. A16/A26 중앙 **3.23 m/층**(10~90% 2.74~3.99) |
    | 용도명 `--usage-field` | **A9** | 건축물용도명 | 단독주택 3,908, 제2종근린생활시설 1,954, 공동주택 1,319, 제1종근린생활시설 914, 빈 값 872 … |
    | 건물 ID `--id-field` | **A1** | GIS건물통합식별번호(28자) | 9,387개 고유(중복 폴리곤 6개), 빈 값 0 |

    근거: V-World 「국가중점데이터_컬럼정의서(26.08.19)_배포용.xlsx」(데이터셋 페이지의 "컬럼 정의서 다운로드", 테이블정의서(전체) `AL_D010` 행)와 `inspect` 표본값·위 통계가 서로 맞는다. 높이가 0이거나 없으면 층수×3.2 m로 추정한다(`DEFAULT_FLOOR_HEIGHT`, 실측 중앙값 3.23 m/층과 일치). 연남동 반경 1 km 빌드에서 9,447동 중 4,258동(45%)이 추정 높이.
  - ✅ **DEM 5 m** — 2026-09-25 사용자 결정: ② 수치지형도로 만든다. 국토정보플랫폼 "공개DEM"은 **90 m 격자**뿐이고(`37608.img`, 253×316, EPSG:5179; 국토지리정보원 안내도 공개 DEM은 90 m, 도시지역 1 m는 LiDAR로 별도 구축 [https://www.ngii.go.kr/kor/content.do?sq=204]), 5 m는 다운로드 목록에 없다. 그래서 1:5,000 **수치지형도 Ver2.0**(SHP, 2025년 제작, 도엽 37608067·068·077·078·087·088, 도엽당 2~5 MB, 같은 신청서)의 등고선 `N3L_F0010000`(`등고수치`, 주곡선 5 m·계곡선 25 m)과 표고점 `N3P_F0020000`(`수치`)으로 5 m DEM을 만든다(`golmok-basemap contour-dem`: 등고선을 5 m마다 재표본 + 표고점 → Delaunay TIN 선형 보간 → 가우시안 σ 1칸). 연남동 ±1.3 km: 등고선 점 95,550 + 표고점 999, TIN이 전 영역을 덮음, 높이 5.0~101.3 m. 표고점 10%(99점)를 빼고 만든 뒤 그 점에서 잰 오차: 중앙 0.63 m, RMSE 2.09 m, 95% 3.2 m, 최대 14.5 m(가장 큰 오차는 등고선 사이 작은 봉우리·정상. 최종 DEM에는 모든 표고점이 들어가 정상이 깎이지 않는다). 90 m 공개DEM과의 차이: 평균 −0.13 m, 표준편차 4.9 m. 옹벽 `N3L_F0040000`의 `높이`는 벽 높이라 쓰지 않는다. 90 m 공개DEM은 가장자리 채움(`--fill-dem`)으로만 남긴다.
  - ✅ **정사영상 좌표**: 2025 정사영상(25 cm, `(B060)정사영상_2025_<도엽>.tif`)은 GeoTIFF 태그·월드파일이 **없다**. 메타데이터 XML은 좌표계(중부원점 GRS80 TM = EPSG:5186)와 도엽번호만 준다. `golmok-basemap georef-ortho`가 도엽번호로 위치를 잡고(이미지 = 도엽 경계상자 + 약 50 m 여유, 중심 정렬), 건물 윤곽선과 영상 경계를 맞춰 보정하고(37608077: peak 0.256 / 차순위 0.138, 보정 (−1, −1) m; 37608078: 0.287 / 0.170, 보정 0), 인접 도엽의 겹침(약 100 m)을 픽셀 단위로 맞춘다(상관 1.000). 절대 위치 약 1 m, 도엽 간 이음새 없음. 빌드된 지형 텍스처에 건물 지붕 윤곽을 겹쳐 맞는 것을 눈으로 확인했다.
  - ✅ **국외 반출** — 2026-09-25 사용자가 법률 자문을 받았고, NGII 파생물(지형 텍스처·스크린샷 등)을 저장소에 올려도 된다고 확인했다(자문 세부 내용은 이 문서에 없음, D-009). 배경: NGII 다운로드 신청서의 "사용자 준수사항"에 동의해야 받을 수 있고, 거기에 「공간정보관리법 제16조 및 제21조에 따라 국토교통부 장관의 허가 없이 측량성과를 국외 반출 시 2년 이하의 징역 또는 2천만원 이하의 벌금」이 적혀 있다. 법 제16조①: "누구든지 국토교통부장관의 허가 없이 기본측량성과 중 지도등 또는 측량용 사진을 국외로 반출하여서는 아니 된다. 다만, … 대통령령으로 정하는 경우에는 그러하지 아니하다." [국가법령정보센터, https://www.law.go.kr/법령/공간정보의구축및관리등에관한법률/제16조]. 생성된 UE 에셋은 법률 때문이 아니라 스크립트로 다시 만들 수 있어서 커밋하지 않는다(`.gitignore`).
  - 지오이드 보정값(Cesium 정렬 시). 아직 필요 없음(정적 임포트).

---

> **D-013~D-017은 WP-10(2026-09-25)이 등록한 제안이다.** 상세(플레이어 가치·마일스톤·구현 규모·의존·리스크)는 [`design/game-features-proposal.md`](design/game-features-proposal.md). 사용자가 승인·수정·보류·폐기를 정한다. MVP 범위(DEVELOPMENT-PLAN §1.3)는 바꾸지 않는다.

### D-013 | 승인 | 2026-09-25 — 포토 모드
- 제안: Phase 1 M7(1.6 폴리시)에 **선택 항목으로 최소판**(일시정지·자유 카메라·DOF·노출·HUD/캐릭터 숨김·고해상도 촬영 + 메타 JSON), Phase 2에 확장(시간대 슬라이더·LUT·사진첩).
- 규모: C++ 1 WP(Fable ultracode, 게임 비주얼 직접 영향) + PC 검증. 의존: WP-05 `golmok.screenshot`, D-010.
- 리스크: 공유 사진에 실제 간판·블러 누락 얼굴 → 공개 전 자문(D-009) 항목에 "사용자 스크린샷 공유" 추가 필요.
- **결정(2026-09-25, 사용자)**: D-013~D-017 전부 승인, 권장 우선순위대로 진행. 최소판은 **WP-12**(`plan/WP-12-photo-mode.md`, Fable ultracode)로 즉시 착수. 확장(시간대 슬라이더·LUT·사진첩)은 Phase 2.
- **결정 2(2026-09-27, 사용자, V-09 PC 검증 뒤 — PR #27·#29)**: ① `MaxMultiplier` 2 유지(3x 복귀는 #59 비동기 저장·진행 표시 뒤) ② 2x 촬영 시 1.2 s 정지 허용(폴리시 단계에서 비동기 저장 검토) ③ `PauseMode` 기본값 `GamePause` 유지 ④ 마우스 시선 속도(1000 px = 35°) 현행 유지, 사용자 체감 후 재검토 ⑤ PC fix c026815(정지 잔상·EV 속도) 채택(Opus 적대 검증 통과, PR #27). 코드 변경 없음(값은 이미 main).
- **결정 3(2026-09-28, 오케스트레이터 D-019 — Fable 설계 결정, V-09b 관찰 뒤)**: **수평 입력만 있을 때 카메라 높이(Z)는 바뀌지 않는다.** 구·footprint 경계·벽에 막힌 이동은 수평면 안에서만 미끄러지고(수평면에 투영한 방향), 수평면 안에서 더 갈 수 없으면 정지한다. 수직 입력(Q/E)이 있을 때만 제약이 Z를 바꿀 수 있다(구면을 따라 미끄러져도 된다). 근거: 포토 모드에서 WASD는 수평 이동이라는 사용자 기대(V-09b: 구∩경계 접합에서 수평으로 밀면 최근접점 투영 때문에 구면을 따라 앵커 높이 쪽으로 내려감, Shift 1.6 s에 −44 cm). 구현(WP-12 후속 수정 2): `GolmokPhotoMath::Constraint::bKeepHeight`(구 클램프를 원하는 높이의 수평 단면 원판 최근접점으로; 그 높이가 구의 높이 범위 밖이면 현재 높이 평면), `AGolmokPhotoCameraPawn::MoveConstrained(…, bKeepHeight)`(벽 슬라이드 Z 성분 0), `Tick`은 Q/E 축이 데드존(|축| ≤ 0.1 — 패드 트리거에 손가락만 얹은 경우 포함) 안일 때 켠다. **확정판(2026-09-28, PR #40 리뷰 M1/M2 뒤 — Fable 설계 결정, 오케스트레이터 D-019; 이전 해석 "설계 §5-2 '전방(피치 포함)'은 그대로 — 피치를 준 W는 시선 방향대로 Z가 변하고 제약·슬라이드만 Z를 더하지 않는다"는 폐기)**: **포토 카메라의 W/S/A/D는 항상 yaw 기준 수평면 이동이다(피치 무시). 높이(Z)는 Q/E(UpDown)만 바꾼다.** WP-12 설계 §3-3(원래 '§5-2'로 잘못 인용)의 "전방(피치 포함)"을 "전방(yaw만)"으로 바꾼다(§5-2 스텝·속도 표는 그대로). 근거: ① 포토 모드에서 WASD는 수평 이동이라는 사용자 기대(대부분의 AAA 포토 모드: 스틱 = 수평면, 트리거/버튼 = 상하)와 결정 3의 근거를 일치시킨다. ② 피치 W/S + 높이 유지 클램프 조합이 구 경계에서 극까지 타고 오르며 틱당 최대 11배 튀는 결함(리뷰 M1)을 별도 가드 없이 없앤다. ③ 런북 §7의 "z 변동 0" 기대가 피치와 무관하게 정확히 성립한다(M2). ④ 벽(슬라이드 평탄화)과 구의 처리가 대칭이 된다(N1). ⑤ Q/E와 3 m 구 반경이 있으므로 시선 방향 돌리(dolly)를 잃는 손실은 작다. 유지: 수직 입력(Q/E, 데드존 0.1)이 있으면 3D 구 클램프 경로(구면을 따라 미끄러져도 됨). 구·경계·벽에 막힌 수평 이동은 수평면에서만 미끄러지고 더 못 가면 정지(`bKeepHeight`·`ClampToSphereXY`·슬라이드 Z 평탄화는 그대로 — 이제 Desired.z == Current.z이므로 방어 수단으로 남는다). 결과: 피치를 숙이고 W를 밀어도 z 변동 0(런북 §7 ⑤), 경사로를 수평으로 밀면 정지(E로 올림, ⑦), 파사드에 피치 W → 정지. 구현: `AGolmokPhotoCameraPawn::Tick`의 전방 `FRotator(0.f, Look.Yaw, 0.f).Vector()`. 겹침에서 벗어나는 후퇴(`bStartPenetrating`, 앵커 쪽 10 cm)는 복구 동작이라 3D 그대로. PC 재검증: 런북 §7 "접합 수평 입력 시 높이 불변".
- **진행(2026-09-29, 오케스트레이터 D-019 — V-09c PC fix #68, [PR #56](https://github.com/wooklym/golmok/pull/56)→[PR #58](https://github.com/wooklym/golmok/pull/58))**: **WP-12 🟢·V-09 🟢**(§4 종료 밝기 1~4·§7 높이 불변 통과). 결정 3 구현 보완: 경사면·계단 모서리에 막히면 슬라이드는 충돌면의 **수평 단면 방향**(수평면에 평탄화한 뒤 충돌면 수평 법선의 안쪽 성분만 제거; 수평 법선 길이 ≤ 0.02(≈1.15°)는 평탄화만). 의도(수평만, 못 가면 정지, 오르지 않음)는 그대로이고 수직 벽 결과는 동일, 3D(Q/E) 경로 불변. 리뷰 R56(Opus 읽기 전용) A 없음; 0.02 임계값은 스캔 바닥 저고도 이동을 PC에서 본 뒤 유지 또는 sin 5°(0.087)로 재판단(R56-1, V-11 카드). 후속(Claude 레인): 슬라이드 방향을 `GolmokPhotoMath.h` 순수 함수로 분리해 numpy 교차검증(R56-2), fixture 단언·(c3) 변형·주석(R56-5/6/7). 절차 기록: 이 PC fix는 Fable PC 세션이 작성했고(2026-09-27 정책상 코딩은 Opus) Opus 서브 리뷰·적대 리뷰로 보완했다 — 이후 PC 카드는 "PC fix 코드는 Opus 서브에이전트, Fable은 판정만"을 명시한다(V-11 카드부터). ⑥ 게임패드는 소유자 항목 C-09.

### D-014 | 승인 | 2026-09-25 — Zone 지도·이동
- 제안: **Phase 2 초반**(Zone 2곳 이상일 때). 정사영상 기반 2D 지도 + Zone footprint·방문 여부 + 선택 이동(선로드 후 텔레포트). 미니맵은 기본 끔.
- 규모: C++ 1~2 WP + 지도 텍스처 도구 + manifest `spawn` 필드(스키마 변경). 의존: WP-09(V-07), D-008, D-012.
- 리스크: 정사영상 파생물의 공개 배포 조건, 위치기반서비스 해당 여부 → 공개 전 자문 [확인 필요].
- **결정(2026-09-25, 사용자)**: 승인. 시점은 제안대로 Phase 2 초반(Zone 2곳 이상·V-07 통과 뒤), D-017과 묶어 **WP-15**로 등록(착수 조건 충족 시 스펙 작성).
- **오케스트레이터 결정(D-019, 2026-09-28)**: WP-15를 **15a**(manifest schema 2 `spawn`/`display_name`, `Map/GolmokTravelSubsystem` 이동, `Save/` 자동 세이브·복원 — 표현 방식·실제 zone 수와 무관, 합성 zone 2곳으로 테스트, 클라우드 Opus ultracode, PC 검증 V-14)와 **15b**(정사영상 지도 텍스처·Slate 지도 UI·미니맵 — D-009 정사영상 파생물 배포 조건 자문·실제 zone 뒤 PC)로 나누어 15a를 WP-14a와 병렬로 시작한다. 근거: V-07 통과, 클라우드 유휴 방지(소유자 지적 2026-09-28), 15a는 브랜치로 되돌릴 수 있음. 스펙 [`plan/WP-15-zone-travel-save.md`](plan/WP-15-zone-travel-save.md). WP-17 `sounds[]`는 v2에 넣지 않는다(V-10·첫 현장 녹음 뒤 결정).
- **진행(2026-09-28, 오케스트레이터 D-019)**: **WP-15a 🟡 코드 완료·PC V-14 대기**([PR #49](https://github.com/wooklym/golmok/pull/49) 병합, session_018Tn23KryyZ9XmYXMAa91Mb). 리뷰 R49(Opus 읽기 전용): (A) 1건(`golmok.save reset` 뒤 1 s 방문 폴링이 현재 zone을 첫 방문으로 재기록 → 리셋 시점의 zone 집합은 떠나기 전까지 억제)·(B) 4건(종료 스냅샷 `OnWorldBeginTearDown` 강제 갱신, 보류 중 수동 저장은 현재 위치, 스펙 002 스폰 값, 런북 로그 줄) 반영. **Fable 판단**: R49-6 `bRestoreInPIE=False` 채택 — 기존 PIE 런북(V-03/07/09/10)의 PlayerStart 결정성을 지키고 제품 복원은 standalone/패키지에서 V-14 §6이 확인 · R49-8 GeoOrigin 없는 레벨(L_Dev)에서는 index zone travel을 거절하고 '다른 지역'은 레벨 원점 30 km 휴리스틱으로 둔다(판단 18) · **WP-14a 연결**: 세이브에 시간대 {분, 모드}를 저장하고 복원은 모드별 즉시(Fixed/Clock: 저장 시각 복원, Realtime: 모드만·로컬 시각), 구 세이브(분 -1)는 프리셋 이름 폴백, 복원 순서는 Fixed로 멈춘 뒤 즉시 점프·모드 설정(2 s 전환·중복 `OnPresetChanged` 없음). `SaveSchemaVersion` 1 유지(필드 추가만). 15b(지도 텍스처·UI)는 D-009 자문·실제 zone 2곳 뒤.

### D-015 | 승인 | 2026-09-25 — 시간대 폴리시·날씨
- 제안: 시간대 폴리시(night look-dev, [`design/lighting-night-lookdev.md`](design/lighting-night-lookdev.md))는 **Phase 1 M7**, 날씨(비)는 **Phase 2 중반, D-010 결과를 본 뒤**. 눈은 제외.
- 규모: 시간대 소(프리셋 값·필요 시 노출 키 추가), 날씨 대(2~3 WP: 상태·젖음 머티리얼·Niagara·소리). 의존: D-010(splat이면 젖음 표현 제한), R5.
- **결정(2026-09-25, 사용자)**: 승인. 시간대 폴리시는 **WP-14**(D-010 확정 뒤, night look-dev는 PC), 날씨(비)는 **WP-16**(Phase 2 중반, D-010 뒤). 눈 제외 유지. 조합 선택(night A+B 등)은 look-dev 결과를 보고 별도 결정.
- **오케스트레이터 결정(D-019, 2026-09-28)**: WP-14를 **14a**(연속 시각 1440분·시계 모드 fixed/clock/realtime·키프레임 `time`·보간·이벤트 계약·콘솔/HUD — 환경 표현 방식과 무관, 프리셋 값 불변, 클라우드 Opus ultracode, PC 검증 V-13)와 **14b**(night look-dev·발광 에셋 — D-010 뒤 PC)로 나누어 14a를 먼저 한다. 근거: D-010 의존은 밤 look-dev뿐이고 PC·C-02 대기로 클라우드가 비어 있음. 스펙 [`plan/WP-14-time-of-day-policy.md`](plan/WP-14-time-of-day-policy.md). 소유자가 뒤집으면 14a 브랜치를 닫는다(되돌릴 수 있음).
- **진행(2026-09-28, 오케스트레이터 D-019)**: **WP-14a 🟡 코드 완료·PC V-13 대기**([PR #51](https://github.com/wooklym/golmok/pull/51) 병합, session_01S3bDop479NqGLXdV66Ky1L). **§2a `hold_minutes` 결정(Fable 게임 감각)**: 4키프레임 선형 보간만으로는 lux < 0.1 구간이 약 29분뿐이라 '밤'이 사실상 없다 → 키프레임별 `hold_minutes`(cycle 프리셋만, time+hold < 다음 키프레임)를 두고 night를 480분(21:30→05:30) 유지한 뒤 2 h 램프. 유지 중 alpha 0·CurrentPreset = night·IsNight true. 그래서 `OnPresetChanged` 중점이 02:30 → 06:30으로 옮겨지고 WP-13 오디오는 무수정으로 19:45/06:30에 전환하며, 14b 가로등이 `IsNight`/`OnNightChanged`를 밤 신호로 쓸 수 있다. **리뷰 R51 계약**: `IsNight`/`CurrentPreset`은 점프 시작 시점의 목표 상태이고 `OnPresetChanged` 콜백 안에서 이미 새 값(R51-5); F5(`NextPreset`)는 시계 기준이면 시간상 다음 키프레임(R51-4); Realtime은 틱 간 실시간 공백이 max(전환 시간, 2 s)를 넘으면 전환으로 재동기(R51-6). 태양 회전 갱신 양자화(VSM/Lumen 비용)는 V-13 성능 수치 뒤 판단(R51-3). 되돌리기: JSON `hold_minutes` 제거·코드 계약 한 줄.
- **검토(2026-09-29, 오케스트레이터 D-019 — 착수 아님)**: (b) 날씨 WP-16의 **16a/16b 분할 검토 메모** [`plan/WP-16-weather.md`](plan/WP-16-weather.md) — 표면 젖음(러프니스·웅덩이·반사)만 D-010에 묶이고 날씨 상태·JSON 조명 수정자·빗줄기 파티클·젖음 파라미터 계약(MPC)·오디오 이벤트 훅·세이브 필드·콘솔/HUD는 표현 방식과 무관하므로 16a(클라우드 Opus ultracode 가능)로 분리 가능. 착수는 V-13·V-14 통과 뒤 클라우드 여유 시(Phase 1 품질 게이트 D-010·V-08·V-12가 소유자·PC에 걸린 동안의 클라우드 후보); 설계 확정은 착수 전 Fable. Niagara 플러그인 활성화(uproject·Build.cs)는 착수 세션의 별도 커밋. 소유자가 뒤집을 수 있음.
- **오케스트레이터 결정(D-019, 2026-10-04 — V-13, 번복 가능)**: **WP-14a 🟢**(V-13 PC 검증 통과, PC PR [#97](https://github.com/wooklym/golmok/pull/97) 클라우드 병합). **시계 모드 태양 갱신(WP-14 판단 #19)**: 매 틱 연속 갱신을 유지하고 양자화는 보류한다. 근거: L_Dev clock x0.5에서 GPU +0.39 ms(ShadowDepths +0.41)이고 중점 히치가 없어 기준 +1 ms 미만이다. 방향광 회전은 엔진 규칙상 VSM 전 페이지를 무효화하므로, 양자화는 평균만 줄이고 최악 프레임은 그대로다. 반면 0.02°·N Hz 계단은 해가 낮을 때 그림자에서 보인다(퀄리티 최우선). 재측정: `L_Basemap_Yeonnam`(다음 PC 카드)과 첫 실제 Zone(V-05/V-06)에서 clock − fixed ≥ 1.0 ms이거나 품질 목표 fps에 못 미치면, 이동 방향광 해상도 바이어스 → ForceInvalidateDirectional → 캐스터 정리 → 화면 오차 상한 양자화 순으로 재검토한다. **14b 입력(V-13 관찰)**: 06:00 램프(지평선 아래 태양 pitch +2.5°·lux 0.63)에서 붉은 화면과 엔진 노출 경고(Exposure −8.8, 안전 범위 [−8, 12])가 났다. 그래서 night look-dev 후보 B(노출 Min/Max EV100 키)를 **필수**로 올린다. 지평선 아래 빛(저녁 19:13~21:29·새벽 05:30~06:06), night 유지 노출 고정, EV 공간 램프, 화면 밤·오디오 밤(19:45) 정렬은 14b 설계 입력이다(WP-14 "병합 기록 — V-13"). 되돌리기: 이 항목을 지운다(코드 변경 없음).
- **오케스트레이터 결정(D-019, 2026-10-04 — Opus 설계, 번복 가능)**: **WP-16a 설계 확정**([`plan/WP-16-weather.md`](plan/WP-16-weather.md) "16a 설계 (확정)"). 착수 조건(V-13·V-14 🟢)이 충족돼 2026-09-29 분할 메모 §2를 대체한다(차이는 스펙 §0-2). 결정: ① 상태 clear/overcast/rain + 비 강도 [0.05, 1](약·중·강은 상태가 아니라 값). 모드 fixed(기본)·schedule — 일정 칸을 시간대 시계의 분으로 고르는 결정적 일정이고, 무작위·날짜별 일정·실제 기상 API는 없다(재현성; 날짜 개념이 없음). ② 전환은 월드 초 20 s smoothstep, 비는 하늘보다 늦게 시작하고 먼저 그친다. 포토 모드 중에는 날씨가 정지하고 변경 명령을 거절한다(멈춘 빗줄기와 조명이 어긋난 사진 방지; Phase 2 포토 확장이 다시 본다). ③ 조명 수정자 7필드(lux·sky·fog·falloff scale, kelvin target/weight, exposure offset; 태양 각도·volumetric 불변 — VSM·캐시 무효화 회피), 합성 순서 = 기저(키프레임 보간·프리셋·레벨 조명) → 날씨 → 실내 오버레이 → 시간대 전환 보간. clear = 항등이라 기존 자동화·런북이 비트 단위로 같다. `IsNight`·`OnPresetChanged`는 기저만 보므로 날씨가 밤 판정과 WP-13 낮/밤 소리를 바꾸지 않는다. 14b 노출 범위 키(Min/Max EV100)는 날씨가 바꾸지 않아 마지막 안전장치로 남는다. 기본 날씨는 clear이고 흐림 기본(R5)은 16b look-dev가 정한다. ④ **Niagara 채택**: 엔진 동봉 Epic 1st-party 플러그인(EnhancedInput·PythonScriptPlugin과 같은 취급, D-002 새 항목 없음, Experimental 아님). 의존 코드는 `Weather/GolmokWeatherRainFx.cpp` 한 파일, 설정은 `.uproject` 플러그인 항목과 `Golmok.Build.cs` `[WP-16 hook]` 한 줄이라 되돌리기 비용이 작다(D-019 ⑤ 아님). 런타임 폴백은 빗줄기 없이 조명·MPC·소리, 스택 폴백은 카메라 부착 카드(16b). 자리표시 에셋 `NS_GolmokRain`은 Python 생성이 미확인이라 PC가 레시피로 저작·커밋. 예산: 빗줄기 ≤ 0.5 ms, 날씨 전체 ≤ +1.0 ms GPU(RTX 5060 1080p), 넘으면 `max_spawn_rate`(데이터)로 낮춘다. ⑤ 젖음 계약 MPC `/Game/Golmok/Weather/MPC_GolmokWeather` 스칼라 `RainIntensity`·`Wetness`·`PuddleAmount`(0~1, 이름 고정). 16a는 값만 쓰고 머티리얼·룩은 16b, splat이면 값은 무시된다. ⑥ 오디오 계약: `UGolmokWeatherSubsystem::OnWeatherChanged(Target, TargetIntensity, bInstant)`(목표 변경 1회)와 `GetRainIntensity()`(매 틱 조회). 소비는 Astra 오디오 레인이고 강도 레이어(실내 감쇠)를 제안한다(`outdoor_rain` 상태도 수용) — 이슈 #30 질의, 구현은 16a 병합 뒤. ⑦ 세이브 `FGolmokSaveWeather{Rule, State(문자열), Intensity, Mode, Wetness, Puddle}`: `CharacterIdRule` 선례로 Rule 0(구 세이브)은 날씨를 복원하지 않고, `SaveSchemaVersion` 1을 유지한다. 복원 순서는 위치 → 시간대 → 날씨 → 캐릭터. ⑧ 등록: 자동화 +3(`Golmok.Weather.Config/Lighting/Runtime`, 36 → 39) + `Save.RoundTrip` 단계, 콘솔 `golmok.weather` 1개, HUD는 `AddExtraHudLineProvider`(Debug/ 무수정). PC 검증 V-16(예약). 되돌리기: 구현 전이면 이 항목과 스펙 절을 지우고, 병합 뒤면 `Weather/`·훅·플러그인 항목을 지운다.
- **진행(2026-10-04, 오케스트레이터 D-019 — WP-16a 구현, 번복 가능)**: **WP-16a 🟡 코드 완료·PC V-16 대기**([#112](https://github.com/wooklym/golmok/pull/112) 병합, 리뷰 [R112](https://github.com/wooklym/golmok/pull/112#issuecomment-5981238403) (A) 0). 설계 대비 변경 3을 채택한다(WP-16 결과 판단 1·14·15): `rain_levels`·강도 범위 [0.05, 1], 포토 중 `fx on|off`도 거절, 에셋 없음 경고는 프로세스당 1회·자동화 중 Display. D-002: 새 의존 없음(Niagara는 엔진 동봉 1st-party, 설계 §7-1). 빗소리는 Astra 답([이슈 #30](https://github.com/wooklym/golmok/issues/30#issuecomment-5980334591))대로 **레이어 방식**(낮/밤/실내 베드 유지 + 별도 빗소리 채널, gain 곡선·실내 감쇠는 `audio.json` 데이터, 추가 Weather API 없음)으로 확정하고 Astra T24로 배정한다.
- **진행(2026-10-04, 오케스트레이터 D-019 — T24 빗소리, 번복 가능)**: Astra T24 [#114](https://github.com/wooklym/golmok/pull/114) 병합 — 오디오가 WP-16a 실제 강수(`GetRainIntensity()`)를 기존 낮/밤/실내 두 슬롯 위 별도 레이어로 소비한다. gain 곡선 0→0 / 0.3→0.35 / 1→0.8, 실내 ×0.35, 문간은 목적 상태 fade(1.0/2.0 s) S-curve — Opus 디자인 리뷰 [R114](https://github.com/wooklym/golmok/pull/114#issuecomment-5981980619)가 초기값으로 채택했다(예측: 강한 비에서 낮 베드 합 +2.1 dB·밤 +3.8 dB·실내 +1.0 dB, 발소리 피크 여유 18.5 → 16.4 dB). 최종 밸런스는 빗소리다운 소스(CC0 채택 또는 합성 변형, Astra T25) 뒤 C-08 청취에서 정한다(현 플레이스홀더는 베드와 같은 저역 노이즈라 판정 불가, R114-1). 새 음원 출처 없음(D-002 변경 없음). 되돌리기: `audio.json`의 `rain` 절 제거(루프·크레딧까지 지우려면 `assets.rain`과 생성 파일도 정리).
- **진행(2026-10-04, 오케스트레이터 D-019 — T25 빗소리 합성 변형, 번복 가능)**: Astra T25 [#115](https://github.com/wooklym/golmok/pull/115) 병합. T25는 베드와 구별되는 합성 rain 질감(1–8 kHz, Python 전용 `synthesis` 필드, 런타임 무변경)을 검사용으로 추가했다. 스펙트럼/클릭 검사는 음질 합격이 아니다. 곡선·실내 ×0.35·발소리 여유의 최종 판단은 C-08 청취이고, 플레이스홀더 PC 카드는 레벨·타이밍·클릭·mute/Photo·복원만 기록한다. 새 라이선스/소스 채택 없음. Opus 디자인 리뷰 [R115](https://github.com/wooklym/golmok/pull/115#issuecomment-5982789631): 같은 RMS에서 K-가중 +3.5 dB라 강한 비 체감은 낮 베드 +2.2 dB다(T24 RMS 예측 −2.1). 그래서 **앞으로 rain 레벨은 RMS가 아니라 K-가중(BS.1770)으로 맞춘다.** R115-1(빗방울 과도음이 들리지 않음)은 들리게 하는 쪽(퀄리티 우선)으로 Astra T26에 배정한다.
- **진행(2026-10-04, 오케스트레이터 D-019 — T26 빗방울·K-가중 gain, 번복 가능)**: Astra T26 [#116](https://github.com/wooklym/golmok/pull/116) 병합. 합성 rain에 들리는 빗방울 과도음(4 s당 36개, 5 ms 포락선 대비 +3.31 dB)을 넣었다. rain 자산 gain은 K-가중(BS.1770 48 kHz 계수·−0.691, 무게이트 루프 비교)으로 0.6023에 맞췄다(강수 1에서 낮 베드 −2.0 dB, R114 관계). Opus 디자인 리뷰 [R116](https://github.com/wooklym/golmok/pull/116#issuecomment-5983689306)가 보수적 초기값으로 채택했다(밤 +1.6 dB·실내 −5.8 dB K, 발소리 피크 여유 ≥ 13.4 dB). C-08은 gain 0.6023 대 0.977(T25 체감)을 비교한다. 새 라이선스·소스 없음. 빗방울 분포(R116-1)와 rain 16–30 s 루프(R116-2)는 PC 청취 전에 한 번에 반영하도록 Astra T27에 배정한다(청취 카드 1회 절약). 되돌리기: rain gain 0.5와 생성기 과도음을 T25(`02c8022a`)로 되돌리고 `rain.wav`를 재생성한다.
- **진행(2026-10-04, 오케스트레이터 D-019 — T27 rain 24 s·빗방울 분포·합성 반복 종료, 번복 가능)**: Astra T27 [#117](https://github.com/wooklym/golmok/pull/117) 병합. rain 합성 루프만 Python 전용 `seconds=24`로 늘렸다(다른 7개 불변). 빗방울 216개는 진폭(log-uniform 14.8 dB)과 감쇠(3–15 ms)를 저마다 다르게 하고, 1–4 kHz 대역·최소 순환 간격 30 ms로 두었다. 같은 K 목표(강수 1 = 낮 베드 −2.0 dB)로 rain gain을 0.5503으로 다시 맞췄다. Opus 디자인 리뷰 [R117](https://github.com/wooklym/golmok/pull/117#issuecomment-5984680780)가 채택했다: K 관계는 T26과 같고, 강한 비의 들리는 방울 크기 폭은 두 배(p10–p90 2.6 → 5.5 dB)가 됐으며, 4 s 반복 단서도 사라졌다. **오케스트레이터 판단(퀄리티 우선): 플레이스홀더 합성 반복은 여기서 멈춘다.** 남은 질문(틱 대 비, 24 s 반복, 약한 비 질감, 실내 필터)은 청취로만 답할 수 있고, 단일 루프는 강도별 밀도를 표현하지 못한다. 다음은 V-16 뒤 wp13 §9 PC 카드와 C-08 청취이고, 최종 질감은 채택 음원(강도별 두 층 설계 포함)으로 정한다. Astra T28은 파형을 바꾸지 않는 런북·테스트·런타임 코드 품질이다. 새 라이선스·소스 없음. 되돌리기: 생성기를 T26으로 되돌리고 `assets.rain.seconds`를 지운 뒤, gain 0.6023으로 `rain.wav`(`1126d5cc`)를 재생성한다.

### D-016 | 승인 | 2026-09-25 — 환경음
- 제안: **기본 앰비언스·발소리·실내 전환은 Phase 1 M5~M7**, Zone별 현장 녹음은 Phase 2(촬영 가이드에 녹음 절차 추가).
- 규모: C++ 1 WP(MetaSounds) + 사운드 에셋(라이선스 원문 D-002 기록, 유료면 사용자 승인). 의존: 애니메이션 채택안(V-08, 발소리 노티파이).
- 리스크: 녹음에 타인의 대화가 담기는 문제(통신비밀보호법·개인정보) — 법령 원문 미확인 [확인 필요], 대화 구간은 쓰지 않는 운영 제안.
- **결정(2026-09-25, 사용자)**: 승인. 기본 앰비언스·발소리·실내 전환은 **WP-13**(`plan/WP-13-ambience-audio.md`, WP-12 다음, Fable ultracode). 사운드는 라이선스 원문이 확인된 무료(CC0 우선) 항목으로 시작하고 **유료 라이브러리 구매는 별도 승인**(미결). 현장 녹음 절차·Zone별 소리는 **WP-17**(Phase 2, 문서·촬영 가이드).
- **진행(2026-09-28, 오케스트레이터 D-019)**: (b) 현장 녹음 절차 문서 완료(Astra T4, [#37](https://github.com/wooklym/golmok/pull/37)): `capture/03-field-recording.md`·`plan/WP-17-field-recording.md`. Zone manifest `sounds[]`는 새 schema_version·로더·검증기·스펙 동시 변경 **제안 단계**(채택은 Zone 2곳·V-10·Fable 청취 뒤, bump는 Claude 레인). 현행 `audio.json` 계약(license 3종·https `source_url`)으로 자체 녹음은 반입 불가 → license 값·내부 기록 ID 계약 확장이 반입 전제이고, 자체 녹음에 CC0 등 공개 라이선스를 붙이는 것은 소유자 항목(라이선스 약정). 운영 규칙: 녹음 기기 음성 메모 iCloud 동기화 끄기. 외장 마이크·바람막이 구매는 소유자 항목(내장 마이크 30 s 시험 실패 시에만 후보 제시). 루프 길이 가설: 도시 원경 스테레오 20~26 s, 룸톤 mono 30~40 s(V-10 청취로 확정).
- **진행(2026-09-28, 오케스트레이터 D-019)**: (a) **WP-13 🟢** — V-10 PC 검증 통과([#53](https://github.com/wooklym/golmok/pull/53) → 클라우드 병합 [PR #54](https://github.com/wooklym/golmok/pull/54)): 판정 근거는 master submix 녹음 파형 분석과 패키지 루프백이며 음색·최종 밸런스 청취는 소유자 항목(STATUS C-08). **Fable 설계 판단(런북 `pc-verify-wp13.md` §7-3 의견)**: ① 실내 크로스페이드 1.0 s 채택(문 통과는 공간 이벤트라 시간대 전환 2 s보다 빨라야 자연스럽고, 측정상 클릭·끊김 0) ② equal-power(sin/cos) 크로스페이드 채택(선형 진폭 보간은 무관한 두 베드 사이에서 중간 1.6~2.8 dB가 꺼짐) ③ Photo mute 진입/해제 0.25 s 페이드 채택(20~40 ms 컷은 클릭은 없지만 거칠다) ④ `stride_scale_by_mesh` 기각(proxy 걷기는 맞지만 달리기가 1.7배) → 캐릭터별 걷기/달리기 보폭 데이터(애니 실측 manny·quinn 67/146, proxy135 54/142, proxy110 45/115 cm)를 임시 채택, V-08 애니 채택 뒤 노티파이 구동으로 교체 ⑤ 볼륨 후보(master 1.0·낮 0.5·밤 0.36·실내 0.30·발소리/착지 1.0, 비율 유지 +9 dB) 임시 적용 — 장치에서 −60 dBFS는 실용상 들리지 않으며 합성 소스 상한 안에서 최대, 최종값은 소유자 청취 ⑥ 임포트가 만드는 `Content/Golmok/Audio/*/SW_*.uasset`은 ignore(단일 소스는 `audio.json`+WAV, `golmok.audio_import`로 재생성). ①~⑤는 Astra **T8**(오디오 레인, `astra-tasks.md`), ⑥은 병합 커밋의 `.gitignore`(핫스팟 훅 블록). 전부 되돌릴 수 있음(JSON 값·곡선·ignore 한 줄). 리뷰(R53-1~11, Opus 읽기 전용) 반영: V-10 범위는 `5f6c810` Audio 코드(T6 #50 이전)·녹음 파형 분석 기준으로 한정하고 #50 런타임 변경은 다음 PC 카드에서 스모크. **레인 규칙 보완(D-019)**: PC 검증 세션은 Astra 레인 런북의 결과 칸·확인 명령·실행 기록 절을 고칠 수 있고, 병합 때 양쪽을 살린다(DEVELOPMENT-PLAN §7.6). **Fable 판단 추가**: ⑦ 리스너가 카메라라 붐 길이에 따라 플레이어 발소리 레벨이 달라짐(Manny −35.8 ~ proxy110 −34.2 dBFS) → 플레이어 자신의 발소리·착지는 거리 감쇠 없이 재생(2D 또는 감쇠 해제; 감쇠는 다른 소스용으로 유지) → T8 ⑦. PC 환경 항목: Windows 보안 대화상자가 GUI 검증 키 입력을 막고 있음(STATUS C-07, 소유자 처리). **T8 병합(2026-09-29, [PR #55](https://github.com/wooklym/golmok/pull/55))**: ①~⑤·⑦ 구현·헤드리스·UE 빌드 검증(Astra). 곡선 결정(리뷰 R55-1, Fable): 전력 보간의 진행값을 sin²(πα/2)(raised cosine)로 성형 — 0↔1은 정확한 sin/cos 법칙, 끝점 급변(첫 틱 −18 dB 점프) 제거, 상보 전력·재타깃 연속성 유지; Photo mute는 단일 소스라 진폭 S-curve, 원샷은 `FadeOut(…, EAudioFaderCurve::SCurve)`. 새 계약: Physics 표면 이름이 세트 id(asphalt/tile/stairs)와 대소문자 무관하게 같아야 매핑되고, 아니면 default + HUD error + 번호당 1회 Warning(C-11 Zone 에셋 단계에서 이름 정식 정의). 최종 음질·밸런스 합격은 포함하지 않음 — C-07 뒤 V-11 카드에서 T6/T8 스모크·재녹음, C-08 청취.

### D-017 | 승인 | 2026-09-25 — 세이브
- 제안: **Phase 2 초반, D-014와 함께**. 자동 저장 슬롯 1개, 위치는 경위도·높이 + zone_id·버전으로 저장(UE 좌표 아님), 시간대·방문 zone·사진 목록.
- 규모: C++ 1 WP(`USaveGame` + `AsyncSaveGameToSlot`), Opus 가능. 의존: D-014, WP-04 Geo, zone 버전 규약.
- **결정(2026-09-25, 사용자)**: 승인. D-014와 함께 **WP-15**(Phase 2 초반).
- **진행(2026-09-28, 오케스트레이터 D-019)**: 15a 세이브 구현 병합([PR #49](https://github.com/wooklym/golmok/pull/49)) — 슬롯 `golmok_auto` 1개, 경위도·타원체고·ENU yaw·zone id/버전·방문·사진 상대 경로(`Saved/` 기준, 절대/`..` 거절)·시간대 {분, 모드}, UE 좌표·개인정보 없음. 자동 저장 트리거: 이동 도착·첫 방문·사진·60 s·종료 동기(강제 스냅샷); 복원 규칙 ①②③·`-GolmokNoRestore`·레벨 불일치 시 위치 복원 안 함·PIE 자동 복원 끔. 상세는 D-014 진행 항목.

### D-018 | ① 승인·② 대기 | 2026-09-27 — 캐릭터 선택·교체와 고유 캐릭터 제작

- **① 승인 범위**: 스타일라이즈드 PBR, 135cm/4.5등신, GASP+스타일 보정은 제작/시험 가설이다. 첫 세트 c01 한 종(모루빛/Morubit은 가칭), 같은 폰의 JSON 로스터·콘솔 교체(18a), V-11/V-12 절차를 진행한다. Phase1 M7 품질 검증 기반이며 메뉴·세이브를 MVP에 넣지 않는다.
- **18b 시점**: V-08·V-12와② 이후 실제 에셋/리타깃/이모트를 추진한다. 선택 UI·선택 저장·커스터마이즈는 Phase2 초반 WP-15와 함께 검토한다. 비율 변경이 가능한 전체 스케일 프록시를 실제4.5등신 리타깃 결과로 취급하지 않는다.
- **② 별도 승인 필요**: 최종 룩·비율/얼굴, 상표 최종 명칭과 미확인 권리 조건, 외주 예산·업체·계약/권리 양도·수정 범위, 비공개 에셋 저장소/협업자 범위, 필요 라이선스·출시 AI 표시 검토. 모든 지출·발주·구매는② 이후다. 인간 아티스트 외주가 권장 경로이며160~280h/4~7주는 견적이 아닌 계획 가설이다.
- **의존·리스크**: V-08 소스 스켈레톤/애니메이션·라이선스, WP-12 사진, D-010 그림자 수신체, WP-13 발소리 세트키, WP-15 저장. 작은 비율의 성인 모캡/관통, 동기 로드 히치/피크VRAM, AI 컨셉의 정합과 권리 한계를 검증한다.
- **이번 병합의 사용자 예외**: “너가 알아서 머지하고 다음 작업 이어가” 및 “설계 부분 문제없는지 자체 리뷰하고 머지해” 지시로 #22/#23에 한해 Astra 자체 리뷰·병합을 승인했다. Fable 리뷰를 완료했다고 기록하지 않는다. 상시 역할 규칙과 최종 엔진 품질 판정·② 승인 절차는 그대로다.
- 근거: [WP-18 설계·리뷰](plan/WP-18-characters.md), [컨셉](design/character-concept.md), [제작 사양/비용·권리](research/11-character-pipeline.md). V-08 추가 시험은 WP-18 마지막 문안의 실제 머리/팔다리 프록시·145/380cm/s·턴/25cm계단·발 미끄러짐/관통·자연스러움/귀여움 채점을 따른다.
- **진행 기록**:
  - 2026-10-04 오케스트레이터 결정(D-019, 되돌릴 수 있음; V-11 PC 결과 [#100](https://github.com/wooklym/golmok/pull/100), 리뷰 [P11](https://github.com/wooklym/golmok/pull/100#issuecomment-5979649367)): (1) **V-11 🟢·WP-18 18a 🟢**. 범위는 로스터 4종·같은 폰 교체·지형/포털 이동을 실제 키 입력 영상으로 검수한 것이다. 애니메이션·리타깃·카메라 품질 합격은 아니다(V-12·V-15·18b). 패키지 캐릭터 쿡·전환은 패키지 재실행 묶음에서 본다(P11-2). (2) **카메라 구도 목표(Astra T23, P11-1)**: 피치 −15° 평지 정지에서 캡슐 바닥이 화면 아래에서 ≥ 12 % 위, 카메라 쪽 반 보폭 발 + 랙(속도/12) ≥ 3 %, 머리 ≤ 80 %(수평 FOV·16:9·SocketOffset 회전 좌표, 충돌 제외). 방법은 `characters.json` 카메라 소켓 Z를 낮추는 것이다(후보 Manny 20·proxy135 10·proxy110 10 → −15° 발 여백 16.5~18 %, 반 보폭+랙 7.7~9.6 %, 머리 73~76 %). 근거: V-11 시트에서 카메라 쪽 이동·계단 하강 때 4종 모두 하체가 잘렸다(현재 소켓 Z 55/45/39에서 −15° 발 여백 5.7/3.5/2.6 %). V-15 블라인드 녹화 전 필수, V-12 전 권장이다. (3) **소형 캐릭터 미끄러짐 사전 등록(P11-6)**: 18b 최종 캐릭터와 V-08b 4.5등신 시험은 정속 걷기 딛은 발 미끄러짐 ≤ 성인 ① 수준(V-11 정의, ≈ 8 cm/m)을 통과 조건으로 둔다. V-11 프록시(메시 축소 × 원본 ABP 보폭)는 22~30 cm/m였다. 자리표시자라 18a에서는 수용하며, ① 프록시를 고치는 데는 공을 들이지 않는다. (4) **패키지 실행 규칙(P11-3, C-07 재발)**: PC 패키지 스모크는 고정 출력 경로(Claude 레인 `package.ps1` `GOLMOK_PKG_DIR`)를 쓴다. 방화벽 창이 뜨면 소유자가 **취소**한다(게임은 인바운드가 필요 없다). `DefaultEngine.ini`(핫스팟)는 바꾸지 않는다.
  - 2026-10-04 오케스트레이터 결정(D-019, 되돌릴 수 있음; T23 [#108](https://github.com/wooklym/golmok/pull/108), 리뷰 [R108](https://github.com/wooklym/golmok/pull/108#issuecomment-5980182522)): (2)의 구도 목표를 로스터 소켓 Z 성인·proxy135 2, proxy110 0 cm로 충족했다(후보 20/10/10은 계단 하강에서 발이 걸려 더 낮춤). 결과는 −15° 카메라가 캐릭터 눈높이에 오는 구도이며 채택한다. 기본 피치를 더 내리는 대안은 파사드·간판 노출이 줄어 기각한다. 계단 여백이 부족하면 다음 수단은 프록시 붐/FOV 또는 피치별 소켓 곡선이다(R108-10). 되돌리기: `characters.json` 소켓 Z를 55/45/39.44로(구도 pytest가 실패한다).
  - 2026-10-09 오케스트레이터 결정(D-019, 되돌릴 수 있음; V-12 카드 발행 점검): V-12 기본 시점(`base*` 48장)을 피치 0에서 **−15°**로 바꾼다. 원안(2026-09-29)의 피치 0은 T23 이전 구도이고, T23 뒤 피치 0은 카메라가 허리 높이라 발이 잘린다(V-11 P11-1). −15°는 (2)에서 채택한 구도 기준과 같다. 얼굴 0.5 m 시점과 채점 항목·평균 규칙은 그대로다. 게임 기본 피치를 −15°로 정한 것은 아니다(코드 기본값 없음, 도착 피치 0 — R108-8은 V-17 §2 뒤).
  - 2026-10-09 오케스트레이터 결정(D-019, 되돌릴 수 있음; Astra T30 [#129](https://github.com/wooklym/golmok/pull/129), 리뷰 [R129](https://github.com/wooklym/golmok/pull/129#issuecomment-6071756631) 디자인 판단): **Quinn 40 cm 장애물 간헐 실패(T12 1회) 반복 실험 종료.** T30에서 main 그대로 14회(K 콜드 3·W 웜 3·L 단독 5·P 접두 3) Locomotion 실패 0/14, 14회 모두 Block 프레임 dt ≈ 8.4 ms(≈ 120 Hz) 조건이고 quinn 진단값이 소수 셋째 자리까지 같았다(X −5041.909·Feet 2.000·Speed 0). 종료 규칙은 실험 전에 정해 두었다(T30 ④). 0/14의 실행당 실패율 95% 상한은 약 19%라 "드물다"까지만 말할 수 있고 원인은 미확정이다. ≈ 60 Hz(T12 당시 조건 불명, H3 모서리 올라탐 가설) 반복은 하지 않는다 — 임계값(X < −5000·Feet < 3·Speed < 1)·물리 설정은 그대로이고, 전체 게이트마다 quinn 진단 줄이 나와 감시가 계속된다. **재개 조건**: (a) 어느 실행에서든 Locomotion Block 단언이 다시 실패하면 그 실행의 index.json·엔진 로그·quinn 진단 줄을 보존하고 T30 ④ H1–H3 규칙으로 분류한다. (b) V-12·V-15 실제 플레이 녹화에서 25 cm(MaxStepHeight)를 넘는 장애물을 올라타는 장면이 보이면 실제 플레이어 증상이므로 우선 조사한다.

### D-019 | 승인 | 2026-09-27 — 자율 진행 규칙: 되돌릴 수 없는 일에만 소유자 승인을 묻는다

- **소유자 지시 원문**: "되돌릴 수 없는 작업이 아니면 소유자 승인 여부 묻지 말고 끝까지 진행하도록 하고, 이를 규칙으로 명시해둬." (PR #28 병합 승인과 함께, Claude 오케스트레이터 세션.)
- **승인이 필요한 것(되돌릴 수 없는 일)**: ① 지출·구매·구독·계약·발주(사운드 라이브러리, 모션 팩, 외주, PC 업그레이드, D-018 ②의 예산·계약 포함) ② 라이선스·법적 약정(약관 동의, 계정 가입, 권리 양도, 출시 표시) ③ 외부 공개·발송(저장소 공개 범위·라이선스 변경, 릴리스·배포, 외부 업체 문의 발송, 블러 전 데이터·개인정보의 외부 업로드 — D-007) ④ 공유 브랜치의 이력 재작성·삭제(force-push, rebase, 브랜치·태그 삭제, `pc/*`·`astra/*` 리셋)와 LFS 에셋·원본 촬영물·데이터 삭제 ⑤ 되돌리기 비용이 큰 스택·데이터 소스 변경(엔진 버전, 재구성 파이프라인 교체, 유료 API) ⑥ 실제 사람에 관한 일(초상·동의·의뢰서 발송).
- **묻지 않고 끝까지 진행하는 것**: PR 병합(Claude WP·Astra PR 모두 — 리뷰 (A) 해소·CI 초록·충돌 없음이면 바로), 설계 결정(D-0xx 제안의 채택 여부는 오케스트레이터가 근거와 함께 정한다 — 게임 설계 판단은 Fable, 코드는 Opus ultracode), 무료·되돌릴 수 있는 에셋 채택(CC0 사운드, 프록시, 플레이스홀더), PC 세션 카드 발행, Astra 과제 배정·큐 변경, 문서·코드·CI 변경, 세션 생성. 라이선스 원문을 확인할 수 없는 에셋(클라우드 403)은 채택하지 않고 소유자에게 **원문 확인**을 요청한다(승인이 아니라 사실 확인).
- **기록·번복**: 오케스트레이터 결정은 이 문서에 "오케스트레이터 결정(D-019)"으로 날짜·근거와 함께 적고, STATUS "결정 필요"에는 되돌릴 수 없는 항목만 남긴다. 소유자는 언제든 뒤집을 수 있고, 뒤집으면 되돌리는 작업을 최우선으로 한다. 승인 표식 `[소유자 승인]`(AGENTS.md §10)은 되돌릴 수 없는 일이 얽힌 PR에만 쓴다.
- **기존 대기 항목 재분류(2026-09-27)**: PR #28·#32 병합 승인 → 불필요(#28은 승인과 함께 병합, #32는 (A) 수정 확인 뒤 바로 병합) · WP-13 CC0 7개 청취 후보 → **오케스트레이터 결정: 채택**(무료·되돌릴 수 있음; 13b에서 반입해 V-10 청취, 소유자가 청취 뒤 교체 가능), BOOM 등 유료 구매 → 소유자(보류) · D-010 환경 표현 방식 → 스파이크 결과로 오케스트레이터(Fable)가 결정·기록, 유료 도구·데이터 구매가 얽힌 부분만 소유자 · night look-dev 조합(D-010 뒤) → 오케스트레이터 · V-08 §5 채점 → Fable이 PC 결과로 채점·기록하되 소유자 채점이 있으면 그것이 우선; GASP·Fab EULA·UE EULA 원문 확인은 소유자 사실 확인 항목 유지 · D-018 ②(예산·계약·권리·출시 표시)·사운드 라이브러리·모션 팩 구매·저장소 공개 범위·라이선스 → 소유자 유지.
- **오케스트레이터 결정(D-019, 2026-09-28)**: WP-13 Audio↔Lighting/Debug 레인 간 연결은 **이벤트 방식**(Tick 관측 아님) — `AGolmokTimeOfDay`에 네이티브 멀티캐스트 델리게이트 `OnPresetChanged(FName, bool)`·`OnInteriorChanged(bool)`, `UGolmokDebugSubsystem`에 HUD 줄 공급자 `ExtraHudLineProviders`를 Astra가 `[WP-13 hook]` 블록으로 추가하도록 허용(Lighting/·Debug/ 4파일 한정, 별도 커밋, 추가만). 근거: 크로스페이드가 프리셋 전환과 같은 프레임에 시작해야 하고 WP-13 스펙 5번이 델리게이트 구독을 요구하며, Debug/가 Audio/를 include하지 않게 하려면 등록 방식이 맞다. Freesound 계정 가입은 약관 동의라 소유자 항목으로 남기고 13b는 플레이스홀더로 진행(이슈 #30 2026-09-28 00:13Z). **보완(2026-09-28, T6 PR #50)**: HUD 줄 공급자는 배열 필드가 아니라 핸들 API `AddExtraHudLineProvider/RemoveExtraHudLineProvider/NumExtraHudLineProviders`(`FDelegateHandle` 키, 멱등 제거)로 바뀌었다 — 같은 `[WP-13 hook]` 블록 안, 다른 레인은 이 API로 등록한다.
- **오케스트레이터 결정(D-019, 2026-09-28)**: WP-14 분할(14a 먼저, 14b는 D-010 뒤) — D-015 항목 참조.
- **오케스트레이터 결정(D-019, 2026-09-28)**: WP-15 분할(15a 이동·세이브·스키마 먼저, 15b 지도 UI는 D-009 자문·실제 zone 뒤) — D-014 항목 참조.
- **오케스트레이터 결정(D-019, 2026-10-09)**: WP-09 V-07 메모 (4) — 포털 leave의 `RequestUnload(Portal)`가 콘솔 `golmok.zone.load`로 pin한 실내를 푸는 현재 동작을 **유지**한다. 콘솔 pin은 디버그 도구이고, 플레이 경로에서 실내를 pin하는 주체는 포털뿐이며(Travel은 실내 목적지를 부모 zone으로 돌린다), 결과는 pin 해제뿐이다. 바꾸려면 pin 출처 분리와 V-07 §8 포털 상태 기계 PC 재검증이 필요하다. 재검토 조건(포털 밖 시스템이 실내를 pin, 콘솔 pin이 절차에 들어감, PC에서 문제 관찰)은 [WP-09](plan/WP-09-ue-zone-index-async.md) 결과 끝에 있다.
- **오케스트레이터 결정(D-019, 2026-10-09)**: **M2(PC 빌드·PIE 검증) 🟢 종료**. 근거: DEVELOPMENT-PLAN M2 기준(UE 5.8.3 C++ 빌드, L_Dev 이동·시간대·디버그 HUD·합성 Zone 로더)과 의존(M1·V-01)을 V-01 §0~2·V-03·V-04·V-07·V-09c가 채웠다. M2가 🔵로 남은 유일한 이유였던 V-01 §3(C-01 리허설 사진의 블러 점검, EgoBlur 동의 필요)은 UE와 무관한 캡처 파이프라인 점검이라 M4(V-05 스파이크 1.1) 선행으로 옮긴다. 이후 PC 카드(V-08b·V-12·V-15~V-18)는 M2 조건이 아니라 각 WP의 검증이다. 소유자가 뒤집으면 M2를 🔵로 되돌리고 V-01 §3을 다시 M2 조건으로 둔다.
- 반영: CLAUDE.md 소유자 규칙, DEVELOPMENT-PLAN §2·§7.6, AGENTS.md 소유자 원칙·§10, STATUS 결정 필요, astra-tasks.md.

### D-020 | 승인 | 2026-09-29 — 모델 정책: 모든 작업을 Opus로

- **소유자 지시 원문**: "지금부터 모든 작업 OPUS 로 해" (2026-09-29, 오케스트레이터 세션에서 `/model claude-opus-5-5` 전환과 함께).
- **내용**: 코딩·리뷰·검증뿐 아니라 게임 설계(설계 패널·"설계 (확정)" 절), 게임성·비주얼 품질 판단(룩 검증·스파이크 판정·폴리시 결정·D-0xx 제안), Astra PR의 설계 리뷰, 조사·문서·단순 도구, 오케스트레이션·병합까지 모두 Claude Opus 5.5로 한다. 코딩은 계속 ultracode(구현 → 적대적 검증). 다른 모델로 세션·서브에이전트를 만들지 않는다. 2026-09-27 모델 정책(코딩 Opus / 설계 Fable)과 D-019 본문의 "게임 설계 판단은 Fable" 문구를 대체한다.
- **관례**: 병합 시 반영 커밋 제목은 앞으로 `WP-NN: 병합 시 반영 (Opus)`, PC 결과의 클라우드 병합 브랜치는 `V-xx: 병합 시 반영 (Opus)`로 한다. 이전 커밋의 `(Fable)`은 그대로 둔다.
- **이력**: 세션 로그·병합 기록에 적힌 "Fable 5.1" 판단(WP-13 T8 오디오 폴리시, WP-14a §2a, WP-15a, WP-12 keep-height 슬라이드, V-12 채점표 등)은 기록대로 두고, 다시 판단할 일이 생기면 Opus가 한다.
- 반영: CLAUDE.md 모델 정책·Astra 절, DEVELOPMENT-PLAN §7.4·§7.6(표·리뷰 절차·리뷰 세션 템플릿), AGENTS.md(품질 판단·리뷰·병합 커밋), astra-tasks.md, STATUS 마지막 갱신, 이슈 #30 알림.

### D-021 | 승인(오케스트레이터 결정, D-019) | 2026-09-30 — 캐릭터 로코모션: GASP Motion Matching 방향 채택
- **근거**: V-08(PC, [PR #21](https://github.com/wooklym/golmok/pull/21), [런북 §8](runbooks/pc-verify-animation.md)). GASP 자체 CMC 폰 ②b는 ① 현행(매니+`ABP_Unarmed`)보다 디딘 발 미끄러짐이 S1·S2에서 약 1/4, S4에서 −16 %였다. 1080p 성능 차이는 없었다(181.0 → 183.1 fps, 게임 스레드 +0.84 ms). 채점은 ① 16 / ②b 21(PC 세션 Opus, 소유자 채점 우선). 단 ②b는 런북 §3-4 조건 밖(GASP 폰·카메라·이동 값)의 **품질 상한**이다. 우리 C++ 폰에 설정만 붙인 ②a는 폰 인터페이스(`BPI_SandboxCharacter_Pawn`)가 없어 작동하지 않았다. 병합 리뷰 R21(Opus)은 방향 채택 근거로는 충분하지만 채택 판정은 통합본으로 다시 해야 한다고 봤다.
- **결정**: ② GASP Motion Matching 로코모션을 **방향으로 채택**한다. 퀄리티 최우선 원칙에 맞고 되돌릴 수 있다. 발효는 소유자의 라이선스 원문 재확인 뒤다(CLAUDE.md: 클라우드에서 원문을 확인할 수 없는 에셋은 소유자 사실 확인 전 채택하지 않는다). 그 전의 통합 작업은 GASP 콘텐츠 없이 우리 코드·도구만 다룬다. 최종 기본값 전환(`manny` 기본 ① → ②)은 WP-19 통합본이 V-15 사전 등록 기준을 통과한 뒤에 한다.
  - V-15 기준: 같은 메시·같은 카메라·블라인드 채점. 합계 ≥ ① + 4, ≥ ②b − 2. S1·S2 미끄러짐 ≤ ①의 1/2. S3은 돌아서기로 측정. 평균 fps 하락 5 % 이하 또는 60 fps 이상.
  - 미통과 시: ① 기본을 유지한다. ②는 설정 옵션으로 남기고 B안(GASP 데이터 + 우리 ABP)을 검토한다.
- **되돌릴 수 있게**: GASP 원본은 **수정하지 않고 저장소 밖**에 둔다. 공개 저장소 커밋 금지(Fab EULA §5(a)). 기본안은 각 PC가 Fab에서 받아 스크립트로 복사하는 방식이다(`add-mannequin.ps1` 패턴). ① 경로는 상시 폴백으로 유지하고, ①↔②는 설정으로 전환한다. GASP가 없는 클론·CI에서도 빌드·테스트가 통과해야 한다.
- **이동 감각**: 최고 속도(걷기 180·달리기 500, 로스터별 145/380 등), 돌아서기(orient-to-movement), 점프 90 cm는 **유지**한다. GASP의 걷기 200·뒷걸음·넘기(traversal)는 채택하지 않는다. **가감속만** V-08b A/B로 정한다. 후보는 P0 현행·P1 중간·P2 GASP이고, 규칙은 미리 정한다. S1·S2 미끄러짐이 ①의 1/2 이하이고 1~5 합이 가장 높은 프로파일을 고른다. 동점이면 빠른 쪽을 고르고, 조작감 2 이하는 탈락이다.
- **Experimental 허용 범위**: 무수정 GASP 로코모션 에셋이 참조해서 켜야 하는 플러그인과 그 의존 플러그인만 허용한다. 기록상 PoseSearch·Chooser·AnimationWarping·MotionWarping(Beta)·AnimationLocomotionLibrary(Beta)·BlendStack·CurveExpression·DrawDebugLibrary·MovieSceneAnimMixer·Mover이고, Offset Root Bone 노드도 포함한다. 조건은 다섯 가지다.
  1. 우리 C++ 모듈은 이들에 의존을 추가하지 않는다(에셋 참조만).
  2. 이동은 CMC 그대로 둔다(Mover 이동 시스템 불채택).
  3. Development·Shipping 패키지 스모크를 통과한다.
  4. `.uplugin` 플래그 표를 기록한다(V-08b).
  5. 엔진 버전을 바꿀 때 재검증한다.
  - 불허: GameplayCameras, Mover 폰·ChaosMover, 넘기·SmartObjects·GameplayInteractions·Locomotor, MetaHuman·LiveLink·RigLogic·HairStrands, `MotionMatchMulti`·UAF. research/09 §5의 Mover 문장은 이 범위로 바꿨다.
- **후속**:
  - **V-08b**(PC 실험, 코드 변경 없음, GASP 폰 그대로): 이동 값 A/B, 돌아서기 모드, Manny·4.5등신 리타깃(D-018 V-08 추가 시험), Offset Root Bone 거리·80 cm 통로·포토 구도·포털, `.uplugin` 플래그 표, 폴리 노티파이, 패키지 스모크, 드라이버·지표 스크립트 `tools/` 커밋, 블라인드 채점.
  - **WP-19**(통합): 1단계 클라우드(Claude 레인)는 상태 공급 컴포넌트·폴백·셋업 스크립트·경로 가드, 2단계 PC GUI는 인터페이스 구현 BP, 3단계 Astra는 로스터 GASP 항목·노티파이 구동 발소리와 GASP 폴리 비활성이다.
  - **V-15**: 통합 검증.
  - 병합 리뷰 R21 (B) 7~12는 V-08b·WP-19에 넣는다.
- **진행 기록**:
  - 2026-09-30: WP-19a [#76](https://github.com/wooklym/golmok/pull/76)·19c T12 [#77](https://github.com/wooklym/golmok/pull/77)·19a-2 [#78](https://github.com/wooklym/golmok/pull/78)·19c T13 [#79](https://github.com/wooklym/golmok/pull/79) 병합. 기본은 여전히 ①(`animation.json` mode abp)이다.
  - 2026-09-30 오케스트레이터 결정(D-019, 되돌릴 수 있음; 리뷰 R77·R78·R79): (1) 원본 GASP 발 폴리는 19b BP가 `footsteps.driver`와 **무관하게** 끄고 Step·Land만 `NotifyFootEvent`로 보낸다. Golmok 폰의 발소리 소스는 `audio.json` 하나로 둔다(D-016/D-002 크레딧 파이프라인과 일관, distance 진단에서도 이중 재생 없음; R79-2). 점프 발성·옷 스침 같은 발 이외 폴리는 V-08b §5 기록 뒤 따로 판단하며 그 전에는 쓰지 않는다. (2) 발소리 auto 판정은 GASP 폰 클래스 단독이 아니라 "네이티브 GASP 폰 ∧ `GetMesh()` 애님 클래스가 GASP ABP"로 한다(R79-1, Astra T15 [#82](https://github.com/wooklym/golmok/pull/82)로 구현; N초 무이벤트 폴백은 19b 연결 누락을 가려 기각). (3) 19b가 확정한 GASP 경로의 `characters.json` 반영은 Astra 후속 과제로 배정하고 19b PC 세션은 이 파일을 고치지 않는다(R77-1). (4) preview와 로스터의 시각 메시 ABP 규칙은 `TargetSkeleton`이 없는 템플릿도 받는 것으로 통일하고, 19b에서 `ABP_GenericRetarget` 값을 확인한 뒤 다시 판단한다(R78-2·R77-13).
  - 2026-09-30: 19c T14 [#80](https://github.com/wooklym/golmok/pull/80) 병합. 오케스트레이터 결정(D-019, 되돌릴 수 있음; 리뷰 R80): (5) `characters.json` ↔ `animation.json` 교차 검사의 GASP 항목 분류는 경로 접두사가 아니라 "`visual`이 있거나 `anim_class`가 ① 공통 ABP가 아닌 항목"으로 한다(R77-1 스펙 문구 정정; `content_root: /Game`에서도 성립, Astra T16). (6) 이 검사 때문에 `animation.json`의 `content_root`·`gasp.anim_class`를 바꾸면 `characters.json`도 함께 바꿔야 한다. 19b가 두 값을 바꾸면 Astra 경로 갱신 브랜치를 19b 브랜치 위 스택으로 배정하고 연달아 병합해 main CI가 빨간 구간을 없앤다.
  - 2026-10-04 오케스트레이터 결정(D-019, 되돌릴 수 있음; V-11 [#100](https://github.com/wooklym/golmok/pull/100), 리뷰 P11-5·P11-6·P11-10): (7) **V-15 기록 항목(채점 밖)**: S5 계단 접지를 V-11 정의(ball 소켓 − 디딤판, 상승 p10 / 하강 p90)로 기록하고, proxy135 정속 미끄러짐도 같은 지표로 기록한다. 지표 정의는 V-08b 드라이버·지표 `tools/` 커밋에서 WP-19 `PlantedSlip`과 하나로 맞춘다(P11-10). V-11 값: 상승 p10 −7~−12 cm, 하강 p90 +10~+13 cm(4종, IK 없음); V-08 ②b S5 p10 −14.1 cm. (8) **발 IK 게이트(P11-5)**: ②c(WP-19 통합본)가 ① 대비 계단 접지를 개선하지 못하면 18b 전에 발 IK 후속(GASP FootPlacement 설정 또는 다리 IK)을 연다. V-15 통과 기준(합계·S1·S2 미끄러짐·fps)은 바꾸지 않는다.
- **소유자 항목**(STATUS 결정 필요):
  - 라이선스 원문 재확인(사실 확인). Fab EULA NoAI 정의와 AI 에이전트 작업 흐름의 관계, Personal/Professional 티어, GASP 설정 파일(ini)이 Content에 드는지, GASP를 참조만 하는 우리 에셋을 공개 저장소에 커밋해도 되는지를 함께 본다.
  - 비공개 에셋 저장소 여부(D-018 ②와 같은 결정).
  - (선택) 녹화 재채점.
- 이 결정은 소유자가 언제든 뒤집을 수 있다.

### D-022 | 승인(소유자 지시) | 2026-11-27 — 개발·검증 머신: Windows PC를 Mac(Apple M5 Max)으로 바꾼다
- **소유자 지시 원문**: "윈도우 피씨 없이 현재 사용중인 맥에서 작업을 전부 완료할 수 있도록 준비해줘." 그리고 "너가 computer-use 등을 사용해서 설치하고 실행할 수 있는 것들은 전부 해줘. 되돌릴 수 없는 작업이 아니면 나한테 묻지 말고 끝까지 진행해." (2026-11-27, 로컬 Mac 오케스트레이터 세션)
- **근거**: Mac 사양은 Apple M5 Max·128 GB·macOS 27.2·arm64다(2026-11-27 로컬 확인). Windows PC(D-006)는 더 쓰지 않는다. D-006의 전제 중 Postshot은 Windows + NVIDIA 전용이다 [확인, research/07 §2].
- **결정**:
  - ① **UE 개발·빌드·PIE·헤드리스 테스트·검증용 패키징을 Mac으로 옮긴다.** 명령은 `tools/ue/*.sh`(Windows `.ps1`과 1:1), 셋업·대응표는 [runbooks/mac-setup.md](runbooks/mac-setup.md), 검증 카드는 V-19, 작업은 [WP-20](plan/WP-20-mac-dev-env.md)이다. Mac 엔진 경로(기본 `/Users/Shared/Epic Games/UE_5.8`)와 UE 명령행 플래그 일부는 [미확인]이라 런북 "미확인" 표에 둔다.
  - ② **엔진 패치 수준: Launcher의 5.8.x 최신(5.8.4 이상)을 쓴다.** 5.8.1~5.8.3은 macOS 27 + Xcode 27에서 게임 타깃 빌드가 ApplePostBuildSync 단계("Bad file descriptor")에서 실패한다. 에디터 빌드는 된다. Epic은 UE-396802로 추적하고 5.8.4에서 고쳤다 [확인, [포럼 1](https://forums.unrealengine.com/t/ue5-8-unable-to-build-game-on-macos-27/2746676)·[포럼 2](https://forums.unrealengine.com/t/5-8-mac-failed-to-finalize-the-app-with-xcode-on-xcode-27-xcodebuild-started-without-stdin-bad-file-descriptor-in-touch-ubt-generated-tiles/2839864)·[5.8.4 핫픽스, 2026-10-20](https://forums.unrealengine.com/t/5-8-4-hotfix-released/2842775)]. 5.8.3에 머물 때의 우회는 Xcode 26.6을 함께 설치하고 `DEVELOPER_DIR`을 그쪽으로 두는 것이다(같은 포럼, Epic 직원 답변). CLAUDE.md의 "5.8.3" 문구를 이 이유와 함께 고쳤다. 같은 5.8 마이너 안의 핫픽스라 D-019 ⑤의 엔진 버전 변경으로 보지 않는다. 오케스트레이터 판단이며 소유자가 뒤집을 수 있다.
    - 주의: Epic의 5.8 Mac 요구 사항 표는 macOS Sonoma 14.5 이상·Sequoia 15 권장, Xcode 26.0 이상·26.1.1 권장이다. macOS 26/27과 Xcode 27은 표에 없다. 이 Mac은 공식 검증 범위 밖이다 [확인, [Epic 문서](https://dev.epicgames.com/documentation/en-us/unreal-engine/macos-development-requirements-for-unreal-engine)]. 같은 표에서 Nanite·VSM은 M2 이상 Beta, Lumen 하드웨어 RT·MegaLights는 Experimental이다.
  - ③ **제품 타깃 플랫폼은 그대로 Windows 고사양 PC다(D-003 변경 없음).** Mac 패키지는 검증용이다. PC 없이 Windows 빌드를 만드는 경로(Mac에서 Win64 패키징 가능 여부, 클라우드 Windows 빌드 등)는 열린 항목이다 [미확인].
  - ④ **재구성 파이프라인(D-005/D-006)은 여기서 정하지 않는다.** RealityScan은 macOS 빌드가 없다("runs primarily on Windows", Linux는 CLI 권장; 모델·텍스처 생성에 NVIDIA CUDA 필요) [확인, [Epic 문서](https://dev.epicgames.com/documentation/realityscan/hardware-and-software-requirements)]. Postshot은 "Windows 10 or later, Nvidia GPU" 전용이다 [확인, [jawset.com](https://www.jawset.com/)]. XGRIDS LCC4Unreal은 Windows·Linux(교차 컴파일)와 DX11/DX12/Vulkan만 적고 macOS·Metal은 없다 [확인, [GitHub README](https://github.com/xgrids/LCC-3DGS-Unreal-Plugin)]. 선택지는 다음과 같고, 스택 변경·지출(D-019 ⑤·①)이라 STATUS "결정 필요"에 소유자 항목으로 둔다.
    - (a) AWS g6e Windows(L40S 48GB)에서 RealityScan·Postshot을 원격으로 돌린다. 블러 뒤 이미지만 올린다(D-007). 지출이다. 서울 리전·Windows AMI는 [미확인].
    - (b) Mac 네이티브로 바꾼다. SfM은 COLMAP 4.x + GLOMAP(BSD, CPU), 메시는 Apple Object Capture(`PhotogrammetrySession`), splat은 Brush(Apache-2.0, arm64 바이너리) 또는 msplat(Apache-2.0, 소스 감사 필요)이다. 도시 규모 품질·좌표 공유는 [미확인]. 스택 변경이다.
    - (c) Agisoft Metashape(Mac 지원, Standard $179 / Pro $3,499). 지출이다. Mac GPU 가속은 [미확인].
    - (d) NVIDIA Windows 머신을 다시 들인다(구매·대여). 지출이다.
    - (e) 보류한다. V-05(스파이크 1.1)와 D-010은 이 결정 뒤로 밀린다.
    - 금지 확인: gsplat-mps·OpenSplat·OpenMVS(AGPL), Inria 3DGS(비상업)는 D-002에 따라 쓰지 않는다. 출처는 r5 조사([EgoBlur](https://github.com/facebookresearch/EgoBlur)·[COLMAP FAQ](https://colmap.github.io/faq.html)·[Brush](https://github.com/ArthurBrussee/brush)·[msplat](https://github.com/rayanht/msplat)·[gsplat-mps](https://github.com/iffyloop/gsplat-mps)·[Metashape](https://www.agisoft.com/buy/online-store/))다.
    - 블러는 결정과 무관하게 Mac에서 돈다. EgoBlur README는 Mac에서 CPU 전용이고 느리다고 적는다 [확인, [EgoBlur](https://github.com/facebookresearch/EgoBlur)]. `golmok-blur --device auto`는 CUDA가 없으면 CPU를 고른다. MPS와 처리 속도는 [미확인].
    - → 2026-11-27 D-023: 소유자 지시 "대체할 수 있는 것들은 대체해."로 (b)의 무료 도구를 스파이크 후보로 설치·스모크했다. (a)·(c)·(d)는 지출이라 소유자 항목으로 남는다.
  - ⑤ **RTX 5060에서 잰 성능 기준선은 이력이다.** V-02·V-03·V-08·V-13·V-14·research/08 수치와 각 런북의 "RTX 5060 8 GB 1080p" 한도는 그대로 둔다. 열린 카드는 Mac에서 같은 세션 기준선을 다시 잰다. 저사양 하한 측정기 역할(D-006, ROADMAP 측정 하한선)은 비어 있다. Metal에서 HUD GPU 시간이 PC 값과 비교되는지는 [미확인].
  - ⑥ **이름**: `pc-verify-*.md` 런북과 `pc/*` 브랜치는 이름을 유지한다. 이제 "PC"는 로컬 검증 머신(Mac)을 뜻한다. 상태 기호 🟡 "코드 완료·PC 검증 대기"도 같은 뜻으로 읽는다.
  - ⑦ D-006 본문 위에 "D-022로 대체" 한 줄만 달고 본문은 그대로 둔다.
  - ⑧ **소유자만 할 수 있는 일**(약관·계정, D-019 ②): Xcode 라이선스 동의(`sudo xcodebuild -license`)와 Apple ID, Epic Games Launcher 로그인·UE EULA 동의와 엔진 설치, `gh auth login`, Fab에서 GASP 받기(D-021 원문 재확인 포함), EgoBlur 모델 라이선스 동의와 다운로드. 오케스트레이터는 대신하지 않는다. 기존 PC에만 있던 자료(베이스맵 원본·빌드 출력, GASP 복사본, 녹화·원시 데이터, 옛 세이브)를 옮길지는 소유자 항목이다. INNORIX 에이전트의 Mac 지원은 [미확인].
  - ⑨ **모델 정책 편차(정직한 기록)**: 2026-11-27 오케스트레이터 세션은 소유자가 시작한 Fable 5.2 세션이었고, 서브에이전트는 모두 Opus 5.5였다. D-020("모든 작업을 Opus로")과 어긋난다. 소유자가 바로잡을 수 있다. 이 세션의 설계 판단은 다음 Opus 세션이 다시 볼 수 있다.
- **되돌릴 수 있게**: Windows 경로(`tools/ue/*.ps1`, `runbooks/pc-setup.md`·`pc-verify-*.md`, ini의 Windows 절)는 지우지도 고치지도 않는다. Mac 쪽은 추가만 한다.
- **이력**: D-006·V-01~V-18의 PC 기록, 세션 로그, 기준선 수치는 기록대로 둔다. D-011의 rawpy 확인(`rawpy.flags`)은 Mac arm64 휠에서 다시 한다 [미확인].
- 반영: CLAUDE.md, AGENTS.md, DEVELOPMENT-PLAN §3·§4·§5.1·§5.2·§6·§7.6·§8·§11, STATUS, ROADMAP, README, tools/README, docs/README, 이슈 #30.
- 이 결정은 소유자가 언제든 뒤집을 수 있다.

### D-023 | 승인(소유자 지시) — 품질 판정은 V-05 | 2026-11-27 — 재구성 파이프라인: 무료 Mac 대체 도구를 스파이크 후보로 들인다
- **소유자 지시 원문**: "대체할 수 있는 것들은 대체해." (2026-11-27, 로컬 Mac 오케스트레이터 세션, D-022 ④의 재구성 도구 선택지에 대해)
- **범위**: 무료이고, 라이선스를 원문으로 확인할 수 있고, 되돌릴 수 있는 Mac 대체만 설치·스모크·기록한다. 돈이 드는 것, 소유자의 계정·약관 동의가 필요한 것, 확인할 수 없는 것은 소유자 항목으로 남긴다. 작업은 [WP-21](plan/WP-21-mac-recon-pipeline.md), 절차는 [runbooks/mac-recon.md](runbooks/mac-recon.md)다.
- **결정**:
  - ① **Mac 스파이크(V-05) 후보로 채택한다.** 최종 품질 결정이 아니다. **D-010은 예약 그대로**이고, 어느 도구를 최종 파이프라인으로 둘지는 실촬영(C-02) 뒤 V-05 결과를 근거로 **소유자가 정한다**(D-005/D-006 스택 변경, D-019 ⑤ — ④). 소유자 지시는 "대체할 수 있는 것"을 들이라는 것이고 최종 제품 스택 확정까지 넘긴 것으로 읽지 않는다.
    - SfM·포즈: **COLMAP 4.2.1**(conda-forge `cpu_lgpl` 빌드, CPU; 증분 `mapper`, 비교용 `global_mapper`/GLOMAP). 설치는 **micromamba 2.10.0-0**(사용자 공간 `~/golmok-tools`, sudo·Homebrew 없음, sha256 고정).
    - splat 학습: **Brush v0.3.0**(`brush-app-aarch64-apple-darwin`, Metal).
    - 메시·텍스처: **`golmok-objcap`**(저장소 `tools/mac/objcap`, Apple Object Capture `PhotogrammetrySession`). 출력 약관 사실 확인(④) 전에는 그 결과물을 커밋·배포하지 않는다.
    - splat 렌더(스파이크 (b)): **Cesium for Unreal 2.31.0**(GitHub 릴리스 Mac universal 바이너리). D-003의 "2.29.x" 고정은 Mac 스파이크에 한해 2.31.0으로 올린다(오케스트레이터 판단, 되돌릴 수 있음). 저장소 `.uproject` 활성화는 아직 하지 않았다 — WP-21 후속 `[WP-21 hook]` 별도 커밋.
    - 보조: conda-forge **ffmpeg 9.1 `lgpl`**, **exiftool 13.64**(mac-setup §1 #6의 Homebrew 항목을 대신한다).
    - 블러: `golmok-blur` CPU(D-022 ④ 그대로).
  - ② **스모크 결과(공개 데이터, 품질 근거 아님)**: AliceVision Buddha 67장(CC-BY-4.0)으로 COLMAP → undistort → Brush(Metal) → PLY → `golmok-splat inspect/clean/tiles`가 끝까지 돌았다(67/67 등록, 재투영 0.320 px; Brush 30k스텝 926 s, PSNR 20.77, 128,783 splat). `golmok-objcap`은 Buddha와 Tyrol 교회 드론 76장(CC BY 4.0)으로 메시·포즈·점군을 냈다(Tyrol full 645 s, 33.0 GB, 250,000 tri). Brush PLY → 3D Tiles → Cesium이 Metal `-game`에서 렌더됐다(저장소 밖 프로젝트 사본). 수치는 WP-21 "결과".
  - ③ **대체하지 못한 것**: 조밀 MVS·Delaunay 메시(COLMAP `patch_match_stereo`는 CUDA 필요, `delaunay_mesher`는 CGAL 필요 — 설치 바이너리에서 확인; OpenMVS는 AGPL 금지), 스파이크 (c) XGRIDS LCC4Unreal(Mac 미지원 — Mac에서는 "해당 없음"), Postshot과의 품질 대등성(V-05).
  - ④ **소유자 항목으로 남는 것**:
    - 스택 변경(D-019 ⑤): V-05 뒤 D-005/D-006의 제품 재구성 스택을 COLMAP·Brush·Object Capture·Cesium(또는 아래 지출 대안)으로 확정하는 것. 그 전까지 이 도구들은 스파이크 후보일 뿐이고 D-010은 예약 그대로다.
    - 지출(D-019 ①): Agisoft Metashape, 클라우드 Windows GPU(AWS g6e 등의 RealityScan·Postshot), NVIDIA Windows 머신. V-05에서 무료 경로가 품질 기준에 못 미치면 이 중에서 고른다.
    - 계정·약관(D-019 ②): EgoBlur 모델 라이선스 동의와 다운로드, Fab(GASP).
    - 사실 확인(법률 판단 아님): Apple Object Capture 출력 — Xcode and Apple SDKs Agreement(Xcode 27.2 동봉본) §2.2 C(2)의 "output generated from an Apple model to train … another artificial intelligence model" 금지가 splat 학습에 걸리는지 [미확인], 출력의 상업 사용을 명시한 Apple 공식 문서를 찾지 못함 [미확인]. 같은 계약 §2.2 A(ii)는 SDK로 소프트웨어 개발을 허용하고 §2.11 F(Your Responsibility)는 "Apple Software and Services" 사용으로 생성된 콘텐츠의 소유권을 주장하지 않는다(이 조항이 Object Capture 출력에 적용되는지 [미확인]).
- **D-002 라이선스 확인**(모두 별도 프로그램으로 우리 데이터에 실행하고 게임에 링크하지 않는다. 출력은 우리 데이터다. Cesium은 예외로 게임에 들어가는 런타임 플러그인이다):
  - COLMAP — new BSD, 의존성과 빌드하면 "may affect the resulting COLMAP license"라는 단서 [확인: [LICENSE](https://raw.githubusercontent.com/colmap/colmap/main/LICENSE)]. conda-forge는 `cpu_gpl`(SuiteSparse/CHOLMOD·CGAL)과 `cpu_lgpl`(CGAL 끔, CHOLMOD 패치로 제거, Eigen simplicial 솔버) 두 변형을 낸다 [확인: [recipe.yaml](https://github.com/conda-forge/colmap-feedstock/blob/main/recipe/recipe.yaml)·`recipe/build.sh`]. **lgpl 변형을 쓴다.** 링크 라이브러리(otool, conda 메타데이터): PoseLib BSD-3, faiss MIT, GLEW BSD-3, onnxruntime MIT, boost BSL, ceres 2.2.0 `cpulgpl` BSD-3, glog BSD, OpenSSL 3 Apache-2.0, metis Apache-2.0, OpenImageIO Apache-2.0, Qt6 LGPL-3.0(동적 링크, `colmap gui`), curl·sqlite·llvm-openmp, Apple OpenGL.framework. env의 이중 라이선스 패키지: FreeImage(GPL-2/3 OR FIPL), freetype(GPL-2 OR FTL), gmp(GPL-2 OR LGPL-3). libgfortran은 GCC 런타임 예외, libheif는 x265(GPL)를 뺀 lgpl 변형으로 고정. **env에 GPL 전용 패키지 없음**(설치 스크립트가 검사). ALIKED ONNX 특징 모델은 가중치 라이선스 [미확인]이라 SIFT만 쓴다.
  - micromamba — BSD-3-Clause [확인: [LICENSE](https://raw.githubusercontent.com/mamba-org/mamba/main/LICENSE)].
  - ffmpeg 9.1 `lgpl` — `--disable-gpl --enable-version3`, `ffmpeg -L` "LGPL v3 or later". 기본 해석이 고른 gpl 빌드(x264/x265)는 쓰지 않는다.
  - exiftool 13.64 — POD "same terms as Perl itself"(GPL-1.0-or-later OR Artistic). 별도 도구이고 기존 파이프라인(tools/README)과 같은 쓰임이다.
  - Brush v0.3.0 — Apache-2.0 [확인: 릴리스 타르볼 동봉 LICENSE, [LICENSE](https://raw.githubusercontent.com/ArthurBrussee/brush/main/LICENSE)]. 바이너리는 Apple 시스템 프레임워크만 링크한다(Mach-O arm64, ad-hoc 서명, 공증 안 됨). v0.3.0 `deny.toml`이 permissive 허용 목록(Apache/MIT/BSD/ISC/Zlib/MPL-2.0 등, GPL 없음)과 openssl 금지를 강제한다. README는 커널 참고로 gsplat(Apache-2.0)을 적고 Inria 코드를 적지 않는다 [확인: [README](https://github.com/ArthurBrussee/brush)]. 크레이트 전체 감사는 하지 않았다 [미확인].
  - Cesium for Unreal 2.31.0 — Apache-2.0 [확인: 배포본 LICENSE; [releases](https://github.com/CesiumGS/cesium-unreal/releases) "for Windows, Linux, macOS, Android, and iOS"]. `ThirdParty.json`: cesium-native Apache-2.0, MikkTSpace Zlib, HTML Tidy, Font Awesome CC BY 4.0(에디터 아이콘). 정적 링크 서드파티(abseil·draco·spz·libwebp·s2·blend2d·asmjit·libjpeg-turbo·ktx·zstd·sqlite·tidy 등)의 개별 LICENSE 원문 [미확인]. 출시 전에 NOTICE 고지가 필요하다.
  - `golmok-objcap` — 패키지 의존성 없이 Apple 프레임워크(RealityKit·Foundation·ImageIO·CoreGraphics·simd)만 쓴다. 약관은 ④.
  - 시험 데이터: AliceVision Buddha CC-BY-4.0 [확인: [dataset_buddha](https://github.com/alicevision/dataset_buddha) LICENSE.md, DOI 10.5281/zenodo.1203283], Tyrol Church CC BY 4.0 [확인: [Tyrol-Church-Photogrammetry-Dataset](https://github.com/IRCSS/Tyrol-Church-Photogrammetry-Dataset) LICENSE.md]. 저장소 밖(`~/golmok_data/recon-smoke/`)에만 둔다.
  - 금지 확인: Inria 3DGS, MASt3R/DUSt3R, OpenMVS·OpenSplat·gsplat-mps(AGPL), Ultralytics는 쓰지 않았다(`test_mac_recon_scripts.py`가 스크립트의 금지 이름을 검사).
- **좌표(측정, 일반화 [미확인])**: Brush는 COLMAP world 좌표를 그대로 쓴다(재중심·재스케일 없음; splat → SfM 점 거리 중앙값 0.0049 단위). 메시와 splat이 좌표를 공유하려면 하나의 COLMAP 희소 모델에서 나와야 하고, 미터·ENU 정합은 그 모델에서 먼저 한 번 한다 [미확인, 끝까지 해 보지 않음]. Object Capture는 실행마다 자기 좌표계를 만든다(같은 76장이 실행 사이에 중앙값 0.116 단위 이동).
- **D-007**: 모든 도구가 로컬에서 돈다. Cesium 타일셋은 `file://`로 읽는다. 부수 발견: UE CrashReportClient가 크래시 리포트(로컬 경로 포함)를 Epic으로 자동 업로드한다. 프로젝트 설정에서 끄는 것을 WP-21 후속으로 둔다(핫스팟 ini, `[WP-21 hook]`).
  - 2026-11-28 추가(영록, 재환 레인 문서 9): 이 Mac의 CrashReportClient 로그(`~/Library/Logs/Unreal Engine/CrashReportClient/`)에 업로드가 모두 6회 있다 — 2026-11-27 01:36~02:31 KST 5회(`CrashReportClient-backup-2026.11.26-*.log` 5개, 크래시마다 파일 5·5·5·6·6개)와 2026-11-28 14:37 KST 재환 J-27 실행의 1회(`CrashReport-UE-Golmok-pid-11197-…`, 파일 7개 `CrashReportClient.ini`·`minidump.dmp`·`info.txt`·`Golmok.log`·`Breadcrumbs_Parallel_0.txt`·`CrashContext.runtime-xml`·`Diagnostics.txt`), 모두 `https://datarouter.ol.epicgames.com`에 `Response=204`·`All uploads done`. 되돌릴 수 없는 외부 발송이 이미 일어난 것이라 사실로 적는다(승인 요청 아님). J-29(재환 과제, 설계 확정)가 에디터 바이너리 무인 실행의 업로드를 끄도록 설계됐다(`Config/DefaultEditorSettings.ini` `bSendUnattendedBugReports=False`). 패키지 앱 크래시의 업로드는 [미확인].
  - 2026-11-28 추가(영록, 재환 레인 문서 10): J-29가 [#166](https://github.com/wooklym/golmok/pull/166)(병합 `3d85160`)으로 들어왔다 — 프로젝트 `Config/DefaultEditorSettings.ini` `[WP-21 hook]`의 `bSendUnattendedBugReports=False`. 편집기 바이너리의 무인(`-unattended`) 실행이 이 값을 `False`로 읽은 것은 마커로 확인했다([mac-recon](runbooks/mac-recon.md) §6 #25). 그 뒤의 크래시에서 CrashReportClient가 뜨지 않는 것은 엔진 소스 읽기다(크래시로 확인하지 않음). 덮지 않는 것: 패키지 앱([미확인]), 이 파일이 없는 트리(J-29 전 커밋). 편집기 Preferences > Privacy > BugReports에서 바꾼 값은 이 사용자 계정·UE 5.8의 모든 프로젝트가 함께 쓰는 `~/Library/Application Support/Epic/UnrealEngine/5.8/Saved/Config/MacEditor/EditorSettings.ini`에 저장되고(엔진 소스 `ConfigContext.cpp:476-480`·`Paths.cpp:238-245` `EngineEditorSettingsDir()`), ini 계층의 마지막 층이라 이 설정보다 앞선다 [미확인 — 소스 읽기, 실행 확인 없음; 2026-11-28 그 파일에 Privacy 항목 없음].
- **오케스트레이터 결정(D-019, 2026-11-29 — 재환 레인 문서 13, 되돌릴 수 있음; J-39 [#176](https://github.com/wooklym/golmok/pull/176) 병합 `7185653`, 리뷰 R176)**: CI 새 잡 `objcap-colmap (macos-26)`(병합 절차상 필수 — 모든 check 행 pass, 공통 12; 브랜치 보호 규칙은 없음) — `runs-on: macos-26` 고정(Xcode 26 SDK, `-latest` 이동을 피함), Xcode 고정 없음, `colmap` 변환 식만 대조(손으로 쓴 fixture + 표준 라이브러리 Python 읽기), `limits`·`run`은 CI에서 돌리지 않음. 공개 저장소라 무료 — 비공개로 바꾸면 macOS 분 과금(D-019). 러너 이미지는 macOS 26 안에서 바뀐다(R176: 두 실행의 이미지 빌드가 달랐고 도구 버전은 같았다 — 잡 첫 단계가 버전을 찍는다). `ci.yml`의 `[J-39 hook]` 블록을 지우면 되돌아간다. 소유자가 뒤집을 수 있다.
- **되돌릴 수 있게**: 도구는 저장소 밖(`~/golmok-tools`)에 있어 폴더를 지우면 없어진다. Windows 경로 문서([pc-spike.md](runbooks/pc-spike.md)·[recon-postprocess.md](runbooks/recon-postprocess.md))는 그대로 두고 Mac판을 더했다. 제품 코드·`.uproject`는 바뀌지 않았다.
- **이력**: D-005·D-006 본문은 그대로 두고 위에 D-023 한 줄씩만 달았다. D-022 ④에도 한 줄을 더했다.
- 반영: WP-21, `runbooks/mac-recon.md`, mac-setup §7, STATUS, DEVELOPMENT-PLAN §5.1·§5.2 V-05·§8 R2·§11, ROADMAP, tools/README, docs/README.
- 이 결정은 소유자가 언제든 뒤집을 수 있다.

### D-024 | 승인(소유자 지시) | 2026-11-28 — 세 번째 구현자: 로컬 LLM 세션 재환에게 오케스트레이터가 과제를 배정한다
- **소유자 지시 원문**: "앞으로 너가 알아서 골목 게임을 완성 될 때 까지 작업들을 재환에게 시켜줘." (2026-11-28, 로컬 Mac 오케스트레이터 세션 영록). 그 전에: "재환이 잘못하고 실수하는 것이 있으면 확실하게 피드백해서 다음번에 같은 실수를 하지 않도록 만들어줘." (2026-11-27, 같은 세션)
- **배경**: 재환은 소유자의 Mac에서 도는 로컬 LLM 세션이다(qwen3.8-flash-next, LM Studio, Claude Code 하네스, `claude-local`로 시작; 권한 확인을 끈 상태로 돈다 — 영록 확인). worktree `~/projects/golmok-jaehwan`의 `local/jaehwan-*` 브랜치에서만 일하고 PR을 열며 병합하지 않는다. 2026-11-27~28에 웹 뷰어·`viewer_server`·그 테스트에서 PR 4개([#131](https://github.com/wooklym/golmok/pull/131)·[#133](https://github.com/wooklym/golmok/pull/133)·[#134](https://github.com/wooklym/golmok/pull/134)·[#135](https://github.com/wooklym/golmok/pull/135))가 병합됐다. 실제 결함(stdout 버퍼링, 느린 `getfqdn`, 스모크 준비 대기 멈춤, listen 백로그 5 → 간헐 실패)을 기준 측정 → 가설 → 켜고 끄는 실험 → 재측정으로 찾았다. 약점은 보고 정확성이었다(확인 안 한 주장, 기억으로 쓴 숫자, 남은 자리표시). #131은 2회, #133은 1회 리뷰에서 보류됐고 #134·#135는 첫 제출에 병합됐다.
- **결정**:
  - ① **재환을 세 번째 구현자 레인으로 둔다.** 오케스트레이터(영록)가 과제를 고르고 배정한다. 소유자에게 과제마다 묻지 않는다(D-019). 과제 목록·절차·규칙 요약은 [plan/jaehwan-tasks.md](plan/jaehwan-tasks.md)다.
  - ② **D-020 예외(소유자가 만든 명시적 예외)**: D-020의 "다른 모델로 세션·서브에이전트를 만들지 않는다"에 대해, **재환의 구현에 한해** 예외를 둔다. 리뷰, 설계, 게임성·비주얼 품질 판단은 Opus(서브에이전트)가 하고, 오케스트레이션·병합·공유 문서 편집은 Claude 세션 영록이 한다 — 영록은 현재 Fable 5.2 세션이다(아래 "정직한 기록", D-022 ⑨와 같은 D-020 편차, 소유자가 바로잡을 수 있다). 재환은 좁고 명령으로 검증되는 과제만 맡는다(룩·조작감 판정, 게임 설계, D-0xx 제안은 맡지 않는다).
  - ③ **안전장치**:
    - worktree 격리: 메인 체크아웃은 재환에게 읽기 전용(2026-11-27 메인 체크아웃 패키지 사고 뒤 규칙 6).
    - 과제마다 허용 파일 목록. Astra 레인과 공유 문서는 고치지 않는다. 핫스팟은 과제가 허용한 훅 블록으로만.
    - 병합 전 **Opus 적대적 리뷰를 재현으로** 한다(PR의 명령을 다시 돌려 숫자·경로·메시지를 대조).
    - 번호 매긴 작업 규칙(2026-11-28 현재 12개)과 실수마다 규칙 번호를 적는 피드백. 원본은 저장소 밖 메모리 파일이고 요약은 jaehwan-tasks.md에 있다. PR 본문 "제출 전 점검표"는 필수다.
    - 진행판: STATUS "병행 트랙 — 재환(로컬 LLM)"과 jaehwan-tasks.md "완료" 표.
    - 재환이 잰 fps·GPU 수치는 판정 근거로 쓰지 않는다(추론이 같은 GPU·통합 메모리를 쓴다, 영향 정도 [미확인]).
    - **남는 위험**: 재환은 권한 확인을 끈 채 돌기 때문에, D-019 ④의 일(force-push, `gh pr merge`, `main` push, 브랜치 삭제)은 **지시로만** 막혀 있다. 위의 안전장치는 모두 절차이고 기술적 차단이 아니다(규칙 6도 2026-11-27 요청 없는 파괴적 작업에서 나왔다). 기술적 차단(`main` 브랜치 보호, 병합·`main` push 권한이 없는 토큰)은 저장소·계정 설정이라 소유자 항목이다 — 원하면 소유자가 정한다. 그 전까지 영록은 병합 전후로 `git log origin/main`과 열린 `local/*` 브랜치를 확인한다.
  - ④ D-019의 되돌릴 수 없는 일(지출, 계정·약관, 외부 공개·발송, 공유 브랜치 이력 재작성·삭제, 비싼 스택 변경, 실제 사람)과 소유자만 할 수 있는 일(촬영, 청취·시각 판정, 로그인, 라이선스 원문 확인)은 재환 과제가 아니다.
- **정직한 기록**: 2026-11-27부터 오케스트레이터 세션(영록)은 소유자가 시작한 Fable 5.2 세션이고, 서브에이전트는 Opus 5.5다(D-022 ⑨와 같은 편차). 이 결정 기록도 그 세션의 Opus 서브에이전트가 썼다. 소유자가 바로잡을 수 있다.
- **되돌릴 수 있게**: 재환 레인을 멈추면 배정을 멈추고 열린 `local/jaehwan-*` PR을 닫거나 영록이 이어받는다. 병합된 재환 코드는 일반 커밋처럼 되돌릴 수 있다. 다른 레인·규칙은 바뀌지 않는다.
- 반영: CLAUDE.md(모델 정책 줄·재환 절), DEVELOPMENT-PLAN §4·§7.4·§7.7, AGENTS.md §5, STATUS(병행 트랙 — 재환·세션 로그·마지막 갱신), plan/jaehwan-tasks.md.
- 이 결정은 소유자가 언제든 뒤집을 수 있다.

### D-026 | 승인(오케스트레이터 설계 결정, D-019 — Opus 판단, D-020) | 2026-11-29 — V-16 §2c: 헤드리스로 만든 `MPC_GolmokWeather`(J-25 사본)를 그대로 커밋한다. 커밋은 영록 카드, 머티리얼 바인딩 확인은 그 뒤 재환 J-46
- (번호 메모: D-025는 J-29 "병합 시 반영"이 영록 몫으로 잡아 둔 번호라 비워 둔다.)
- **물음**: J-25가 창 없는 편집기(`UnrealEditor-Cmd -nullrhi`)로 만든 MPC 파일(`~/golmok-tools/kept/J-25-2026-11-28/MPC_GolmokWeather.uasset`, 1995바이트, sha256 `cf7251ed897cf98bad6839d2c7fc0981d0e1a02469f1788fb962cf110333dd76`)을 V-16 §2c대로 그대로 커밋해도 되는가, 아니면 GUI로 다시 만들거나 더 확인한 뒤에 커밋하는가.
- **근거**:
  - J-25([#170](https://github.com/wooklym/golmok/pull/170), `46cf175`): 생성기 `weather_setup.run()`이 첫 프로세스에서 `created`, 둘째 프로세스에서 `ok`(파일 바뀜 없음). 셋째 프로세스가 읽은 스칼라는 3개(`RainIntensity`·`Wetness`·`PuddleAmount`, 이 순서, 기본값 0), 벡터는 0개. MPC가 있을 때 `Golmok.Weather.Runtime`의 MPC 단계는 실패 0(`-nullrhi`, 게임 스레드 값만 — pc-verify-wp16a §12 #9·#10).
  - J-43([#182](https://github.com/wooklym/golmok/pull/182), `12deb16`, 리뷰 R182 병합 판정): 파일을 UE 없이 태그로 읽으면 GUID 넷(StateId `65B152F3…545A`, Id 셋)이 서로 다르고 0이 아니다. 새 편집기 프로세스 넷(읽기 둘, 다시 저장 하나, 다시 저장 뒤 읽기 하나)이 본 Id 셋은 모두 파일과 같다. `save_loaded_asset`로 다시 저장한 파일은 바이트까지 같다(`same=0`, 실제로 썼다 — `asset-written yes`). 증거는 `~/golmok-tools/kept/J-43-2026-11-29/evidence`(`in/`·`out/`의 사본 둘 다 sha256 `cf7251ed…dd76`). StateId는 파일에서만 읽었다. 확인하지 않은 것: 실제 머티리얼의 바인딩, GUI 저장, 다른 장치(모두 `-nullrhi`).
  - 엔진 읽기(5.8.4, `/Users/Shared/Epic Games/UE_5.8/Engine/`): 머티리얼의 Collection Parameter 노드는 MPC의 파라미터 `Id`로 묶인다. 로드할 때는 Id에서 이름을 다시 찾고(`MaterialExpressions.cpp:17151-17160`), 컴파일할 때는 Id로 자리를 찾는다(`:17179-17204`). 파라미터 Id는 구조체를 만들 때마다 새 GUID이고(`MaterialParameterCollection.h:22-39`), `PostLoad`는 유효한 Id와 StateId를 바꾸지 않는다(`ParameterCollection.cpp:52-84`). 렌더 자원(유니폼 버퍼)은 실행 중에만 만들어지고 파일에 쓰이지 않는다(`:42-50`·`:953-961`). 그래서 `-nullrhi`로 만들었다는 사실은 파일 내용에 영향이 없다. J-43 읽기의 `counts scalars 3 vectors 0 other 0`(StateId와 `ScalarParameters` 밖의 태그 없음)이 그 파일 쪽 증거다.
  - 2026-11-29 Opus가 이 Mac에서 한 오프라인 확인(UE 없음): ① 보관 파일의 인쇄 가능한 문자열(ASCII 4자 이상·UTF-16)에는 패키지 경로, `++UE5+Release-5.8`, 클래스·속성 이름, 파라미터 이름 셋, 패키지 현지화 이름공간 GUID 하나(`D2A80D9A…3CAC`)가 있고, 그 밖에는 헤더의 GUID·해시 바이트가 우연히 인쇄 가능한 4바이트로 이어진 조각 둘(`$'7s`·`/7Ju`)과 낱말 `Base` 하나뿐이다(2026-11-29 정정, 재환 레인 문서 16 — 처음 글은 "…만 있다"였다; `strings -a -n 4`의 전체 목록은 [#188](https://github.com/wooklym/golmok/pull/188) 본문). `/Users`·사용자 이름·worktree 이름·역슬래시 경로는 0건이다(공개 저장소에 올라가도 개인 정보가 없다). ② 첫 4바이트 `C1 83 2A 9E`(LFS 포인터가 아니다). ③ Id 셋과 StateId를 패키지가 쓰는 16바이트 꼴로 찾으면 각각 정확히 한 번 나온다. ④ 엔진 콘텐츠 견본(`Engine/Content/ArtTools/RenderToTexture/Materials/M_RenderNormalizedDepth_01.uasset` → `MPC_R2T`)에서 머티리얼 파일에 MPC 파라미터 Id의 16바이트가 그대로 한 번 들어 있다(`ParameterId` 태그 뒤). 머티리얼은 MPC의 Id를 복사해 들고 있으므로, MPC를 다시 만들면 그 머티리얼들의 노드가 풀린다. ⑤ 이 MPC를 로컬 bare 저장소에 `.gitattributes`대로 `git add`하면 색인에 포인터가 들어간다(`oid sha256:cf7251ed…dd76`, `size 1995`). 그 저장소를 clone하고 switch하면 받은 파일은 1995바이트이고 읽기 전용(`r--r--r--`, lockable)이며 sha256이 같다. 그 트리에서 `check_repo.py`는 `OK`다(J-46 dry-run). ⑥ 2026-11-29 `origin/main` `9ec5238`에는 `.uasset`·`.umap`이 하나도 없다. 이 MPC가 저장소의 첫 Unreal 이진 에셋이자 첫 lockable LFS 파일이 된다.
- **결정**:
  - ① **J-25 사본을 바이트 그대로 커밋한다**(sha256 `cf7251ed…dd76`, 경로 `unreal/Golmok/Content/Golmok/Weather/MPC_GolmokWeather.uasset`). GUI로 다시 만들지 않고, 커밋 전에 `weather_setup.run()`을 새 경로에서 다시 돌리지 않는다. 이유는 넷이다. (a) 이 에셋의 정체는 Id 셋이다. 다시 만들면 Id만 새로 바뀌고 얻는 것이 없다. 파일 내용은 StateId와 스칼라 셋뿐이라 GUI로 만든 것과 꼴이 같다(엔진 읽기, J-43 `other 0`). (b) 네 새 프로세스와 다시 저장에서 Id가 그대로였고, 다시 저장은 바이트까지 같았다. (c) 아직 이 MPC를 참조하는 머티리얼이 없다. 지금 바꾸는 비용은 거의 0이지만 16b 머티리얼이 하나씩 늘 때마다 커진다. 그래서 정할 것은 "지금 이 파일로 고정"이다. (d) 개인 정보 검사가 깨끗하다(근거 ①).
  - ② **MPC를 NS보다 먼저, 혼자 커밋한다.** V-16 §2c는 MPC·NS 두 에셋을 한 커밋에 넣는 꼴이다. NS(§2b)는 Niagara 에디터 GUI 저작이라 시점이 다르다. MPC만 먼저 넣고 NS는 §2b 때 따로 커밋한다(§2c 본문은 지우지 않고 날짜 메모를 단다). 그때부터 `Golmok.Weather.Runtime`의 MPC 단계는 모든 clone에서 skip 없이 돈다(J-25에서 본 것과 같다).
  - ③ **누가·어떻게: 영록 카드(Claude 세션, 이 Mac)다. 재환 과제가 아니다.** 이유는 셋이다. 이것이 저장소의 첫 lockable LFS 이진 파일이다. GitHub에 올린 LFS 객체는 저장소를 지우지 않는 한 사실상 지울 수 없다(D-019 ④의 "LFS 에셋 삭제"가 되돌릴 수 없는 일로 든 것의 반대편이다 — 올리는 순간 그 바이트가 공개 저장소에 남는다). 잠금은 서버 상태다. D-024 ④는 재환에게 되돌릴 수 없는 일을 주지 않는다. 커밋 자체는 되돌릴 수 있다(되돌림 커밋). 그래서 소유자 승인 항목은 아니다(D-019 — 공개 대상이 개인 정보가 없는 2 KB 설정 에셋이다). 카드 절차는 아래와 같다.
    1. 새 worktree(메인 체크아웃이 아니다)를 `origin/main`에서 떼고 가지 `pc/v16-mpc-commit`을 만든다. 보관 파일을 위 경로에 복사하고 다음을 확인한다: sha256 `cf7251ed…dd76`, 첫 4바이트 `c1832a9e`, 근거 ①의 문자열 검사 0건, J-43 펜스 `j43-uasset-py` 출력 = 펜스 `j43-expected-file`.
    2. `git check-attr filter lockable -- <경로>`가 `filter: lfs`·`lockable: set`이어야 한다. 그 경로 하나만 `git add`한다(`git add -A`·`.` 금지, §2c). 그다음 `git diff --cached --name-only`가 한 줄이고, `git show :<경로>`가 포인터 세 줄(`version https://git-lfs.github.com/spec/v1`, `oid sha256:cf7251ed…dd76`, `size 1995`)인지 본다.
    3. 커밋 `V-16 §2c: MPC_GolmokWeather(J-25 헤드리스 생성본, J-43 확인) — D-026`(본문에 sha256·J-25·J-43 PR 번호), push, PR을 연다. `git lfs ls-files`에 그 경로가 있어야 한다. CI는 표로 판정한다.
    4. 병합 전에 다른 장치를 대신해 확인한다. 그 PR 가지를 scratch에 새로 clone(LFS 받기)하면 파일 sha256이 같아야 한다. 같은 clone에서 `check_repo.py`가 `OK`여야 한다.
    5. Opus가 그 PR을 리뷰한 뒤(작은 카드다 — 경로 하나, 바이트 대조) 병합한다(D-019 — 리뷰된 초록 PR). 병합 뒤 `git lfs lock <경로>`를 걸고 출력을 §13 §2c 칸에 적는다. 거부되면 그 메시지를 적고 계속한다(§2c와 같다). 잠금은 같은 GitHub 계정을 쓰는 세션들을 기술적으로 막지 못하는 표지다. 실제 보호는 절차다: 이 파일을 고칠 수 있는 것은 영록 카드뿐이고, 재환 과제는 sha256으로 바뀌지 않았음을 본다(J-46).
    6. 같은 카드가 런북을 고친다. pc-verify-wp16a §2a를 "커밋된 MPC 확인 — `w.run()` → `ok`(만들지 않음)" 절차로 바꾸고(Windows·GUI 글은 지우지 않고 날짜 메모), §2c에 "MPC는 D-026 카드로 먼저 커밋, NS는 §2b 때"를 쓰고, §13 표의 §2a·§2c 칸을 채운다(커밋 해시·LFS·잠금 결과). STATUS V-16 행과 이 결정의 "진행 기록"도 고친다. §2a의 경고는 그대로 둔다: 어느 장치에서든 `w.run()`이 `created`를 내면 그 파일을 커밋하지 않고 `git lfs pull`과 첫 4바이트를 본다.
  - ④ **커밋 전에 꼭 확인할 것은 ③의 1·2·4다. 모두 UE 없이 한다.** 이것 말고 Unreal로 더 확인해야 커밋할 수 있는 것은 없다. 남은 [미확인](머티리얼 바인딩, GUI 저장, 다른 장치)은 이 파일에 한정된 위험이 아니다. 같은 Id 구조를 가진 어떤 MPC에도 똑같이 있는 것이고, 확인하는 데 필요한 것도 커밋된 파일이다.
  - ⑤ **16b의 첫 머티리얼 전의 관문: 재환 J-46**(카드 병합 뒤, 헤드리스, 머티리얼 커밋 없음). 커밋된 MPC에서 `weather_setup.run()`이 `ok`인지 본다. 시험 머티리얼의 Collection Parameter 노드 넷을 Python으로 만들고 저장한다. 그중 하나는 `PuddleAmount`에 묶은 뒤 알림 없이 이름만 `J46Stale`로 바꾼다. 새 프로세스 둘이 그 노드를 `PuddleAmount`로 읽는지, 다른 셋은 `RainIntensity`·`Wetness`·`None`(없는 이름 대조군)으로 읽는지 본다. 파일 바이트에 세 Id와 `J46Stale`가 있는지도 본다. 이것은 커밋의 관문이 아니다. 16b가 이 MPC를 참조하는 머티리얼을 만들기 전의 관문이다. 그 뒤(설계 예정, 재환 헤드리스): 커밋된 트리에서 J-22 패키지 확인(컨테이너에 MPC 1줄, 게임 로그 `mpc ok`)과 `test.sh` 전체 39를 다시 돌린다. GUI 부분(§2a 에셋 창의 값·수정 표시, §2b NS, §4 PIE의 셰이더 값)은 V-16 GUI 몫(영록·Opus)이다.
- **되돌리는 조건**(어느 것이든 16b 머티리얼이 이 MPC를 참조하기 전에 보는 것이 싸다):
  - (가) J-46에서 노드가 Id로 다시 묶이지 않는다. 예를 들어 그 노드가 `J46Stale`로 읽히거나, 파일에 Id 바이트가 없거나, 대조군이 `None`이 아니다. 그러면 16b 머티리얼 착수를 멈추고 Opus가 원인을 본다. 원인이 이 파일이면(예: GUI로 만든 MPC는 묶이고 이것은 안 묶임) 머티리얼이 생기기 전에 되돌림 커밋을 하고, §2a 수동 GUI 절차로 다시 만든 파일로 J-43·J-46을 다시 돌린 뒤 커밋한다. 원인이 엔진 동작이면 이 결정과 무관하다 — 16b 설계(WP-16 §8 계약)를 다시 본다.
  - (나) 새 clone의 LFS 받기가 다른 바이트를 준다(③의 4, J-46 할 일 1의 `mpc-sha`). 그러면 되돌림 커밋을 하고 원인을 찾는다.
  - (다) GUI에서 열고 저장(V-16 §2a 에셋 창 확인)한 뒤 Id가 바뀐다. 의도한 편집이 아니면 그 저장을 커밋하지 않는다(잠금 보유 세션만 고친다). 바뀐 Id를 받아들여야 하면 그때 있는 머티리얼을 모두 다시 묶는다.
  - (라) 16b가 파라미터를 더 원한다. 그때는 추가만 한다(WP-16 §8 — 이름 변경·삭제 금지). 앞 셋의 Id는 그대로여야 하므로, 고친 파일에 J-43 꼴 확인(Id 셋 불변)을 돌린 뒤 커밋한다.
  - (마) 엔진 판을 올린 뒤 다시 저장하면 Id가 바뀐다(엔진 읽기로는 `PostLoad`가 유효한 Id를 두므로 바뀌지 않아야 한다). 판을 올릴 때마다 J-43 꼴 확인을 한 번 한다.
  - (바) 소유자가 뒤집는다. 되돌림 커밋으로 트리에서는 빠진다. GitHub의 LFS 객체는 남는다(지우는 것은 D-019 ④ — 소유자 승인 항목).
- **재환에게 주지 않는 것**: 이 MPC의 커밋·교체·LFS 잠금과 풀기, §2a 절차 다시 쓰기, 바인딩 결과의 해석, 16b 착수 판단(D-024 ④, D-020). 재환은 J-46처럼 펜스 대조로 끝나는 헤드리스 확인만 한다.
- **정직한 기록**: 이 판단은 영록 세션의 Opus 서브에이전트가 했다(D-020 — 설계 판단). 증거는 모두 이 Mac 한 대에서 `-nullrhi` 헤드리스로 얻었다. 렌더된 것은 없다. 엔진 동작 가운데 실행으로 본 것은 J-25·J-43의 MPC 쪽뿐이다. 머티리얼 쪽은 아직 엔진 소스 읽기와 엔진 콘텐츠 견본 하나뿐이다(J-46이 잰다).
- **진행 기록**: (영록 카드 병합·잠금 결과, J-46 결과를 여기에 날짜와 함께 더한다.)
  - 2026-11-29 영록 카드 ③ 1~4·6: worktree `origin/main` `488aa7e`에서 가지 `pc/v16-mpc-commit`. 복사한 파일 sha256 `cf7251ed…dd76`·1995바이트·첫 4바이트 `c1832a9e`, 문자열 검사(ASCII 4자 이상·UTF-16)에 `/Users`·사용자 이름·worktree 이름·역슬래시 0건, J-43 `j43-uasset-py` 출력 = `j43-expected-file`(diff 0), `check-attr` `filter: lfs`·`lockable: set`, 스테이징 1줄, 포인터 세 줄(`oid sha256:cf7251ed…dd76`, `size 1995`). 커밋 `490decf`, push(LFS 객체 1개 업로드), [#188](https://github.com/wooklym/golmok/pull/188). 새 clone: 받은 파일 sha256 같음·`r--r--r--`·`check_repo.py` `OK`. 잠금(③ 5)은 병합 뒤 — 이 기록 때 `git lfs locks` 빈 출력. 런북 §2a·§2c 메모·§13 칸과 STATUS V-16 행은 같은 PR의 둘째 커밋.
  - 2026-11-29 영록 카드 ③ 5(기록은 재환 레인 문서 16): [#188](https://github.com/wooklym/golmok/pull/188)이 `5dd086c`로 병합됐다(merge commit — 실행과 독립 검증은 Opus 워크플로, 새 clone에서 받은 파일 sha256 일치·개인 정보 문자열 0건; PR diff는 영록이 확인). 병합 뒤 `git lfs lock`을 걸었다: `git lfs locks` 한 줄 — `unreal/Golmok/Content/Golmok/Weather/MPC_GolmokWeather.uasset`, owner `wooklym`, ID `65443944`(`locked_at` 2026-11-29T04:30:13Z; 문서 16 작성 때 메인 체크아웃에서 `git lfs locks`를 읽기만 해서 다시 확인). 잠금 결과는 pc-verify-wp16a §2c 메모·§13 §2c 칸과 STATUS V-16 행에 적었다. 이로써 ③의 1~6이 끝났고 J-46(⑤)의 선행이 풀렸다.
  - 2026-11-30 J-46 PR [#201](https://github.com/wooklym/golmok/pull/201)(`67d3df0`, 리뷰 R201 — 기록은 재환 레인 문서 23): 커밋된 MPC에 묶은 시험 머티리얼 — 저장된 이름이 아니라 Id로 다시 묶임, `weather_setup.run()` `ok`; 셰이더·렌더·GUI는 [미확인]. 보탬(문서 23): 새 편집기 프로세스 두 번 모두 이름만 바꾼 노드를 `PuddleAmount`로, 없는 이름을 `None`으로 읽었고, R201의 독립 파싱에서 세 Id가 시험 머티리얼의 해당 노드 `ParameterId` 뒤에 한 번씩 있었다; MPC sha256 `cf7251ed…dd76` 그대로(되돌리는 조건 (가)·(나) 해당 없음). 남은 [미확인]은 설계 9의 넷 — 셰이더 컴파일과 렌더 값, GUI 머티리얼 편집기, 다른 장치·엔진 판, 실제 16b 머티리얼(`M_ZoneScan*`)이고, 런북 §13 J-46 줄은 셰이더 컴파일과 렌더 값, GUI 머티리얼 편집기, 다른 장치만 적었다 — 엔진 판과 실제 16b 머티리얼은 없다(펜스 글자 그대로라 고치지 않음; 2026-11-30 재환 레인 문서 24에서 '앞 셋'을 고침). ⑤의 헤드리스 확인은 끝났다 — 그 뒤의 J-22 패키지·`test.sh` 39 다시 돌리기는 설계 예정.
- 이 결정은 소유자가 언제든 뒤집을 수 있다.

### D-027 | 승인(오케스트레이터 결정, D-019 — 소유자 확인 2026-11-30) | 2026-11-30 — J-41b(`golmok-mesh walkcheck` 계단·좁은 통로)를 R205가 찾은 알려진 거짓 통과 하나를 적고 병합한다. 후속 J-41c가 고친다
- **물음**: R205 코드 렌즈가 J-41b([#205](https://github.com/wooklym/golmok/pull/205), head `5e88298`)에서 새 거짓 통과 하나를 찾았다 — 기준 `5b814fc`이 맞게 막던 경우다. 그 한계를 둔 채 병합하는가, 고칠 때까지 막는가.
- **사실**(R205 — 원문 사본 `~/golmok-tools/kept/J-41b-2026-11-30/R205-result.json`; 병합 커밋 `c155edf` 본문): 턱(0.25 m 이하) 가장자리에 선, 격자 한 칸(0.10 m)보다 얇은 낮은 벽(낮은 쪽에서 0.30~0.50 m — 턱 높이 + 0.25 m까지)이 격자 위치에 따라 통과로 읽힌다(예: 턱 0.2 m에 두께 0.04 m·높이 0.4 m 벽). 원인은 발 높이를 반지름 안의 턱 바닥으로 올려 벽 표본이 벽 띠 밖으로 빠지고, 벽 양쪽 칸이 높이 차 0.25 m 이하의 4-이웃이라 이어지는 것이다. 두께 0.10 m 이상이면 막힌다; `--spacing 0.05`에서도 두께 0.04 m 이하는 격자 위치에 따라 통과로 읽힌다(스무 자리 중 0.04 m 하나·0.02 m 아홉, 0.06 m 이상은 0 — 문서 25 검증; R205는 0.04 m를 한 자리에서만 재었다). 같은 리뷰가 재현한 J-41b의 고침: 챌판 0.25 m 이하 계단(0.28/0.17·0.30/0.15·0.25/0.20·0.28/0.25 등 — 기준은 0.45/0.17·0.35/0.12만 닿음)과 폭 0.87 m 이상 축 정렬 통로(기준은 1.0 m만)가 닿고, 0.30 m 턱·1.5 m 벽·0.84 m 미만 통로·0.26 m 챌판 계단은 그대로 막힌다.
- **결정**: 병합한다(2026-11-30, `c155edf`). 이유: ① J-41b는 더 크고 흔한 거짓 막힘(골목의 얕은 디딤판 계단과 1.0 m 안팎의 통로)을 고친다 — R205도 계단 고침을 큰 순이득으로 보고 병합을 권했다. ② walkcheck는 선별(screening) 보조이고 판정이 아니다 — G2·ROADMAP 1.4의 완료 기준은 V-06의 PIE 걷기이고, walkcheck의 결과는 PIE에서 확인한다([recon-postprocess](runbooks/recon-postprocess.md) §4). ③ 한계는 그 런북의 §4 walkcheck 줄에 적었고(재환 레인 문서 25), 후속 J-41c(문서 25 설계 확정 — 이웃 칸 잇기 규칙)가 고친다. 소유자가 2026-11-30 영록 세션에서 "이대로 두기"로 확인했다(영록의 기록 — 그 대화 원문은 이 저장소에 없다).
- **되돌리는 조건**: J-41c 병합 전에 실제 zone 충돌 메시에서 이 한계(턱 가장자리의 얇은 낮은 벽)가 걷기 확인 순서를 바꿀 만큼 나오면 J-41c를 앞당긴다. 소유자가 뒤집으면 J-41b 병합을 되돌림 커밋으로 뺀다 — 계단·통로 고침도 함께 빠진다.
- **닫음**: J-41c 병합 때 이 항목 끝에 날짜 든 닫음 한 줄을 더한다(J-41c "병합 시 반영" ③ — 항목을 지우지 않는다).
- **정직한 기록**: 병합 판정은 영록 세션(Fable 5.2 — D-022 ⑨·D-024의 D-020 편차)이 했고, 이 기록은 그 세션의 Opus 서브에이전트가 썼다.
- 이 결정은 소유자가 언제든 뒤집을 수 있다.
- **2026-11-30 닫음**: J-41c([#212](https://github.com/wooklym/golmok/pull/212), 병합 `3897b23`)에서 고쳤다 — 이웃한 두 칸은 어느 쪽에든 둘의 낮은 바닥보다 한 턱(0.25 m) 넘고 캡슐 높이(1.84 m) 이하로 높은 벽 표본이 있으면 잇지 않는다. 리뷰 R212(원문 사본 `~/golmok-tools/kept/J-41c-2026-11-30/R212-result.json`)가 재현했다: 연석 0.10·0.20·0.25 m × 벽 꼭대기 0.26~0.40 m × 가장자리와 3 cm 앞·뒤의 70자리에서 이어짐 0(180조합 × 50자리에서도 0 — 기준 `a229c2c`는 최대 43/50), 문틀·볼라드·정원 벽·통로·계단·보·천장은 기준과 같음. 남은 것: 낮은 쪽 면적이 벽 길이 × 0~약 0.4 m 크게 나온다; 턱 가장자리 뒤 턱 위에 선 얇은 벽(턱 윗면에서 한 턱 이하)은 가장자리에서의 거리에 따라 격자 위치나 놓인 방향으로 통과·막힘이 갈리기도 한다(어느 거리에서 어떻게 갈리는지는 아래 2026-11-30 메모의 R216 행렬이 잰 범위다 — 이 자리에 있던 J-41d 설계 2의 거리 어림은 R216과 어긋나 재환 레인 문서 29에서 뺐다; 새 격자 의존 — 턱 0.2 m·두께 0.02 m·꼭대기 0.30~0.45 m에서 기준 49/50, J-41c 25/50; 캡슐이 턱 모서리에 걸친 뒤 넘는 두 번 오르기라 오프라인 모델로는 정할 수 없다); 시험이 규칙의 방향·하한·낮은 쪽·발 원판 대칭을 못 박는다. 이 셋은 J-41d(재환 레인 문서 27 설계 확정 — 시험 +17과 독스트링)가 받고, 두 번 오르기 자체는 J-41e 후보다. 런북 [recon-postprocess](runbooks/recon-postprocess.md) §4 walkcheck 줄의 한계 문장은 재환 레인 문서 27에서 통째로 바꿨다(`--spacing 0.05`로 다시 돌리라는 말은 뺐다 — 고친 뒤에는 맞지 않다). 이 줄은 재환 레인 문서 27의 Opus 서브에이전트가 썼다(병합 판정은 영록 세션).
- **2026-11-30 메모(J-41d 병합 기록, 리뷰 R216)**: 위 닫음 줄의 "남은 것" 셋째(시험이 규칙을 못 박음)는 J-41d([#216](https://github.com/wooklym/golmok/pull/216))가 시험과 독스트링으로 받았다(R212 생존 변형 일곱이 잡힘). 턱 가장자리 뒤 벽의 갈림은 R216이 잰 행렬(턱 0.10·0.20·0.25 m, 배치 15곳)로 바로잡는다: 앞면이 가장자리에서 0.05~0.10 m 뒤이면 축에 나란한 배치는 모두 막히고 30°·45° 배치에서 이어지기도 한다(두께 0.20 m도 같다), 0.15 m 뒤부터는 모든 배치에서 통과이며 그 가운데 0.15 m 뒤·0.20~0.25 m 높이와 0.20 m 뒤·0.25 m 높이는 처짐 어림으로는 못 오른다(전부터 있던 낙관, [미확인]). 두 번 오르기와 이 낙관은 J-41e(설계 선행). 런북 [recon-postprocess](runbooks/recon-postprocess.md) §4 walkcheck 줄의 그 절도 같은 범위로 바꿨다. 이 줄은 재환 레인 문서 28의 Opus 서브에이전트가 썼다(병합 판정은 영록 세션).
- **2026-12-01 메모(J-41f 병합 기록, 리뷰 R234)**: 위 메모의 범위(0.05~0.10 m 뒤는 축에 나란한 배치에서 모두 막힘, 0.15 m 뒤부터 모든 배치에서 통과)는 R216이 발자국 고리를 장면과 함께 옮겨 격자 정렬이 바뀌지 않은 값으로 보인다(R227). J-41e([#227](https://github.com/wooklym/golmok/pull/227))는 같은 틈으로 병합하지 않고 닫았고 J-41f([#234](https://github.com/wooklym/golmok/pull/234), 병합 `170c33c`)가 대신했다: 격자를 고정하고 다시 잰 범위는, 꼭대기가 길에서 한 턱 넘고 턱 윗면에서 한 턱 이하인 벽에서, 앞면 0.03·0.04 m 뒤 막힘, 0.05~0.14 m 뒤 격자 정렬에 따라(축에 나란한 0.05 m도 앞면이 칸 경계에 꼭 놓인 배치에서 통과할 수 있다 — R234 1/300), 0.15 m 뒤부터 통과이고(J-41f 설계 1 — 설계자 행렬 149,600번; R234 독립 행렬 0.03·0.04 m 통과 0/4080, 0.15 m부터 8160/8160), 높이·두께로는 읽히지 않는다 — 앞면이 칸·표본 경계에 꼭 놓인 90° 배치에서 부동소수 반올림으로 갈리는 예외만 있다(R234: 벽 높이로 갈린 묶음 6/6,480, 턱 높이로 갈린 묶음 18/15,120). 그 띠 밖에서는 높이만으로 읽힌다(꼭대기가 길에서 한 턱 이하면 통과, 턱 윗면에서 한 턱 넘으면 막힘 — R234 8,640/8,640·19,440/19,440). 규칙은 그대로다(깨끗한 규칙이 없다 — J-41e 설계 3). 2D 읽기의 거짓 막힘(0.03~0.14 m 뒤 벽을 StepUp은 오를 수 있는데 막힘으로 읽힘)은 독스트링에 없다(R234 C — 열린 점). 문서 31이 쓴 이 줄의 글("높이·두께로 읽히지 않는다")은 R234와 다른 곳(띠 조건, 경계 예외, 축에 나란한 0.05 m)을 R234대로 고쳐 넣었다 — R234가 앞선다. 이 줄은 재환 레인 문서 31의 Opus 서브에이전트가 쓰고 문서 33의 Opus 서브에이전트가 R234와 대조해 넣었다(병합 판정은 영록 세션).

### D-028 | 승인(오케스트레이터 결정, D-019 — 소유자가 뒤집을 수 있음) | 2026-12-01 — 재환 레인 운영 넷과 플레이 빌드 우선
- **결정자**: 영록(로컬 Mac 오케스트레이터, Claude Fable 5.2 — D-022 ⑨·D-024에 적힌 D-020 편차), D-019 자율 규칙. 다섯 모두 되돌릴 수 있고 소유자가 언제든 뒤집을 수 있다. 기록은 2026-12-02 재환 레인 문서 40.
- **결정**:
  - ① **재환 과제 절은 독립 검증 전에 싣고 배정한다**(문서 35a~35c·36a~36c·37a~37c·38a~38c·39a·39b — [#245](https://github.com/wooklym/golmok/pull/245)·[#247](https://github.com/wooklym/golmok/pull/247)·[#249](https://github.com/wooklym/golmok/pull/249)·[#252](https://github.com/wooklym/golmok/pull/252)·[#254](https://github.com/wooklym/golmok/pull/254)·[#256](https://github.com/wooklym/golmok/pull/256)·[#258](https://github.com/wooklym/golmok/pull/258)·[#259](https://github.com/wooklym/golmok/pull/259)·[#261](https://github.com/wooklym/golmok/pull/261)·[#263](https://github.com/wooklym/golmok/pull/263)·[#265](https://github.com/wooklym/golmok/pull/265)·[#266](https://github.com/wooklym/golmok/pull/266)·[#269](https://github.com/wooklym/golmok/pull/269), 39b [#270](https://github.com/wooklym/golmok/pull/270)는 2026-12-02 문서 40 때 열림). 이유: 재환은 과제 하나를 10~25분에 끝내는데 검증된 설계는 한 시간쯤 걸려, 기다리면 재환이 논다. 위험은 병합 전 재현 리뷰(Opus)와, 기대와 다른 값마다 재환이 멈춰 보고하는 것이 진다. 리뷰가 절의 결함을 찾으면 진행 중인 절 글은 바꾸지 않고 "결과" 줄과 병합 커밋 본문에 적어 다음 절에서 고친다(예: 이름표의 `기준 + 3` — J-44d·J-41i·J-44e, `cmd-not-run.log` 17줄 — 문서 40 기록).
  - ② **본문이 말이 없기만 하거나, 틀린 문장이 절의 고정 글에서 옮긴 것뿐이면 PR을 보류하지 않고 병합하고, 고침은 병합 커밋 본문에 쓴다.** 보류는 재환이 쓴 거짓 문장에만 한다. 예: J-45i([#255](https://github.com/wooklym/golmok/pull/255) `dc0b1be` — 본문에 빠진 거절 넷과 보고 덧붙임의 틀린 말을 병합 커밋 본문에), J-44d([#262](https://github.com/wooklym/golmok/pull/262) `12a7af7` — 고정 펜스 `j44d-unverified-md`의 "55·46·66"을 55·43·66으로). 그 앞의 J-42c([#253](https://github.com/wooklym/golmok/pull/253))는 게시본에 빠진 일탈과 틀린 수 하나로 한 번 보류했다(R253).
  - ③ **소유자가 2026-12-01 울트라코드를 끈 뒤 리뷰와 설계는 Workflow 스크립트 대신, 영록이 만든 지시문을 받은 Opus 에이전트(Agent 도구)로 돈다**(리뷰는 코드·과정 두 렌즈 — 첫 예 R257, 병합 커밋 `cd2582e` 본문). 모델 정책(D-020 — 리뷰·설계는 Opus)은 그대로다.
  - ④ **`resume`이 없는 옛 꼴 절의 보류**: 재환이 다음 과제의 `s1`을 돌아 표지 파일이 다음 과제를 가리킨 뒤 앞 과제의 보류를 보내야 하면, 영록이 `$TMPDIR/jaehwan/active-task.txt`를 그 과제로 직접 고친 뒤 보류를 보낼 수 있다(증거 폴더 밖의 표지 파일 하나만). 한 번 했다: J-42c 보류 때 14:35(R253 — 병합 커밋 `1441d2e` 본문). 그 뒤의 절(J-42d 절 설계 25 r7부터)은 `resume` 단계가 이것을 대신하고, 영록은 `active-task.txt`를 손으로 고치지 않는다.
  - ⑤ **우선순위 — 플레이 빌드.** 2026-12-01 소유자가 Mac에서 처음 빌드를 켜 봤다(에디터, 그다음 `-game`으로 L_Dev와 이 Mac에서 임포트한 L_Basemap_Yeonnam). 소유자의 말: "에디터 말고 게임 플레이를 할 수 있게 해줘", "캐릭터도 고를 수 없고 맵도 서울이랑 전혀 다른데?" 그래서 재환 큐를 파이프라인 도구 시험 보강("뒤 조각" 연쇄)에서 플레이 빌드로 돌린다 — 목표는 "에디터가 아니라 게임을 켜고, 서울 같은 곳에 서서, 캐릭터를 고른다". 영록의 플레이 계획(2026-12-01, P1~P15) 요약: 켜기 — P1 `tools/ue/play.sh`(재환 J-47), P11 패키지 `.app`으로 베이스맵 실행, P12 소유자 실행 아이콘; 맵 — P2 `tools/ue/import-basemap.sh`(헤드리스 재생성 — J-49), P3 기본 맵은 바꾸지 않음(아래), P4 알아볼 수 있는 연남동 자리에서 시작(`basemap_import` 시작 지점 인자 — J-50, 자리 고르기는 Opus), P5 건물 정점 색 진단(J-51, 보고만), P6 서울 룩 1차(데이터 없이 머티리얼·조명 — Opus), P14 서울 룩 2차(도로·전봇대·간판 판 — 소유자의 PC 원천 데이터 복사 뒤), P15 진짜 서울은 실촬영 골목 Zone(C-01·C-02·V-05·V-06 — 소유자 경로); 캐릭터 — P7 선택 화면 순수 모델(J-48), P8 최소 C++ 선택 화면과 키 안내, P9 Astra 통지와 레인 쪽 지원 과제; P10 재환 큐 재조정(이 결정), P13 Mac 확인(V-19·WP-20).
    - **캐릭터 선택 화면을 앞당긴다**: D-018 "18b 시점"의 "선택 UI·선택 저장·커스터마이즈는 Phase2 초반 WP-15와 함께 검토한다" 가운데 선택 UI를 지금 최소판으로 만든다 — 새 `Source/Golmok/UI/` 폴더의 C++ 화면을 Claude Opus 세션이 J-48의 순수 모델로 짓는다. 최종 캐릭터(룩·비율·얼굴, 외주·권리)는 그대로 D-018 ②이고 소유자가 정한다.
    - **`GameDefaultMap`은 바꾸지 않는다**(`Config/DefaultEngine.ini`의 L_Dev 그대로): 실행 스크립트(J-47)가 맵을 고른다. 베이스맵 레벨은 커밋되지 않는(gitignore) 생성 에셋이라, 기본 맵으로 두면 새 체크아웃과 그 레벨 없이 만든 패키지에서 기본 맵 로드가 실패한다. 다시 정하는 조건: 커밋할 수 있는 홈 Zone 레벨이 생길 때.
- **함께 적는 일**: 소유자의 요청으로 영록이 2026-12-01 언리얼을 열었고, 소유자가 Google Drive에 올린 PC 빌드 출력을 받아 썼다(소유자의 말: "구글 드라이브에 golmok_basemap 폴더를 올려놨어. 거기서 다운로드 받아다 써줘.") — 이 Mac의 `~/golmok_basemap/yeonnam`에서 베이스맵을 헤드리스로 임포트했고 `-game`으로 그 레벨을 띄웠다(결과 [mac-setup §9](runbooks/mac-setup.md) 2026-12-01 행 — 생성 에셋은 커밋하지 않음, 모습 판정 없음).
- **되돌릴 수 있게**: ①·② — 검증 뒤 배정·보류 규칙으로 돌아가면 된다(병합된 PR은 일반 커밋처럼 되돌릴 수 있다). ③ — 울트라코드가 다시 켜지면 Workflow로 돌린다. ④ — 다음 절부터 `resume`이 대신한다. ⑤ — 큐 차례만 바뀐다(후보 행은 백로그에 남는다); 선택 화면은 새 폴더 하나라 빼기 쉽다; 기본 맵은 바뀌지 않았다.
- 반영: [plan/jaehwan-tasks.md](plan/jaehwan-tasks.md)(백로그 "다음" 문단, J-47~J-51 행), [plan/STATUS.md](plan/STATUS.md)(재환 절 "플레이 빌드" 행).
- **정직한 기록**: 다섯 판단은 영록 세션(Fable 5.2 — D-022 ⑨·D-024의 D-020 편차)이 했고, 이 기록은 그 세션의 Opus 서브에이전트가 썼다.
- 이 결정은 소유자가 언제든 뒤집을 수 있다.

### D-029 | 승인(오케스트레이터 결정, D-019 — 소유자가 뒤집을 수 있음) | 2026-12-02 — 에이전트 에디터(Unreal MCP) 운용, 리허설 없는 길, 재환 메시지 꼴 넷
- **결정자**: 영록(로컬 Mac 오케스트레이터, Claude Fable 5.2 — D-022 ⑨·D-024에 적힌 D-020 편차), D-019 자율 규칙. 셋 모두 되돌릴 수 있고 소유자가 언제든 뒤집을 수 있다. 기록은 2026-12-02 재환 레인 문서 41.
- **결정**:
  - ① **에이전트 에디터 — Epic 동봉 Unreal MCP를 명령줄로만 켠다**([#275](https://github.com/wooklym/golmok/pull/275), 병합 `d4567a0`, 리뷰 R275 — 첫 판정 HOLD, 반영 커밋 `2eac217` 뒤 병합; 런북 [`runbooks/mac-agent-editor.md`](runbooks/mac-agent-editor.md)). 소유자 요청(2026-12-02, 글자 그대로): "언리얼 MCP 를 사용할 수 있는지, 사용한다면 어떻게 사용하는게 도움이 될지 리서치하고 적용해줘".
    - UE 5.8.4 Launcher에 동봉된 실험 플러그인 `ModelContextProtocol`을 **명령줄로만** 켠 두 번째 에디터를 **별도 worktree `~/projects/golmok-ue-agent`**에서 **127.0.0.1:18765**로 띄우고, 표준 라이브러리 CLI `tools/mac/uemcp.py`로 부른다(`tools/mac/agent-editor.sh start|status|stop`). `Golmok.uproject`·`Config/Default*.ini`·`Golmok.Build.cs` 등 핫스팟은 바꾸지 않는다 — 소유자가 여는 에디터에는 플러그인이 없고 `init_unreal.py`는 환경 변수만 읽고 끝난다. 엔진 동봉 플러그인을 명령줄로 켜는 것은 되돌릴 수 있어 D-019 승인 대상이 아니다.
    - **막는 도구**(`BlockedNames` — 런북 §4): 저장·삭제·이동·복제·파일 쓰기·가져오기·새 패키지, Fab, `ProgrammaticToolset`(`execute_tool_script`의 샌드박스는 벗어날 수 있다 — R275), `AssetTools.read_file`; 콘솔은 정확한 명령 이름 목록만, `uemcp.py`는 프록시를 쓰지 않는다. 확인값(2026-12-02, #275 병합 커밋 본문): 툴셋 21 → 19, 도구 268 → 243(엔진 도구 30개 차단 + Golmok 도구 5개).
    - **Claude 설정에 MCP 서버로 등록하지 않는다**(`.mcp.json`·`~/.claude.json` 없음) — 로컬 LLM 세션 재환이 같은 프로젝트 경로를 쓰기 때문이다. 세션은 `uemcp.py`를 Bash로 부른다.
    - **MCP로 본 화면·시험 결과는 반복용 관찰이다** — 카드·런북의 판정과 증거는 지금처럼 `./tools/ue/test.sh`와 런북 캡처로 남긴다(GPU를 로컬 LLM과 나눠 쓰므로 fps·GPU 수치도 근거가 아니다).
    - **커뮤니티 MCP 서버는 채택하지 않는다**: 조사(2026-12-02, Opus) 때 chongdashu·flopperam·kvick 저장소에는 LICENSE 파일이 없었고(D-002 기준으로 채택할 수 없음), LICENSE가 있는 후보(ChiR24/EngineWire, MIT)도 서드파티 C++ 플러그인을 내려받아 프로젝트에 넣어야 해 소유자 승인(D-019)이 필요한데 얻는 것이 공식판보다 크지 않다.
    - **남은 것(소유자 사실 확인 — 승인 아님)**: 플러그인이 서버 시작 때 UE EULA 6(e)를 든다(로그 원문 `Data transmitted via this plugin to your connected LLM service is Licensed Technology under the UE EULA. You are responsible for ensuring your LLM provider does not use it as training input.`) — 6(e) 원문은 읽지 못했다 [미확인]. 확인 전에는 시험 범위에서만 쓰고, 에이전트 에디터는 꺼 둔다(문서 41 때 07:59 KST 쯤 포트 18765에 LISTEN 없음). 그 밖에 [미확인]: 주소 고정 인자가 실제로 읽히는지(기본값과 같아 구분되지 않음), 오프스크린 뷰포트의 노출·Lumen이 `-game`과 같은지, `--window` 모드.
  - ② **리허설 없는 길**: 소유자 요청(2026-12-02, 글자 그대로): "리허설 없이 할 수 있는 방법 찾아줘". 조사 메모(Opus 2026-12-02, 저장소 밖 — 읽기만)를 바탕으로:
    - **C-01 리허설 여행은 5분 탁상 시험과 실촬영 첫 20장의 계속/중단 관문으로 대신할 수 있다.** 탁상 시험은 촬영 전날 집에서 아무 방 사진 20장과 Blackmagic 영상 30초를 실촬영 때 쓸 방법으로 Mac에 옮기는 것(ProRAW 형식·현상·전송·블러·영상 설정을 Claude 세션이 확인); 첫 20장 관문은 현장에서 셔터 속도와 흔들림을 보고 사진 패스를 계속할지 정한다(가이드 #1 §4-C ②를 20장 숫자로 옮긴 기준 — 오케스트레이터가 바꿀 수 있다). 잃는 것은 "실패해도 아깝지 않은 연습"이다. 탁상 시험을 할지는 소유자의 답을 기다린다(STATUS "결정 필요").
    - **실촬영이 생길 때까지 플레이 구역은 절차적 배경과 CC0 재질로 임시로 채운다**(서울 룩 1·2차 — 플레이 계획 P6·P14). D-004의 "플레이 구역은 전부 실촬영으로 채운다"의 **임시 예외일 뿐**이고, 실촬영(C-02) 목표와 D-004는 그대로다. CC0 재질은 채택할 때마다 출처·URL·확인일을 D-002 꼴로 적는다.
    - **생성형 AI 텍스처는 최종 에셋에서 계속 뺀다**(D-002 그대로 — 컨셉 전용). **Google Photorealistic 3D Tiles·Street View는 쓸 수 없다**(조사 메모가 읽은 약관: 3D 객체를 Photorealistic 3D Tiles에서 "extracted, traced, or otherwise derived"하는 것 금지 — https://developers.google.com/maps/documentation/tile/policies). 네이버 거리뷰·카카오 로드뷰 약관 원문과 S-Map·V-World 3D의 이용 조건은 [미확인]이다(조사 메모의 표시 그대로).
    - **소유자 몫으로 남은 것**(D-019 — 되돌릴 수 없거나 소유자만 할 수 있음): 탁상 시험(할지와 실행), EgoBlur 모델 신청과 모델 라이선스 동의(실사진은 블러 없이 다음 단계로 갈 수 없다 — D-007), S-Map 문의 발송(초안 `docs/outreach/smap-inquiry-draft.md`), 베이스맵 원천 데이터(V-World SHP·NGII 정사영상) 다시 받기(로그인·신청서 동의는 소유자).
  - ③ **재환 메시지의 꼴 넷**(2026-12-02 밤 — 리뷰 R271·R272·R277·R279가 센 일탈에서):
    - **멈춤 글은 한 줄**(J-48b 절의 g1): J-48·J-47에서 재환이 멈춤 글 파일을 Read한 뒤 손으로 옮겨 실행 번호가 3줄씩 달랐다 — J-48b부터 멈춤 메시지는 `stop-line` 파일의 한 줄이고, 영록이 멈춤 글 파일을 직접 읽는다(R279: 멈춤 글 둘이 한 줄 그대로).
    - **영록의 답은 다음 이름표를 가리키지 않는다** — "awaiting.txt의 끝 줄과 이 절이 말하는 대로"만 쓴다(J-47 배정 때 영록 메모: 멈춘 재환을 깨우며 다음 이름표를 가리킨 답이 절의 흐름과 어긋났다 — R272가 "영록 답 문안의 잘못"으로 셈).
    - **메모리 쓰기 창은 "다음 배정 메시지가 오기 전까지"**: 접수 메시지에 "이 접수 뒤 메모리 파일에 교훈을 적어도 된다"는 줄을 넣되(R271 — J-45j 보고 뒤 병합 알림 전 메모리 쓰기), 끝을 "다음 배정 메시지의 첫 Read 앞까지"로 쓰면 배정 뒤 첫 Read 앞의 쓰기를 허락하는 꼴이 된다(R277 — J-47 03:14:25) — 그래서 "다음 배정 메시지가 오기 전까지"로 쓴다.
    - **접수 메시지는 배정이 아니라고 적는다**: J-48b 보고 뒤 재환이 접수 글의 "다음 배정 메시지를 기다린다"를 배정으로 읽어 오지 않은 J-49 배정에 대해 멈춤 메시지를 보냈다(R279) — 접수 글에 "이 글은 배정이 아니다; 배정 메시지는 첫 줄이 `J-NN 배정(영록)`"을 넣는다.
- **함께 적는 일**: 문서 39c [#276](https://github.com/wooklym/golmok/pull/276)(`d3a52a5`)은 **영록의 실수**를 고쳤다 — 문서 40([#273](https://github.com/wooklym/golmok/pull/273))이 `mac-setup.md`에 한 행을 더해, 이미 실린 J-47 절의 그 런북 기준 해시와 패치 뒤 해시가 어긋났는데 영록이 문서 40을 병합하기 전에 보지 않았다. 앞으로 문서를 병합하기 전에 다음에 배정할 절의 기준 해시 파일을 그 문서가 건드리는지 본다(이 문서 41이 `mac-setup.md`·`tools/tests/test_ue_mac_scripts.py`·`tools/ue/*`를 건드리지 않는 까닭 — 진행 중인 J-49의 기준 해시).
- **되돌릴 수 있게**: ① — `agent-editor.sh stop`, 새 파일들을 지우면 끝난다(핫스팟·`.uproject` 그대로). ② — 리허설 여행을 다시 넣으면 된다; 임시 배경은 실촬영 Zone이 들어오면 바뀐다. ③ — 메시지 꼴만 바뀐다.
- 반영: [plan/STATUS.md](plan/STATUS.md)(재환 절 "플레이" 행들, "결정 필요"), [plan/jaehwan-tasks.md](plan/jaehwan-tasks.md)(J-45j "결과" 줄).
- **정직한 기록**: 판단은 영록 세션(Fable 5.2 — D-022 ⑨·D-024의 D-020 편차)이 했고, 조사(Unreal MCP·리허설 없는 길)와 이 기록은 Opus 서브에이전트가 했다.
- 이 결정은 소유자가 언제든 뒤집을 수 있다.
### D-030 | 승인(오케스트레이터 결정, D-019 — 소유자가 뒤집을 수 있음) | 2026-12-02 — 재환 단계 실행기의 읽기 문과 Bash 셈, 리뷰 에이전트의 패턴 kill 사고와 규칙, 두 절 앞선 큐, 접수와 메모리 쓰기
- **결정자**: 영록(로컬 Mac 오케스트레이터, Claude Fable 5.2 — D-022 ⑨·D-024에 적힌 D-020 편차), D-019 자율 규칙. 넷 모두 되돌릴 수 있고 소유자가 언제든 뒤집을 수 있다. 기록은 2026-12-02 재환 레인 문서 42.
- **결정**:
  - ① **읽기 문과 Bash 셈**(J-47b 절 설계 30 k1 — 문서 44a [#285](https://github.com/wooklym/golmok/pull/285); J-48c 절 설계 31 m1~m3 — 문서 45a [#289](https://github.com/wooklym/golmok/pull/289); J-51b 절 설계 32 n1 — 문서 46a [#293](https://github.com/wooklym/golmok/pull/293)): 단계 실행기가 요약 검사가 읽는 그 세션 기록에서 Read와 Bash 호출을 골라 센다. Read는 앞 결정 뒤의 것을 이름 붙은 것(이 단계와 앞 단계의 이름표·끝 줄이 이름 붙인 것 — m2)·이름 붙지 않은 것·실패한 것으로 나누고, 이름 붙지 않았거나 실패한 Read가 3번을 넘으면 그 단계 호출을 한 번 거절한다(멈춤이 아니다 — 다시 낸 줄은 지난다); 거절된 같은 단계에서 다시 3번을 넘거나 한 번에 8번 이상이면 멈춘다. Bash는 호출 줄 펜스의 줄도 요약 표시 줄도 아닌 것을 세어, 0보다 크면 그 단계 호출을 한 번 거절하고 다음 결정은 지난다. 합계는 PR 본문의 과정 일탈 목록(dev 때의 수 — n2)과 완료 보고의 마지막 줄(`reads ⑱`이 찍는 한 줄 — m1; 영록이 `reads-final.log`와 견준다)에 실린다. 마지막 단계 호출 뒤의 Read·Bash와 세션 기록이 없을 때는 영록이 세션 기록으로 센다.
    - 까닭: J-51(R284 — [#284](https://github.com/wooklym/golmok/pull/284) 병합 커밋 본문)에서 이름표·끝 줄이 이름 붙이지 않은 Read가 30번이었고(없는 경로 26번 — 모두 오류), 그 가운데 18번은 영록이 10:15에 "이름 붙이지 않은 파일은 Read하지 않는다"고 답한 뒤였다 — 어느 가드도 Read를 보지 못했다. J-48c(R290 — [#290](https://github.com/wooklym/golmok/pull/290))에서 실행기 밖 Bash `true` 한 번(12:51:33)을 어느 가드도 세지 못했다.
    - 실전(병합 커밋 본문): J-47b named 166·unnamed 0·failed 0(R286), J-49b named 179·unnamed 0·failed 0(R288), J-48c named 181·unnamed 4·failed 0(R290 — 넷 모두 다른 단계의 이름표), J-45k의 unnamed 3은 다시 돈 단계의 끝 줄 파일을 세는 스크립트의 틈(R292 — 재환의 일탈 아님). J-51b(R294 — [#294](https://github.com/wooklym/golmok/pull/294))에서 n1의 첫 실전: 리뷰가 세션 기록에서 다시 센 실행기 밖 Bash가 `bash.log` 27 결정 모두와 같게 0, Read named 165·unnamed 0·failed 0.
  - ② **사고와 규칙 — 에이전트는 이름·패턴으로 프로세스를 죽이지 않는다**: 2026-12-02 13:25~13:26 KST 영록 쪽 리뷰 에이전트(R290 코드 렌즈)가 뒷정리로 `pkill -f`를 써서 재환의 J-45k 변형 실행 프로세스 둘을 죽였고, 변형 m06 한 줄이 기대와 달라져(failed=2) 재환의 s4가 13:30에 멈췄다(거짓 멈춤 — 재환의 잘못도 절의 잘못도 아니다). 영록의 첫 답(13:32)은 절의 기대 값을 탓해 틀렸고 둘째 답(13:45)이 바로잡았다; 설계자가 m06을 열 번 다시 돌려 열 번 모두 기대대로였고, 다시 돈 s4도 기대대로였다(R292 — [#292](https://github.com/wooklym/golmok/pull/292) 병합 커밋 본문). 규칙: 리뷰·설계 에이전트는 `pkill -f`·`killall`처럼 이름·패턴으로 프로세스를 죽이지 않는다 — 자기가 띄운 PID만 죽인다(재환의 실행이 같은 Mac에서 돈다). 모든 에이전트 지시문에 이 한 줄을 넣는다(R292 리뷰 지시문부터).
  - ③ **두 절 앞선 큐와 사슬 해시**: 재환 과제 절은 적어도 둘 앞서 설계하고, 그 문서 PR은 앞 과제가 도는 동안 올려 병합해 둔다(절은 선행 설계본 — 독립 검증 전 배정, D-028 ① 그대로). 까닭: 접수 뒤 다음 배정까지 재환이 기다린 시간이 J-51 앞 52분(R284), J-47b 앞 57분(R286 — 설계 지연)이었고, 문서 PR을 미리 올린 뒤로는 J-49b 앞 10분(11:50~12:00), J-48c 앞 7분(12:33~12:40), J-45k 앞 3분, J-51b 앞 8분(14:15~14:23)이었다(영록 메모). 같은 파일을 차례로 고치는 사슬 과제는 뒤 과제의 바탕 해시를 앞 과제 절의 패치 뒤 해시로 고정하고(J-49b의 바탕은 J-47b `j47b-expected-after-sha`의 시험 파일 값 — J-47b "병합 시 반영" ②; R286 "패치 뒤 해시 넷 일치(시험 파일 `6af5fc60…` — J-49b의 기준)"), 앞 과제는 병합 커밋으로만 병합해 파일을 한 글자도 고치지 않는다. 파일이 겹치지 않는 두 과제(J-48c·J-45k, J-51b·J-49c)는 병합 차례와 상관없이 배정한다(각 절의 "병합 시 반영" ②).
  - ④ **접수와 메모리 쓰기**: 완료 보고의 접수 메시지는 배정이 아니라고 적는다(D-029 ③ 그대로 — "배정 메시지는 첫 줄이 `J-NN 배정(영록)`"). 재환의 메모리 파일 쓰기는 접수와 다음 배정 메시지 사이에만, Write 도구로만 한다(Bash로 메모리 파일을 고치지 않는다). 까닭: J-48b 보고 뒤 재환이 MEMORY.md를 Bash awk로 고쳤다(R279 — 문서 41 완료 표). 지킨 것: R284·R286·R288 "메모리 Write 셋은 배정 전".
- **되돌릴 수 있게**: ① — 다음 절의 실행기 스크립트에서 읽기 문을 빼면 끝난다(코드·도구는 그대로); ② — 지시문 한 줄; ③ — 설계를 맡기는 때만 바뀐다; ④ — 메시지 꼴만 바뀐다.
- 반영: [plan/jaehwan-tasks.md](plan/jaehwan-tasks.md)("다음" 문단, 완료 행), [plan/STATUS.md](plan/STATUS.md)(재환 절 행, 세션 기록).
- **정직한 기록**: 판단은 영록 세션(Fable 5.2 — D-022 ⑨·D-024의 D-020 편차)이 했고, 이 기록은 그 세션의 Opus 서브에이전트가 썼다.
- 이 결정은 소유자가 언제든 뒤집을 수 있다.

### D-031 | 승인(소유자 지시) — 세부는 오케스트레이터 결정(D-019, 소유자가 뒤집을 수 있음) | 2026-12-02 — 촬영 없는 완성 경로 (소유자 지시 2026-12-02)
- **소유자 지시 원문**: "내가 추가로 촬영하거나 하는 일 없이 인터넷 상에 존재하는 데이터로 완성할 수 있도록 플랜을 수정해줘." (2026-12-02, 로컬 Mac 오케스트레이터 세션)
- **근거 조사**: Opus 설계 세션 메모(저장소 밖, 2026-12-02 — 출처 표 원문 확인일 2026-12-02)와 그 앞의 조사(D-029 ②). 법률 자문이 아니다.
- **결정**:
  - ① **Phase 1 완성(M7)을 다시 정의한다.** 목표 2·3을 "실촬영 골목 1곳·실촬영 실내 1곳"에서 **"공공데이터 지오메트리 위에 절차적 메시와 CC0 재질로 근경까지 지은 연남동 골목 구역 1곳(200~300 m, 교차로 1~2곳)"**과 **"그 구역 안 실제 건물 윤곽 1층에 지은 가상 가게 실내 1곳(절차적 방 + CC0 가구)"**으로 바꾼다. 목표 1(베이스맵 위 3인칭 이동)은 그대로다. 촬영·현장 방문·동의서는 Phase 1 핵심 경로에 없다. 게이트 M3~M7·G3~G5의 확인할 수 있는 기준은 [DEVELOPMENT-PLAN §3·§6](DEVELOPMENT-PLAN.md)에 적는다.
  - ② **플레이 구역의 표현 방식은 "(a') 절차적 메시 + CC0 PBR, Nanite + Lumen"이다**(오케스트레이터 결정). M4는 D-010 스파이크 대신 50 m 시험 블록의 룩 채점(12항목, Opus — 소유자 채점이 있으면 우선)으로 닫는다. **D-010은 예약 그대로** 실촬영 트랙 전용으로 남는다.
  - ③ **목표 룩을 정직하게 바꾼다**: "그 골목의 사진 재현"이 아니라 "실제 지도 위에 지은, 근경 0.5 m까지 무너지지 않는 서울 주택가"다. 블록 배치·골목 폭·건물 높이·층수·용도·언덕은 실측(국토부·국토지리정보원)이고, 실제 상호·간판·그 골목만의 흔적은 나오지 않는다. 간판은 모두 **가상 상호**다(실제 상호·상표·사람 0 — research/05 §상표·초상 위험 회피).
  - ④ **보류(⏸, 지우지 않음)** — "실촬영 트랙": C-01 리허설·C-02 골목 촬영·C-05 실내 동의·촬영·C-06 S-Map 문의, V-01 §3·V-05·V-06, 탁상 시험(D-029 ②), EgoBlur 모델 동의, D-023 ⓪①④(재구성 스택 확정·지출 대안·Object Capture 출력 약관 확인). 코드·런북·WP-02~07·09·11·21 산출물은 그대로이고, 다시 켜면 같은 Zone manifest 계약으로 들어와 구역 위에 덮인다. D-004의 "플레이 구역은 전부 실촬영으로 채운다", D-008의 "홈 Zone은 첫 촬영물 중에서 고른다"는 이 결정으로 보류한다(본문은 그대로, 위에 한 줄). 홈 Zone은 연남동이고, 구역 경계는 Opus가 공공데이터로 고른다. D-029 ②의 "임시 예외"는 이 결정으로 Phase 1의 정식 경로가 된다.
  - ⑤ **데이터·에셋 출처(라이선스는 원문 확인, 2026-12-02)**:
    - 채택(이미): GIS건물통합정보 — 공공누리 "출처표시 (제 1유형)"(https://www.data.go.kr/data/15083092/fileData.do); NGII 정사영상·공개DEM — "이용허락범위 제한 없음"(https://www.data.go.kr/data/15059919/fileData.do, https://www.data.go.kr/data/15059920/fileData.do).
    - 채택 후보: 국토교통부_도로중심선(연속수치지형도에서 추출, 전국 SHP 2025) — "출처표시 (제 1유형)"(https://www.data.go.kr/data/15146878/fileData.do). 받는 경로·로그인 필요 여부는 [미확인].
    - CC0 재질·모델: ambientCG — "even for commercial purposes, all without asking permission"(https://docs.ambientcg.com/license/), Poly Haven — "You can use our assets for any purpose"(https://polyhaven.com/license; 웹 스크래핑 금지 §3.2라 낱개로 받는다), Kenney — "free to use them, even in commercial projects"(https://kenney.nl/support). 채택할 때마다 파일별 출처·URL·확인일을 D-002 꼴로 적는다. 두 사이트에서 받기에 계정이 필요한지는 [미확인] — 필요하면 소유자 항목이다.
    - 한글 글꼴: Noto Sans/Serif KR 등 SIL OFL 1.1(https://raw.githubusercontent.com/notofonts/noto-cjk/main/Sans/LICENSE) — "may be bundled, redistributed and/or sold with any software"(https://openfontlicense.org/open-font-license-official-text/), 글꼴 단독 판매 금지, 고지 동봉.
    - 쓰지 않음: OpenStreetMap("you may distribute the result only under the same license." https://www.openstreetmap.org/copyright)과 Overture 건물·교통(ODbL, https://docs.overturemaps.org/attribution/) — 게임에 든 결합 DB의 공유 의무 위험, 1유형 데이터로 충분. Google Photorealistic 3D Tiles·Street View(D-001; "extracted, traced, or otherwise derived" 금지·"Offline uses" 금지 https://developers.google.com/maps/documentation/tile/policies). Mapillary(CC BY-SA·스크래핑 금지 https://www.mapillary.com/terms)·KartaView. 네이버·카카오 거리뷰([미확인], 쓰지 않음). 국토부 도시계획 보행자우선도로·보차혼용통로(4유형 "상업적 이용금지, 변경금지" https://www.data.go.kr/data/15147473/fileData.do). 서울시 가로수 2026 연간판(4유형 [2차]) — 1회성 OA-1325("이용허락범위 제한 없음", https://data.seoul.go.kr/dataList/OA-1325/S/1/datasetView.do)만 수종 비율 참고로 쓸 수 있다. Fab(Megascans)·Sketchfab은 핵심 경로 밖(계정·약관, Fab §6(a) 결합 금지 — D-002).
    - **생성형 AI 텍스처는 계속 뺀다**(D-002·D-029 ②). CC0 스캔 재질로 충분하고 다시 열 이유를 찾지 못했다.
    - **[미확인] 하나를 정직하게 적는다**: 국토지리정보원 1:5,000 수치지형도 Ver2.0(남한)의 공공누리 유형을 원문으로 확인하지 못했다. 서울시 1:1,000 수치지형도 안내 페이지는 4유형을 단다(https://news.seoul.go.kr/gov/archives/528208 — 페이지 글 대상일 수 있음). 확인 전에는 그 도로경계·보도 레이어를 쓰지 않고, 이미 만든 5 m DEM(D-012)의 근거 확인을 소유자 사실 확인으로 올린다. 4유형이면 90 m 공개DEM으로 되돌린다.
  - ⑥ **성능 판정(오케스트레이터 제안, 소유자 결정 대기)**: 제품 목표(D-003, ROADMAP Windows 4K/1440p 60 fps)는 바꾸지 않는다. Windows 측정 기계가 없으므로(D-022 ⑤) M7의 성능은 Mac M5 Max에서 판정한다 — 구역 고정 경로, 2560×1440 `-RenderOffscreen`, TSR, 평균 ≥ 60 fps·1 % low ≥ 45 fps·GPU ≤ 14 ms, 재환 모델을 내린 상태. Windows 목표 GPU 측정은 공개 전 게이트(Phase 3)로 옮긴다. 소유자가 Windows 측정을 M7 조건으로 원하면 기계·클라우드 지출(D-019 ①)이다.
  - ⑦ **최종 캐릭터는 M7 조건이 아니다**(오케스트레이터 제안): M7은 지금 로스터(마네킹·프록시, D-021 발효 시 GASP)로 닫고, D-018 ②는 소유자 결정으로 그대로 남는다.
- **소유자 몫으로 남는 것**(D-019 — 촬영·방문 없음): 베이스맵 원천 데이터를 옛 PC에서 옮기거나 다시 받기(V-World·국토정보플랫폼 로그인·신청서 동의 — 서울 룩 2판의 조건), 수치지형도 공공누리 유형 사실 확인, ⑥의 성능 판정 기계, D-018 ②, Fab 계정·GASP 원문 확인(D-021), UE EULA 6(e) 사실 확인(D-029 ①), (선택) Freesound 계정·C-08 청취.
- **새 핵심 경로**: P4(시작 지점) → P6(서울 룩 1차)·P8(선택 화면) → WP-22(구역 선정·룩 목표) → WP-23(길바닥)·WP-24(근경 파사드 키트)·WP-26(가상 간판) → WP-25(거리 소품) → WP-27(실내) → WP-28(원천 데이터 2판, 소유자 뒤) → WP-29(폴리시·성능·고지·M7). 크기·담당·날짜는 [DEVELOPMENT-PLAN §5.5·§9](DEVELOPMENT-PLAN.md).
- **되돌릴 수 있게**: 실촬영 트랙은 지우지 않았다 — 소유자가 촬영을 다시 원하면 ④의 ⏸ 항목을 ⚪로 되돌리고 D-004·D-008 위의 한 줄을 지우면 된다. 구역은 Zone 계약으로 들어가므로 실촬영 Zone이 오면 같은 자리를 덮는다. ②·⑥·⑦은 오케스트레이터 결정이라 소유자가 언제든 뒤집을 수 있다.
- 반영: [ROADMAP](ROADMAP.md) Phase 1 목표·1.0~1.6, [DEVELOPMENT-PLAN](DEVELOPMENT-PLAN.md) §0·§1.3·§3·§5.3~§5.5·§6·§8·§9·§11, [plan/STATUS.md](plan/STATUS.md)(마일스톤·플레이 행·트랙 1B·1C·결정 필요), D-004·D-008 위 한 줄.
- **정직한 기록**: 이 기록과 조사는 Opus 5.5 설계 세션이 썼다. 병합 전 영록(오케스트레이터)이 검토한다. `plan/jaehwan-tasks.md` 끝의 "게임 완성까지의 경로" 절은 과제 절 뒤에 있어 이번에 고치지 않았다 — 그 절의 완성 정의는 이 결정 전의 글이다.
- 이 결정은 소유자가 언제든 뒤집을 수 있다.

### D-032 | 승인(소유자 지시) — 세부는 오케스트레이터 결정(D-019, 소유자가 뒤집을 수 있음) | 2026-12-08 — 지어낸 골목: 실제 장소 재현을 내려놓고 CC0 건물 키트로 골목을 짓는다
- **소유자 지시 원문**: "다른 방법을 생각해봐. 꼭 서울의 모습을 완전히 그대로 나타날 필요는 없어" (2026-12-08). CC0 키트로 지은 시험 골목 화면을 본 뒤: "동의해. 이제 나에게 묻지 말고 끝까지 진행 해" (2026-12-08). 같은 날 앞서 무료 CC0 에셋 사용도 승인했다("사용해줘.").
- **배경**: QA 11~13라운드 평균이 5.2에서 멈췄다. 세 평가자가 함께 꼽은 천장은 "지도 윤곽을 밀어 올린 상자 건물에 셰이더로 그린 창"이었다(D-031 ②의 표현 방식).
- **결정**:
  - ① **플레이 맵은 지어낸 골목 `L_Alley` 다.** 실제 창·문·벽돌·처마 형상이 있는 CC0 모듈 키트를 산책 경로(`Config/Golmok/discoveries.json` 의 `walk_path`)를 따라 폭 6 m 로 세운다. 발견 장소 11곳, 살펴보기 12곳, 골목 가게의 좌표는 그대로 둔다. D-031 ①·③의 "연남동 골목 구역"과 "실제 지도 위에 지은 서울 주택가"는 이 결정으로 대체된다. 한국어 가상 상호 간판(실제 상호·상표·사람 0)은 그대로다.
  - ② **키트**: Quaternius "Downtown City MegaKit [Standard]" — CC0 1.0 Universal. zip 안의 `License_Standard.txt` 가 "CC0 1.0 Universal (CC0 1.0) Public Domain Dedication" 이라고 밝힌다. 받은 곳 <https://quaternius.itch.io/downtown-city-megakit>, 확인일 2026-12-08, sha256 `5b1a945576d54cdbb4ccc9c3d52711e6d530da74c74c586407ecc28b165335da`. 무료 판이고 계정을 만들지 않았다. 출처 글은 `unreal/Golmok/Content/Golmok/Kit/ATTRIBUTION.md`. 원본과 가져온 에셋은 git 에 넣지 않는다(`tools/ue/add-kit.sh`, `/Game/GolmokLocal/Kit`).
  - ③ **게임이 시작하는 맵과 글**: `GameDefaultMap` 과 메뉴의 시작 맵을 `L_Alley` 로 바꿨다. 시작 화면 부제는 "골목 산책", 발견·살펴보기 글은 새 골목의 모습(평지, 벽돌 벽, 막다른 끝)에 맞췄다.
  - ④ **QA 기준표**: 15라운드부터 게임 정의를 "지어낸 골목을 걷는 산책 게임"으로, 3번 항목의 "서울 골목답다"를 "지어낸 골목으로서 한 장소처럼 어울리는가"로 바꿨다. 눈금과 나머지 항목은 그대로다.
  - ⑤ **알려진 한계(정직하게)**: 키트의 양식은 서양 도심 벽돌 건물이다. 한국어 간판·소품·가게로 설정을 입혔지만 한국 주택가의 건물 양식은 아니다. 베이스맵 가져오기(`basemap_import`, `L_Basemap_Yeonnam`)와 WP-22~28 산출물은 지우지 않았다.
- **같은 날의 다른 오케스트레이터 결정(D-019)**: 플레이어 캐릭터에 Microsoft Rocketbox `Male_Adult_04`(MIT, `Content/Golmok/Characters/ATTRIBUTION.md`)를, 환경음에 Freesound 의 CC0 소리(`Content/Golmok/Audio/ATTRIBUTION.md`)를 들였다. Freesound 계정은 소유자가 만들었다.
- **모델 기록**: 이 QA 루프의 오케스트레이션은 소유자 지시("오케스트레이터 에이전트는 fable로")대로 Fable 이 했고, 구현 커밋은 로컬 LLM(재환, D-024), QA 평가와 리뷰는 Opus 서브에이전트가 했다. D-020 과 다른 부분은 소유자 지시에 따른 것이다.
- **되돌릴 수 있게**: `DefaultEngine.ini` 의 `[QA14 hook]` 한 줄과 `GolmokMenuSubsystem.h` 의 `StartMap` 을 `L_Basemap_Yeonnam` 으로 되돌리면 옛 맵에서 시작한다. 이 결정은 소유자가 언제든 뒤집을 수 있다.
