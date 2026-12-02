# Golmok 개발 전체 과정 설계 (Development Plan)

작성일: 2026-09-24 · 상태: **v1, Phase 0 산출물(PR #1) 기반** · 2026-12-02 [D-031](DECISIONS.md)(촬영 없는 완성 경로)로 §0·§1.3·§1.4·§3·§5.3·§5.4·§5.5(새)·§6·§8·§9·§11 수정
근거: `ROADMAP.md`, `DECISIONS.md`(D-001~D-012), `ARCHITECTURE.md`, `research/01~08`
읽는 순서: 이 문서 → `plan/STATUS.md`(현재 상태) → 해당 `plan/WP-*.md`(작업 패키지 상세)

> 이 문서는 "무엇을, 누가, 어디서, 어떤 순서로, 언제 끝났다고 볼지"를 정한다.
> `ROADMAP.md`는 Phase 1의 목표·품질 기준·단계(1.0~1.6)를 정의한 원본이며, 이 문서는 그것을 **실행 단위(작업 패키지)와 검증 게이트**로 풀어 쓴 것이다. 충돌하면 `DECISIONS.md` > `ROADMAP.md` > 이 문서 순으로 우선한다.

---

## 0. 한 장 요약

| 항목 | 내용 |
|---|---|
| 제품 | 실제 서울 골목을 촬영해 3D로 재구성하고, 그 안을 걷고 뛰며 건물 안까지 들어가는 PC 게임 |
| 최우선 원칙 | **게임 퀄리티**(D-003). 난이도·비용보다 최종 화면 품질 |
| 엔진·스택 | UE 5.8.x 최신 패치(≥ 5.8.4, D-022; 2026-11-27까지 5.8.3) + Cesium for Unreal, C++ 로직, Unreal Python 자동화, Python 도구, Git LFS |
| 재구성 | RealityScan(메시) + Postshot(splat), 얼굴·번호판 블러 필수. 둘 다 macOS 미지원이라 Mac에서의 처리 방식은 소유자 결정 대기(D-022 ④) |
| 실행 주체 3곳 | **클라우드 Claude 세션**(코드·도구·문서, UE 없음) / **로컬 Mac Claude 세션**(UE 빌드·에디터·패키징·테스트, D-022 2026-11-27; 그전에는 Windows PC 세션) / **사용자**(촬영·구매·계정·판단) |
| Phase 1 목표 | 베이스맵 위 3인칭 이동 + **공공데이터·절차적 메시·CC0 재질의 연남동 골목 구역 1곳 + 가상 가게 실내 1곳**(D-031, 2026-12-02 — 촬영·방문·동의서 없음; 이전 목표 "실촬영 골목·실내"는 실촬영 트랙으로 보류) (품질 목표 fps는 ROADMAP) |
| 진행 방식 | 클라우드에서 **작업 패키지(WP) 단위로 순차 개발** → PC에서 검증 게이트 통과 → 실데이터로 통합 |
| 다음 Phase | 2: 서버 파이프라인·크라우드 촬영 앱 / 3: 법률 자문·공개 베타 |

---

## 1. 비전과 제품 정의

### 1.1 한 줄 정의
"내가 걸었던 서울 골목을, 그대로 걸을 수 있는 게임." 촬영으로 만든 Zone이 서울 지도 위에 하나씩 쌓인다(D-008: 가는 곳마다 찍어 올리는 누적 방식). 최종 비전은 크라우드소싱으로 서울 골목을 채우는 것이다.

### 1.2 플레이어 경험 (MVP)
1. 게임을 켜면 **홈 Zone**(연남동 후보, D-008)의 골목 입구에 선다. 주변은 LOD1 배경 건물과 지형(D-004, D-012), 발밑과 눈앞은 실촬영 골목이다.
2. 걷고 뛰고 점프하며 골목을 끝까지 간다. 턱·계단·주차 차량이 실제 위치에 있고, 캐릭터 그림자가 바닥과 벽에 떨어진다.
3. 시간대를 바꾼다(아침·낮·저녁·밤). 같은 골목이 다르게 보인다.
4. 문 앞에 서면 들어갈 수 있는 가게가 표시된다. 문을 열고 들어가 실내를 둘러보고 다시 나온다.
5. (선택) 포토 모드로 장면을 찍는다.

### 1.3 MVP 범위 (Phase 1, ROADMAP과 동일)
- **들어감**: 3인칭 이동, 배경 베이스맵, 골목 Zone 1곳(D-031: 공공데이터 + 절차적 메시 + CC0 재질의 구역; 이전 "실촬영"은 보류), 실내 Zone 1곳(D-031: 가상 가게, 절차적 방 + CC0 가구), 시간대 조명, 디버그·측정 도구, 품질 목표 fps, 최소 캐릭터 선택 화면·키 안내(D-028 ⑤)
- **안 들어감**: 멀티플레이, 퀘스트·수집, 세이브, 메뉴·설정 UI(최소 키 안내만), 모바일, 서버, 촬영 앱, 공개 배포
- **게임 기능 제안**: D-013~D-017 승인(2026-09-25, `design/game-features-proposal.md`) — 포토 모드, Zone 지도·이동, 시간대·날씨, 환경음, 세이브. **D-018 ① 승인(2026-09-27)**: Phase1의 캐릭터 로스터·콘솔 검증(WP-18a), 최종 에셋은V-08/V-12·② 이후, 선택 UI·세이브·커스터마이즈는Phase2 초반. 수집 요소는 미등록. 위 "안 들어감"의 MVP 범위를 바꾸지 않는다.

### 1.4 품질 정의
ROADMAP "품질 목표"를 그대로 쓴다. 요약하면 (1) 고사양에서 4K 60fps, (2) 중급에서 1440p 60fps, (3) 사용자 PC(RTX 5060, 1080p) 30fps 이상(2026-11-27 D-022로 이 PC가 빠져 하한 측정기는 비어 있다. Mac 수치는 같은 세션 기준선으로만 비교한다), (4) 근경 0.5m 텍스처 유지, (5) 캐릭터 그림자 자연스러움. D-031(2026-12-02): 목표 룩은 "실제 지도 위에 지은, 근경 0.5 m까지 무너지지 않는 서울 주택가"이고(그 골목의 사진 재현이 아님), Windows 기계가 없는 동안 M7 성능은 Mac 기준(§6 G4)으로 판정한다. 품질은 **스크린샷 비교 + `golmok-perf` 수치**로 판단하고 결과를 `research/08`에 남긴다.

---

## 2. 개발 원칙 (요약, 원문은 CLAUDE.md·DECISIONS.md)
1. **퀄리티 최우선.** 선택지가 갈리면 화면 품질이 높은 쪽.
2. **조사·설계 → 승인 → 코드.** 돈이 들거나 되돌릴 수 없는 일(지출·라이선스 약정·외부 공개·이력 삭제·되돌리기 비용이 큰 스택/데이터 소스 변경, [D-019](DECISIONS.md) 목록)만 사용자 승인. 그 밖의 결정은 오케스트레이터가 내려 DECISIONS에 기록하고 끝까지 진행한다(2026-09-27 소유자 지시). 라이선스는 원문 확인 후 기록(D-002).
3. **로직은 C++, 에디터 작업은 Unreal Python, Blueprint 최소.** 바이너리 에셋은 LFS. 원본 촬영물·.ply·RealityScan 프로젝트·모델 가중치는 git 금지.
4. **프라이버시 우선.** 모든 이미지는 `golmok-blur` 후 재구성. 블러 전 데이터는 외부 서비스 업로드 금지(D-007).
5. **검증되지 않은 것은 완료가 아니다.** 클라우드에서 쓴 UE 코드는 로컬 검증 머신(2026-11-27부터 Mac, D-022)의 게이트(§6)를 통과해야 "완료". 클라우드 산출물은 `plan/STATUS.md`에 "🟡 코드 완료·검증 대기"로 표기한다.
6. **문서가 상태의 원본.** 결정은 `DECISIONS.md`, 진행은 `ROADMAP.md` + `plan/STATUS.md`, 작업 상세는 `plan/WP-*.md`.

---

## 3. 전체 로드맵과 마일스톤

```
Phase 0  조사·설계 ─────────────────────────────── ✅ 완료 (PR #1)
Phase 1  MVP
  ├ 1A  클라우드 코드 트랙   WP-01~08 ✅ M1 (2026-09-25) → 후속 WP-09~13·14a·15a·16a·17·18a·19a 병합 (13·17·18a는 Astra)
  ├ 1B  PC 셋업·검증 트랙    V-01~V-18 (PC Claude 세션 + 사용자) — M2 🟢(2026-10-09), WP별 PC 검증 계속   ← 지금 여기
  │     └ 2026-11-27 D-022: 검증 머신을 Mac으로 → WP-20·V-19(mac-setup.md) 뒤 열린 카드를 Mac에서 실행
  ├ 1C  촬영·데이터 트랙     C-01~C-06 (사용자) — ⏸ 2026-12-02 D-031로 촬영 항목 보류(실촬영 트랙)
  ├ 1D  (D-031) 구역 룩 확정 M4 — 50 m 시험 블록 룩 채점 (전: 스파이크 1.1 → D-010, 실촬영 트랙으로 보류)
  ├ 1E  통합: 골목 구역(공공데이터·절차적·CC0) + 가상 가게 실내 + 조명·폴리시   ← 2026-12-02부터 여기(§5.5)
  └ 1F  검수·회고 → Phase 2 계획
       (보류) 실촬영 트랙: C-01 → C-02 → V-05 → D-010 → V-06, C-05 — 다시 켜면 같은 Zone 계약으로 구역 위에 덮인다
Phase 2  파이프라인 자동화(COLMAP+gsplat) · Zone 백로그 처리 · 촬영 앱 · 게임 기능 확장
Phase 3  법률 자문 · 약관·신고 · 공개 베타 · 배포
```

| 마일스톤 | 내용 | 완료 기준 | 의존 |
|---|---|---|---|
| **M1 클라우드 코드 완료** — **🟢 2026-09-25** | WP-01~08이 main에 있고 클라우드 테스트(pytest, lint, CI) 통과 | `plan/STATUS.md`에 WP 전부 🟡 이상, CI 초록 (PR #2~#13) | 없음 |
| **M2 PC 빌드·PIE 검증** | UE 5.8.3에서 C++ 빌드 성공, L_Dev에서 이동·시간대·디버그 HUD·Zone 로더(합성 데이터) 동작 | `runbooks/pc-verify-*.md` 체크리스트 통과, 스크린샷 | M1, V-01 |
| **M3 배경 베이스맵** | 실데이터(SHP+DEM+정사)로 홈 Zone 반경 1km 배경 임포트, 캐릭터가 걸음 | ROADMAP 1.2 완료 기준. D-031: 홈 Zone = 연남동이므로 "홈 Zone 확정 뒤 재확인"은 없어지고, Mac 재임포트(2026-12-02, 액터 128)와 `play.sh` 게임 실행으로 닫는다 | M2, C-03 |
| **M4 구역·룩 확정**(D-031; 전: D-010 확정 — 실촬영 트랙으로 보류) | ① 구역 경계 GeoJSON·시작 지점이 저장소에 있다(WP-22) ② 50 m 시험 블록 1개를 근경 등급으로 짓고 고정 시점 10곳(원경 3·중경 4·근경 0.5 m 3)을 캡처 ③ Opus 룩 채점표 12항목(옥상·벽재·창·1층 상가·담장·길바닥·노면 표시·전신주와 전선·생활 소품·낡은 흔적·조명과 대기·반복) 평균 ≥ 3.5/5, 1점 0개(소유자 채점이 있으면 우선) | `research/08` 구역 룩 절, D-031 ② 표현 방식 유지 또는 수정 기록 | M3, P6, WP-22~24 |
| **M5 골목 구역**(D-031) | 구역 전 구간 걷기·뛰기 | 지면 추적 격자(1 m) 명중 100 %, `golmok-mesh walkcheck` 끼임 0, 경로 재생 3바퀴 떨림(속도 급변 > 200 cm/s²) 0, 아래 방향 추적 구멍 0, 근경 텍셀 밀도 ≥ 512 px/m(바닥·1층 벽), 근경 시점 3장 채점 ≥ 3, 캐릭터 그림자 캡처, §6 G4 성능 | M4, WP-25·26 |
| **M6 실내 Zone**(D-031: 가상 가게) | 문 → 실내 → 문 왕복, 노출·조명 전환 자연스러움 | `Golmok.Portal.*` 자동화가 구역 레벨에서 Success, 실내 소품 끼임 0, 근경 시점 3장 채점 ≥ 3 | M5, WP-27(전: C-05 — 보류) |
| **M7 MVP 완료** | 폴리시·성능 튜닝, 공개 전 점검(G5), 패키지 `.app`이 구역에서 시작, 회고, Phase 2 계획(전: 블러 누락 재검사 — 촬영물이 없어 해당 없음) | ROADMAP 1.6 완료 기준, §6 G4·G5 | M6, WP-29 |

---

## 4. 실행 주체와 역할 분담

| 주체 | 할 수 있는 것 | 할 수 없는 것 |
|---|---|---|
| **클라우드 Claude 세션** (Opus, 이 저장소만 있음) | Python 도구·테스트, UE C++/Python 소스 작성, 문서, CI, 웹 뷰어, 합성 데이터 테스트 | UE 빌드·에디터 실행, GPU 학습, 실데이터 접근, 결제·로그인 |
| **로컬 Mac Claude 세션** (2026-11-27부터, D-022; 소유자 Mac M5 Max·macOS 27, Claude Desktop) | UE 빌드·PIE·헤드리스 테스트·검증용 Mac 패키징(`tools/ue/*.sh`), 에디터 Python 실행, 실데이터 빌드, `golmok-blur`(CPU), fps 측정(Mac 기준선) | RealityScan/Postshot·XGRIDS LCC4Unreal(macOS 미지원, D-022 ④), DLSS, 결제·약관 동의·계정 로그인(소유자, `runbooks/mac-setup.md` 규칙) |
| **재환 — 로컬 LLM 세션** (2026-11-28부터, [D-024](DECISIONS.md); 소유자 Mac, qwen3.8-flash-next / LM Studio, worktree `golmok-jaehwan`) | 오케스트레이터가 배정한 좁은 구현·검증 과제([`plan/jaehwan-tasks.md`](plan/jaehwan-tasks.md)): 도구·테스트·CI, 자기 worktree의 UE 빌드·헤드리스 테스트·검증용 패키지, 런북 결과 칸·[미확인] 행 | 병합, 공유 문서 편집, Astra 레인 파일, 게임 설계·룩·조작감 판정, 정본 성능 수치(같은 GPU를 써 오염), 메인 체크아웃 쓰기, 결제·약관·계정 |
| ~~**PC Claude 세션** (사용자 Windows PC, Claude Desktop/`claude remote-control`)~~ — 2026-11-27 D-022로 Mac 세션이 대신한다(이력) | UE 빌드·PIE·패키징, 에디터 Python 실행, RealityScan/Postshot 실행, 실데이터 빌드, fps 측정 | 결제·약관 동의·계정 로그인(사용자 확인 필요, `runbooks/pc-setup.md` 규칙) |
| **사용자** | 촬영, 하드웨어·소프트웨어 구매, 계정·약관, 데이터 다운로드(로그인), 동의서 서명, 품질 채점, 결정 승인 | — |

**핸드오프 규칙**
- 클라우드 → PC: WP마다 `runbooks/pc-verify-<wp>.md`를 남긴다. 2026-11-27 D-022부터 "PC"는 로컬 검증 머신(Mac)이고, 이름은 그대로 쓴다. Mac 세션은 `.ps1` 명령을 `runbooks/mac-setup.md` 대응표의 `.sh`로 바꿔 실행한다. PC 세션은 그 체크리스트대로 검증하고 결과(통과/수정/스크린샷)를 같은 파일 하단 "결과"에 적는다. 수정한 코드는 같은 브랜치에 커밋한다.
- PC → 클라우드: 검증에서 나온 API 수정·설계 변경은 커밋 메시지와 `plan/STATUS.md`에 남긴다. 다음 클라우드 세션은 시작 시 STATUS를 읽는다.
- 사용자 → 세션: 촬영물은 `captures/INDEX.md`에 등록, 결정은 `DECISIONS.md`에 승인 표기.

---

## 5. Phase 1 상세 계획

### 5.1 트랙 1A — 클라우드 코드 (Claude Opus 세션, 순차 실행)

UE 에디터와 실데이터 없이도 만들 수 있고, 합성 데이터로 테스트할 수 있는 것을 먼저 만든다. 각 WP는 **한 세션이 처음부터 끝까지** 맡는다. 순서는 의존 관계 순이다.

| WP | 이름 | 핵심 산출물 | 완료 기준(클라우드) | 검증(PC) | 의존 |
|---|---|---|---|---|---|
| **WP-01** | 저장소 기반·CI | GitHub Actions(pytest, ruff, 설정 파일 검증), ruff 설정, `plan/STATUS.md` 운영 시작 | CI 초록, 기존 테스트 통과 | 없음 | — |
| **WP-02** | Zone 데이터 모델·CLI `golmok-zone` | manifest JSON 스키마(ARCHITECTURE §3.2), `init/validate/index/transform/exclude` 명령, ENU↔ECEF, Zone Index 셀 생성, 스펙 문서 | 합성 Zone으로 테스트 통과, 스키마 검증 | 실 Zone manifest 생성 | WP-01 |
| **WP-03** | 재구성 후처리 도구 `golmok-mesh`, `golmok-splat` | 메시 청크 분할(UDIM 유지), 충돌 메시 생성(단순화·평면 스냅·소요소 제거), blocker 평면, splat PLY 검사·크롭·플로터 제거, **PLY → 3D Tiles(KHR_gaussian_splatting) 로컬 변환기**(스파이크 (b)용, D-007 준수) | 합성 메시·PLY로 테스트, 3d-tiles-validator 통과 | RealityScan/Postshot 실출력으로 실행 | WP-02 |
| **WP-04** | UE C++ 런타임 1: Geo·Zone | `Geo/`(원점·ENU↔UE 변환 서브시스템), `Zones/`(manifest 파서, `AGolmokZone`, `UGolmokZoneSubsystem`: 거리 기반 로드, 우선순위, 배경 숨김·충돌 스왑) | 코드 리뷰 체크리스트, 합성 manifest 픽스처, PC 검증 런북 | **빌드 + PIE**(합성 Zone) | WP-02 |
| **WP-05** | UE C++ 런타임 2: 포털·조명·디버그 | `Portals/`(문 트리거, 실내 레벨 스트리밍, 노출 전환), `Lighting/`(시간대 프리셋 런타임 전환, 실내외 블렌드), `Debug/`(충돌 와이어프레임, 성능 HUD, 카메라 경로 녹화·재생 콘솔 명령) | 동일 | **빌드 + PIE** | WP-04 |
| **WP-06** | UE Python 에디터 자동화 2차 | `zone_import.py`(청크 메시+UDIM VT+충돌 임포트·배치), `interior_setup.py`(실내 서브레벨·포털 배치), `spike_runner.py`(시점·프리셋·경로 일괄 캡처와 CSV 프로파일 안내), `basemap_import` 보강(exclude 반영) | 순수 함수 단위테스트(unreal 모듈 모킹), PC 런북 | 에디터 실행 | WP-03, WP-05 |
| **WP-07** | 정합·검수 도구 `golmok-align` | GPS prior → 유사변환 → 베이스맵 LOD1과 ICP, 품질 지표(ICP RMSE, footprint IoU, 수직 기울기)를 manifest.quality에 기록, 블러 누락 재검사 리포트 | 합성 데이터 테스트 | 실 Zone 정합 | WP-02, WP-03 |
| WP-08 (선택) | 웹 내부 검수 뷰어 `tools/viewer` | 3D Tiles + Zone footprint + 충돌 오버레이(Three.js, MIT 스택) | Playwright 스모크 | 브라우저 | WP-02 |
| **WP-09** | UE C++ 런타임 3: Zone Index 발견·비동기 로드 | `Zones/GolmokZoneIndex`(셀 파서, 3×3 셀 조회, `GolmokGeoMath` 셀 공식), `UGolmokZoneSubsystem::DiscoverZones`(Index 기반 스폰·파괴, `Evaluate()` 밖), `AGolmokZone::LoadAsync`(FStreamableManager, `Loading` 상태·취소), `zone_import --with-index`, 콘솔 `golmok.zone.index`, V-03 디버그 표시 정리(HUD render ms, 실내 `blocked`) | 합성 Index 픽스처 pytest, g++ 셀 공식 교차검증, UE 자동화 5개, PC 런북 | **빌드 + PIE**(배치 액터 없이 발견·로드, 히치 비교) | WP-04, WP-05, WP-06 |
| **WP-10** | 애니메이션 평가·게임 기능 제안(문서) | `research/09-animation-ue58.md`, `runbooks/pc-verify-animation.md`, `design/game-features-proposal.md`(D-013~ 제안), `design/lighting-night-lookdev.md` | 링크 검사, 출처 인용 | PC 평가(런북), 사용자 승인 | — |
| **WP-12** | 포토 모드 최소판(D-013) | `Photo/`(포토 모드 서브시스템·자유 카메라 폰, 반경·footprint 클램프, FOV·노출·DOF·롤, 캐릭터/오버레이 숨김), `Config/Golmok/photo.json`, `golmok.photo*` 콘솔, 사진 PNG + 메타 JSON, 순수 헤더 g++ 교차검증 | UE 자동화 `Golmok.Photo.*`, pytest, 런북 | **빌드 + PIE**(V-09) | WP-05, WP-09 |
| **WP-13** | 환경음 기본(D-016 (a)) | `research/10-ambience-sources.md`(라이선스 원문 인용), `Audio/`(앰비언스 서브시스템 크로스페이드, 발소리 컴포넌트, 콘솔), `Config/Golmok/audio.json`, `audio_import.py`, WAV(LFS, ≤ 40 MB) 또는 플레이스홀더 생성기 | UE 자동화 `Golmok.Audio.*`, pytest, 런북 | **빌드 + PIE**(V-10) | WP-05, WP-12 |
| **WP-14a** | 시간대 폴리시 14a — 연속 시각·시계 모드(D-015 (a), D-010 독립; 2026-09-28 D-019) | `Lighting/GolmokClockMath.h`(g++ 교차검증), `GolmokTimeOfDay` 시각·모드 fixed/clock/realtime·보간·`OnNightChanged`·콘솔 `golmok.tod time/mode/rate/status`·HUD, `Config/Golmok/lighting_presets.json` schema 2(`time`), `lighting.py`, 런북 `pc-verify-wp14a.md`; 스펙 `plan/WP-14-time-of-day-policy.md`. 14b(night look-dev·발광 에셋)는 D-010 뒤 PC | UE 자동화 `Golmok.Lighting.Clock`(+PresetsFile/PresetApply 유지), pytest, 런북 | **빌드 + PIE**(V-13) | WP-05, WP-12, WP-13(이벤트 계약) |
| **WP-15a** | Zone 이동·세이브·manifest v2(D-014·D-017 중 지도 UI 제외; 2026-09-28 D-019) | `docs/spec/zone-manifest.md` schema 2(`spawn`·`display_name`, v1 호환)·validator·CLI·생성기, `AGolmokZone::GetSpawnUE`, `Map/GolmokTravelSubsystem`(선로드→페이드→텔레포트, `golmok.travel`), `Save/GolmokSaveGame`·`GolmokSaveSubsystem`(자동 슬롯 1·경위도·방문·사진 색인·복원 폴백, `golmok.save/load`), 순수 헤더 `GolmokTravelMath.h`·`GolmokMapMath.h`, 런북 `pc-verify-wp15a.md`; 스펙 `plan/WP-15-zone-travel-save.md`. 15b 지도 UI·텍스처는 D-009 자문·실제 zone 뒤 | UE 자동화 `Golmok.Zone.ManifestV2`·`Golmok.Travel.Teleport`·`Golmok.Save.RoundTrip`, pytest, 런북 | **빌드 + PIE**(V-14) | WP-04, WP-09(V-07), WP-12(사진 훅), WP-14a(시간대 API) |
| **WP-16a** | 날씨(비) 16a — 상태·조명 수정자·빗줄기·젖음/오디오 계약(D-015 (b) 중 D-010 독립 부분; 2026-10-04 D-019, 설계 Opus) | `Weather/`(순수 헤더 `GolmokWeatherMath.h` g++ 교차검증, `UGolmokWeatherSubsystem`: clear/overcast/rain + 비 강도·fixed/schedule(시간대 시계 분 기준 결정적 일정)·월드 초 20 s 전환·강수 지연·젖음/웅덩이 적분, `GolmokWeatherRainFx` Niagara 빗줄기 — 카메라 추종·실내 끔), `Config/Golmok/weather.json`, `AGolmokTimeOfDay` 합성 단계(기저 → 날씨 → 실내 오버레이, clear = 항등), MPC `MPC_GolmokWeather`(RainIntensity·Wetness·PuddleAmount, 값만), 오디오 계약 `OnWeatherChanged`·`GetRainIntensity()`(소비는 Astra), 세이브 `FGolmokSaveWeather`(Rule 0/1), `golmok.weather`·HUD 공급자, 사진 메타 `weather`, 훅(`.uproject` Niagara·Build.cs·DefaultGame.ini 쿡·등록부), 런북 `pc-verify-wp16a.md`; 스펙 `plan/WP-16-weather.md`. 16b(젖은 표면·반사·빗줄기 룩·look-dev)는 D-010 뒤 PC | UE 자동화 `Golmok.Weather.Config/Lighting/Runtime`(+ `Save.RoundTrip` 날씨 단계), pytest(g++ 교차검증·스키마·MPC 셋업·훅), 런북 | **빌드 + PIE**(V-16) — 상태 🟡 코드 완료(2026-10-04, [#112](https://github.com/wooklym/golmok/pull/112))·V-16 대기 | WP-14a(V-13), WP-15a(V-14), WP-12, WP-05(실내), WP-13(빗소리는 Astra 과제) |
| **WP-19** | GASP 모션 매칭 로코모션 통합([D-021](DECISIONS.md); 2026-09-30 설계 확정 Opus) — 19a 클라우드 기반 / 19b PC GUI 바인딩 / 19c Astra 로스터·발소리 | 19a(Claude 레인): `Animation/`(순수 헤더 `GolmokLocomotionMath.h` g++ 교차검증, 상태 공급 컴포넌트 `UGolmokLocomotionStateComponent`, `AGolmokGaspCharacter`, `GolmokAnimationConfig`), `Config/Golmok/animation.json`(mode abp/gasp, ① 폴백 규칙), `golmok.anim`, `tools/ue/add-gasp.ps1`·`gasp_import.py`, GASP 경로 가드(`check_repo`), GameMode 훅, 런북 `pc-verify-wp19.md`(A절 19b·B절 V-15). 19b(PC): `BPI_SandboxCharacter_Pawn` 구현 BP(로컬 전용)·T3D 텍스트·`animation.json` 확정 값. 19c(Astra): 로스터 GASP 항목·노티파이 구동 발소리. GASP 원본은 커밋하지 않는다(Fab EULA §5(a)); 스펙 `plan/WP-19-gasp-locomotion.md` | UE 자동화 `Golmok.Animation.Config/StateProvider/Fallback/GaspSmoke`(GASP 없으면 Info skip), pytest, ① 불변(기본 mode abp) | 19b 런북 A절 → **V-15**(B절) — 상태 🟡 19a 코드 완료·PC 대기(2026-09-30, [#76](https://github.com/wooklym/golmok/pull/76)·[#78](https://github.com/wooklym/golmok/pull/78)) · 19b ⚪ D-021 발효·V-08b 뒤 · 19c Astra T12~T17 병합(19b 확정 경로 반영은 19b 뒤) | V-08([D-021](DECISIONS.md)), V-08b, WP-18a(로스터), WP-13(발소리) |
| **WP-11** | 웹 검수 뷰어 2차: 충돌·blocker 오버레이 | `tools/viewer` collision.glb/blockers.glb 오버레이·토글(Cesium.Model, glTF Y-up 변환), 서버 GLB 서빙(경로 탈출 금지), Playwright 스모크 | `npm test`, pytest | 브라우저 | WP-03, WP-06, WP-08 |
| **WP-20** | Mac 단독 개발 환경 전환([D-022](DECISIONS.md); 2026-11-27, 로컬 Mac 세션) | `tools/ue/{common,build,generate-project-files,open-editor,package,test,add-mannequin,add-gasp}.sh`(`.ps1`과 1:1, Windows 파일은 그대로), `runbooks/mac-setup.md`(설치·`.ps1` → `.sh` 대응표·미확인 표), 공유 문서 Mac 줄, `plan/WP-20-mac-dev-env.md` | pytest·ruff·`check_repo.py` 통과(Mac 로컬), 스크립트 정적 검사 | V-19(Mac: 빌드·헤드리스 테스트·PIE·검증용 패키지) | D-022, 소유자 Xcode·Epic·UE 설치 |
| **WP-21** | Mac 재구성 파이프라인 대체([D-023](DECISIONS.md); 2026-11-27, 로컬 Mac 세션) | `tools/mac/install-recon-tools.sh`(micromamba·COLMAP 4.2.1 `cpu_lgpl`·ffmpeg/libheif `lgpl`·exiftool·Brush v0.3.0, sha256 고정, 저장소 밖 `~/golmok-tools`), `tools/mac/recon-smoke.sh`, `tools/mac/objcap`(`golmok-objcap`, Apple Object Capture), Cesium for Unreal 2.31.0 Mac 렌더 스모크, `runbooks/mac-recon.md`, `plan/WP-21-mac-recon-pipeline.md` | 스크립트·objcap 정적 테스트(20), 공개 데이터 스모크(COLMAP → Brush → `golmok-splat`, objcap 메시, Cesium on Metal) — 품질 근거 아님 | V-05(Mac판 재구성 절차, 실촬영 C-02 뒤 품질 판정) | D-022 ④, WP-20 |

- **후속(M1 이후, 2026-09-25 등록)**: 계획서에 남아 있던 항목을 WP-09(Zone Index 런타임 발견·비동기 로드 + V-03 디버그 표시 정리, Fable ultracode), WP-11(뷰어 충돌·blocker 오버레이, Opus), WP-10(애니메이션 평가·게임 기능 제안 문서, Opus)으로 묶었다. 순서 WP-09 → WP-11 → WP-10. `replaces.building_ids` 단위 런타임 숨김은 제외(베이스맵 타일이 건물을 병합하므로 빌드 단계 `golmok-zone exclude`가 정본, D-012).
- **게임 기능(D-013~D-017 승인 2026-09-25, 권장 우선순위대로)**: WP-12 포토 모드 → WP-13 환경음 기본(둘 다 Fable ultracode, 1.6 폴리시의 선택 항목이며 MVP 범위 §1.3은 그대로) → **WP-14** 시간대 폴리시(D-015 (a); 2026-09-28 오케스트레이터 결정 D-019로 분할 — **14a** 연속 시각·시계 모드는 D-010과 무관해 먼저(클라우드, `plan/WP-14-time-of-day-policy.md`), **14b** night look-dev·발광 에셋은 D-010 확정 뒤 PC) → **WP-15** Zone 지도·이동 + 세이브(D-014·D-017; 2026-09-28 D-019로 분할 — **15a** 이동·세이브·manifest v2는 V-07 통과·합성 zone 2곳으로 먼저(클라우드, `plan/WP-15-zone-travel-save.md`), **15b** 지도 UI·정사영상 텍스처는 D-009 자문·실제 zone 뒤 PC) → **WP-16** 날씨 비(D-015 (b); 2026-10-04 오케스트레이터 결정 D-019로 분할 — **16a** 상태·조명 수정자·빗줄기·젖음/오디오 계약은 표현 방식과 무관해 V-13·V-14 통과 뒤 먼저(클라우드, `plan/WP-16-weather.md` 설계 확정), **16b** 젖은 표면·반사·look-dev는 D-010 뒤 PC) → **WP-17** 현장 녹음 절차·Zone별 소리(D-016 (b), 문서·촬영 가이드, Opus). WP-14 이후 스펙은 착수 조건이 충족될 때 쓴다.
- WP-08은 ROADMAP 1.6의 "(웹, 선택)"이었으나 2026-09-24에 CesiumJS 기반으로 **완료**했다(`tools/viewer`, `golmok-viewer`). UE 디버그 도구(WP-05)는 그대로 진행한다.
- Phase 2 서버 파이프라인(COLMAP+gsplat)은 이 트랙에 넣지 않는다(D-005: MVP는 수동).
- **병행(ChatGPT Astra, §7.6 캐릭터 레인, 2026-09-26 등록)**: **WP-18** 플레이어 캐릭터 — 설계(`design/character-concept.md`, `research/11-character-pipeline.md`, `plan/WP-18-characters.md`, D-018 제안) → 18a(`Characters/`, `Config/Golmok/characters.json`, 플레이스홀더 마네킹 교체·콘솔, 핫스팟은 훅만; pytest·g++ 교차검증·UE 자동화 `Golmok.Character.*`, 검증 V-11) → 18b(실제 에셋·리타깃·이모트, V-08·V-12 룩 검증·D-018 ② 뒤). 2026-09-27부터 오디오 레인 **WP-13** 환경음 기본(T3, V-10)·**WP-17** 현장 녹음 절차(T4, 문서)도 Astra가 맡았다(§7.6 레인 표, `plan/astra-tasks.md`). WP-16a 빗소리 레이어(T24~T29, V-18)와 WP-19c(T12~T17)도 Astra 레인이다.

### 5.2 트랙 1B — PC 셋업·검증 (PC Claude 세션 + 사용자)

2026-11-27 D-022부터 이 트랙은 소유자 Mac의 로컬 Claude 세션이 실행한다. 셋업은 V-19(`runbooks/mac-setup.md`)이고, V-01~V-18의 Windows PC 기록은 이력이다.

| V | 내용 | 런북 | 의존 | 상태(2026-10-09) |
|---|---|---|---|---|
| V-01 | PC 셋업: Git LFS, Python 도구, UE 5.8.3, VS 2026, 빌드, L_Dev, 리허설 사진 점검 | `runbooks/pc-setup.md` §0~§4 (기존) | 사용자 설치 | 🔵 §0~2 🟢(2026-09-24), §3 리허설은 C-01 사진·EgoBlur 모델 동의 대기 |
| V-02 | 베이스맵 실데이터 빌드·임포트 | `runbooks/pc-setup.md` §5 (기존) | V-01, C-03 | 🟢 |
| V-03 | WP-04/05 C++ 빌드·PIE 검증(합성 Zone, 포털, 조명, 디버그) | `runbooks/pc-verify-wp04.md`, `pc-verify-wp05.md` | V-01, M1 | 🟢 2026-09-25 |
| V-04 | WP-06 에디터 Python 검증(합성 청크 임포트, 실내 서브레벨) | `runbooks/pc-verify-wp06.md` | V-03 | 🟢 2026-09-28(V-04b 2026-09-29·V-04c 2026-10-04 🟢) |
| V-05 | RealityScan/Postshot 실행 → WP-03·07 도구로 후처리·정합 → 스파이크 1.1 측정 | `runbooks/pc-spike.md`(WP-06에서 작성) | V-04, C-01, C-02 | ⚪ C-01·C-02·EgoBlur 모델 동의 대기. Mac 재구성 절차는 `runbooks/mac-recon.md`(D-023·WP-21: COLMAP·Object Capture·Brush·Cesium 무료 후보, 스모크 통과; 조밀 MVS 메시·LCC는 Mac 대체 없음, 지출 대안은 소유자). C-04 PC 업그레이드는 취소 |
| V-06 | 골목 Zone·실내 Zone 통합, 성능 튜닝, 패키징 | `runbooks/pc-integrate.md`(M4 이후 작성) | M4 | ⚪ D-010 뒤 |
| V-07 | WP-09 Zone Index 발견·비동기 로드 검증(배치 액터 없이 발견·로드, 히치 비교) | `runbooks/pc-verify-wp09.md`(WP-09에서 작성) | V-04 | 🟢 2026-09-26 |
| V-08 | 애니메이션 3안 PC 평가(L_Dev, 게임패드) | `runbooks/pc-verify-animation.md`(WP-10에서 작성) | V-01 | 🟢 2026-09-30 → [D-021](DECISIONS.md) ② GASP 방향 |
| V-08b | GASP 통합 전 PC 실험(이동 값 A/B·돌아서기·Manny·4.5등신 리타깃·`.uplugin` 표·패키지 스모크, 제품 코드 변경 없음) | `runbooks/pc-verify-v08b.md` | V-08(D-021) | ⚪ 카드 발행(2026-10-04), PC 대기 |
| V-09 | WP-12 포토 모드 검증 | `runbooks/pc-verify-wp12.md` | WP-12, V-07 | 🟢 V-09c 2026-09-29(V-09·V-09b 뒤 재검증) |
| V-10 | WP-13 환경음 검증(Astra 레인) | `runbooks/pc-verify-wp13.md` | WP-13 | 🟢 2026-09-29(V-10b 🟢 2026-10-04), 소유자 청취 C-08 남음 |
| V-11 | WP-18a 캐릭터 목록·교체 검증(Astra 레인) | `runbooks/pc-verify-wp18a.md` | WP-18a | 🟢 2026-10-04. 패키지 재실행(2026-10-09, [#121](https://github.com/wooklym/golmok/pull/121)·[#123](https://github.com/wooklym/golmok/pull/123))에서 quinn 미쿡 → 쿡 훅 추가, 재확인은 V-17 §5 ③ |
| V-12 | 캐릭터 룩 검증(프록시) | `runbooks/pc-verify-v12.md` | V-11, T23([#108](https://github.com/wooklym/golmok/pull/108)) | ⚪ 카드 발행(2026-10-09; 런북·채점표 2026-09-29), PC 대기 |
| V-13 | WP-14a 시간대 폴리시 검증 | `runbooks/pc-verify-wp14a.md` | WP-14a | 🟢 2026-10-04 |
| V-14 | WP-15a Zone 이동·세이브 검증 | `runbooks/pc-verify-wp15a.md` | WP-15a, V-07 | 🟢 2026-10-04(후속 P14-2 확인은 V-17 §1) |
| V-15 | WP-19 통합 검증(같은 메시·우리 카메라·블라인드 채점, D-021 사전 등록 기준) | `runbooks/pc-verify-wp19.md` B절 | WP-19(19a·19b·19c), V-08b | ⚪ WP-19 뒤 |
| V-16 | WP-16a 날씨 검증(MPC·NS 에셋 저작 포함) | `runbooks/pc-verify-wp16a.md` | WP-16a | ⚪ 카드 발행(2026-10-04), PC 대기 |
| V-17 | 2026-10-04 후속 묶음(도착 카메라·카메라 구도·Full Precision UV·베이스맵 성능·패키지 재실행·TraceLog 인자) | `runbooks/pc-verify-v17.md` | [#107](https://github.com/wooklym/golmok/pull/107), [#108](https://github.com/wooklym/golmok/pull/108) | ⚪ 카드 발행(2026-10-04). §6·§5 ①② ✅(2026-10-09), §5 ③ quinn 재확인·§1~§4 남음 |
| V-18 | WP-13 빗소리 레이어 검증(Astra T24~T29) | `runbooks/pc-verify-v18.md` | V-16 | ⚪ 카드 발행(2026-10-05), PC 대기 |
| V-19 | Mac 셋업·빌드·헤드리스 테스트·검증용 패키지·빈 L_Dev Mac 기준선(D-022) | `runbooks/mac-setup.md`(WP-20에서 작성) | WP-20, 소유자 Xcode·Epic·UE 설치 | 🔵 진행 중(2026-11-27): 빌드·자동화 39 Success·패키지 `.app` 통과, Astra 레인 빌드 막힘은 [#132](https://github.com/wooklym/golmok/pull/132)로 수정(main 새 체크아웃 Mac 재확인 대기)·창 모드 에디터·PIE 확인 남음 |

상태 칸은 2026-10-09 기준 요약이다. 정본은 `plan/STATUS.md` 트랙 1B·병행 트랙이다.

### 5.3 트랙 1C — 촬영·데이터·구매 (사용자)

| C | 내용 | 가이드 | 언제 |
|---|---|---|---|
| C-01 | ⏸ 보류 — D-031. 아이폰 리허설(사진 20장 + 영상 1분) → EXIF 점검 | `capture/01` §4-C | 실촬영 트랙을 다시 켤 때 |
| C-02 | ⏸ 보류 — D-031. 골목 촬영 누적(가는 곳마다), 홈 Zone 후보 골목 1곳 이상(사진 약 1,300장, 영상 15분+) | `capture/01`, `captures/INDEX.md` | 실촬영 트랙을 다시 켤 때 |
| C-03 | 베이스맵 데이터 다운로드(GIS건물통합정보 서울 SHP, NGII DEM·정사영상) | `runbooks/pc-setup.md` §5 | V-01 이후 |
| C-04 | 하드웨어·소프트웨어: GPU/저장장치/RAM 업그레이드 여부 결정(D-006), Postshot Studio 구독, XGRIDS 라이선스 문의 | `research/07` §2, D-006, D-009 | 스파이크 전 |
| C-05 | ⏸ 보류 — D-031. 실내 동의: 카페 등 1곳 서명 → 실내 촬영 | `outreach/interior-consent-form-draft.md`, `capture/02` | 실촬영 트랙을 다시 켤 때 |
| C-06 | ⏸ 보류 — D-031. S-Map 문의 발송(병행), 회신 관리 | `outreach/smap-inquiry-draft.md` | 소유자가 원할 때(선택) |
| C-10 | (D-031) 베이스맵 원천 데이터: 옛 PC `%USERPROFILE%\golmok_data\`(vworld·ngii)를 Mac으로 옮기거나 다시 받기 — 서울 GIS건물통합정보 `AL_D010_11_<기준일>.zip`(V-World 로그인), 수치지형도 Ver2.0 1:5,000 6도엽·공개DEM `37608`·정사영상 2025 25 cm `37608077`·`078`(국토정보플랫폼 로그인·신청서 동의, INNORIX Mac 지원 [미확인]), (새) 국토교통부_도로중심선(data.go.kr 15146878, 받는 경로 [미확인]) | `runbooks/pc-setup.md` §5, D-031 | 서울 룩 2판(WP-28) 전 |
| C-11 | (D-031) 사실 확인: 수치지형도 Ver2.0 1:5,000의 공공누리 유형(국토정보플랫폼 다운로드 화면·신청서 문구) — 5 m DEM(D-012)과 도로경계·보도 레이어의 근거 | D-031 ⑤ | 아무 때나(빠를수록 좋음) |

### 5.4 의존성 그래프 (핵심 경로)

```
WP-01 → WP-02 → WP-03 → WP-06 ─┐
             └→ WP-04 → WP-05 ─┤
             └→ WP-07 ─────────┤
V-01 (PC 셋업) ← 사용자 설치     ├→ V-03/V-04 (PC 검증) → M2
C-03 (데이터) → V-02 → M3       │
C-01 → C-02 (촬영) ─────────────┴→ V-05 (스파이크) → M4 (D-010) → V-06 → M5 → C-05 → M6 → M7
```

- **핵심 경로는 사용자 촬영(C-02)과 PC 셋업(V-01)**이다. 클라우드 트랙(1A)은 이와 독립이라 먼저 끝낼 수 있다.
- D-010이 정해지기 전에는 Zone 시각 레이어 포맷을 코드에 고정하지 않는다. WP-04의 Zone 로더는 **메시(Nanite) 경로를 기본**으로 구현하고, splat 레이어는 플러그인 액터를 붙일 수 있는 확장점만 둔다.
- **위 그래프는 2026-12-02 D-031 전의 것이다**(실촬영 트랙 — 보류). 새 핵심 경로는 아래와 같다. 소유자 촬영이 빠졌고, 핵심 경로는 Opus 세션의 룩 작업과 영록의 Mac 확인이다.

```
P2 ✅ 실 임포트 → P4 시작 지점(J-50 ✅·J-53·J-54) ─┐
P5 ✅ → P6 서울 룩 1차 ─────────────────────────────┼→ A: 플레이할 수 있는 임시 동네
P7 ✅ → P8 선택 화면·키 안내 ────────────────────────┘
WP-22 구역 선정 → WP-23 길바닥 ─┬→ WP-25 거리 소품 ─┐
              └→ WP-24 근경 파사드 키트 → WP-26 가상 간판 ─┼→ M4(룩 채점) → B: 서울 룩 2차 → M5
C-10 원천 데이터(소유자) → WP-28 원천 2판 ───────────────────┘
WP-24 → WP-27 가상 가게 실내 → M6 → WP-29 폴리시·성능·고지 → M7
```

### 5.5 D-031 작업 꾸러미 (2026-12-02, 새 핵심 경로)

원칙: 룩·조작감·품질 판정은 Opus 세션(D-020). 재환은 설계 패치가 있는 순수 로직 + 시험만(D-024 — 화면 판정·fps 근거 아님). 새 코드는 Claude 레인(`Content/Python/golmok/`, `tools/golmok_tools/basemap/`, 새 폴더)에 두고 핫스팟을 피한다(§7.6). CC0 에셋은 채택할 때마다 파일별 출처·URL·확인일을 D-002 꼴로 적고, 재배포가 허용되는 CC0 원본만 LFS로 커밋한다(Fab 원본은 공개 저장소 금지). 구역 레벨은 생성 스크립트 + 커밋된 CC0 원본으로 다시 만들 수 있게 한다 — 그러면 D-028 ⑤의 `GameDefaultMap` 재검토 조건이 열린다.

| ID | 내용 | 크기 | 누가 | 선행 |
|---|---|---|---|---|
| P4 마감 | 시작 지점: J-50 `run(spawn=…)`(병합) + J-53 `import-basemap.sh --spawn` + J-54 `spawn-candidates` → Opus가 자리를 고르고 영록이 헤드리스 확인 | S | 재환 + Opus + 영록 | J-50 |
| P6 | 서울 룩 1차: 노출·흐림 기본 조명·초록 방수 옥상·벽돌 줄눈·방범창·실외기·지면 색 보정 | M | Opus(재환은 HLSL 정적 시험) | P5 |
| P8 | 최소 Canvas 캐릭터 선택 화면·키 안내(D-028 ⑤) | M–L | Opus | P7 |
| WP-22 | 구역 선정·룩 목표: 연남 구역 경계(200~300 m, 교차로 1~2) GeoJSON, 시작 지점, 룩 채점표(§3 M4), 참고 기준(공공데이터와 서울 주택가 일반 특징만 — 거리뷰 사진은 쓰지 않음) | S | Opus | — |
| WP-23 | 길바닥: 1판은 빌드 출력의 건물 윤곽 사이 공간에서 차도·보도 폴리곤, 턱 15 cm·배수구·맨홀 메시, CC0 아스팔트·보도블록, 정사영상은 색 마스크로만; 2판은 도로중심선·원본 정사영상(WP-28) | L | 설계·룩 Opus / 순수 기하(폴리곤 오프셋·턱 메시·UV) 재환 | WP-22 |
| WP-24 | 근경 파사드 키트(구역 안 건물만): 창 개구부 깊이·창틀·방범창·실외기·발코니·옥탑·물탱크·1층 상가(셔터·유리)·담장/대문, 용도·층수 규칙, CC0 PBR 8~12종 + 데칼 | L | Opus / 재환(Python 기하 생성기 순수 부분) | WP-22, P6 |
| WP-25 | 거리 소품: 전신주·변압기·전선(현수선)·가로등·자판기·화분·분리수거·주차 고깔·볼라드 — 절차 생성 메시 + CC0 재질, 중심선 따라 배치 규칙 | M | Opus / 재환(배치 규칙 순수 함수) | WP-23 |
| WP-26 | 가상 간판: 가상 상호 생성기(단어 목록, 실재 상호 금지 사람 검수), OFL 한글 글꼴 → 텍스처 아틀라스, 가로형·돌출·창문 시트 3유형, 밤 발광 | M | Opus / 재환(생성기·아틀라스 순수 부분) | WP-24 |
| WP-27 | 가상 가게 실내 1곳: 구역 안 1층 상가 윤곽 → 절차적 방·카운터, Poly Haven CC0 가구·소품, 실내 조명 오버레이, `interior_setup`·포털 | L | Opus | WP-24 |
| WP-28 | 원천 데이터 2판: 원본 정사영상·도로중심선 반영, 건물 속성 `inspect`(사용승인일·구조 컬럼이 있으면 연대별 벽재), 수치지형도 레이어는 C-11 확인 뒤 | M | 재환(도구) + Opus | C-10, C-11 |
| WP-29 | 폴리시·성능·고지·M7: 시간대 4종·흐림 기본, 반복 줄이기, `golmok-perf` Mac 기준(§6 G4), 패키지 시작 맵, `Credits/` 고지(공공누리 1유형·CC0·OFL·Cesium NOTICE), 회고 | M | Opus + 영록 | 위 전부 |

---

## 6. 검증 게이트

| 게이트 | 어디서 | 통과 조건 | 실패 시 |
|---|---|---|---|
| **G1 클라우드** | GitHub Actions + 세션 내 pytest | pytest·ruff 통과, 설정 파일 유효, 문서 링크 유효 | 같은 세션에서 수정 후 재실행 |
| **G2 빌드·PIE** | PC 세션(2026-11-27부터 Mac 세션, D-022) | `build.ps1` 성공(Mac: `./tools/ue/build.sh`·`./tools/ue/test.sh` 성공), PIE에서 런북 체크리스트 전부 통과, `Golmok.log` 에러 0 | PC 세션이 수정·커밋. 설계 변경이 필요하면 STATUS에 기록 → 다음 클라우드 세션 |
| **G3 실데이터** | PC 세션(Mac 세션; 재구성 도구는 D-022 ④ 결정 뒤) | 실 SHP/DEM/사진/PLY로 도구 실행 성공, 결과 육안 확인. D-031: 실 공공데이터(건물·지형·정사영상·도로중심선)와 채택한 CC0 에셋으로 도구가 끝까지 돌고 결과를 확인(사진·PLY는 실촬영 트랙) | 도구 수정 |
| **G4 품질·성능** | PC 세션(Mac 세션) + 사용자 채점 | ROADMAP 품질 목표 fps(Mac은 같은 세션 기준선 비교, RTX 5060 수치는 이력), 스크린샷 채점표(`research/08`). **D-031 ⑥(제안, 소유자 결정 대기)**: Windows 기계가 없는 동안 M7 성능은 Mac M5 Max — 구역 고정 경로, 2560×1440 `-RenderOffscreen`, TSR, 평균 ≥ 60 fps·1 % low ≥ 45 fps·GPU ≤ 14 ms, 재환 모델을 내린 상태. Windows 목표 GPU 측정은 공개 전(Phase 3). 채점은 §3 M4의 12항목 룩 채점표(Opus, 소유자 채점 우선) | 튜닝 반복, 필요하면 D-031 ② 재검토 |
| **G5 프라이버시·법** | 사용자 + 세션 | 렌더 결과 얼굴·번호판 누락 0(재검사 도구), 동의서 기록, 보안시설 회피 확인. **D-031**: 촬영물이 없으면 블러 재검사·동의서는 해당 없음 — 대신 간판 문자열이 모두 가상 상호 생성기 출력이고 실재 상호와 겹치지 않음(사람 검수), 실제 인물 0, `Credits/` 출처 고지(공공누리 1유형·CC0 기록·OFL 글꼴·Cesium NOTICE) 완비 | 재블러·재촬영·Zone 보류. D-031: 간판·고지 수정 |

---

## 7. 세션 운영 프로토콜 (트랙 1A)

### 7.1 브랜치·PR
- 통합 브랜치: **`claude/hopeful-allen-f0a0jb`** (PR #1 브랜치를 그대로 잇는다. PR #1이 먼저 병합되면 이 PR의 diff는 자기 변경만 남는다. **PR #1은 squash가 아니라 merge commit으로 병합**하는 것을 권장한다. add/add 충돌을 피하기 위해서다.)
- 모든 WP 세션은 이 브랜치에서 시작해 이 브랜치로 push한다. 세션은 순차 실행이므로 충돌이 없다. 새 PR은 만들지 않는다(이미 열린 PR을 쓴다).
- 커밋 단위: WP당 1~3개, 메시지 접두어 `WP-0N:`. `main` push·병합·force-push·히스토리 재작성 금지.

### 7.2 세션 시작·종료 절차 (각 WP 세션이 따른다)
1. 읽기: `CLAUDE.md` → `docs/DEVELOPMENT-PLAN.md` §2·§7 → `docs/plan/STATUS.md` → 자기 `docs/plan/WP-0N-*.md` → 관련 코드.
2. `docs/plan/STATUS.md`의 자기 WP를 `🔵 진행 중`으로 바꾸고 세션 ID를 적어 첫 커밋에 포함한다.
3. 구현·테스트. 라이선스가 있는 새 의존성은 원문을 확인하고 `DECISIONS.md` D-002 표에 추가한다.
4. 완료 기준을 전부 만족하면: 테스트 통과 로그를 WP 문서 "결과"에 요약, `STATUS.md`를 `🟡 코드 완료·PC 검증 대기`(UE 코드) 또는 `🟢 완료`(클라우드에서 완전 검증 가능한 것)로 갱신, `ROADMAP.md`의 해당 행 상태 갱신, PC 검증이 필요하면 `runbooks/pc-verify-<wp>.md` 작성.
5. 마지막 커밋 메시지에 "다음 세션 인계" 3줄(한 것, 남은 것, 주의)을 넣고 push.
6. 완료 기준을 못 채우면 `🔴 막힘`으로 표기하고 원인·시도한 것·필요한 결정을 STATUS에 적는다. 부분 산출물도 push한다.

### 7.3 세션 프롬프트 템플릿
```
당신은 Golmok 프로젝트의 WP-0N 담당 세션이다. 저장소의 CLAUDE.md, docs/DEVELOPMENT-PLAN.md(§2, §7),
docs/plan/STATUS.md, docs/plan/WP-0N-<name>.md를 먼저 읽고, WP-0N을 처음부터 끝까지 구현한다.
브랜치 claude/hopeful-allen-f0a0jb에서 작업하고 같은 브랜치로 push한다. 새 PR을 만들지 않는다.
완료 기준·산출물·검증 방법은 WP 문서를 따른다. 끝나면 STATUS.md와 WP 문서 "결과"를 갱신한다.
사용자 확인이 필요한 일(결제, 약관, 스택 변경)은 하지 말고 STATUS에 "결정 필요"로 적는다.
```

### 7.4 모델·예산·시간
- **모델 정책(2026-09-29 소유자 지시 D-020, 반드시 준수; 2026-09-27 규칙을 대체)**: **모든 작업을 Claude Opus 5.5로 한다.** 코딩은 Opus + ultracode(멀티 에이전트 워크플로: 구현 → 적대적 검증)로 UE C++, 에디터 Python, 도구, 테스트, 런북, CI 수정을 한다. 게임 설계(설계 패널·"설계 (확정)" 절), 게임성(비주얼·플레이 감각) 판단(룩 검증·스파이크 판정·폴리시 결정·D-0xx 제안), Astra PR의 코드·설계 리뷰, 조사·다운로드·문서·단순 도구·CI, 오케스트레이션·병합도 Opus로 한다. 다른 모델로 세션·서브에이전트를 만들지 않는다. 이력: WP-04~09·WP-12는 옛 규칙(Unreal·게임성 영향 작업 = Fable ultracode)으로, 2026-09-27~29의 설계·품질 판단은 2026-09-27 규칙(설계 = Fable 5.1)으로 실행했고 그 기록은 그대로 둔다. 이전 지시 "검증 단계는 Opus"(2026-09-24)는 그대로다.
- **ChatGPT Astra 병행(2026-09-26 사용자 결정)**: ChatGPT Astra도 §7.6 레인 안에서 UE C++를 포함한 구현을 맡는다. Astra 변경은 병합 전에 **Opus ultracode 적대적 코드 리뷰**를 거치고, 게임 설계·품질 가설을 바꾸면 **Opus 설계 리뷰**를 더한다(D-020 모델 정책). PC 런북 검증은 Claude WP와 같이 병합 뒤 `🟡 코드 완료·PC 검증 대기` 상태에서 PC 세션이 한다. 엔진 안 품질의 최종 판단(룩 검증, 스파이크, 폴리시)은 Claude(Opus)가 한다(D-020).
- **재환(로컬 LLM) 병행(2026-11-28 소유자 지시, D-024)**: 로컬 LLM 세션 재환(qwen3.8-flash-next / LM Studio)이 오케스트레이터가 배정한 과제를 구현한다. 위 모델 정책("다른 모델로 세션·서브에이전트를 만들지 않는다")에 대한 소유자의 명시적 예외이고 **재환의 구현에만** 적용된다. 재환 PR의 리뷰(Opus 적대적 리뷰, 재현으로), 설계, 품질 판단은 Opus(서브에이전트)로 하고, 오케스트레이션·병합은 Claude 오케스트레이터 세션(영록)이 한다 — 영록은 현재 Fable 5.2 세션이다(D-022 ⑨·D-024 "정직한 기록"의 D-020 편차, 소유자가 바로잡을 수 있다)(§7.7).
- 권한 모드: auto. 세션당 예상 1~3시간(ultracode 세션은 더 길 수 있다).
- 오케스트레이션: 설계 세션(이 문서를 쓴 세션)이 WP 세션을 하나씩 만들고, 끝나면 브랜치를 받아 pytest·STATUS·CI를 확인하고, 조건(CI 초록·충돌 없음·STATUS 🟢/🟡)을 만족하면 PR을 merge commit으로 병합한 뒤(사용자 승인 2026-09-24) 다음 세션을 만든다.
- 실패·중단 시: 같은 WP를 새 세션으로 다시 시작한다. STATUS의 인계 메모 덕분에 이어서 할 수 있다.

### 7.5 코드 규칙 (WP 공통)
- Python: 3.11+, `ruff` 통과, 타입 힌트, 순수 함수 우선, 외부 도구(ffmpeg 등)는 서브프로세스 경계에서만. 테스트는 `tools/tests/`, 합성 데이터는 테스트 코드 안에서 생성(픽스처 파일 최소).
- UE C++: 모듈 `Golmok` 안에 폴더별(`Geo/ Zones/ Portals/ Lighting/ Debug/`). 엔진 5.8 공개 API만, 플러그인(Cesium, XGRIDS)에 **컴파일 의존 금지**(런타임에 클래스 이름으로 찾거나 Python이 연결). `UPROPERTY(Config)`로 ini 설정. 로그 카테고리 `LogGolmok`. 새 모듈 의존은 `Golmok.Build.cs`에 추가하고 WP 문서에 이유를 적는다.
- Unreal Python: `unreal` 모듈 호출은 얇은 어댑터 함수로 감싸고, 계산 로직은 순수 함수로 분리해 클라우드에서 단위테스트한다.
- 문서: 한국어. 사실은 확인 수준 표기([확인]/[2차]/[미확인]).

### 7.6 에이전트 협업: Claude ↔ ChatGPT Astra (2026-09-26 사용자 결정)
사용자는 ChatGPT Astra(이하 Astra)를 Claude(Opus; D-020)와 함께 쓴다. Astra 쪽 상시 규칙은 저장소 루트 [`AGENTS.md`](../AGENTS.md)에 있다. 이 절은 두 쪽이 같이 지킨다. 목표는 두 가지다. **파일이 겹치지 않게 나누고**, 겹치더라도 **기계적으로 풀 수 있게** 한다.

**역할**

| | Claude(Opus 5.5 — ultracode 코딩·리뷰·설계·품질 판단 전부, D-020) | ChatGPT Astra |
|---|---|---|
| 맡는 일 | 기존 WP 순서(WP-12~17), Astra PR 적대적 리뷰와 병합, 엔진 안 품질 판단(룩 검증·스파이크·폴리시), 공유 문서 갱신 | 배정받은 레인의 WP(조사·설계·코드·테스트·런북, UE C++ 포함), 컨셉 이미지 |
| 브랜치 | `claude/*`(WP 통합 브랜치 `claude/hopeful-allen-f0a0jb`), 로컬 검증 머신(2026-11-27부터 Mac, D-022)은 이름 그대로 `pc/*` | `astra/<wp>-<주제>`(예: `astra/wp-18-design`) |
| 병합 | §7.4 오케스트레이션 | 스스로 병합하지 않는다. Claude 리뷰(Opus 코드 + 필요 시 Opus 설계) → (A) 해소·CI 초록 → 병합 세션이 merge commit으로 병합. 사용자 승인은 되돌릴 수 없는 일이 얽힌 PR에만(D-019, 2026-09-27) |

**레인(파일 소유)**: 레인 주인만 그 파일을 고친다. 새 레인은 사용자나 오케스트레이터가 WP를 배정할 때 이 표에 더한다. 예외(D-019, 2026-09-28): PC 검증 세션은 레인 런북(`docs/runbooks/pc-verify-*.md`)의 결과 칸·확인 명령·실행 기록 절을 고칠 수 있다(코드·설정·에셋은 아님). D-022(2026-11-27) 뒤에는 Mac 검증 세션에 같은 예외가 적용된다. 확인 명령 절에 Mac 명령을 덧붙이는 것도 여기에 든다.

| 레인 | 주인 | 경로 |
|---|---|---|
| 캐릭터(WP-18) | Astra | `unreal/Golmok/Source/Golmok/Characters/`, `Source/Golmok/Tests/GolmokCharacterRoster*.cpp`, `unreal/Golmok/Config/Golmok/characters.json`, `tools/tests/test_ue_character_roster*.py`, `tools/tests/test_ue_config_characters.py`, `tools/tests/fixtures/ue/charactermath*`, `docs/design/character-*`, `docs/spec/characters*`, `docs/research/11-*`, `docs/plan/WP-18*`, `docs/runbooks/pc-verify-wp18*`, `docs/outreach/character-*`, `docs/images/characters/` |
| 오디오(WP-13·WP-17) | Astra (2026-09-27 배정, `docs/plan/astra-tasks.md`) | `unreal/Golmok/Source/Golmok/Audio/`, `Source/Golmok/Tests/GolmokAudio*.cpp`, `unreal/Golmok/Config/Golmok/audio.json`, `unreal/Golmok/Content/Golmok/Audio/`, `unreal/Golmok/Content/Python/golmok/audio_import.py`(+ `audio_pure.py`), `tools/scripts/make_placeholder_audio.py`, `tools/tests/test_ue_audio*.py`, `tools/tests/test_ue_config_audio.py`, `tools/tests/test_ue_python_audio_import.py`, `tools/tests/test_make_placeholder_audio.py`, `tools/tests/audio_weighting.py`, `tools/tests/fixtures/ue/audiomath*`, `docs/research/10-*`, `docs/plan/WP-13*`, `docs/plan/WP-17*`, `docs/runbooks/pc-verify-wp13*`, `docs/capture/03-*` |
| 기존 게임 시스템 | Claude(Opus) | `Source/Golmok/{Geo,Zones,Portals,Lighting,Debug,Photo}/`, `Player/`(파일이 모두 핫스팟이라 아래 훅 규칙을 따른다), 그 밖의 `Source/Golmok/Tests/*`, `Config/Golmok/*.json`(위 캐릭터 파일 제외), `unreal/Golmok/Content/Python/golmok/`, 기존 `tools/tests/*`(아래 핫스팟 제외) |
| 파이썬 도구 | 배정한 쪽 | `tools/golmok_tools/<모듈>/` 모듈 단위 |
| 문서 | 작성자 | 자기 WP 문서와 자기가 만든 research·design·runbook 문서 |

**공유 핫스팟 파일**: 두 쪽 모두 고칠 수 있지만 충돌이 잘 나는 파일이다.
- 코드·설정: `Source/Golmok/Player/GolmokCharacter.{h,cpp}`, `Player/GolmokPlayerController.{h,cpp}`, `GolmokGameMode.{h,cpp}`, `Golmok.Build.cs`, `Config/Default*.ini`, `tools/pyproject.toml`, `.github/workflows/ci.yml`, `tools/scripts/check_repo.py`, `.gitattributes`, `.gitignore`
- 등록 목록 테스트: 모듈 전체를 고정 목록과 정확히 비교하는 테스트다. 새 콘솔 명령, 새 모듈 의존, 새 소스 폴더를 더하면 이 목록에 한 줄을 더해야 한다.
  - `tools/tests/test_ue_wp09_fixture.py`의 `CONSOLE_COMMANDS`(모든 `FAutoConsoleCommandWithWorldAndArgs` 이름)와 `BUILD_CS_*`
  - `tools/tests/test_ue_zone_fixture.py`의 `CONVENTION_FOLDERS`
- 문서: `docs/plan/STATUS.md`, `docs/DECISIONS.md`, `docs/ROADMAP.md`, `docs/DEVELOPMENT-PLAN.md`, `CLAUDE.md`, `AGENTS.md`, `README.md`, `tools/README.md`

핫스팟 규칙:
1. **먼저 피한다.** 자기 폴더의 서브시스템, 엔진 델리게이트(예: `APlayerController::OnPossessedPawnChanged`), 자기 콘솔 명령, 자기 JSON 설정(`Config/Golmok/<기능>.json`)으로 해결할 수 있으면 핫스팟을 고치지 않는다.
2. **못 피하면 훅(hook)으로 최소 수정한다.**
   - 기존 줄은 고치거나 옮기거나 다시 포맷하지 않는다. 새 줄만 더한다. 기존 줄을 꼭 고쳐야 하면 PR 설명에 이유를 적는다.
   - 새 줄은 파일이나 섹션의 끝에 표지로 감싸 둔다: C++ `// [WP-NN hook] …` ~ `// [/WP-NN hook]`. 클래스 멤버는 클래스 본문의 끝(`};` 앞)에 둔다. ini는 자기 섹션을 파일 끝에 둔다. Build.cs는 모듈 이름 한 줄과 이유 주석 한 줄이다. Python 목록은 원소 한 줄을 목록 끝에 더하고 줄 끝에 `# [WP-NN hook] <이유>`를 단다.
   - 훅은 **별도 커밋**(`WP-NN: hook <파일>`)으로 둔다. 충돌이 나면 그 커밋만 새 main 위에 다시 적용한다.
3. **공유 문서는 Claude 쪽이 고친다.** Claude WP 세션은 지금처럼(§7.2) STATUS의 자기 행, ROADMAP, D-002 표를 제자리에서 고친다. 공유 문서에는 훅 표지를 쓰지 않는다. Astra는 자기 WP 문서 끝의 "병합 시 반영" 절에 문안을 두고, 병합하는 Claude(Opus) 세션이 옮긴다. STATUS의 Astra 행은 "병행 트랙" 절에 따로 두어 다른 표와 붙지 않게 한다.
4. **유니티 빌드 이름**: 모듈은 유니티 빌드라 .cpp들이 이어 붙는다. 파일 범위 도우미는 익명 namespace 대신 자기 이름의 namespace(예: `GolmokCharacters`)에 둔다. 두 브랜치가 각자 통과해도 병합 뒤 이름이 겹치면 빌드가 깨진다(`tools/tests/test_lighting_presets.py`의 모듈 전체 검사는 익명 namespace만 잡는다).
5. **번호**(WP, V, D, research 번호)는 STATUS에 예약된 것만 쓴다. 새 번호가 필요하면 "병합 시 반영"에 예약 요청으로 적는다. 두 쪽이 같은 번호를 쓰면 먼저 병합된 쪽이 그 번호를 갖는다.

**동기화**
- 착수할 때와 PR을 올리기 전에 `git fetch origin`을 하고, 열린 브랜치가 같은 파일을 건드리는지 본다: `git diff --stat origin/main...origin/<브랜치>`(특히 `claude/hopeful-allen-f0a0jb`, `pc/*`, `astra/*`). 겹치면 PR 설명에 적는다.
- main을 따라갈 때는 자기 브랜치에 `git merge origin/main`을 한다. push한 브랜치는 rebase나 force-push를 하지 않는다.
- PR은 WP 단계마다 작게 나눈다. 커밋 순서는 ① 자기 레인 파일 ② 훅 ③ 문서다.
- 리뷰를 요청하기 전에 main과 충돌이 없는 상태로 만든다.

**충돌 해결**: 나중에 병합하는 쪽이 자기 브랜치에서 푼다.

| 파일 | 해결 |
|---|---|
| 상대 레인 파일 | 레인 주인의 버전을 그대로 쓴다. 내 의도가 필요하면 훅이나 후속 PR로 다시 넣는다 |
| 레인 런북의 PC 결과 칸·확인 명령·실행 기록 절 | 양쪽을 살린다 — PC 세션이 채운 결과·§7 실행 기록은 버리지 않고, 레인 주인의 절차 문장 변경도 유지한다(V-10 [#54](https://github.com/wooklym/golmok/pull/54) 방식) |
| 핫스팟의 훅 블록 | 양쪽을 다 살린다(서로 독립된 추가 줄이다). main 쪽 블록을 먼저 둔다 |
| STATUS·DECISIONS·ROADMAP·DEVELOPMENT-PLAN | main 버전을 받고 내 행·항목만 다시 넣는다 |
| 생성물·픽스처 | 손으로 합치지 않고 생성기로 다시 만든다(예: `tools/scripts/make_index_fixture.py`, `make_synthetic_zone.py`) |
| 번호 | 먼저 병합된 쪽이 갖는다. 나중 쪽이 번호를 바꾼다 |

해결한 뒤에는 게이트를 다시 돌린다: `ruff check`, `ruff format --check`, `pytest -q`, `check_repo.py`. C++을 건드렸으면 가능할 때 `tools/ue/build.ps1`과 `tools/ue/test.ps1`도 돌린다(Mac은 `./tools/ue/build.sh`와 `./tools/ue/test.sh`, D-022). 해결 커밋 메시지는 `merge origin/main: <충돌 파일> — <해결 방법>`이다.

**Astra PR 리뷰·병합**
- **소통 채널(2026-09-27)**: 고정 이슈 [#30](https://github.com/wooklym/golmok/issues/30) + PR 코멘트(AGENTS.md §10). 오케스트레이터는 과제·리뷰 요약·병합 알림을 이슈 코멘트 `[오케스트레이터 → Astra]`로, Astra는 push/완료/질문/세션 종료를 `[Astra → 오케스트레이터]`로 남긴다. 소유자 승인은 되돌릴 수 없는 일(D-019)이 얽힌 PR에만 필요하고, Claude 세션의 말 또는 PR의 `[소유자 승인]` 코멘트로 온다(Astra는 쓰지 않음); 그 밖의 PR은 리뷰 (A) 해소·CI 초록이면 오케스트레이터가 바로 병합한다. 리뷰·승인·병합은 비동기이며 Astra는 기다리지 않고 다음 과제를 시작한다. 오케스트레이터는 체크인(약 1시간)마다 이슈 #30을 읽는다.
- Astra PR 설명: 요약, 레인 파일 목록, 훅 목록(파일·표지), "병합 시 반영" 위치, 테스트 결과, 겹치는 브랜치.
- 병합 흐름
  1. Opus ultracode 적대적 코드 리뷰를 받는다(필수). 게임 설계·품질 가설을 바꾸는 PR은 Opus 설계 리뷰를 더한다. 결과는 PR 리뷰 코멘트로 남긴다.
  2. 확정 결함은 Astra가 자기 브랜치에서 고친다. 사용자가 지시하면 Claude(Opus)가 직접 고친다.
  3. 되돌릴 수 없는 일(지출·라이선스 약정·외부 공개·삭제, D-019)이 얽힌 PR만 사용자가 승인한다(Claude 세션에서 말하거나 PR에 `[소유자 승인]` 코멘트). 그 밖의 PR은 1·2가 끝나고 CI가 초록이면 바로 4로 간다(2026-09-27).
  4. Astra가 push를 멈춘 것을 확인한다. 병합 세션(오케스트레이터)이 Astra 브랜치에 **마지막 커밋 하나**(`WP-NN: 병합 시 반영 (Opus)` — 커밋 제목은 관례; 2026-09-29 이전 커밋은 `(Fable)`)를 더한다. 이 커밋은 리뷰 요약을 WP 문서 "리뷰" 절에, "병합 시 반영" 문안을 STATUS·DECISIONS·ROADMAP·DEVELOPMENT-PLAN에 옮긴다. Claude가 Astra 브랜치와 레인 파일을 고치는 유일한 예외다.
  5. merge commit으로 병합한다. PC 검증은 병합 뒤 🟡 상태에서 한다(§7.4).
- 스택 PR(앞 단계 PR 위에 쌓은 PR)은 앞 단계 브랜치를 base로 연다. 앞 PR부터 병합한다. 앞 PR이 병합되면 base를 `main`으로 바꾸고 `git merge origin/main`을 한다.
- 리뷰 세션 프롬프트 템플릿:
```
당신은 Golmok의 Astra PR 리뷰·병합 세션이다(코드 리뷰는 Opus 5.5 ultracode, 설계 부분도 Opus 5.5 — D-020). CLAUDE.md, DEVELOPMENT-PLAN §7.4·§7.6,
AGENTS.md, 브랜치 astra/<…>의 WP 문서와 diff를 읽는다. 레인·훅 규칙 위반, 정확성, 게임 품질, 라이선스를
적대적으로 검증하고 결과를 PR 리뷰 코멘트로 남긴다. 확정 결함은 Astra에게 돌려보낸다(사용자가 지시하면 직접 고친다).
(A) 해소·CI 초록이면(되돌릴 수 없는 일이 얽힌 PR만 사용자 승인 뒤, D-019) Astra가 push를 멈춘 것을 확인하고 Astra 브랜치에 마지막 커밋 `WP-NN: 병합 시 반영 (Opus)`을 더한다.
이 커밋으로 리뷰 요약을 WP 문서 "리뷰" 절에, "병합 시 반영" 문안을 STATUS·DECISIONS·ROADMAP·DEVELOPMENT-PLAN에 옮긴다.
그다음 merge commit으로 병합한다.
```


### 7.7 로컬 LLM 구현자 재환 (2026-11-28 소유자 지시, D-024)
소유자 지시 "앞으로 너가 알아서 골목 게임을 완성 될 때 까지 작업들을 재환에게 시켜줘."(2026-11-28)에 따라 오케스트레이터(영록)가 재환에게 과제를 고르고 배정한다. 과제 목록·완료 기준·작업 규칙 요약은 [`plan/jaehwan-tasks.md`](plan/jaehwan-tasks.md), 규칙 원본은 저장소 밖 메모리 파일(`jaehwan-working-rules.md`)이다.
- **누구**: 소유자 Mac의 로컬 LLM 세션(qwen3.8-flash-next, LM Studio, Claude Code 하네스). worktree `~/projects/golmok-jaehwan`에서만 일한다. 메인 체크아웃은 읽기 전용이다.
- **브랜치**: `local/jaehwan-<주제>`(origin/main 기준). 다른 쪽은 이 브랜치에 커밋하지 않는다. §7.6 "동기화"의 겹침 확인 대상에 `local/*`도 넣는다.
- **과제**: 좁고 명령으로 검증되는 일만 — 도구·테스트·CI, 자기 worktree의 UE 빌드·헤드리스 테스트·검증용 패키지, 열린 카드의 헤드리스 단계와 [미확인] 행. 과제마다 허용 파일을 정한다. Astra 레인 파일과 공유 문서는 고치지 않고, 핫스팟은 과제가 허용한 훅 블록으로만 고친다. 게임 설계·룩·조작감 판정, D-019의 되돌릴 수 없는 일, 소유자만 할 수 있는 일은 맡기지 않는다. 설계가 필요한 과제는 Opus 설계 메모를 먼저 쓴다.
- **소통**: 세션 간 메시지와 PR 코멘트. 이슈 #30은 Astra 채널이다.
- **리뷰·병합**: 재환은 병합하지 않는다. PR 본문에 "제출 전 점검표"(작업 규칙 1~12)를 넣고 CI 모든 행이 초록일 때 보고한다. 오케스트레이터(영록)가 Opus 서브에이전트로 적대적 리뷰를 **재현으로** 하고, 실수마다 규칙 번호를 적는다. 새 종류의 실수면 규칙을 더한다. (A)가 해소되고 CI가 초록이면 merge commit으로 병합하고, 병합 커밋에 작성자(재환)와 리뷰 id를 적는다. 공유 문서(STATUS "병행 트랙 — 재환" 등)는 병합한 Claude 세션이 고친다.
- **측정**: 재환의 추론이 같은 GPU·통합 메모리를 쓰므로, 재환이 잰 fps·GPU 수치는 판정 근거로 쓰지 않는다. GUI·`-game`·패키지 실행은 GUI 잠금(`"$TMPDIR/claude/gui-foreground.lock"`)을 따른다.

---

## 8. 리스크와 대응

| # | 리스크 | 영향 | 대응 | 트리거 |
|---|---|---|---|---|
| R1 | 클라우드에서 쓴 UE C++가 5.8 API와 안 맞음 | 빌드 실패 | 보수적 API만 사용, PC 검증 런북, PC 세션이 수정 권한 | 빌드 에러 |
| R2 | 재구성 도구(RealityScan·Postshot)와 XGRIDS LCC4Unreal이 macOS 미지원(2026-11-27 D-022; 이전 리스크는 RTX 5060 8GB의 Postshot 품질 한계). 2026-11-27 D-023 무료 Mac 대체(COLMAP·Object Capture·Brush·Cesium)는 공개 데이터 스모크만 통과 — 골목 규모 품질·시간·좌표 공유는 [미확인] | 스파이크·D-010 지연, Mac 경로의 품질이 Windows 경로에 못 미칠 수 있음 | D-023: 무료 후보로 V-05 진행([mac-recon.md](runbooks/mac-recon.md)). 품질 미달이면 지출 대안(Metashape, 클라우드 Windows GPU, NVIDIA 머신) — 소유자 결정 | V-05 측정 결과 |
| R3 | 촬영 지연(날씨·시간) | 핵심 경로 지연 | 클라우드 트랙을 먼저 끝내 대기 시간 최소화. 리허설로 재촬영 방지 | C-02 미완 |
| R4 | XGRIDS 배포 라이선스 불명 | D-010 (c) 채택 불가 | 문의(D-009), 대안 Volinga, 최악은 (a) 메시 단독 | 회신 없음 |
| R5 | 메시 경로 텍스처에 구운 조명 → Lumen 부자연 | 품질 | 흐린 날 촬영, delight 도구 평가(스파이크) | 채점 저조 |
| R6 | 홈 Zone 실내 동의 실패 | M6 지연 | 후보 3곳 접촉, 조건(크레딧 표기) 제시 | 거절 |
| R7 | Git LFS 용량·대역폭(10GiB) 초과 | 비용 | 게임용 파생물만 LFS, 대용량은 저장소 밖 | 경고 메일 |
| R8 | 법률(보안시설·초상권·저작권) | 공개 불가 | 비공개 MVP, 05 문서 자문 항목, 공개 전 자문(D-009) | 공개 결정 시 |
| R9 | Opus 세션 실패·중단·요금 한도 | 일정 | 재시작 프로토콜(§7.4), STATUS 인계 | 세션 실패 |
| R10 | (D-031) 절차·CC0 구역이 "깨끗한 세트장"으로 보임 — 그 골목만의 때·덧댄 배관·전단·실제 간판이 없다 | 품질(근경 사실감) | CC0 스캔 재질 4K + 데칼 층, 건물별 노화값, 흐림 기본 조명, 구역 안 공들인 자리 2~3곳, 반복 규칙(같은 모듈 연속 3 이하), M4 채점 | M4 채점 < 3.5 |
| R11 | (D-031) 수치지형도 Ver2.0 1:5,000의 공공누리 유형 [미확인] — 이미 쓴 5 m DEM(D-012)의 근거 | 라이선스 | 소유자 사실 확인(C-11). 확인 전 새 레이어 안 씀, 4유형이면 90 m 공개DEM("제한 없음")으로 되돌림 | C-11 결과 |
| R12 | (D-031) Windows 목표 GPU 측정 없음, Mac에서 Nanite·VSM은 Beta(D-022 ②) | 성능 근거 | Mac 기준 + 여유(GPU ≤ 14 ms), Windows 측정은 공개 전 — 소유자가 원하면 지출 | 소유자 결정 |
| R13 | (D-031) 원천 데이터가 Mac에 없음(옛 PC) | 서울 룩 2판 지연 | 1판은 빌드 출력만으로, 2판은 C-10 뒤 | C-10 미완 |

---

## 9. 일정 추정 (사용자 가용 시간에 따라 변동)

**D-031 다시 어림(2026-12-02 기준)** — 가정: Opus 설계·구현 세션 하루 1~2개, 영록 Mac 확인 매일, 재환 하루 작은 과제 1~3개(리뷰 포함), 소유자 원천 데이터 이전(C-10)이 1주 안(늦으면 B는 1판으로 닫음), M7 성능은 Mac 판정(D-031 ⑥ — 소유자가 받아들일 때).

| | 낙관 | 보통 | 비관 | 끝났다고 보는 기준 |
|---|---|---|---|---|
| **A** 플레이할 수 있는 임시 동네 | 2026-12-06 | 2026-12-10 | 2026-12-18 | `play.sh`(또는 패키지)로 켜면 연남 시작 자리에 서고, 캐릭터를 고르고, 룩 1차가 들어간 동네를 걷는다(P2·P4·P6·P8) |
| **B** 서울 룩 2차 | 2026-12-23 | 2027-01-08 | 2027-01-29 | 구역 길바닥·근경 파사드 키트·전신주와 전선·가상 간판이 들어가 M4 채점 통과 |
| **C** 새 M7 | 2027-01-20 | 2027-02-12 | 2027-03-19 | §3의 M5·M6·M7 기준 |

비관 쪽 위험: 재환 처리량(과제마다 리뷰 두 렌즈), Mac의 Nanite·VSM Beta 문제, 실내 룩 반복, C-10 지연. 아래 주차 표는 2026-09-24 원안(이력)이다.

| 주차 | 클라우드 트랙 | PC·사용자 트랙 |
|---|---|---|
| 1주 | WP-01~03 | V-01 셋업, C-01 리허설, C-03 데이터 다운로드, C-04 업그레이드 결정 |
| 2주 | WP-04~05 | V-02 베이스맵, C-02 첫 골목 촬영 |
| 3주 | WP-06~07 | V-03/V-04 검증, RealityScan·Postshot 첫 처리 |
| 4~5주 | (수정 대응) | V-05 스파이크 1.1 → **D-010** |
| 6~7주 | 통합 지원 코드 | V-06 골목 Zone 통합, 홈 Zone 확정, C-05 실내 동의·촬영 |
| 8주 | | 실내 Zone, 폴리시, MVP 완료(M7), 회고 |

클라우드 트랙만 보면 약 7세션(1~3시간씩)이라 2~3일 안에 끝날 수 있다. 전체 일정은 촬영과 PC 검증이 정한다.

---

## 10. Phase 2·3 개요

**Phase 2 — 확장 (MVP 회고 후 상세 계획)**
- 서버 자동화 파이프라인: COLMAP 4.2 + gsplat(D-002 준수), 충돌 메시 자동화, 정합·검수 자동 지표 → `pipeline/` (ARCHITECTURE §5). RunPod(Linux) 또는 국내 클라우드.
- Zone 백로그 일괄 처리(C-02에서 쌓인 골목들), Zone Index 서빙(정적 JSON → 필요 시 PostGIS API).
- 게임 기능(D-013~D-017 **승인** 2026-09-25): 포토 모드 확장(시간대 슬라이더·LUT·사진첩), Zone 지도·이동 + 세이브(WP-15), 날씨 비(WP-16), 현장 녹음·Zone별 소리(WP-17). 최소판·기본판(WP-12·13)은 Phase 1 1.6 선택 항목.
- 크라우드 촬영 앱(ARKit 포즈, 촬영 표시, 지오펜스), 업로드·검수 도구, 동의·신고 관리.
- 모바일 재평가.

**Phase 3 — 공개**
- 법률 자문 6항목(05 문서) 일괄, 약관·개인정보처리방침, 위치기반서비스사업 신고, 보안성 검토(제35조의6, 2026-12-03 시행).
- 랜드마크 블랙리스트·옵트아웃 레지스트리, 실내 동의 재취득(변호사 검토 양식).
- 국내 리전 호스팅(D-007), 배포 채널 결정, 공개 베타.

---

## 11. 사용자 결정·행동 대기 목록 (2026-12-02 기준; 처음 작성 2026-09-24)

| # | 항목 | 어디에 기록 |
|---|---|---|
| 1 | ~~PR #1 병합(merge commit 권장) → 이 PR 리뷰~~ → 2026-09-24 PR #1·#2 병합(merge commit) | GitHub |
| 2 | ~~PC 업그레이드 여부(GPU → 저장장치 → RAM)~~ → 2026-11-27 D-022로 Windows PC를 쓰지 않아 취소. 대신 재구성 파이프라인 Mac 대체(#12) | D-006, D-022 |
| 3 | 홈 Zone 선택(첫 촬영 후) | D-008 |
| 4 | Postshot Studio 구독, XGRIDS 문의 발송 | D-005, D-009 |
| 5 | S-Map 문의 발송 | 1.0e |
| 6 | ~~MVP 이후 게임 기능 우선순위~~ → **2026-09-25 D-013~D-017 전부 승인, 권장 우선순위대로**(WP-12 → 13 → 14 → 15 → 16 → 17, §5.1). 남은 결정: 사운드 라이브러리 유료 구매 여부(WP-13a가 후보·가격을 정리했다 — BOOM Urban Europe 구매는 보류, 소유자 결정) | D-013~D-017 (승인), STATUS 결정 필요 |
| 7 | 실내 동의 후보 가게 접촉 | C-05 |
| 8 | ~~애니메이션: GASP 라이선스 원문 확인(Fab 리스팅·Fab EULA·UE EULA — 클라우드에서 403) → V-08 평가 뒤 3안 중 채택~~ → 2026-09-30 V-08 완료, [D-021](DECISIONS.md) ② GASP 방향 채택(오케스트레이터 결정, D-019). 남은 소유자 항목: 라이선스 원문 재확인(사실 확인 — 확인 전에는 D-021 미발효), GASP 에셋 보관 방식(비공개 저장소는 D-018 ②와 같은 결정), (선택) 녹화 재채점 | `runbooks/pc-verify-animation.md` §0·§8, D-002, [D-021](DECISIONS.md), STATUS 결정 필요 |
| 9 | ~~night 프리셋 look-dev 조합 선택(D-010 뒤 폴리시)~~ → 2026-09-27 D-019로 소유자 항목에서 빠졌다. 오케스트레이터(Opus, D-020)가 D-010 스파이크 뒤 WP-14b에서 정한다 | `design/lighting-night-lookdev.md`, [D-019](DECISIONS.md) 재분류 |
| 10 | D-018 ①(캐릭터 제작 가설·18a) 승인. **② 대기**: V-08/V-12 뒤 최종 룩/명칭·외주 예산/권리 계약·비공개 저장소·필요 라이선스/출시 표시. 지출은② 이후 | [D-018](DECISIONS.md), [WP-18](plan/WP-18-characters.md) |
| 11 | ~~PC 방화벽(C-07) 보안 조치: 2026-10-09 PC 확인에서 워크트리 3곳의 패키지 `Golmok.exe` 인바운드 규칙이 **허용**(Public, 모든 포트)이었다 → 세 규칙을 **차단**으로 바꾼다(삭제하면 창이 다시 뜨므로 차단). 새 경로에서 창이 뜨면 **취소**하거나 차단 규칙을 미리 만든다. `setx GOLMOK_PKG_DIR`는 다음 PC 카드 §0에서 PC 세션이 한 번 실행한다(소유자 일 아님)~~ → 2026-11-27 D-022로 Windows PC를 쓰지 않아 닫는다. 남은 소유자 조치: 옛 PC를 켜 두거나 네트워크에 붙여 두면 세 허용 규칙을 차단하거나 삭제한다(폐기·오프라인이면 없음). macOS 방화벽 창 대응은 [미확인], V-19에서 확인 | STATUS C-07, `runbooks/pc-setup.md` §2a |
| 12 | D-022 Mac 전환의 소유자 항목: ~~재구성 파이프라인 Mac 대체~~ → 2026-11-27 소유자 지시("대체할 수 있는 것들은 대체해.")로 무료 대체를 들임([D-023](DECISIONS.md)), Xcode 라이선스·Epic 로그인·UE EULA·UE 5.8.x 설치, `gh auth login`, Fab GASP, EgoBlur 모델 동의, PC 자료 이전, PC 없는 Windows 빌드 경로 | [D-022](DECISIONS.md), STATUS 결정 필요 |
| 13 | D-023 재구성 소유자 항목: V-05 뒤 제품 재구성 스택 확정(D-005/D-006 스택 변경, D-019 ⑤), V-05에서 무료 경로가 품질 기준에 못 미칠 때의 지출 대안(Metashape·클라우드 Windows GPU·NVIDIA 머신), Apple Object Capture 출력 약관 사실 확인(SDK 계약 §2.2 C(2)·상업 사용) | [D-023](DECISIONS.md), STATUS 결정 필요 |
| 14 | D-031 촬영 없는 완성(2026-12-02): 남는 소유자 항목 — C-10 원천 데이터 옮기기·다시 받기(로그인·신청서 동의), C-11 수치지형도 공공누리 유형 사실 확인, M7 성능을 Mac으로 판정할지 Windows 측정에 지출할지, D-018 ②, Fab·GASP 원문(D-021), UE EULA 6(e)(D-029 ①), (선택) Freesound 계정·C-08. 핵심 경로에서 빠진 것: 3·5·7(홈 Zone 선택·S-Map·실내 동의), 13(재구성 스택·지출 대안·Object Capture 약관), EgoBlur 동의, 탁상 시험 | [D-031](DECISIONS.md), STATUS 결정 필요 |

이 표는 요약이다. 최신 소유자 항목의 정본은 `plan/STATUS.md` "결정 필요"와 트랙 1C다(Freesound 계정 가입 여부, C-08 청취, C-09 게임패드 등).
