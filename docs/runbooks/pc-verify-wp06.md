# PC 검증 런북 — WP-06 UE Python 에디터 자동화 2차: zone_import·interior_setup·spike_runner (V-04)

대상: PC Claude 세션(또는 사용자). 전제: V-03 통과(`runbooks/pc-verify-wp04.md` §1~§3, `runbooks/pc-verify-wp05.md` §1~§8 — 빌드 OK, `L_ZoneTest` 존재, `golmok.tod/path/screenshot` 콘솔 동작 확인).
소요: 합성 zone 생성 1분 + 임포트·실내 20분 + PIE 걷기 15분 + spike_runner 리허설 30분 + -game 성능 20분. 결과는 이 문서 하단 §11 "결과 기록"과 `docs/plan/STATUS.md`(V-04 행, WP-06 행)에 적는다.

클라우드 세션은 Unreal 에디터를 실행할 수 없었다. 모든 `unreal.*` 호출은 "🟡 PC 검증 대기"다. **에디터 Python이 예외를 내거나 기대 로그와 다르면 §12의 표(번호 #1~#39)를 보고 고친 뒤 커밋**한다(`WP-06: PC fix …`). 설계 의도를 바꾸는 수정이면 `docs/plan/WP-06-ue-python-automation.md` "결과"에 한 줄 적는다(DEVELOPMENT-PLAN §4 핸드오프 규칙: 검증 결과는 이 파일 하단, API 수정·설계 변경은 커밋 메시지와 STATUS에).

규칙:
- 이 문서의 기대 로그는 **코드의 `golmok/_pure.py` `LOG` 표에서 옮겨 적은 것**이다(`tools/tests/test_ue_python_pure.py::test_log_formats_are_quoted_in_runbook`이 양방향 드리프트를 잡는다). 로그 문자열을 바꾸면 `_pure.LOG`와 이 문서를 **함께** 고친다. 기대 로그는 항상 ```` ``` ```` 블록 안에 둔다.
- 기대 수치는 생성기가 쓰는 `<out>\zones\<zone_id>\v1\expected.json`이 정본이다(설계 §4-4와 같다; `tools/tests/test_make_synthetic_zone.py`가 생성 파일과 대조한다). 로그의 `…`는 PC에서만 정해지는 실측값(임포터 매핑, 경로, ms)이다.
- `<Project>` = `unreal\Golmok`, `<Saved>` = `<Project>\Saved`. 에디터 Python은 Output Log 창의 Python 입력줄(또는 `py` 콘솔 명령)로 실행한다.

## 0. 대상 파일
| 파일 | 상태 | 내용 |
|---|---|---|
| `Content/Python/golmok/_pure.py` | 신규 | unreal 비의존 순수 함수·상수·`LOG`(경로 규약·UDIM·MTL·임포트 계획·bbox·OBJ/GLB 사전변환·로그 포맷·경로 JSON·명령줄·PowerShell·컨택트 시트·리포트). 클라우드 테스트 완료 |
| `Content/Python/golmok/zone_import.py` | 신규 | `run(zone_dir, version=None, level=None, geo_origin=None, save=True, remeasure=False, reimport_textures=True)`, `import_assets(plan, work_dir, …)`, `ZoneImportError(step, message)` — OBJ 청크·UDIM 텍스처·`M_ZoneScan`/`MI_*`·충돌 GLB 임포트, `manifest.json`·`blockers.json` 복사, GeoOrigin, `AGolmokZone.rebuild_in_editor()` |
| `Content/Python/golmok/interior_setup.py` | 신규 | `run(zone_dir, version=None, level=None, save=True, register=False, remeasure=False, reimport_textures=True)` — 포털 왕복 검사(순수) → 에셋(zone_import 재사용) → 서브레벨 `L_<zone_id>`(PointLight 1개, 태그 `GolmokInteriorSetup`) → 부모 zone 재빌드 |
| `Content/Python/golmok/spike_runner.py` | 신규 | `prepare`, `configure_pie_window`(유인 새 창 PIE용 선택 도우미), `apply_layers`, `save_layer_levels`, `capture_all(mode="pie"\|"editor", quit_editor=)`, `perf_all(quit_editor=)`, `game_scripts(label_suffix=)`, `contact_sheet`, `report_template` — PIE 상태기계 무인 캡처(`HighResShot 2560x1440` 명시 해상도), `-game` CSV 스크립트 |
| `Content/Python/golmok/materials.py` | 수정 | `build_zone_scan_material(default_texture, vt=True, overwrite=False)`, `zone_scan_instance(texture, parent, path)` (`M_ZoneScan`·`M_ZoneScan_NoVT`) |
| `Content/Python/golmok/basemap_import.py` | 수정 | `_set_geo_origin(origin)` + `run()` 한 줄(베이스맵 manifest origin → `AGolmokGeoOrigin`), docstring `--exclude` |
| `Content/Python/golmok/synthetic_zone.py` | 수정 | `_spawn_interior_sublevel(..., specs=None, delete_tag=None, on_removed=None)`, `_spawn_sublevel_actor`가 `spec["tags"]` 적용, `register_interior_sublevel(zone_id=…, version=…)`; `run()` 시그니처 불변 |
| `Content/Python/golmok/viewpoints.py` | 수정 | `capture(tag, names=None, presets=None, game_view=True, on_done=None)` |
| `tools/scripts/make_synthetic_zone.py` | 신규 | 합성 zone 생성기(RealityScan 흉내 원본 + 실제 `golmok-mesh chunk/collision/blockers` 파이프라인 + `expected.json`) |
| `tools/tests/fake_unreal.py`, `tools/tests/test_ue_python_{pure,zone_import,interior_setup,spike_runner}.py`, `tools/tests/test_make_synthetic_zone.py`, `tools/tests/fixtures/ue/chunk_manifest_min.json` | 신규 | 클라우드 테스트(가짜 `unreal`) |
| `docs/runbooks/pc-spike.md` | 신규 | 스파이크 1.1 전체 절차(이 런북 §1~§8 통과가 전제) |

전제 확인:
- [ ] `git pull` 후 `cd tools; .\.venv\Scripts\Activate.ps1; pip install -e ".[zone,mesh,dev]"; pytest -q` 초록(`test_ue_python_*.py`·`test_make_synthetic_zone.py` 포함). 여기서 빨간 것은 PC 문제가 아니라 코드 문제 — 클라우드 세션에 돌려보낸다.
- [ ] 에디터 실행 — **합성 검증에서는 에디터도 §8 `-game`과 같은 `-ini:` 인자로 띄운다**(`.\tools\ue\open-editor.ps1`은 인자를 안 받으므로 `UnrealEditor.exe "<uproject>" -ini:Game:[/Script/Golmok.GolmokZoneSubsystem]:bDiscoverFromIndex=False`). WP-09 zone 인덱스 발견(`Config/DefaultGame.ini` `bDiscoverFromIndex=True`)이 켜져 있으면 인덱스의 WP-04/05 합성 zone이 `L_ZoneTest06` PIE에 겹쳐 로드된다(V-04 T5, §12 #39). 설정 파일은 바꾸지 않는다(이 프로세스만):
  ```powershell
  cd <repo>
  $ue = if ($env:UE_ROOT) { $env:UE_ROOT } else { "C:\Program Files\Epic Games\UE_5.8" }
  $uproject = (Resolve-Path "unreal\Golmok\Golmok.uproject").Path
  Start-Process (Join-Path $ue "Engine\Binaries\Win64\UnrealEditor.exe") -ArgumentList "`"$uproject`"", '-ini:Game:[/Script/Golmok.GolmokZoneSubsystem]:bDiscoverFromIndex=False'
  ```
  `-ini:` 인자는 작은따옴표로 감싼 채 둔다(PowerShell이 `-`로 시작하는 맨 인자를 매개변수 토큰으로 파싱하지 않게; 생성 `.ps1`도 같다). PIE에서 HUD 존 블록 첫 줄(= `golmok.zone.list` 첫 줄)이 `…, 0 discovered, …`면 격리된 것. 실 스파이크(`pc-spike.md`)는 이 인자 없이 띄운다(인덱스 발견 켬).
- [ ] 위 에디터에서 → **검증용 맵 사본 `L_ZoneTest06`**을 만든다. WP-04/05 픽스처 `z_synthetic_001`은 합성 zone과 **같은 원점·겹치는 footprint**라 한 맵에 두면 겹침 해소 규칙(우선순위·버전 동률 → zone id 순, `z_synthetic_001` < `z_synthetic_scan_001`)으로 WP-06 zone의 시각 레이어가 숨겨지고 WP-04 벽·포털이 §3/§5/§7에 섞인다. 원본 `L_ZoneTest`는 WP-05 `Golmok.Portal.*` 자동화 테스트가 계속 쓰므로 건드리지 않는다. Output Log → Python: **재실행 시(V-04b D2)**: `L_ZoneTest06`이 이미 있으면 Save As가 `Existing objects could not be deleted, unable to duplicate World`로 실패하므로(`save_map` False) 아래 블록 대신 `les.load_level('/Game/Golmok/Maps/L_ZoneTest06')`로 연다.
  ```python
  import unreal
  les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
  assert les.load_level('/Game/Golmok/Maps/L_ZoneTest')
  ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
  world = ues.get_editor_world()
  assert unreal.EditorLoadingAndSavingUtils.save_map(world, '/Game/Golmok/Maps/L_ZoneTest06')
  world = ues.get_editor_world()
  if not world.get_path_name().startswith('/Game/Golmok/Maps/L_ZoneTest06'):
      assert les.load_level('/Game/Golmok/Maps/L_ZoneTest06')
      world = ues.get_editor_world()
  assert world.get_path_name().startswith('/Game/Golmok/Maps/L_ZoneTest06'), world.get_path_name()
  eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
  for a in eas.get_all_level_actors():
      if a.get_actor_label() in ('Zone_z_synthetic_001','Zone_z_synthetic_001_interior'):
          eas.destroy_actor(a)
  assert unreal.EditorLoadingAndSavingUtils.save_map(world, '/Game/Golmok/Maps/L_ZoneTest06')
  ```
  기대: `L_ZoneTest06`에 `GeoOrigin`·`Zone_Ground`·`PlayerStart`·조명만 남고 `AGolmokZone`은 0개(§4 뒤에는 실외+실내 방 = 2개; `spike_runner` 로그의 `actors N`이 그 수). 이후 이 런북의 `level=` 인자와 `-game` 맵은 전부 `/Game/Golmok/Maps/L_ZoneTest06`(생성기 `next:` 안내도 같다). `.gitignore`에 사본·시점 파일이 있다(커밋되지 않음). V-03에서 경로 B 등록을 했다면 사본에도 `L_z_synthetic_001_interior` 스트리밍 항목이 남지만 부모 zone 액터가 없어 무해하다.
- [ ] 디스크 여유: OBJ 사본(`<Saved>\Golmok\zone_import\…`)은 원본 텍스트 크기와 같다(합성 zone은 수백 KB; 실 zone은 원본의 2배 확보).
- [ ] 작업 폴더(git 밖): `D:\golmok_synth`(없으면 생성기가 만든다).

## 1. 합성 zone 생성 (PowerShell, tools venv)
```powershell
cd <repo>
python tools\scripts\make_synthetic_zone.py --out D:\golmok_synth --interior
golmok-zone validate --check-files --strict D:\golmok_synth\zones\z_synthetic_scan_001\v1\manifest.json
golmok-zone validate --check-files --strict D:\golmok_synth\zones\z_synthetic_scan_001_room\v1\manifest.json
```
기대 stdout(ASCII만; `--interior`면 `wrote` 27줄):
```
wrote recon/z_synthetic_scan_001/scan.obj
wrote recon/z_synthetic_scan_001/scan.mtl
wrote recon/z_synthetic_scan_001/tex/ground.png
wrote recon/z_synthetic_scan_001/tex/facade.1001.png
wrote recon/z_synthetic_scan_001/tex/facade.1002.png
wrote recon/z_synthetic_scan_001/tex/facade.1011.png
wrote zones/z_synthetic_scan_001/v1/manifest.json
…
wrote zones/z_synthetic_scan_001_room/v1/expected.json
next: import golmok.zone_import as zi; zi.run(r"D:\golmok_synth\zones\z_synthetic_scan_001", level="/Game/Golmok/Maps/L_ZoneTest06", geo_origin="area")
```
`golmok-zone validate`는 두 manifest 모두 `OK`(경고 0).
- [ ] 파일 목록이 정확히 다음과 같다(대소문자 포함): `recon\z_synthetic_scan_001\{scan.obj, scan.mtl, tex\ground.png, tex\facade.1001.png, tex\facade.1002.png, tex\facade.1011.png}`, `zones\z_synthetic_scan_001\v1\{manifest.json, expected.json, blockers.json, blockers.glb, collision.glb, collision\c_e000_n000.glb, collision\c_w001_n000.glb, visual\c_e000_n000.obj, visual\c_w001_n000.obj, visual\scan.mtl, visual\chunk_manifest.json}`, `recon\z_synthetic_scan_001_room\{room.obj, room.mtl, tex\room.1001.png}`, `zones\z_synthetic_scan_001_room\v1\{manifest.json, expected.json, collision.glb, collision\c_e000_n000.glb, visual\c_e000_n000.obj, visual\room.mtl, visual\chunk_manifest.json}`.
- [ ] 탐색기에서 PNG 4장(+1): `facade.1001.png` **빨강** 바탕, 흰 숫자 `1001`, 좌상단 흰 사각형 **1개**; `facade.1002.png` **초록**, `1002`, 사각형 **2개**; `facade.1011.png` **파랑**, `1011`, 사각형 **3개**; `ground.png` **회색**, 숫자 없음; `room.1001.png` **노랑**, `1001`, 사각형 1개. 모두 256×256, 2 px 검은 테두리.
- [ ] `visual\scan.mtl`의 `map_Kd`가 버전 폴더 **밖**을 가리킨다: `map_Kd ../../../../recon/z_synthetic_scan_001/tex/ground.png`, `map_Kd -bm 1 ../../../../recon/z_synthetic_scan_001/tex/facade.<UDIM>.png`. `visual\chunk_manifest.json`의 `missing`은 `{"mtl": [], "textures": []}`, `total_tris` 132, 청크 `c_w001_n000`(66 tri, tiles [1001, 1002])·`c_e000_n000`(66 tri, tiles [1001, 1011]).
- [ ] `expected.json`(실외)의 값이 아래 §2·§3 표와 같다(생성기가 계산한 정본. 다르면 이 문서가 낡은 것 — 문서를 고친다).

실패 시: pytest가 초록인데 여기서 실패하면 환경 문제(권한·경로·비ASCII 콘솔). 이미 폴더가 있으면 `exists; use --force`(rc 2) → `--force`(네 출력 폴더를 지우고 다시 만든다). `ERROR install tools with pip install -e ".[zone,mesh]"` → extras 설치. 검증 실패(rc 1)는 stderr의 메시지대로.

## 2. `zone_import.run` (에디터 Python, `L_ZoneTest06`)

> **수정됨(태그 우선, [PR #122](https://github.com/wooklym/golmok/pull/122))** — UDIM 병합 판정은 먼저 텍스처의 에셋 레지스트리 태그 `Dimensions`(소스의 논리 크기 = UDIM 캔버스, RHI와 무관; §12 #42)를 읽고, 태그가 없을 때만 `blueprint_get_size_x/y`를 쓴다. 그래서 헤드리스(`-nullrhi`·커맨드릿)도 GUI와 같은 판정을 한다: 합성 zone은 `T_facade … size=512x512 vt=on (merged by importer)`, 텍스처 WARNING 없음, `done … 8 assets, 0 warnings`이고, importer가 병합하지 않았으면 헤드리스에서도 `(packed from 3 tiles)`다(이 헤드리스 팩 경로 `_pack_udim_tiles`는 PC 미실행 — 지금까지의 PC는 Interchange가 병합해 V-04 프로브의 `make_udim_virtual_texture_from_texture2_ds` 직접 호출만 확인했다, [R122](https://github.com/wooklym/golmok/pull/122#issuecomment-6065848475) B1). 아래 #69의 `(size unverifiable without RHI)` WARNING은 이제 태그를 읽지 못한 헤드리스 실행에서만 나온다(그때는 §12 #42에 기록).
>
> **수정됨(#69, V-04b F1~F3)** — 이전 임시 주의 "`zi.run`은 GUI 에디터에서만(`-nullrhi` 금지)"는 해제한다: `Dimensions` 태그(§12 #42, [PR #122](https://github.com/wooklym/golmok/pull/122))가 없고 `-nullrhi`(`unreal.SystemLibrary.get_command_line()`)이거나 텍스처 크기가 0이면 UDIM 폴백(`_pack_udim_tiles`)을 부르지 않고 `(merged by importer (size unverifiable without RHI))` + `zone_import: WARNING texture T_facade: UDIM merge not verifiable without RHI (-nullrhi); pack fallback skipped - check the texture in a GUI editor (runbook #4)`를 남긴다(이때 `done`은 `1 warnings`; GUI 에디터에서 `T_facade`가 512×512·3색인지 눈으로 확인). 괄호 안은 원인이다(R69-6): `-nullrhi`·`/nullrhi`, 커맨드릿이면 `(commandlet -run=pythonscript without -AllowCommandletRendering)`, 크기 0이면 문장이 `UDIM merge not verifiable: the editor reports size 0x0 (no texture data yet); …`로 바뀌고 텍스처 줄은 `(merged by importer (size 0x0))`다(한 변만 0이면 `size 512x0` 식; R81-7; RHI가 없으면 크기와 무관하게 위 문구). 폴백 타일은 UDIM 규칙 밖 이름의 work 폴더 사본에서 임포트한다(§12 #4·#38). 헤드리스 스모크는 V-04c(2026-10-04)에서 PC 확인 — §11 인계 9. 작업 경로는 절대 경로(§12 #31), 텍스처는 제자리 재임포트(§12 #8·#37).

```python
import golmok.zone_import as zi
r = zi.run(r"D:\golmok_synth\zones\z_synthetic_scan_001", level="/Game/Golmok/Maps/L_ZoneTest06", geo_origin="area")
```
기대 로그(값은 `expected.json`; `…` = 매핑 실측. 계획 단계는 에디터 호출 0회이므로 첫 줄이 안 나오면 파일 문제다):
```
zone_import: plan z_synthetic_scan_001 v1: chunks=2 collision=2 (chunks) textures=2 materials=2 blockers=1
zone_import: importer mapping cache miss -> <Project>\Saved\Golmok\zone_import\importer_mapping.json
zone_import: obj importer route=fbx (probe imported 1 static mesh)
zone_import: obj importer mapping scale=… M=… (fit error 0.00 cm)
zone_import: glb importer mapping scale=… M=… (fit error 0.00 cm)
zone_import: texture /Game/Golmok/Zones/z_synthetic_scan_001/v1/Textures/T_facade tiles=[1001, 1002, 1011] size=512x512 vt=on (merged by importer)
zone_import: texture /Game/Golmok/Zones/z_synthetic_scan_001/v1/Textures/T_ground tiles=[] size=256x256 vt=on (single texture, vt enabled after import)
Created /Game/Golmok/Materials/M_ZoneScan          (첫 실행만 = M_ZoneScan이 없을 때)
zone_import: material /Game/Golmok/Zones/z_synthetic_scan_001/v1/Materials/MI_facade parent=/Game/Golmok/Materials/M_ZoneScan texture=T_facade
zone_import: material /Game/Golmok/Zones/z_synthetic_scan_001/v1/Materials/MI_ground parent=/Game/Golmok/Materials/M_ZoneScan texture=T_ground
zone_import: chunk /Game/Golmok/Zones/z_synthetic_scan_001/v1/SM_c_e000_n000 tris=66 bounds ok (error 0.00 cm) slots=facade=MI_facade,ground=MI_ground
zone_import: chunk /Game/Golmok/Zones/z_synthetic_scan_001/v1/SM_c_w001_n000 tris=66 bounds ok (error 0.00 cm) slots=facade=MI_facade,ground=MI_ground
zone_import: full precision UVs (LOD0) on 2/2 chunks (2 set, 0 already on)
zone_import: collision /Game/Golmok/Zones/z_synthetic_scan_001/v1/SM_z_synthetic_scan_001_collision_c_e000_n000 bounds ok (error 0.00 cm) complex-as-simple nanite=off
zone_import: collision /Game/Golmok/Zones/z_synthetic_scan_001/v1/SM_z_synthetic_scan_001_collision_c_w001_n000 bounds ok (error 0.00 cm) complex-as-simple nanite=off
zone_import: copied blockers.json, manifest.json -> <Project>\Content\Golmok\Zones\z_synthetic_scan_001\v1
zone_import: geo origin lat=37.560000 lon=126.923000 h=40.000 (spec area origin)
LogGolmok: Zone z_synthetic_scan_001 v1 root: zone-local (0,0,0) -> UE (17670.59, -22198.00, 999.37) cm; (10,0,0) m -> (18670.59, -22198.02, 999.34) cm; yaw -0.0012 deg
LogGolmok: Zone z_synthetic_scan_001: chunk c_e000_n000 bbox center -> level (…) cm          (c_w001_n000도 한 줄)
LogGolmok: Zone z_synthetic_scan_001: blocker glass_1 (glass) rel (-800, -500, 150) cm yaw 90.0 extent (5, 150, 125) -> level (16870.59, -22697.99, 1149.37)
LogGolmok: Zone z_synthetic_scan_001: portal door_1 -> z_synthetic_scan_001_room rel (500, -700, 0) cm yaw -90.0 radius 100 cm -> level (18170.58, -22898.01, 999.33) [entry]
LogGolmok: Zone z_synthetic_scan_001 v1 loaded in x ms: chunks 2/2 (0 wire boxes), collision 2/2, blockers 1/1, portals 1 (WP-05)
zone_import: zone Zone_z_synthetic_scan_001 rebuilt
zone_import: done z_synthetic_scan_001 v1: 8 assets, 0 warnings -> <Project>\Saved\Golmok\zone_import\z_synthetic_scan_001\v1\import_result.json
  - chunk /Game/Golmok/Zones/z_synthetic_scan_001/v1/SM_c_e000_n000: ok (…)
  - …
```
표기 차이는 §11 표에 실측을 적는다: 메시 임포트와 마스터 기본 텍스처는 스크래치 폴더 `<폴더>/_import`(마스터 기본 텍스처는 `/Game/Golmok/Materials/_import`)로 들어가 규약 경로로 옮겨지므로 임포트마다 `zone_import: moved <src> -> <dst> (importer placement; runbook #37)` 줄이 하나씩 끼어든다(첫 실행 5줄: `T_ZoneScanDefault`·청크 2·충돌 2; 무해 — `<src>` 경로 형태, 특히 OBJ가 `_import/<이름>`인지 `_import/<소스>/StaticMeshes/…`인지를 §11·§12 #37에 기록). zone 텍스처(`T_facade`·`T_ground`)는 스크래치 없이 `Textures/`에 `replace_existing=True`로 바로 임포트하므로 `moved` 줄이 없다(V-04b F3; 대신 `WARNING <src> renamed to …/Textures/T_x (importer naming; runbook #4)`가 나오면 PNG가 다른 이름으로 놓인 것 → §12 #37); 임포터가 텍스처·머티리얼 부산물을 만들면 그 사이에 `zone_import: deleted importer-created asset <path>` 줄이 끼어든다(무해, 개수 기록); `size=`가 `256x256`처럼 다르면 UDIM 병합 판정이 폴백을 탄 것(§12 #4, 아래 실패 항목); `, vt enabled after import`가 붙는지 여부는 임포터 기본값(기록만); 첫 실행 뒤에는 `cache hit`이 되고 `route`·`mapping` 세 줄이 사라진다(`zi.run(..., remeasure=True)`로 다시 측정).
- [ ] 콘텐츠 브라우저 `/Game/Golmok/Zones/z_synthetic_scan_001/v1/`: `SM_c_e000_n000`, `SM_c_w001_n000`, `SM_z_synthetic_scan_001_collision_c_e000_n000`, `SM_z_synthetic_scan_001_collision_c_w001_n000`, `Textures/T_facade`, `Textures/T_ground`, `Materials/MI_facade`, `Materials/MI_ground` — **그 외 없음**(`_probe` 폴더·`Textures/_tiles`·`_import`·`Textures/_import` 스크래치 폴더·`SM_*/StaticMeshes`·`SM_*/Materials` 폴더·임포터가 만든 `scan`·`facade` 머티리얼/텍스처가 남아 있으면 §12 #1·#6·#37). `/Game/Golmok/Materials/`: `M_ZoneScan`·`T_ZoneScanDefault`(256×256 회색, VT ✔, sRGB ✔ — 마스터 전용 기본 텍스처, §12 #10) 존재, `M_ZoneScan_NoVT`·`T_ZoneScanDefault_NoVT`·`_import` **없음**.
- [ ] `T_facade` 더블클릭: Virtual Texture Streaming ✔, sRGB ✔, 크기 512×512(UDIM 2×2 캔버스; 정보 패널에 `UDIM`/블록 표시), 미리보기 빨강(좌하 1001)·초록(우하 1002)·파랑(좌상 1011), 숫자가 **바로 읽힌다**(거울·뒤집힘이면 §12 #4에 실제 방향을 적는다 — UE는 UDIM을 세로로 뒤집고 메시 UV도 함께 바꾼다). `T_ground` 256×256, VT ✔, sRGB ✔.
- [ ] `SM_c_e000_n000` 더블클릭: Nanite ✔(Nanite Settings › Enabled), LOD0 Build Settings › Use Full Precision UVs ✔(§12 #41), 머티리얼 슬롯 `facade`→`MI_facade`, `ground`→`MI_ground`(슬롯 이름이 `usemtl`과 다르면 §12 #7), Approx Size ≈ 1500×1500×600 cm; `SM_c_w001_n000` ≈ 1500×1500×530 cm. `SM_z_synthetic_scan_001_collision_c_e000_n000`: Collision Complexity "Use Complex Collision As Simple", Nanite ✖, 머티리얼 기본.
- [ ] `MI_facade` 더블클릭: Parent `M_ZoneScan`, 텍스처 파라미터 `BaseColor` = `T_facade`. `M_ZoneScan`: BaseColor 샘플러 Sampler Type **Virtual Color**, 기본 텍스처 **`T_ZoneScanDefault`**(zone 텍스처가 아님), Roughness 0.8 상수, Used with Nanite ✔, 컴파일 오류 없음(오류면 §12 #10).
- [ ] 아웃라이너 `Golmok/GeoOrigin`(Latitude 37.56, Longitude 126.923, HeightEllipsoidal 40), `Golmok/Zones/Zone_z_synthetic_scan_001` 위치 (17670.59, −22198.00, 999.37) cm, State = Loaded, LastError 비어 있음, MissingAssetCount 0, Manifest.Portals 1개(door_1). 런타임 컴포넌트(청크 2·충돌 2·`Blocker_glass_1`)는 위 `LogGolmok` 줄로 대조한다.
- [ ] 뷰포트(GeoOrigin에서 동 176.7 m·남 222 m·위 10 m): 회색 경사 지면 30×15 m(서쪽 −0.3 m ~ 동쪽 +0.3 m), 동쪽에 **빨간 벽**(x 1..9 m, 높이 6 m, 문 구멍 x 4..6 m·높이 2.2 m)과 **파란 블록**(x 10..13 m, 2 m 높이), 서쪽에 **초록 벽**(x −11..−5 m, 높이 5 m, 창 구멍 x −9.5..−6.5 m·z 0.25..2.75 m)과 그 창에 시안 와이어 박스(`Blocker_glass_1`, 3×2.5 m). 벽마다 타일 숫자 `1001`/`1002`/`1011`이 보이고 흰 사각형 개수가 1/2/3. 합성 박스 UV는 u∝+x·v∝z 고정 규칙이라 숫자는 남(−y)면에서만 바로 읽힌다. 북(+y)면(실내에서 본 빨간 파사드 포함)은 좌우 거울, 동·서(±x)면과 윗면은 색 줄무늬가 정상이다. UDIM 방향(§12 #4)은 `T_facade` 미리보기와 남면으로만 판정한다.
- [ ] `<Saved>\Golmok\zone_import\z_synthetic_scan_001\v1\import_result.json`: `route`, `obj_mapping`·`glb_mapping`의 `scale`·`m`·`err`, `assets` 8개 모두 `"ok": true`, `warnings: []`. `route`와 두 매핑을 §11 표에 옮긴다. 같은 폴더 `visual\SM_c_e000_n000.obj`·`visual\scan.mtl`(절대경로 `map_Kd`)·`collision\*.glb`가 사본이다(에셋의 Source File은 이 사본 — Reimport 대신 `zi.run` 재실행이 정본 워크플로).
- [ ] `<Project>\Content\Golmok\Zones\z_synthetic_scan_001\v1\`에 `manifest.json`·`blockers.json` **두 파일만**(OBJ·PNG·GLB·`chunk_manifest.json` 없음).

수치 대조(`expected.json`; 좌표는 level UE cm, area 원점 37.56/126.923/40):
| 항목 | 기대값 | 어디서 |
|---|---|---|
| zone root 위치 / Yaw | (17670.59, −22198.00, 999.37) / 0.0 (로그 −0.0012°) | `root:` 로그, 액터 디테일 |
| 청크 `c_e000_n000` UE bounds(zone-local) | min (0, −1500, 0) max (1500, 0, 600) | 에셋 Approx Size, `zi.chunk` bounds ok |
| 청크 `c_w001_n000` UE bounds | min (−1500, −1500, −30) max (0, 0, 500) | 같음 |
| blocker `glass_1` | 상대 (−800, −500, 150), extent (5, 150, 125), 레벨 (16870.59, −22697.99, 1149.37) | `blocker glass_1` 로그 |
| 포털 `door_1` | 상대 (500, −700, 0), Yaw −90, 반경 100 cm, 레벨 (18170.58, −22898.01, 999.33) | `portal door_1` 로그 |
| PlayerStart(§3) | (17670.59, −22398.00, 1149.36) | `expected.json.player_start_ue_cm` |

실패 시:
- `zone_import: ERROR plan: …` — 메시지의 접두대로(`chunk_manifest.json missing`·`texture missing`·`bbox mismatch` …): 생성기 출력이 깨진 것 → §1 `--force` 재생성. 에디터는 건드리지 않았으므로 바로 재실행.
- `zone_import: ERROR probe: OBJ import failed on routes fbx, interchange, legacy_flag: …` → §12 #1. Output Log에서 세 route의 임포터 오류를 §11에 옮긴다. `probe: obj importer mapping fit failed (error x cm)` → §12 #2(임포터가 정점을 옮기거나 합침).
- `zone_import: ERROR chunk c_e000_n000: imported bounds … != expected … (error x cm); importer mapping may have changed: run with remeasure=True (runbook #2)` → `zi.run(..., remeasure=True)`; 그래도 실패면 §12 #2·#28(`import_result.json`의 매핑을 §11에).
- 텍스처 줄이 `vt=off` → §12 #5(`M_ZoneScan_NoVT`가 생기고 그 MI의 parent가 NoVT — 렌더는 되지만 기록); `tiles=[1001, 1002, 1011] size=512x512 … (packed from 3 tiles)`(태그 우선 [PR #122](https://github.com/wooklym/golmok/pull/122) 전에는 팩 직후 blueprint 크기라 `size=256x256`일 수 있었다) → 임포터가 UDIM을 안 묶어 `UDIMTextureFunctionLibrary` 폴백을 탄 것(정상 동작, §12 #4에 기록); `(tile 1001 only (WARNING))` + `zone_import: WARNING texture T_facade: UDIM tiles not merged; using tile 1001 only (runbook #4)` → 폴백도 없음, 빨간 타일만 보임 → §12 #4; `size=?x? vt=on (merged by importer (size unknown))` + `zone_import: WARNING texture T_facade: UDIM merge could not be verified by size (runbook #4)` → `Dimensions` 태그(§12 #42)와 `blueprint_get_size_x`가 모두 없거나 앵커 PNG 크기를 읽지 못함(폴백 판정 불가, 이때 `done`은 `1 warnings`) — 텍스처 에디터에서 크기 512×512와 타일 3색을 눈으로 확인하고 §12 #4에 기록. `(merged by importer (size unverifiable without RHI))` + `WARNING texture T_facade: UDIM merge not verifiable without RHI (-nullrhi|/nullrhi|commandlet -run=… without -AllowCommandletRendering); pack fallback skipped …` → 헤드리스(`-nullrhi`·커맨드릿)인데 `Dimensions` 태그를 읽지 못해(§12 #42 — [PR #122](https://github.com/wooklym/golmok/pull/122) 뒤로는 비정상, 기록) 폴백을 건너뛴 것(괄호가 원인, R69-6), 또는 `(merged by importer (size 0x0))` + `… not verifiable: the editor reports size 0x0 (no texture data yet); …` → 태그가 없고 RHI가 있는데(또는 #40으로 판정 불가) 크기가 아직 0이라 건너뛴 것(R81-7·R87-4)(V-04b F1; 에디터가 끝나지 않으면 정상) — GUI 에디터에서 `T_facade`를 열어 확인하고 §12 #4에. `WARNING SystemLibrary.get_command_line unavailable: -nullrhi not detectable; …` → §12 #40. `WARNING EditorAssetLibrary.get_tag_values failed (<예외>); texture sizes read from blueprint_get_size_x/y (runbook #42)` → 태그 호출이 예외를 냈다(임포트 1회에 1줄, `done`의 warnings에 포함). 판정은 종전 `blueprint_get_size_x/y` 규칙대로 했다 → 예외 문구를 §12 #42에.
- `zone_import: WARNING StaticMeshEditorSubsystem.get_lod_build_settings/set_lod_build_settings unavailable: chunk meshes keep half-float UVs - set Use Full Precision UVs in the Static Mesh editor (LOD0 Build Settings) by hand (runbook #41)`(또는 `MeshBuildSettings.use_full_precision_u_vs not settable (…)`·`set_lod_build_settings did not keep use_full_precision_u_vs=True`로 시작) → 임포트 1회에 1줄(`done`의 `1 warnings`에 포함), 임포트는 계속되고 `full precision UVs (LOD0) on 0/2 chunks …`. 청크마다 손으로 켜고 §12 #41에 실제 API 이름을 기록.
- `zone_import: WARNING chunk c_e000_n000: slot 'xxx' left with the importer default (runbook #7)` → 슬롯 이름이 `usemtl`도 아님 → §12 #7(`dir(mesh.get_editor_property("static_materials")[0])`로 이름 확인).
- `zone_import: WARNING unexpected asset … left in place` → 임포터가 만든 정체불명 에셋. 종류를 §11에 적고 손으로 삭제.
- `zone_import: WARNING texture import failed; could not delete <path> - the next run's cleanup step removes it (runbook #8)` → 텍스처 임포트가 실패한 뒤(바로 앞의 `ERROR`가 원인) 그 임포트가 만든 Texture2D·Material을 지우지 못한 것(R69-11). 이 줄은 원인이 아니다: 앞의 `ERROR`를 먼저 해결(§12 #4·#8·#37)하고 재실행하면 cleanup 단계(`_cleanup_folder`, `zi.cleanup` 줄)가 계획 밖 `<path>`를 지운다. 재실행 뒤에도 남으면 cleanup 단계가 `zone_import: WARNING cleanup: could not delete <path> (runbook #8)`을 남긴다(지우지 못한 것에는 `deleted` 줄이 없다) — `<path>`와 `LogAssetRegistry` 줄을 §11에 적고 에디터를 닫은 뒤 손으로 삭제.
- `zone_import: WARNING cleanup: could not delete <path> (runbook #8)`의 `<path>`가 `…/_import/…`이거나 폴더 `…/_import` 자체 → 임포트 스크래치 폴더 삭제(`delete_directory`)가 False를 돌려줘 그 에셋(또는 빈 폴더)이 남았다. 그 에셋에는 `deleted` 줄이 없다. `<path>`와 그 앞의 엔진 경고 줄을 §11에 적고 §12 #8대로 처리.
- `zone_import: WARNING <src> renamed to <dst> (importer naming; runbook #n)` → 임포터가 `destination_name`과 다른 이름을 붙였다(스크래치 폴더에서의 이동 자체는 경고가 아니라 `moved` 줄). 실제 이름을 §11에, §12 #n·#37. `ERROR <step>: <path> exists and could not be deleted (referenced?)` → 이전 임포트 에셋을 지우지 못했다: 에디터에서 그 에셋을 연 창을 닫고 재실행, 그래도면 §12 #8. `zone_import: ERROR replace: <path> still exists after delete_asset returned True (does_asset_exist=True; on disk <…>.uasset: present|absent); … Work-around (runbook #8): close the editor, delete the folder <Project>\Content\Golmok\Zones\<zone>\v<n> on disk, reopen the editor and re-run` → 강제 삭제가 True를 돌려줬는데 에셋이 남았다(V-04b F3; rename·duplicate는 시도하지 않음): 에디터를 닫고 디스크에서 `<Project>\Content\Golmok\Zones\<zone>\v<n>` 폴더(그 버전만 — 다른 버전은 남긴다)를 지운 뒤 에디터를 다시 열어 재실행하고, 메시지의 `on disk` 값을 §11·§12 #8에.
- `zone_import: WARNING texture T_x: engine imported x_1002.png as a UDIM (…; name matches [._]####); rename the file (runbook #38)` 또는 계획 경고 `'x_1002.png' matches the engine UDIM name rule …` → 파일 이름이 엔진 UDIM 규칙에 걸린다. §12 #38.
- `zone_import: WARNING M_ZoneScan BaseColor default was <path>; set to /Game/Golmok/Materials/T_ZoneScanDefault (runbook #10)` → 이 수정 전에 만든 마스터(기본 텍스처가 zone 텍스처)를 제자리에서 고친 것. 한 번만 나오면 정상; 매번 나오면 §12 #10.
- 뷰포트에 벽이 안 보이고 `LogGolmok … chunks 0/2` → `MissingAssetCount`; 에셋 이름이 `SM_c_e000_n000`과 다르게 임포트됐다(§12 #6·#29 rename 경로).

## 3. PIE 걷기 (합성 실외)
PlayerStart가 `expected.json.player_start_ue_cm` = (17670.59, −22398.00, 1149.36) cm(zone-local (0, 2, 0) m, 지면 위)에 있는지 확인하고(다르면 옮긴다) PIE. 콘솔(`)에서 `golmok.zone.list` → `z_synthetic_scan_001  v1  prio 10  loaded  dist 0.0 m`(실내 `z_synthetic_scan_001_room`은 §4 전이라 목록에 없다).
- [ ] 북서쪽 **초록 벽**(x −11..−5 m, y 5 m)으로: 창 구멍(x −9.5..−6.5 m, z 0.25..2.75 m)을 통해 너머가 보이지만 **보이지 않는 유리에 막힌다**(`Blocker_glass_1`); 창 옆 벽 조각에도 막힌다. `show collision`으로 시안 박스 확인 가능.
- [ ] 동쪽 **빨간 벽**(x 1..9 m, y 7 m): 문 구멍(x 4..6 m, 높이 2.2 m)은 **통과**, 나머지는 막힘. 문 앞에서 Warning `Portal door_1: no AGolmokZone 'z_synthetic_scan_001_room' in this level; sublevel only`·`LevelStreaming: sublevel package missing` — §4 전에는 정상(무해).
- [ ] **파란 블록**(x 10..13 m, y 2..4 m, 2 m 높이): 올라가지 못하고 막힌다(계단 높이 초과).
- [ ] 경사 지면(서 −0.3 m → 동 +0.3 m)을 30 m 걷는 동안 지면을 뚫지 않는다. 지면 끝(y 0·15 m, x ±15 m)에서 떨어지면 `Zone_Ground`(WP-04가 만든 400 m 지면)로 내려간다.
- [ ] HUD(F1) `pos` 줄이 zone-local (0, 2) m 근처에서 **ENU ≈ (176.7, 224.0, 10.9~11.2)**.
- [ ] PIE 종료 시 에러·ensure 없음.

실패 시: 지면을 뚫으면 충돌 에셋의 Collision Complexity 확인(§2 체크·§12 #9); 유리를 지나가면 `Content\Golmok\Zones\z_synthetic_scan_001\v1\blockers.json` 복사 여부와 `Blocker_glass_1` 컴포넌트 확인; 문이 막히면 청크 임포트가 문 구멍 없는 다른 파일을 읽은 것(사본 폴더 확인).

## 4. `interior_setup.run` (에디터 Python, `L_ZoneTest06`)
```python
import golmok.interior_setup as it
r = it.run(r"D:\golmok_synth\zones\z_synthetic_scan_001_room", level="/Game/Golmok/Maps/L_ZoneTest06")
```
기대 로그(①~⑤ 포털 검사·계획까지는 레벨 열기와 `Zone_<parent>`의 `version` 읽기뿐 — 임포트·스폰 0회. 부모는 **레벨 액터의 `version`**(Content의 최신 v<n>이 아님)으로 검사·재빌드하고, 그 액터의 `version`은 바꾸지 않는다):
```
interior_setup: portal door_out<->door_1 same point (err 0.000 m), opposite yaw (err 0.0 deg)
zone_import: plan z_synthetic_scan_001_room v1: chunks=1 collision=1 (chunks) textures=1 materials=1 blockers=0
zone_import: importer mapping cache hit -> <Project>\Saved\Golmok\zone_import\importer_mapping.json
zone_import: texture /Game/Golmok/Zones/z_synthetic_scan_001_room/v1/Textures/T_room tiles=[1001] size=256x256 vt=on (single texture)
zone_import: material /Game/Golmok/Zones/z_synthetic_scan_001_room/v1/Materials/MI_room parent=/Game/Golmok/Materials/M_ZoneScan texture=T_room
zone_import: chunk /Game/Golmok/Zones/z_synthetic_scan_001_room/v1/SM_c_e000_n000 tris=60 bounds ok (error 0.00 cm) slots=room=MI_room
zone_import: full precision UVs (LOD0) on 1/1 chunks (1 set, 0 already on)
zone_import: collision /Game/Golmok/Zones/z_synthetic_scan_001_room/v1/SM_z_synthetic_scan_001_room_collision_c_e000_n000 bounds ok (error 0.00 cm) complex-as-simple nanite=off
zone_import: copied manifest.json -> <Project>\Content\Golmok\Zones\z_synthetic_scan_001_room\v1
LogGolmok: Zone z_synthetic_scan_001_room v1 root: zone-local (0,0,0) -> UE (17770.58, -22918.00, 999.34) cm; …
LogGolmok: Zone z_synthetic_scan_001_room: chunk c_e000_n000 bbox center -> level (…) cm
LogGolmok: Zone z_synthetic_scan_001_room: portal door_out -> z_synthetic_scan_001 rel (400, 20, 0) cm yaw 90.0 radius 100 cm -> level (18170.58, -22898.01, 999.33) [marker]
LogGolmok: Zone z_synthetic_scan_001_room v1 loaded in x ms: chunks 1/1 (0 wire boxes), collision 1/1, blockers 0/0, portals 1 (WP-05)
LogGolmok: Zone z_synthetic_scan_001_room v1 unloaded
interior_setup: sublevel /Game/Golmok/Zones/z_synthetic_scan_001_room/v1/L_z_synthetic_scan_001_room actors=['Interior_Light_z_synthetic_scan_001_room'] (level coordinates)
LogGolmok: Zone z_synthetic_scan_001 v1 root: zone-local (0,0,0) -> UE (17670.59, -22198.00, 999.37) cm; (10,0,0) m -> (18670.59, -22198.02, 999.34) cm; yaw -0.0012 deg
LogGolmok: Zone z_synthetic_scan_001: chunk c_e000_n000 bbox center -> level (…) cm          (c_w001_n000도 한 줄)
LogGolmok: Zone z_synthetic_scan_001: blocker glass_1 (glass) rel (-800, -500, 150) cm yaw 90.0 extent (5, 150, 125) -> level (16870.59, -22697.99, 1149.37)
LogGolmok: Zone z_synthetic_scan_001: portal door_1 -> z_synthetic_scan_001_room rel (500, -700, 0) cm yaw -90.0 radius 100 cm -> level (18170.58, -22898.01, 999.33) [entry]
LogGolmok: Zone z_synthetic_scan_001 v1 loaded in x ms: chunks 2/2 (0 wire boxes), collision 2/2, blockers 1/1, portals 1 (WP-05)
interior_setup: exterior zone Zone_z_synthetic_scan_001 rebuilt
interior_setup: done z_synthetic_scan_001_room v1 -> <Project>\Saved\Golmok\zone_import\z_synthetic_scan_001_room\v1\import_result.json
```
(긴 worktree 경로(`.claude\worktrees\<이름>`)에서는 이 앞에 `zone_import: WARNING …/SM_z_synthetic_scan__ollision_c_e000_n000 renamed to /Game/Golmok/Zones/z_synthetic_scan_001_room/v1/SM_z_synthetic_scan_001_room_collision_c_e000_n000 (importer naming; runbook #29)` 한 줄이 더 나오고 room `import_result.json`의 `warnings`가 1개다 — Interchange가 50자 충돌 메시 이름을 41자로 줄여 임포트한 것을 규약 이름으로 되돌린 것(V-04·V-04c, §12 #29). 결과 에셋은 같다. `T_room`의 `, vt enabled after import` 접미는 §2와 같은 임포터 기본값에 따른다. 실외 zone의 재빌드 줄은 서브레벨 저장 뒤 `L_ZoneTest`를 디스크에서 다시 열었기 때문 — 트랜지언트 컴포넌트·`door_1` 포털 복원.)
- [ ] `door_1`(entry)와 `door_out`(marker)의 `level (…)`이 **같은 점** (18170.58, −22898.01, 999.33)이고 yaw는 −90.0 / 90.0. 실내 zone root (17770.58, −22918.00, 999.34) = 실외 zone-local (1.0, 7.2, 0) m.
- [ ] 콘텐츠 브라우저 `/Game/Golmok/Zones/z_synthetic_scan_001_room/v1/`: `SM_c_e000_n000`, `SM_z_synthetic_scan_001_room_collision_c_e000_n000`, `Textures/T_room`, `Materials/MI_room`, `L_z_synthetic_scan_001_room` — 그 외 없음. `Content\Golmok\Zones\z_synthetic_scan_001_room\v1\manifest.json` 한 파일(blockers 없음).
- [ ] `T_room` 256×256 노랑, VT ✔; `MI_room` parent `M_ZoneScan`; `SM_c_e000_n000`(room) Nanite ✔, 슬롯 `room`→`MI_room`, Approx Size ≈ 800×680×340 cm.
- [ ] 아웃라이너 `Golmok/Zones/Zone_z_synthetic_scan_001_room`(State = Unloaded; PIE에서 문이 로드), `Zone_z_synthetic_scan_001`(Loaded). **Levels 창(Window › Levels)에 서브레벨 등록 없음**(기본 경로 `LevelInstance`; `register=True`는 `NamedStreamingLevel` 전용).
- [ ] 서브레벨 `L_z_synthetic_scan_001_room`을 더블클릭해 열면 `Golmok/Interior/Interior_Light_z_synthetic_scan_001_room` PointLight **하나만**(태그 `GolmokInteriorSetup`, 3000 cd·3000 K, 실내-local (400, −340, 250) cm = 방 중앙 천장 아래 — 레벨 좌표로 놓임), PPV·DirectionalLight·`AGolmokZone`·`AGolmokPortal` 없음. 확인 후 `L_ZoneTest`를 다시 연다.
- [ ] `import_result.json`(room)의 `interior` 블록: `sublevel`, `round_trip.ok true`, `parent z_synthetic_scan_001`, `parent_version` = 레벨의 `Zone_z_synthetic_scan_001` Details › `Version`(여기선 1), `actors ['Interior_Light_z_synthetic_scan_001_room']`.
- (`register=True`로 돌렸을 때만) 등록이 마지막 에디터 단계다: `add_level_to_world`가 서브레벨을 current level로 만들므로 sz가 영속 레벨을 current로 되돌리고(`set_current_level_by_name`) 영속 맵을 경로로 저장한다(`save_map`, V-03·pc-findings #4). 끝난 뒤 Window › Levels에서 **`L_ZoneTest`가 current(굵게)**이고 저장 프롬프트 없이 다른 맵을 열 수 있어야 한다. 서브레벨이 current로 남았거나 `synthetic_zone: … is still the current level` 경고가 나오면 §12 #36. `register=True` 재실행은 지난번 영속 맵과 함께 저장된 Levels 항목을 `GameplayStatics.get_streaming_level`로 찾아 재사용한다(`add_level_to_world`를 다시 부르지 않음 — 이미 있는 레벨이면 None): 로그 `synthetic_zone: sublevel <sublevel> already registered in Levels; kept (initially unloaded, hidden)`, `could not register` 경고 없음, Levels 창 항목 1개.

실패 시:
- `interior_setup: ERROR manifest: kind must be interior …` → 실외 폴더를 넘긴 것. `ERROR portal: door_out vs door_1: x m apart, yaw error y deg (fix the manifests before importing)` → 생성기 출력이 손상됨 → §1 `--force` 재생성(정상 출력은 0.000 m·0.0°).
- `interior_setup: ERROR parent: Zone_z_synthetic_scan_001 is v<n> but <Content>/Golmok/Zones/z_synthetic_scan_001/v<n>/manifest.json is missing: run zone_import.run on that version` → 레벨 액터의 버전에 맞는 Content 사본이 없다: §2의 `copied` 줄 확인, 또는 그 버전으로 `zi.run(..., version=<n>)`. `ERROR parent: Zone_z_synthetic_scan_001 not in level …` → §2를 먼저(다른 레벨을 연 것).
- `interior_setup: ERROR sublevel: …` → `sz._spawn_interior_sublevel`(WP-05 §11 #45·#46 동일 경로) — `LevelEditorSubsystem.new_level` 저장 프롬프트가 떴으면 §12 #12.
- 서브레벨에 PointLight가 없거나 위치가 실내-local 그대로(레벨 원점 근처) → `zone.get_actor_transform()`이 `unload_in_editor()` 뒤에 무효 → §12 #11.

## 5. PIE 포털 왕복
PIE(HUD F1 켬). PlayerStart에서 **동 5 m·북 5 m**의 빨간 벽 문(x 5, y 7 m; 트리거 반경 1 m)으로 북진. 기대 로그 순서(WP-05 런북 §5와 동일 규칙):
```
LogGolmok: Zone z_synthetic_scan_001_room v1 loaded in x ms: chunks 1/1 (0 wire boxes), collision 1/1, blockers 0/0, portals 1 (WP-05)
LogGolmok: Portal door_1 (z_synthetic_scan_001 -> z_synthetic_scan_001_room): player within 100 cm -> load [zone z_synthetic_scan_001_room loaded (pinned)]; sublevel /Game/Golmok/Zones/z_synthetic_scan_001_room/v1/L_z_synthetic_scan_001_room (LevelInstance)
LogGolmok: TimeOfDay: interior overlay on (source door_1, base (level))
LogGolmok: Portal door_1: crossed inward
LogGolmok: TimeOfDay: interior overlay off -> (level)
LogGolmok: Portal door_1: crossed outward
LogGolmok: Zone z_synthetic_scan_001_room v1 unloaded
LogGolmok: Portal door_1: player left -> unload z_synthetic_scan_001_room; sublevel out
```
- [ ] 문 앞 1 m 안에서 실내 로드 → 문 너머 **노란 방**(8×6.8 m, 높이 3 m, 타일 숫자 `1001`)과 **따뜻한 PointLight**가 보인다(서브레벨 스트림 인). 방 안에서 숫자는 북벽(안쪽이 −y면)에서만 바로 읽히고, 남쪽 빨간 파사드 안쪽(+y면)은 좌우 거울, 서·동벽·바닥·천장은 노란 줄무늬가 정상이다(§2 합성 박스 UV 규칙 — UDIM 결함 아님). HUD `portals` 줄에 `door_1 (…) active outside; sublevel visible (LevelInstance) | door_out (z_synthetic_scan_001_room -> z_synthetic_scan_001) (marker)`.
- [ ] 문 평면(y 7.0..7.2 m)을 넘으면 2 s 동안 안개 0·노출 +1 EV, HUD `tod: … [interior: door_1]`.
- [ ] 방 안 보행: 서·동·북 벽·천장에 막히고 바닥(방 z 0 = 실외 지면 높이)을 걷는다. 남쪽 벽은 실외 빨간 파사드(문 구멍만 통과). 방과 파사드 사이 틈 없음(방 y ≥ 7.2 m, 파사드 y 7.0..7.2 m).
- [ ] 되돌아 나오면 오버레이 off, 트리거를 벗어난 3 s 뒤 실내 언로드. `golmok.zone.list`에 `z_synthetic_scan_001_room  v1  prio 20  unloaded`.
- [ ] PIE 종료 시 에러·ensure 없음; 에디터에 Transient 포털·재생 폰 잔류 없음.

실패 시: WP-05 런북 §5 표대로(부호 반전이면 그 문서 §11 #8). 실내가 로드되지 않으면(`sublevel package missing`) §4의 서브레벨 패키지 경로가 `L_z_synthetic_scan_001_room`인지 확인(C++ `GolmokZoneManifest::SublevelPackagePath` 규약).

## 6. 재실행 idempotency
1. 서브레벨 `L_z_synthetic_scan_001_room`을 열어 큐브 액터 하나(라벨 `ManualProp`, 태그 없음)를 놓고 저장, `L_ZoneTest`로 복귀.
2. §2를 `zi.run(r"D:\golmok_synth\zones\z_synthetic_scan_001", level="/Game/Golmok/Maps/L_ZoneTest06", geo_origin="area", reimport_textures=False)`로 다시, §4를 그대로 다시.
```
zone_import: importer mapping cache hit -> <Project>\Saved\Golmok\zone_import\importer_mapping.json
zone_import: texture /Game/Golmok/Zones/z_synthetic_scan_001/v1/Textures/T_facade tiles=[1001, 1002, 1011] size=512x512 vt=on (skipped: exists)
zone_import: texture /Game/Golmok/Zones/z_synthetic_scan_001/v1/Textures/T_ground tiles=[] size=256x256 vt=on (skipped: exists)
…
interior_setup: removed 1 GolmokInteriorSetup actors from /Game/Golmok/Zones/z_synthetic_scan_001_room/v1/L_z_synthetic_scan_001_room
interior_setup: sublevel /Game/Golmok/Zones/z_synthetic_scan_001_room/v1/L_z_synthetic_scan_001_room actors=['Interior_Light_z_synthetic_scan_001_room'] (level coordinates)
```
- [ ] 에셋이 **덮어써진다**(`SM_c_e000_n000_2`·`T_facade_1` 같은 접미 없음; `replace_existing=True`). 콘텐츠 브라우저 목록이 §2·§4와 동일.
- [ ] 아웃라이너에 `GeoOrigin`·`Zone_z_synthetic_scan_001`·`Zone_z_synthetic_scan_001_room`이 각 1개(중복 스폰 없음).
- [ ] 서브레벨에 `ManualProp`이 **살아남고** `Interior_Light_…`는 1개(태그 `GolmokInteriorSetup`만 지우고 다시 만든다).
- [ ] §5 왕복이 그대로 동작.
3. 텍스처까지 다시 임포트하는 기본 재실행: `zi.run(r"D:\golmok_synth\zones\z_synthetic_scan_001", level="/Game/Golmok/Maps/L_ZoneTest06", geo_origin="area")`(`reimport_textures` 기본 True — `T_facade`·`T_ground`는 규약 경로에 `replace_existing=True`로 **제자리** 재임포트(삭제·rename 없음, 같은 에셋 객체라 `MI_*` 참조 유지; V-04b F3), `SM_*`는 이전 에셋을 지우고(`delete_asset`은 참조를 확인하지 않는 강제 삭제) 스크래치에서 옮긴다).
- [ ] `zone_import: done … 8 assets, 0 warnings`(`M_ZoneScan … default was …` 경고 없음), 그 사이 `moved` 줄 4개(청크 2·충돌 2; 텍스처는 제자리, `T_ZoneScanDefault`는 이미 있어 다시 만들지 않음). `full precision UVs (LOD0) on 2/2 chunks (2 set, 0 already on)` — 청크는 새로 임포트한 에셋이라 매번 다시 켠다(`already on`이 나오면 임포터가 값을 넘겨받은 것, 기록만; §12 #41).
- [ ] **PC 재현 카드(V-04b F3)**: 에디터를 완전히 닫고 **새 에디터 프로세스**에서 `L_ZoneTest06`을 연 직후 이 3단계만 다시 실행한다(V-04b에서 `rename_asset`이 "An asset already exists at this location"으로 실패한 조건). 통과하면 `done … 0 warnings`; 실패하면 `zone_import: ERROR replace: …` 줄 전체(대상 경로·`does_asset_exist`·디스크 `.uasset` present/absent)와 Output Log의 `LogAssetRegistry`·`LogUObjectGlobals` 줄을 §11에 옮기고, 우회는 에디터 종료 → 디스크 `<Project>\Content\Golmok\Zones\z_synthetic_scan_001\v1` 폴더 삭제 → 재실행(§12 #8). `could not rename …`/`RenameAsset failed`로 나와도(잔존 검사는 에셋 레지스트리 기준이라 디스크·메모리 패키지 잔존은 잡지 못함) 같은 기록(디스크 `.uasset` 유무, `LogAssetRegistry`·`LogUObjectGlobals` 줄)을 남긴다(R69-2). 제자리 재임포트 뒤 텍스처 줄에 `, vt enabled after import`가 붙으면 기록만 한다(엔진이 파이프라인 기본값을 다시 적용한 경우, R69-9). → V-04c(2026-10-04) 통과: `0 warnings`·`moved` 4·접미 없음(§11 인계 9).
- [ ] `M_ZoneScan` 더블클릭: 기본 텍스처 여전히 `T_ZoneScanDefault`, 컴파일 오류 없음. `MI_facade`·`MI_ground`의 `BaseColor`가 새 `T_facade`·`T_ground`이고 뷰포트의 벽 색·타일 숫자가 §2와 같다(회색 격자 기본 머티리얼이면 §12 #10).
- [ ] UDIM 폴백 PC(§2에서 `packed from 3 tiles`였던 경우)에서도 같다: `T_facade`는 제자리에서 다시 묶인다(`deleted importer-created asset …/Textures/T_facade` 줄 없음).

## 7. spike_runner 리허설 (합성 zone, `L_ZoneTest06`)
시점 10개를 저장한다(이름 고정: research/08 조건 3/4/3). 뷰포트를 옮겨 가며:
```python
import golmok.viewpoints as v
v.save("far_01"); v.save("far_02"); v.save("far_03")          # 원경: 지면 끝에서 벽들을 한눈에
v.save("mid_01"); v.save("mid_02"); v.save("mid_03"); v.save("mid_04")   # 중경: mid_01 프리셋 비교, mid_02 청크 이음새(x 0 m 경계), mid_04 얇은 구조물(창틀)
v.save("near_01"); v.save("near_02"); v.save("near_03")      # 근경 0.5 m: 타일 숫자, near_03 캐릭터 그림자 자리
import golmok.spike_runner as s; s.prepare()
```
```
spike_runner: viewpoints L_ZoneTest06: 10 saved, missing=[]
```
(빠진 이름은 `missing=['mid_04']`처럼 나온다. 시점 파일 `Config\Golmok\Viewpoints\L_ZoneTest06.json`.)

무인 캡처(PIE 상태기계; 태그 `a`만, 프리셋 2개 → 20장):
```python
s.capture_all(tags=("a",), presets=("clear_noon", "night"), mode="pie")
```
기대 로그(시점마다 `>` 3줄 + `captured` 1줄; 프리셋이 바뀔 때만 `golmok.tod`):
```
spike_runner: layers tag=a zone_visual=True Spike_b=False Spike_c=False (actors 2, editor)
spike_runner: PIE begin tag=a
spike_runner: > golmok.hud 0
spike_runner: layers tag=a zone_visual=True Spike_b=False Spike_c=False (actors 2, pie)
spike_runner: > golmok.tod clear_noon
spike_runner: > golmok.path play vp_far_01
spike_runner: > HighResShot 2560x1440 filename="<Project>/Saved/Screenshots/Golmok/a/clear_noon/far_01"
spike_runner: captured <Project>\Saved\Screenshots\Golmok\a\clear_noon\far_01.png (2560x1440)
spike_runner: > golmok.path stopplay
spike_runner: > golmok.path play vp_far_02
…
spike_runner: > golmok.tod night
…
spike_runner: PIE end tag=a
spike_runner: done capture: 20 saved, 0 missing -> <Project>\Saved\Screenshots\Golmok
```
(`actors N`은 가시성을 바꾼 액터 수 — 합성 레벨에는 zone 1개뿐. PIE는 **레벨 뷰포트 안에서** 돈다: `editor_request_begin_play()`는 엔진이 목적지를 첫 활성 레벨 뷰포트로 고정하고 플레이 모드·New Window Size 설정을 보지 않는다. 그래서 크기는 창이 아니라 `HighResShot 2560x1440`이 정한다(엔진이 `<name>00000.png`로 쓰고 spike_runner가 `<name>.png`로 개명). 3 s 워밍업 뒤 카메라가 시점을 차례로 돈다; 시점당 약 5~6 s. 재생 중 캐릭터는 숨는다.)
- [ ] `<Saved>\Screenshots\Golmok\a\clear_noon\` 10장 + `a\night\` 10장, 모두 **2560×1440**(레벨 뷰포트 크기와 무관), HUD 없음, 캐릭터 없음, 시점 이름과 내용이 맞다(`far_01.png`가 원경). `…00000.png`가 남아 있지 않다. 단 `a\night\` 10장은 V-03 실측(`pc-verify-wp05.md` 결과 표 §3 메모, STATUS V-03 ⑤)대로 **검은 화면이 정상**(태양 off + real-time SkyLight; D-010 look-dev 범위, WP-06 밖) — 파일 10장·2560×1440·폴더(`a\night\`, `a\current\` 아님)·`> golmok.tod night` 로그만 확인한다.
- [ ] **백그라운드 재확인(§12 #35, V-01)**: 같은 명령을 **에디터 창을 뒤로 보낸 채**(다른 창을 앞에) 한 번 더. V-01에서는 에디터 뷰포트가 백그라운드에서 그리기를 멈췄다 — 레벨 뷰포트 PIE도 멈추는지는 확인되지 않았다. 결과(동일 / 느림 / `missing … (timeout)` 연속)와 걸린 시간을 §11에. 멈추면 캡처는 창을 앞에 두고 돌린다(설계 변경 필요 여부를 인계 메모에).
- [ ] **무인 실행(§12 #34)**: `-ExecCmds`는 쉼표로 명령을 나누므로(pc-setup.md) 인자에 쉼표가 있는 호출은 파일로 넘긴다. 에디터를 닫고 PowerShell에서
  ```powershell
  Set-Content -Encoding utf8 "$env:TEMP\golmok_capture_a.py" 'import golmok.spike_runner as s; s.capture_all(tags=("a",), presets=("clear_noon",), quit_editor=True)'
  & "$env:UE_ROOT\Engine\Binaries\Win64\UnrealEditor.exe" "<Project>\Golmok.uproject" /Game/Golmok/Maps/L_ZoneTest06 '-ini:Game:[/Script/Golmok.GolmokZoneSubsystem]:bDiscoverFromIndex=False' -ExecCmds="py $env:TEMP\golmok_capture_a.py"
  ```
  GUI 에디터(`UnrealEditor.exe`)여야 한다 — PIE는 렌더링이 필요하므로 `UnrealEditor-Cmd`·`-nullrhi`로는 안 된다. 끝에 `, Quit`/`QUIT_EDITOR`를 붙이지 않는다: `Quit`는 에디터를 끝내지 않고(V-03), `QUIT_EDITOR`는 비동기 상태기계가 끝나기 전에 에디터를 닫는다. 기대 로그 끝:
  ```
  spike_runner: done capture: 10 saved, 0 missing -> <Project>\Saved\Screenshots\Golmok
  spike_runner: capture finished; quitting the editor (quit_editor=True)
  ```
  에디터 프로세스가 PIE 종료 뒤(최대 5 s) 스스로 끝난다. 끝나지 않으면 §12 #34.
- [ ] 컨택트 시트:
  ```python
  s.contact_sheet(tags=("a",), presets=("clear_noon", "night"))
  ```
  ```
  spike_runner: contact sheet -> <Project>\Saved\Screenshots\Golmok\contact_sheet.html
  ```
  브라우저로 열면 프리셋별 표 2개(시점 10행 × 열 `(a) 메시 Nanite+Lumen | (b) Cesium splat | (c) XGRIDS LCC | (a+c) 하이브리드`), (a) 열에 20장, 나머지 열은 `missing`.
- [ ] (선택) 유인 경로: 에디터 창을 앞에 두고 `s.capture_all(tags=("a",), presets=("clear_noon",), mode="editor")` → `viewpoints.capture`가 뷰포트에서 10장(`Capturing 10 screenshots -> …` 로그, 같은 폴더에 덮어씀).
- [ ] `s.report_template()` → `<Saved>\Golmok\spike\report_template.md`(표 헤더가 `docs/research/08-spike-results.md`와 같다).

실패 시:
- `a\night\*.png`가 전부 검정 → 정상(위 체크 참고, V-03 ⑤), 조치 없음·§12로 가지 않는다. `a\clear_noon\`까지 검정일 때만 아래 `golmok.path play: ERROR` 항목(§12 #24)을 본다.
- `spike_runner: WARNING PIE did not start …` / `spike_runner: PIE begin tag=a` 뒤 60 s 침묵 → §12 #16(레벨 뷰포트가 하나도 열려 있지 않으면 `editor_request_begin_play()`는 아무것도 하지 않는다: 레벨 뷰포트를 열고 재시도. Play 드롭다운의 모드는 이 호출에 영향이 없다; 안 되면 창을 앞에 두고 `mode="editor"`).
- `spike_runner: WARNING <path>: 1280x720, expected 2560x1440 (runbook #35)`처럼 크기 경고 → PNG는 저장됐지만 `HighResShot 2560x1440`이 그 크기로 렌더하지 않았다(§12 #35; 최대 텍스처 크기·GPU 메모리). 실제 크기를 §11에 적고 `viewpoints.RES_X/RES_Y`를 바꿀지 결정.
- `spike_runner: missing <path> (timeout)` → 파일이 30 s 안에 안 생김: 콘솔 명령이 PIE 월드에 닿지 않는다(§12 #15; 로그에 `golmok.*: no debug subsystem`이면 월드가 에디터 월드), `HighResShot`이 다른 이름(카운터 `00001` 등)으로 썼다(§12 #30; 폴더를 보고 이름을 §11에), 또는 에디터 창이 뒤에 있어 레벨 뷰포트가 그리기를 멈췄다(§12 #35).
- 파일이 `…\a\current\far_01.png`에 생기고 missing 보고 → `golmok.tod`가 `AGolmokTimeOfDay`를 못 찾음(§12 #13; L_ZoneTest 조명 액터 태그 `GolmokLighting` 확인 — WP-05 런북 §3).
- `spike_runner: WARNING viewpoints: … not saved` / `missing=[…]` → `v.save` 누락.
- `golmok.path play: ERROR …` 뒤 검은 화면 → 2샘플 600 s 경로 JSON을 C++ 파서가 거부(§12 #24). `<Saved>\Golmok\Paths\vp_far_01.json`을 §11에 첨부.

## 8. `-game` 성능 (정본)
1. PIE에서 경로 녹화(WP-05 런북 §7과 같은 규칙): 콘솔 `golmok.path record walk_01` → **3 s 제자리** → 약 60 s 걷기(지면 전체·문 왕복 포함) → `golmok.path stop` → `<Saved>\Golmok\Paths\walk_01.json`. PIE 종료.
2. 레이어 맵 저장(태그 b·c·ac; 합성 레벨엔 `Spike_*` 액터가 없으니 zone 가시성만 다르다). 현재 맵을 Save As(`EditorLoadingAndSavingUtils.save_map`)로 `L_Spike_<tag>`에 저장 → 레이어 적용 → 저장; 태그마다 원본을 다시 연다. 레이어는 `L_Spike_<tag>`가 열린 뒤에만 적용하고 원본은 저장하지 않는다. 원본(`L_ZoneTest06`, 외부 액터 패키지 포함)에 저장 안 된 변경이 있으면 아무것도 열거나 저장하기 전에 `RuntimeError: /Game/Golmok/Maps/L_ZoneTest06 has unsaved changes; save or discard them, then rerun save_layer_levels (runbook #18)`로 멈춘다 — §7 `capture_all`이 남긴 레이어 플래그일 수 있으니(J26) 원본에 저장하지 말고 버린 뒤(File › Open Level로 `L_ZoneTest06`을 다시 열고 저장 프롬프트에서 Don't Save) 재실행, 직접 고친 내용이면 저장 뒤 재실행. 월드를 `duplicate_asset`으로 복제한 뒤 `load_level`하면 5.8.3에서 fatal이라 쓰지 않는다(`Old world … not cleaned up by garbage collection while loading new map!` → World Memory Leaks, EditorServer.cpp:2544; §0 사본에서 PC 재현 2026-09-28 — 이 함수는 같은 패턴이라 선제 수정, T5·V-04b PC 확인):
   ```python
   import golmok.spike_runner as s
   s.save_layer_levels()
   ```
   ```
   spike_runner: layers tag=b zone_visual=False Spike_b=True Spike_c=False (actors 2, editor)
   spike_runner: layer level /Game/Golmok/Maps/L_Spike_b saved (tag b)
   spike_runner: layers tag=c zone_visual=False Spike_b=False Spike_c=True (actors 2, editor)
   spike_runner: layer level /Game/Golmok/Maps/L_Spike_c saved (tag c)
   spike_runner: layers tag=ac zone_visual=True Spike_b=False Spike_c=True (actors 2, editor)
   spike_runner: layer level /Game/Golmok/Maps/L_Spike_ac saved (tag ac)
   ```
   - [ ] `/Game/Golmok/Maps/L_Spike_b`·`L_Spike_c`·`L_Spike_ac` 3개, 끝에 `L_ZoneTest06`로 복귀. `L_Spike_b`를 열면 `Zone_z_synthetic_scan_001`의 `Auto Managed` ✖만 저장돼 있다(Visual 표시 상태 `bVisualVisible`은 UPROPERTY가 아니라 저장되지 않음; `-game` b에서는 zone이 로드되지 않아 시각·충돌 모두 없음 — V-04b D1) 디테일 `AutoManaged` ✖.
   - [ ] 에디터가 끝까지 살아 있다(fatal·`World Memory Leaks` 없음). 태그마다 `spike_runner: WARNING save_map left /Game/Golmok/Maps/L_ZoneTest06 open; opening /Game/Golmok/Maps/L_Spike_<tag> from disk (runbook #18)`가 찍히면 `save_map`이 열린 월드의 패키지 이름을 바꾸지 않는 것이다(동작은 정상; §12 #18 확인 결과로 §11에 적는다). 이 줄이 없으면 이름 바꾸기(Save As) 동작이 확인된 것. WARNING 뒤 fatal이면 로그를 §11에 붙이고 에디터를 다시 연 뒤 태그마다 수동: `L_ZoneTest06` 열기 → File › Save Current Level As로 `L_Spike_<tag>` 저장 → `s.apply_layers("<tag>")` → (b·c) `Zone_*` 디테일 `AutoManaged` 끄기 → 저장. 다른 오류·경고 문구는 §12 #18.
3. 스크립트 생성·실행(`discover_from_index=False`: 합성 검증이라 `-game` 프로세스마다 WP-09 인덱스 발견을 끈다 — §0·§12 #39):
   ```python
   s.game_scripts(paths=("walk_01",), tags=("a", "b"), discover_from_index=False)
   ```
   ```
   spike_runner: -game script -> <Project>\Saved\Golmok\spike\run_game_perf.ps1 (2 runs)
   ```
   - [ ] `.ps1`의 `Invoke-GolmokRun` 줄마다 `'-ini:Game:[/Script/Golmok.GolmokZoneSubsystem]:bDiscoverFromIndex=False'`가 `-ExecCmds` 바로 앞에 한 번. 셋째 줄 `$pathDirs`에 프로젝트 `Saved\Golmok\Paths`(경로 JSON 원본 폴더)가 없다 — `%LOCALAPPDATA%` 후보만, 후보가 없으면 `$pathDirs = @()`이고 `foreach` 복사 줄이 없다(T5의 Copy-Item 자기 복사 경고 제거).

   에디터를 **닫고** PowerShell:
   ```powershell
   & "<Project>\Saved\Golmok\spike\run_game_perf.ps1"
   ```
   기대 출력(run마다 1~2분; `-RenderOffscreen`이라 창이 뜨지 않는다):
   ```
   csv a_clear_noon_walk_01 -> C:\Users\<me>\AppData\Local\UnrealEngine\5.8\Saved\Profiling\CSV\Profile(…).csv
   csv b_clear_noon_walk_01 -> …
   golmok-perf "<Project>\Saved\Golmok\spike\csv\a_clear_noon_walk_01.csv" "<Project>\Saved\Golmok\spike\csv\b_clear_noon_walk_01.csv" --label a_clear_noon_walk_01 --label b_clear_noon_walk_01 --markdown
   ```
   - [ ] `<Saved>\Golmok\spike\csv\a_clear_noon_walk_01.csv`·`b_…csv` 생성. 로그 `<Saved>\Golmok\spike\game_a_clear_noon_walk_01.log`에 `GolmokDebugSubsystem: path play 'walk_01' (60.x s, 60x samples) + CsvProfile` → `CsvProfile Start (path 'walk_01')` → `csv: …` 줄이 있고 프로세스가 스스로 종료했다(`-ExitAfterCsvProfiling`; 타임아웃 900 s kill이면 Warning `… timeout after 900 s`).
   - [ ] **CSV 프레임 수 ≈ 경로 길이 × fps**(60 s × ~150 fps ≈ 9,000; 첫 2 s는 `golmok-perf`가 버린다). 3,000 근처면 `-csvCaptureFrames`가 섞인 것(명령줄에 있어서는 안 된다 — `.ps1` 확인).
   - [ ] 마지막 줄의 `golmok-perf …` 명령을 tools venv에서 실행 → 표 2행(`a_clear_noon_walk_01`, `b_clear_noon_walk_01`; b는 zone 시각 레이어가 꺼져 fps가 더 높다). 표를 §11에 붙인다. CSV 위치(프로젝트 `Saved` vs `%LOCALAPPDATA%`)를 §11에.

실패 시: 로그에 `golmok.*: no debug subsystem in this world (game / PIE only).`가 `path play` 앞에 있고 CSV 없음 → `-ExecCmds`가 맵 로드 전에 실행된 것(§12 #17) → §9의 PIE 참고치로 대체하고 §11에 "PIE"라고 적는다. `run_game_perf.ps1`의 `Write-Warning … no CSV newer than …` → 두 Saved 후보 모두에 CSV가 없음: 로그의 `csv: no Profile*.csv yet in …` 줄과 실제 폴더를 §11에. `UnrealEditor.exe` 경로 오류 → §12 #27(`$env:UE_ROOT` 설정 후 `s.game_scripts` 재생성). `L_Spike_b` 저장 실패 → §12 #18(File › Save Current Level As로 수동 저장 후 `apply_layers("b")` 재실행).

## 9. PIE 성능 참고치 (선택)
에디터에서:
```python
s.perf_all(paths=("walk_01",), tags=("a",))
```
```
spike_runner: layers tag=a zone_visual=True Spike_b=False Spike_c=False (actors 2, editor)
spike_runner: PIE begin tag=a
spike_runner: > golmok.hud 0
spike_runner: layers tag=a zone_visual=True Spike_b=False Spike_c=False (actors 2, pie)
spike_runner: > golmok.tod clear_noon
spike_runner: > golmok.path play walk_01 --csv
spike_runner: csv <Project>\Saved\Profiling\CSV\Profile(…).csv -> golmok-perf "<Project>\Saved\Profiling\CSV\Profile(…).csv" --label a_clear_noon_walk_01 --markdown
spike_runner: PIE end tag=a
spike_runner: done perf (PIE, reference only): 1 saved, 0 missing -> <Project>\Saved\Profiling\CSV
```
- [ ] PIE(에디터) CSV는 `<Project>\Saved\Profiling\CSV\`. `golmok-perf` 표 1행을 §8의 `-game` 값과 나란히 §11에(에디터 오버헤드만큼 낮다 — 참고치).
- [ ] `spike_runner: csv …` 줄은 `> golmok.path play walk_01 --csv` 뒤 **경로 길이 + 약 2 s**에 찍힌다(엔진은 `CsvProfile Start` 즉시 `Profile(<stamp>).csv`를 만들고 경로가 끝날 때까지 쓴다 — `perf_all`은 경로가 끝난 뒤 쓰인 파일이 `CSV_SETTLE_S` 2 s 동안 안 바뀌어야 받는다(후속 #29: 엔진의 쓰기 간격이 길면 관측한 최대 간격 × 1.5, 최대 `CSV_SETTLE_MAX_S` 10 s — 그만큼 `csv` 줄도 늦다); T5 인계 6의 0.3 s 조기 완료 수정). `golmok-perf` 프레임 수 ≈ 경로 길이 × fps(2프레임이면 조기 완료 재발 — §11에). 프레임 수가 길이 × fps보다 몇 초분 적으면 히치(셰이더 컴파일·서브레벨 로드·GC)로 게임 시간이 실제 시간보다 늦어져 재생이 JSON 길이를 넘긴 채 CSV 쓰기 간격이 그때까지 관측한 최대 간격 × 1.5(settle 2~10 s)를 넘은 경우다 — 짧은 경로(첫 쓰기 간격은 세지 않음)·꼬리에서 느려진 쓰기·10 s 초과 포함(PR #44 리뷰 F1, 후속 #29·PR #47 리뷰 R29-1) — 참고치라 재실행으로 충분, §11에 프레임 수를 적는다.

실패 시: `spike_runner: missing <Project>\Saved\Profiling\CSV\Profile*.csv (timeout, a_clear_noon_walk_01; <csv> not complete: last change … s after play, path … s)` → CSV는 있지만 경로 길이 + 60 s 안에 완성되지 않았다: 마지막 변경이 타임아웃 직전(경로 길이 + 60 s 근처)이면 파일이 계속 쓰이는 중(`CsvProfile Stop`이 안 됨 — Output Log의 `GolmokDebugSubsystem: path play 'walk_01' finished …`·`csv: …` 줄 확인), 경로 길이보다 1 s 넘게 앞이면 캡처가 일찍 끝났다(경로 중단 — 같은 로그의 `stopped (…)` 사유). 파일 이름·두 수치를 §11에. `(timeout, …)`만 있으면 CSV가 아예 없다(§12 #15·#17).

## 10. `basemap_import` 보강 (선택; V-02 베이스맵이 있는 PC)
`L_Basemap_Yeonnam`을 열고 WP-04 런북(V-02)과 같은 명령으로 재실행:
```python
import golmok.basemap_import as b; b.run(r"D:\golmok_basemap\yeonnam")
```
```
basemap_import: GeoOrigin lat=… lon=… h=… (basemap origin; ellipsoidal = DEM orthometric + --geoid-offset)
```
- [ ] 아웃라이너 `Golmok/GeoOrigin`의 Latitude/Longitude/HeightEllipsoidal = 베이스맵 `manifest.json`의 `origin`(`CesiumGeoreference`와 같은 값). 이미 있으면 갱신만(중복 없음, §12 #20).
- [ ] `--exclude`는 에디터에서 할 일이 없다(빌드 시 타일에서 제외됨; docstring 확인만).

## 11. 결과 기록

2026-09-28 Astra T5, 별도 worktree, main `b8b442c`(PR #43) 반영. **T5 실행·보고 완료, V-04 최종 판정은 리뷰에서 확정.** §0·§8 GC 차단은 Save As로 해소했다. 선택 §9 실패와 아래 부분 확인·미실행 항목은 남긴다. 제품 코드 수정 없음.

| 항목 | 결과 | 메모·실측 |
|---|---|---|
| 전제(pytest·`L_ZoneTest06` 사본) | **통과** | UE5.8.3 빌드 5.32s 성공. 08:44Z 오케스트레이터 지시의 Save As §0 실행 성공. 원본 L_ZoneTest SHA-256 전후 동일 |
| §1 생성(파일 27개·PNG·validate OK) | **통과** | --interior 파일27개, PNG5개256×256 디코딩·색/숫자/흰 사각형 확인. 실외·실내 strict validate 오류0·경고0. 자체 Saved/T5Synthetic 사용(D: 대체) |
| §2 route / obj mapping / glb mapping | **통과** | route=fbx. OBJ scale=1, GLB scale=100, 양쪽 M=diag(1,-1,1), err=0 |
| §2 텍스처 | **부분 확인** | facade tiles=[1001,1002,1011], 512×512, merged by importer; ground256×256; VT 모두 true. 낮 캡처에 빨강1001·초록1002·파랑1011 표시. 모든 면의 숫자 방향은 미확인 |
| §2 청크·충돌 | **부분 확인** | 청크2개 각66tris·bounds_error_cm=0·unmatched=[]·ground/facade 슬롯 일치; 충돌2개 bounds오차0. 두 청크 Nanite enabled=True 직접 조회. 실제 보행 충돌은 §3 통과 |
| §2 GeoOrigin·Zone 액터·뷰포트 | **부분 확인** | 에디터 액터 목록 GeoOrigin·Zone_z_synthetic_scan_001·Zone_z_synthetic_scan_001_room 각1개. 낮 캡처 확인. GeoOrigin API=(37.56,126.923,40.0), expected.json.area_origin과 일치 |
| §3 PIE 걷기(유리·문·블록·경사) | **드라이버 통과** | InputKey 실제 CharacterMovement. 1s 압박 Δ위치: 유리0.000cm·벽1.219cm·블록0.000cm(<5). 장애물 남면 접촉 좌표도 단언. 약30m 경사 최저 발바닥−지면=+2.158cm. 시작 HUD ENU=(176.71,223.98,10.94) |
| §4 실내 | **부분 확인** | round_trip.ok=true, dist=4.578891290460186e-06m, yaw_err=6.523411732928253e-05deg, parent_version=1. 서브레벨 생성, 조명1개. #29 importer 긴 이름 축약→rename 경고1개. PointLight API=3000cd·3000K·use_temperature=True, area-level 위치=(18170.579,-23258.019,1249.316), room-local 환산=(400,-340,250)cm |
| §5 포털 왕복 | **드라이버 통과** | 문 통과 local north=889.487cm, inward→overlay off/outward→trigger 이탈 후 unload를 2회 확인. 노란 방·1001·따뜻한 조명·interior HUD 캡처. 실내 서·북·동벽1s 압박 Δ=0cm, 접촉x=162.102/y=1337.918/x=837.899cm. 천장은 위쪽 충돌 trace local z=299.999cm 확인(실제 점프는 미실행) |
| §6 재실행 | **부분 확인** | reimport_textures=False 및 True, interior_setup 재실행 완료. ManualProp 보존·Interior_Light 각1개. True 재임포트 경고0·크기512/256 정상. False 직후 readback32×32 → 새 에디터 12s 대기 후512/256 확인(아래). 재임포트 뒤 §5 실제 드라이버 왕복 통과 |
| §7 시점·캡처·무인 종료 | **파일 생성 통과 / HUD 관찰** | 고정 시점10개 저장·prepare 누락0. a×clear_noon/night 20장 모두2560×1440, 0 missing. 인덱스 분리 후 재검증: 전경53.656s·백그라운드67.063s 각각20/20. 메모장을 앞에 두어도 PIE 그리기 지속, 약25% 느림(단일 비교). quit_editor=True 후 프로세스 종료 |
| §7 컨택트 시트·템플릿 | **생성 확인** | contact_sheet.html·report_template.md 생성. HTML table2개·img20개 확인, 실제 이미지도 별도 열어 확인. 브라우저 file:// 접근은 도구 보안정책으로 거부되어 HTML 렌더는 미확인(우회하지 않음) |
| §8 레이어 맵·-game CSV | **통과** | PR #43 반영 후 b·c·ac Save As→디스크 재열기→저장 성공, 원본 맵 해시 불변. walk_01 73.003s·731샘플. a/b 모두 CSV 생성·경로 종료·자동 종료 성공(아래). `-game`은 Saved 아래 실행 사본 스크립트에 `bDiscoverFromIndex=False`를 더해 측정(원본 스크립트 불변, 인계 7). 레이어 상태(`L_Spike_b` Visual off·AutoManaged ✖·`L_ZoneTest06` 복귀)는 GUI로 눈으로 확인하지 않았고 AutoManaged 저장값 readback도 없음(Astra PR #41 코멘트 11:07Z, 리뷰 T5); 근거는 로그뿐 — `t5-save-layers-fixed.log`의 `spike_runner: layers tag=b zone_visual=False Spike_b=True Spike_c=False (actors 2, editor)`(10:10:50Z), 이어서 `L_ZoneTest06` 오디오 디바이스 재등록(원본 재로드)과 `T5_LAYERS ['/Game/Golmok/Maps/L_Spike_b', '/Game/Golmok/Maps/L_Spike_c', '/Game/Golmok/Maps/L_Spike_ac']`. 저장된 Visual/AutoManaged 값의 독립 검증은 다음 PC 세션(§8 2단계 체크) |
| §9 PIE 참고치 | **실행 실패(선택)** | perf_all이 기록 중인 CSV 생성만 보고 PIE 종료. 73s 경로 대신 첫2s 제외2프레임만 남음. fps 참고값으로 인정하지 않음 |
| §10 basemap GeoOrigin | **미실행(선택)** | 다른 세션의 베이스맵을 변경하지 않음 |
| 게이트 | **통과** | ruff check, format103파일, PR #43 병합 후 pytest763 passed/77 skipped, check_repo OK. UE 전체 -SetupDevLevel 재실행: 28 Success(21+경고7), fail0; RenderEvidence 기본 NOT EXECUTED를 제외한 실제27개. 별도 opt-in 보행은 실행 성공 |
| 고친 API | **문서만** | 승인된 §0 Save As 절차 및 §12 #8·#18 관찰 기록. 제품 Python/C++ 수정 없음. 09:14Z 승인된 Astra 테스트 opt-in 드라이버2파일 추가/연결 |

### InputKey 실행 근거 (오케스트레이터 09:14Z 허용)

`Tests/GolmokCharacterRosterZoneWalk.cpp`를 기존 RenderEvidence의 `-GolmokZoneWalk` opt-in으로 연결했다. 새 테스트 등록 없음(총28개 유지). `-GolmokZoneWalkMap=/Game/Golmok/Maps/L_ZoneTest06` 필수·DoesPackageExist 검사, 코스 선택은 `-GolmokZoneWalkCourse=0..5`. 실시간 PIE, PlayerStart 초기 배치1회 외 텔레포트 없음. 각 코스 위치·HUD·단언·엔진 화면을 Saved/Automation/WP06ZoneWalk에 기록한다. 실제 키보드/애니메이션 품질 판정은 아니다.

§3 지시대로 사본의 PlayerStart를 expected.json=(17670.59,-22398,1149.36)으로 옮겼다. 원본에서 상속된 이전 위치는 local north=-5m였다. 이전 Zone 인덱스가 다른 합성 Zone을 중첩 로드하는 것도 발견해 최초 실행은 판정에서 제외했다. 최종 프로세스에만 `-ini:Game:[/Script/Golmok.GolmokZoneSubsystem]:bDiscoverFromIndex=False`를 적용(설정 파일 변경 없음). 드라이버는 발견된 Zone이 있거나 PlayerStart가 기대 위치와5cm 이상 다르면 실패한다. 시작 HUD=2 placed zones·0 discovered.

실행: 렌더링 UnrealEditor.exe에 위 옵션과 `-ExecCmds="Automation RunTests Golmok.Character.RenderEvidence;Quit" -ReportExportPath=<Saved>/Automation/T5WalkFinal` 전달. 코스0~4 단언13개와 추가 코스5(실내) 단언12개, 합계25개 통과, 각 실행 보고서 succeeded=1/failed=0, exit0. 최종 실내 코스 빌드6.01s 성공. 경로 녹화는3s 제자리 뒤 지면·문 왕복2회를 포함, 최종73.003s/731샘플. 첫 오염 실행·PlayerStart 조정 전 실행은 최종 결과에 포함하지 않았다.

포털 로그(UTC, 최종 실행 첫 왕복; 보존 로그 `tools/.venv/t5-walk-final.log`의 LogGolmok 줄 원문 — Astra가 PR #41 코멘트(11:07Z)로 제공, 리뷰 T3. 첫 두 줄(비동기 로드·preload)은 §5 기대 블록에 없는 WP-09 줄이고, 그 뒤는 기대 블록과 같은 순서다. 오버레이 on은 진입 2.6 s 뒤, 트리거 이탈(42.786) 3.7 s 뒤 언로드):
```text
[2026.09.28-09.27.34:756][888]LogGolmok: Zone z_synthetic_scan_001_room v1: async load requested (2 assets, 0 missing, priority 100)
[2026.09.28-09.27.34:756][888]LogGolmok: Portal door_1: interior preload requested -> zone z_synthetic_scan_001_room loading (pinned)
[2026.09.28-09.27.34:783][891]LogGolmok: Zone z_synthetic_scan_001_room: chunk c_e000_n000 bbox center -> level (18170.58, -23258.02, 1149.32) cm
[2026.09.28-09.27.34:783][891]LogGolmok: Zone z_synthetic_scan_001_room: portal door_out -> z_synthetic_scan_001 rel (400, 20, 0) cm yaw 90.0 radius 100 cm -> level (18170.58, -22898.01, 999.33) [marker]
[2026.09.28-09.27.34:783][891]LogGolmok: Zone z_synthetic_scan_001_room v1 loaded (async 26.0 ms wait + 0.9 ms build): chunks 1/1 (0 wire boxes), collision 1/1, blockers 0/0, portals 1 (WP-05)
[2026.09.28-09.27.35:006][918]LogGolmok: Portal door_1 (z_synthetic_scan_001 -> z_synthetic_scan_001_room): player within 100 cm -> load [zone z_synthetic_scan_001_room loaded (pinned)]; sublevel /Game/Golmok/Zones/z_synthetic_scan_001_room/v1/L_z_synthetic_scan_001_room (LevelInstance)
[2026.09.28-09.27.37:621][223]LogGolmok: TimeOfDay: interior overlay on (source door_1, base clear_noon)
[2026.09.28-09.27.37:621][223]LogGolmok: Portal door_1: crossed inward
[2026.09.28-09.27.42:786][836]LogGolmok: TimeOfDay: interior overlay off -> clear_noon
[2026.09.28-09.27.42:786][836]LogGolmok: Portal door_1: crossed outward
[2026.09.28-09.27.46:521][284]LogGolmok: Zone z_synthetic_scan_001_room v1 unloaded
[2026.09.28-09.27.46:521][284]LogGolmok: Portal door_1: player left -> unload z_synthetic_scan_001_room (zone z_synthetic_scan_001_room unloaded (portal)); sublevel out
```

[유리 압박](pc-verify-wp06-glass.jpg), [실내 보행](pc-verify-wp06-interior.jpg). 종료 시 zone.list=실외 loaded·실내 unloaded. 추가 실내 코스에서 진입2.100s 후 전환 종료·fog=0·exposure bias=base+1EV를 직접 계측했다. 천장 검증은 trace이며 점프 동작으로 과장하지 않는다.

### `-game` 성능(1920×1080, a/b)

RTX5060, 다른 UE 프로세스 없는 상태에서 실행. 원본 생성 스크립트는 보존하고 Saved 아래 실행 사본에만 위 인덱스 탐색 비활성 옵션을 추가했다. CPU/GPU를 쓰는 검사와 겹치지 않았다. 경로73.0s·731샘플, CsvProfile Start→csv 로그 확인, -csvCaptureFrames 없음, 타임아웃 아닌 자동 종료. CSV는 프로젝트 Saved/Profiling/CSV/Profile(20260928_184024).csv에 생성됐고 Saved/Golmok/spike/csv/a_clear_noon_walk_01.csv로 복사됐다. 아래 프레임은 golmok-perf의 첫2s 제외 후 집계다. 단일 실행 수치이며 품질 승인/성능 목표 통과 판정은 아니다.

| 구성 | 프레임 | 평균 fps | 1% low fps | 프레임 p50 ms | p99 ms | Game ms | Render ms | GPU ms |
|---|---|---|---|---|---|---|---|---|
| a_clear_noon_walk_01 | 9861 | 139.1 | 11.1 | 4.63 | 90.27 | 1.80 | 7.18 | 6.56 |
| b_clear_noon_walk_01 | 11675 | 164.6 | 12.4 | 3.03 | 80.78 | 1.41 | 6.07 | 5.58 |

b는10:11:13.654Z CsvProfile Start→10:12:26.632Z csv→10:12:26.700Z ExitAfterCsvProfiling(exit0), 원본 CSV는 Saved/Profiling/CSV/Profile(20260928_191113).csv. a/b 모두 단일 실행이며 성능 목표·품질 승인으로 해석하지 않는다.

생성된 PowerShell의 pathDirs 첫 항목이 원본 경로와 같아 Copy-Item의 자기 자신 덮어쓰기 경고가 있었다. Continue 정책 아래 다음 경로 복사·실행·CSV 수집은 완료됐다. 제품 스크립트 변경 없이 관찰로 인계한다 → [#44](https://github.com/wooklym/golmok/pull/44)(2026-09-28)에서 `_pure.copy_path_dirs`로 원본 폴더를 `$pathDirs`에서 제외(V-04b 2026-09-29 PC 확인: 자기 복사 경고 0줄, §11 인계 8).

### 재현과 인계

1. **§0 선행 차단 해소**: 기존 duplicate_asset→load_level(copy)는 07:13:27Z EditorServer.cpp:2544의 `World Memory Leaks: 2 leaks objects and packages`로 종료했다. 오케스트레이터 [08:44Z 정정](https://github.com/wooklym/golmok/pull/41#issuecomment-5866539207)에 따라 §0를 save_map(world, copy)로 변경해 실제 성공. 원본 SHA-256은 실행 전후 `F284238B2172AC784923EDCD28499DD5A963341C3631FAFD6923BC7AD0E9F3D3`로 동일.
2. **§8 독립 차단 재현**: 정상 L_ZoneTest06을 연 새 에디터에서 `import golmok.spike_runner as s; s.save_layer_levels()` 실행. 09:14:17Z `T5 LAYER START` 직후 첫 L_Spike_b의 복제 World가 GC에 남아 같은 fatal 발생. `T5 LAYER COMPLETE` 없음. PR #43 main b8b442c 반영 후10:10:50~52Z에 b·c·ac 세 맵 생성 성공. Save As는 열린 맵 이름을 바꾸지 않았고, 각 태그에서 #18 ④ 경고 뒤 디스크 재열기가 성공했다(fatal 없음). 원본 L_ZoneTest06 SHA-256은 전후 `ce6ef0994258335e4fb0596b883a095fb610d0393ef11516916941cb388024b5`로 동일. 새 에디터의 저장된 원본으로 시작했으며 dirty 검사 경고 없음. `t5-save-layers-fixed.log` 보존. §12 #18은 병합 지시대로 main 문안을 유지하고 PC 관찰은 여기에 기록한다.
3. **§7 HUD 기대 불일치**: `golmok.hud 0` 이후에도 이미지 좌상단에 `path: play vp_...` 줄이 남는다. GolmokHUD.cpp의 `!Debug->IsHudVisible()` 분기는 IsPlaying일 때 이 줄을 명시적으로 그린다. 일반 HUD와 캐릭터는 숨지만 런북의 HUD 없음 기대를 충족하지 못한다. 캡처 전용 숨김 여부는 오케스트레이터 09:18Z 답변: 재생 중 표시는 의도된 설계이며 캡처 증거에 영향 없음.
4. **텍스처 readback**: reimport_textures=False와 다음 에디터 시작 직후 facade/ground `blueprint_get_size_x/y`가32×32. True 재임포트 보고는512/256이고 실제 캡처에 숫자/색이 보인다. 별도 새 에디터에서 텍스처를 로드한 뒤 slate tick으로12s 대기하자09:15:09Z facade512×512·ground256×256으로 정상화됐다. 즉시 조회는 임시 크기일 수 있으므로 재실행 기대값 판정은 준비 완료 후 해야 한다. 제품 손상으로 판정하지 않는다.
5. **night 관찰**: 첫 실행은 Zone 인덱스 중첩이 있어 외관 판정에서 제외했다. 인덱스 분리 후에도 실내 PointLight가 켜진 시점은 노란 조명이 보이므로 전부 검정은 아니다. 기존 V-03 기록과 이번 측정 조건을 구별하며 야간 품질 판정은 하지 않는다.

6. **선택 §9 조기 완료**: `s.perf_all(paths=("walk_01",),tags=("a",),quit_editor=True)`에서09:43:44.970 CsvProfile Start→09:43:45.313 sr.csv/PIE end→09:43:46.972 done perf1 saved. CSV Profile(20260928_184344).csv의 golmok-perf 집계는 첫2s 제외2프레임이다. _PiePerf WAIT_CSV가 새 Profile 파일 존재/mtime만으로 완료 판정하므로, 생성 중인 파일과 기록 완료를 구별하는 Claude 레인 후속이 필요하다 → [#44](https://github.com/wooklym/golmok/pull/44)(2026-09-28)에서 `_pure.csv_complete`로 수정, §9 기대 대기 시간 갱신, V-04b 2026-09-29 PC 확인(§11 인계 8). 73초 성능값으로 사용하지 않으며 t5-pie-perf.log와 CSV를 로컬 보존했다.

7. **설계와 다른 동작 — Zone 인덱스 발견 중첩(리뷰 T2)**: WP-09 zone 인덱스 발견이 WP-04/05 합성 zone을 `L_ZoneTest06` PIE/`-game`에 겹쳐 로드해 WP-06 zone 시각 레이어를 가렸다(첫 실행은 판정에서 제외). 최종 에디터·`-game` 프로세스에만 `-ini:Game:[/Script/Golmok.GolmokZoneSubsystem]:bDiscoverFromIndex=False`를 주었고, `-game`은 Saved 아래 실행 사본 스크립트에만 이 옵션을 더했다(원본 생성 스크립트·설정 파일 불변). 영향 절 §3/§5/§7/§8. 런북 §0/§8과 `spike_runner.game_scripts`에 이 격리를 넣는 것은 Claude 레인 후속(오케스트레이터 작업 #28) → [#44](https://github.com/wooklym/golmok/pull/44)(2026-09-28)로 반영: §0 에디터 실행 줄, §8 3단계 `discover_from_index=False`, §12 #39(V-04b 2026-09-29 PC 확인(§11 인계 8)).

8. **PR #44 PC 확인(V-04b, 2026-09-29)**: Claude PC 세션(워크트리 `wonderful-herschel-567471`, 브랜치 `pc/v04b-verify-wp06-followup`)이 main `5f6c810`(PR #44·#45)에서 §0~§4를 새로 만들고 §8·§9를 돌렸다. 그 사이 main이 `87e13d8`(PR #47 WAIT_CSV 적응형 settle 포함)로 앞서 있어, 그 빌드에서 §8 3단계와 §9를 한 번 더 돌렸다(두 빌드 판정 동일). 에디터와 `-game`은 모두 §0 `-ini:…bDiscoverFromIndex=False`로 띄웠다. HUD 존 블록 첫 줄은 `zones: 2 zones (load < 150 m, unload > 250 m), 2 basemap actors tagged, 0 discovered, 0 loading`이다(§12 #39 격리 확인). `-game` 로그 두 개에는 `discovered from index` 줄이 없다. §8 1단계: `walk_01`은 T5와 같은 InputKey 드라이버(ZoneWalk course 4: 3 s 제자리 → 지면 동서 횡단·문 왕복 2회)로 녹화했다. 73.0 s·731샘플, 단언 5개 통과. §8 2단계 `s.save_layer_levels()`: 태그마다 #18 ④ WARNING(열린 맵 이름 불변 → 디스크에서 다시 열기) 뒤 b·c·ac가 저장됐다. fatal·`World Memory Leaks` 없음, 원본 `L_ZoneTest06.umap` mtime 불변. **눈 확인(데스크톱 캡처)**: 직후 탭·아웃라이너가 `L_ZoneTest06`이고 Zone Details `Auto Managed` ✔. `L_Spike_b`를 열면 탭·아웃라이너가 `L_Spike_b`이고 `Zone_z_synthetic_scan_001` Details `Auto Managed` ✖(기본값과 다름 표시)이며, Python 읽기도 `auto_managed=False`다(실내 zone도 False). 단 Visual 레이어는 에디터에서 구별되지 않는다. 에디터로 연 맵은 a·b 모두 zone이 `State=Unloaded`·컴포넌트 0개라 벽이 보이지 않고, `bVisualVisible`은 UPROPERTY가 아니어서 맵에 저장되지 않는다. 저장되는 차이는 `bAutoManaged`뿐이고, `-game` b에서는 zone이 로드되지 않는다(시각·충돌 모두 없음 — §8 2단계 "(충돌만)" 문구와 다름, 관찰만). §8 3단계 `.ps1`: `$pathDirs = @('C:\Users\<me>\AppData\Local\UnrealEngine\5.8\Saved\Golmok\Paths')` 한 항목이고 프로젝트 `Saved\Golmok\Paths`는 없다. 두 `Invoke-GolmokRun` 줄 모두 `'-ini:…bDiscoverFromIndex=False'`가 `-ExecCmds` 바로 앞에 한 번 있고, `-csvCaptureFrames`는 없다. `87e13d8` 생성본은 `5f6c810` 생성본과 바이트 단위로 같다. 에디터를 닫고 실행한 결과는 경고 0줄(Copy-Item 자기 복사 경고 없음, 모든 스트림 캡처), 168 s였다. a/b CSV가 프로젝트 `Saved\Profiling\CSV`에 생겼고, `path play 'walk_01' finished (end of path) after 73.0 s` 뒤 `ExitAfterCsvProfiling`으로 스스로 종료했다(exit 0). CSV 프레임은 a 10,453·b 11,937로 경로 길이 × fps와 맞는다. `golmok-perf`(첫 2 s 제외, `5f6c810` / `87e13d8`): a 10,163 / 10,143프레임·평균 143.4 / 143.1 fps·1% low 8.4 / 8.7, b 11,627 / 11,605프레임·164.0 / 163.6 fps·12.5 / 12.6. T5(139.1 / 164.6)와 같은 수준이며, 단일 실행이라 품질·목표 판정은 아니다. §9 `s.perf_all(paths=("walk_01",), tags=("a",), quit_editor=True)`(에디터 창 앞): `> golmok.path play walk_01 --csv` 04:33:37.139Z → `spike_runner: csv …` 04:34:52.251Z = **75.1 s(경로 73.0 + 2.1 s)**. CSV 쓰기 끝(`Capture Ended`) 2.0 s 뒤에 수락됐다. CSV 8,564프레임, `golmok-perf` 8,348프레임·117.6 fps(PIE 참고치, 에디터 120 fps 상한 근처; T5는 2프레임). 이어서 `done perf (PIE, reference only): 1 saved, 0 missing`, 에디터 자기 종료. `87e13d8`(PR #47)에서는 75.3 s(73.0 + 2.3 s; 수락은 쓰기 끝 2.2 s 뒤 = settle 2 s + 폴링 0.25 s)·8,619 / 8,381프레임·118.1 fps였고, 재실행은 필요 없었다. 준비 단계에서 본 것(제품 코드 수정 없음, 재현 절차·로그는 PR 설명): ① `-nullrhi` 헤드리스 `zi.run`에서 UDIM 폴백이 엔진 assert로 종료, ② 긴 worktree 경로에서 상대 `Saved` 경로가 MAX_PATH를 넘음(실내 충돌 GLB 사본; 짧은 junction 경로로 우회), ③ 새 에디터 프로세스에서 기존 텍스처 위 재임포트의 rename 실패, ④ ZoneWalk 드라이버가 창 포커스를 잃으면 W 키가 flush되어 멈춤. ④는 명령줄 `-ini:Input:[/Script/Engine.InputSettings]:bShouldFlushPressedKeysOnViewportFocusLost=False`·`-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorPerformanceSettings]:bThrottleCPUWhenNotForeground=False`로 재녹화했다(ini 파일 불변). 정밀화(리뷰 R67-3/11, 병합 커밋): `87e13d8` 빌드의 §9 +2.3 s는 기본 settle 2 s + 폴링 ≤0.25 s 경로이며 적응 확대(관측 최대 변경 간격 × 1.5)는 이 PC에서 발동하지 않았다(클라우드 테스트만); `$pathDirs` "없음"은 목록에서 제외됐다는 뜻이다(프로젝트 `Saved\Golmok\Paths`는 경로 JSON 원본 폴더라 `copy_path_dirs`가 뺀다); `-game` 로그 개수·"경고 0줄·168 s"는 빌드별 표기가 없어 `5f6c810` 실행 기준으로 읽고, `87e13d8` §9의 원시 시각 두 줄은 PC 세션 코멘트 대기(R67-12).

9. **#69 F1~F3 PC 확인(V-04c, 2026-10-04)**: Claude PC 세션(Opus 5.5, 워크트리 `adoring-newton-f2023a`, 브랜치 `pc/v04c-verify-wp06-f1f3`, main `8e7cfc5`)이 F1·F2·F3과 선택 (b)를 확인했다. **판정: 모두 통과, 제품 코드 수정 없음.** 준비: `build.ps1` 성공(C++ 무수정, 250 s). 경고 55줄은 전부 엔진 헤더 `Class.h` C4996과 컴파일러 버전 안내이고, 프로젝트 경로의 경고는 0이다. 이 PC에는 D: 드라이브가 없어 합성 zone을 세션 scratchpad `…\scratchpad\synth`에 만들었다(`--interior`, `validate --strict` 두 개 OK). gitignored 콘텐츠(마네킹, `L_Dev`·`L_ZoneTest`·`L_ZoneTest06`, `Materials/M_ZoneScan`·`T_ZoneScanDefault`, 실내 zone)는 V-04b 워크트리에서 복사했다. `Zones\z_synthetic_scan_001`은 복사하지 않았으므로 디스크에서 지운 상태와 같다. `Saved\Golmok\zone_import`도 없어 첫 실행은 cache miss다. GUI 단계는 카드 순서대로 V-11 → V-13 → V-14 다음에 GUI 잠금을 잡고 돌렸다(19:45~20:05 KST). 다른 세션이 측정하는 동안에는 헤드리스도 돌리지 않았다.
   - **F1 헤드리스 스모크 — 통과.** 명령은 V-04b와 같고 `-abslog=<…>`만 더했다: `UnrealEditor-Cmd.exe <uproject> -ExecCmds="py <zi.run 스크립트>" -unattended -nullrhi -nosplash -nopause -nosound`. 스크립트 끝은 `SystemLibrary.quit_editor()`다. 38 s 뒤 exit 0으로 끝났고 assert·Critical error는 없었다. `get_command_line`은 Python에 노출돼 있다(`_no_rhi_reason()` = `'-nullrhi'`, #40 경고 없음).
     ```
     zone_import: importer mapping cache miss -> C:\Users\user\golmok\.claude\worktrees\adoring-newton-f2023a\unreal\Golmok\Saved\Golmok\zone_import\importer_mapping.json
     zone_import: WARNING texture T_facade: UDIM merge not verifiable without RHI (-nullrhi); pack fallback skipped - check the texture in a GUI editor (runbook #4)
     zone_import: texture /Game/Golmok/Zones/z_synthetic_scan_001/v1/Textures/T_facade tiles=[1001, 1002, 1011] size=256x256 vt=on (merged by importer (size unverifiable without RHI))
     zone_import: texture /Game/Golmok/Zones/z_synthetic_scan_001/v1/Textures/T_ground tiles=[] size=256x256 vt=on (single texture, vt enabled after import)
     zone_import: done z_synthetic_scan_001 v1: 8 assets, 1 warnings -> C:\Users\user\golmok\.claude\worktrees\adoring-newton-f2023a\unreal\Golmok\Saved\Golmok\zone_import\z_synthetic_scan_001\v1\import_result.json
     ```
     `size=256x256`은 첫 블록(타일) 크기다. 같은 시점 에셋 태그 `Dimensions`는 `512x512`이므로 R67의 "첫 블록 크기" 가설이 맞다. 나머지 단계도 오류 없이 끝났다: `moved` 4줄(청크 2·충돌 2, `T_ZoneScanDefault`는 이미 있어 만들지 않음), `deleted importer-created asset` 2줄(충돌 GLB 머티리얼), 머티리얼 2개, zone 리빌드(`chunks 2/2 … blockers 1/1, portals 1`), `L_ZoneTest06` 저장. route는 fbx, OBJ scale 1 / GLB scale 100, M=diag(1,−1,1), fit error 0.00 cm로 T5와 같다. **GUI 눈 확인(새 GUI 에디터)**: 로드 직후 `blueprint_get_size_x/y`는 32×32(인계 4와 같은 임시 크기)였고 20 s 뒤 512×512가 됐다. 텍스처 에디터 정보는 `임포트됨 256x256x2x2`·`표시 512x512`·가상 스트리밍이다. 빨강 1001은 좌하, 초록 1002는 우하, 파랑 1011은 좌상에 있고, 숫자가 바로 읽히며 흰 사각형은 1/2/3개다([캡처](pc-verify-wp06-v04c-tfacade.jpg)).
   - **F3 새 에디터 재임포트 — 통과.** 앞선 프로세스들이 텍스처를 임포트하고 종료했다(`T_facade`·`T_ground`는 F1, `T_room`은 아래 F2의 헤드리스 §4). 그 뒤 새 GUI 에디터 프로세스에서 `L_ZoneTest06`을 연 직후 §6 3단계 `zi.run(…, geo_origin="area")`(`reimport_textures` 기본 True)와 `it.run` 1회를 돌렸다.
     ```
     zone_import: texture /Game/Golmok/Zones/z_synthetic_scan_001/v1/Textures/T_facade tiles=[1001, 1002, 1011] size=512x512 vt=on (merged by importer)
     zone_import: texture /Game/Golmok/Zones/z_synthetic_scan_001/v1/Textures/T_ground tiles=[] size=256x256 vt=on (single texture)
     zone_import: done z_synthetic_scan_001 v1: 8 assets, 0 warnings -> C:\Users\user\golmok\.claude\worktrees\adoring-newton-f2023a\unreal\Golmok\Saved\Golmok\zone_import\z_synthetic_scan_001\v1\import_result.json
     zone_import: texture /Game/Golmok/Zones/z_synthetic_scan_001_room/v1/Textures/T_room tiles=[1001] size=256x256 vt=on (single texture)
     ```
     `moved` 줄은 `zi.run`에서 4줄(청크 2·충돌 2), `it.run`에서 1줄(실내 청크)이다. 텍스처에 대한 `deleted`·`renamed` 줄은 0이다. `ERROR replace`, `could not rename`, `RenameAsset failed`도 0이다. 제자리 재임포트 뒤 `, vt enabled after import`는 붙지 않았다(R69-9 해당 없음). 에디터를 연 직후 텍스처 크기는 32×32였지만, 재임포트 직후의 텍스처 줄은 512×512다. `MI_facade`·`MI_ground`·`MI_room`의 BaseColor는 그대로 `T_facade`·`T_ground`·`T_room`이고 parent는 `M_ZoneScan`이다. 뷰포트 남면의 숫자와 색도 §2와 같다([캡처](pc-verify-wp06-v04c-reimport.jpg)). 콘텐츠 브라우저와 디스크 목록은 §2·§4와 같다(`_import`·`_tiles`·`_probe` 없음).
   - **F2 긴 경로 — 통과.** 이 워크트리 `C:\Users\user\golmok\.claude\worktrees\adoring-newton-f2023a`(junction 없음, `LongPathsEnabled=0`)에서 세 가지를 돌렸다: 헤드리스 §4(`it.run`, `-nullrhi`), 위 F3, 그리고 `Saved\Golmok\zone_import`를 지운 뒤 새 GUI 에디터에서 §2(cache miss)·§4. 다섯 로그의 `zone_import`·`interior_setup` 경로 줄(cache·copied·done) 43줄에 `..`는 없다. 실내 충돌 GLB 사본 `…\Saved\Golmok\zone_import\z_synthetic_scan_001_room\v1\collision\SM_z_synthetic_scan_001_room_collision_c_e000_n000.glb`가 매번 만들어졌다. 정규화 경로로 193자이고, V-04b의 상대 형식(`C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64\..\..\..\..\..\..\…`)이었다면 265자 > 260이다. 실외 충돌 사본은 183자다.
     ```
     zone_import: copied manifest.json -> C:\Users\user\golmok\.claude\worktrees\adoring-newton-f2023a\unreal\Golmok\Content\Golmok\Zones\z_synthetic_scan_001_room\v1
     interior_setup: done z_synthetic_scan_001_room v1 -> C:\Users\user\golmok\.claude\worktrees\adoring-newton-f2023a\unreal\Golmok\Saved\Golmok\zone_import\z_synthetic_scan_001_room\v1\import_result.json
     ```
     실내 충돌은 매번 `…/SM_z_synthetic_scan__ollision_c_e000_n000 renamed to …/SM_z_synthetic_scan_001_room_collision_c_e000_n000 (importer naming; runbook #29)` WARNING을 낸다. V-04 ⑤와 같은 Interchange 이름 축약이고 무해하다. 엔진 자신의 `LogSavePackage`·`MAP LOAD FILE` 줄은 여전히 `../../../../../../Users/…` 상대 경로지만 실패는 없다(엔진 동작, 범위 밖).
   - **선택 (a) — 해당 없음.** 이 PC는 GUI에서도 `merged by importer`이고 `packed from 3 tiles`가 나오지 않는다. 그래서 폴백 팩(`Textures/_tiles/T_facade_u0v0`)은 여전히 PC 미확인이다.
   - **선택 (b) 커맨드릿 — 통과.** `UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script=<스크립트> -unattended -nosplash -nopause -nosound`(`-nullrhi` 없음)로 돌렸다. 엔진 로그는 `rhiname="Null"`이고, `_no_rhi_reason()`은 `'commandlet -run=pythonscript without -AllowCommandletRendering'`이다. `zone_import: WARNING texture T_facade: UDIM merge not verifiable without RHI (commandlet -run=pythonscript without -AllowCommandletRendering); pack fallback skipped - check the texture in a GUI editor (runbook #4)`가 나왔고 `done … 8 assets, 1 warnings`로 끝났다. 커맨드릿 안에서도 레벨 열기·리빌드·저장이 됐다(exit 0, 12 s).
   - **관찰(제품 코드와 무관).** ① 눈 확인용 에디터에서 검증 드라이버가 `T_facade` 텍스처 에디터 창을 연 채 `quit_editor()`를 불렀다. 창을 파괴하는 도중 `UnrealEditor-TextureEditor.dll` EXCEPTION_ACCESS_VIOLATION으로 끝났다(저장할 것이 없던 프로세스). 크래시 리포터는 보내지 않고 닫았다. 이후 프로세스는 텍스처 에디터를 열지 않아 정상 종료했다. 텍스처 에디터를 연 채 무인 종료하지 않는다. ② GUI 임포트 뒤 콘텐츠 브라우저(`…/_import/…/Materials`)와 메시지 로그(FBX 스무딩 그룹 경고)가 떠 있는 창으로 남아 뷰포트를 가린다. 무해하다. ③ `Start-Process`로 GUI 에디터를 띄울 때는 `-ExecCmds=py <경로>`를 따옴표로 감싸 한 인자로 넘겨야 한다. 그렇지 않으면 `Cmd: py`만 실행된다.
10. **태그 우선 PC 확인([PR #122](https://github.com/wooklym/golmok/pull/122), 2026-10-09)**: Claude PC 세션(Opus 5.5, 워크트리 `infallible-noyce-1fb7a9`, 브랜치 `claude/infallible-noyce-1fb7a9`, main `3cfeec5` + 이 PR의 Python)이 확인했다. **판정: 헤드리스·GUI·커맨드릿 모두 통과.** 준비: `build.ps1` 성공(306 s). 합성 zone(`--interior`)은 세션 scratchpad에 만들었다. 다른 워크트리의 콘텐츠는 복사하지 않았다(`zi.run`이 새 레벨 `L_ZoneTagProbe`를 만든다). 헤드리스는 숨김 창으로 돌렸고, GUI는 다른 세션(V-11 패키지 재실행)이 GUI 잠금을 푼 뒤 잠금을 잡고 돌렸다.
   - **헤드리스 `-nullrhi`** — `UnrealEditor-Cmd.exe <uproject> -ExecCmds="py <probe>" -unattended -nullrhi -nosplash -nopause -nosound`, exit 0, assert 없음:
     ```
     zone_import: texture /Game/Golmok/Zones/z_synthetic_scan_001/v1/Textures/T_facade tiles=[1001, 1002, 1011] size=512x512 vt=on (merged by importer)
     zone_import: texture /Game/Golmok/Zones/z_synthetic_scan_001/v1/Textures/T_ground tiles=[] size=256x256 vt=on (single texture, vt enabled after import)
     zone_import: done z_synthetic_scan_001 v1: 8 assets, 0 warnings -> C:\Users\user\golmok\.claude\worktrees\infallible-noyce-1fb7a9\unreal\Golmok\Saved\Golmok\zone_import\z_synthetic_scan_001\v1\import_result.json
     ```
     그 시점 값: `_no_rhi_reason()` = `'-nullrhi'`. `T_facade`의 태그는 `512x512`이고, `AssetRegistryHelpers.create_asset_data(…).get_tag_value("Dimensions")`도 같다. `blueprint_get_size_x/y`는 256×256이고, `_texture_size_and_source` = `((512, 512), 'tag')`다. `T_ground`는 셋 다 256이다. 같은 프로세스의 `it.run`은 아래 WARNING 1줄로 끝났다(room `warnings` 1개). 이 워크트리 경로는 `focused-herschel-9c2aa9`와 길이가 같다(§4·§12 #29).
     ```
     zone_import: WARNING /Game/Golmok/Zones/z_synthetic_scan_001_room/v1/_import/SM_z_synthetic_scan_001_room_collision_c_e000_n000/StaticMeshes/SM_z_synthetic_scan__ollision_c_e000_n000 renamed to /Game/Golmok/Zones/z_synthetic_scan_001_room/v1/SM_z_synthetic_scan_001_room_collision_c_e000_n000 (importer naming; runbook #29)
     ```
   - **GUI 에디터** — `UnrealEditor.exe <uproject> /Game/Golmok/Maps/L_ZoneTagProbe "-ExecCmds=py <probe>" -unattended`, exit 0. 헤드리스가 만든 텍스처를 에디터 시작 직후(0.06 s) 읽었을 때 `T_facade`의 태그는 `512x512`였고 `blueprint_get_size_x/y`는 **32×32**(V-04c의 임시 크기)였다. `T_ground`도 태그 `256x256`, 32×32였다. `zi.run`(제자리 재임포트) 뒤 텍스처 줄은 `size=512x512 vt=on (merged by importer)`·`T_ground … (single texture)`이고 `done … 8 assets, 0 warnings`다. 그 직후부터 45 s 동안 1 s마다 읽은 태그와 `blueprint_get_size_x/y`는 같았다(512×512, 256×256). **판정: GUI에서 텍스처가 컴파일된 뒤에는 태그 == `blueprint_get_size_x/y`다.** 에디터 시작 직후에는 blueprint만 32×32이고 태그는 처음부터 소스 크기다. 그래서 태그 우선은 GUI에서도 더 안전하다.
   - **`get_tag_values` 조회 방식(§12 #42)** — 반환형은 `unreal.Map`(텍스처 태그 21개)이고 키 형은 `Name`이다. `"Dimensions" in tags`·`tags.get("Dimensions")`·`tags["Dimensions"]`는 모두 `512x512`다(Map은 str 키를 받는다). `Name == str`은 참이지만 `hash(Name) != hash(str)`라, Python `dict`로 옮기면 str 조회가 빗나간다. V-04 프로브의 "str 조회 실패"는 이 경우로 추정한다. 코드는 `{str(k): str(v)}`로 읽으므로 두 경우 모두 맞다. 객체 경로(`…/T_facade.T_facade`)로 불러도 값이 같다.
   - **커맨드릿** — `UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script=<probe> -unattended -nosplash -nopause -nosound`(`-nullrhi` 없음, 엔진 `rhiname="Null"`), exit 0: `T_facade … size=512x512 vt=on (merged by importer)`, 태그 `512x512`·blueprint 256×256, `_texture_size_and_source` = `((512, 512), 'tag')`. 커맨드릿의 #4 WARNING은 사라졌다. 대신 커맨드릿에서는 `zone_import: WARNING StaticMeshEditorSubsystem.get_lod_build_settings/set_lod_build_settings unavailable: chunk meshes keep half-float UVs - set Use Full Precision UVs in the Static Mesh editor (LOD0 Build Settings) by hand (runbook #41)`가 나와 `done … 8 assets, 1 warnings`다. 이 PR과 무관한 #41(#107) 동작이다. `-nullrhi` 에디터와 GUI는 `full precision UVs (LOD0) on 2/2 chunks (2 set, 0 already on)`이다(§12 #41).
   - 드라이버(`probe_zi.py`)와 로그는 세션 scratchpad `v04d/`에 두고 커밋하지 않는다. 생성 에셋(`Zones/z_synthetic_scan_001*`, `Maps/L_ZoneTagProbe`, `Materials/M_ZoneScan`·`T_ZoneScanDefault`)도 커밋하지 않는다.

증거: [실외 타일 캡처](pc-verify-wp06-exterior.jpg), [HUD 상태줄 잔류](pc-verify-wp06-capture-hud.jpg). 원본20장2560×1440은 로컬 Saved/Screenshots/Golmok/a에 보존. 로그 tools/.venv/t5-saveas-import.log, t5-interior-reimport.log, t5-capture.log, t5-layer-crash.log, t5-texture-readback.log, 초기 t5-startup-crash.log 보관. 생성 에셋·원본PNG·검증 스크립트는 커밋하지 않는다. 시점은 에디터 Python 카메라 API로 저장했으며 수동 비행/보행으로 기록하지 않았다.

**병합 시 반영 — STATUS V-04 행 인계 문안**: T5 실행·보고 완료(최종 상태는 리뷰에서 확정). §0·§8 Save As로 GC 차단 해소, 원본 L_ZoneTest·L_ZoneTest06 해시 불변. 합성 입력27개 strict validate·실외/실내 import·ManualProp 보존 재실행 확인. InputKey6코스25단언·73.003s/731샘플 경로, 전경/백그라운드 각20장2560×1440·누락0·자동 종료 확인. b/c/ac 레이어 맵 생성 및 a/b -game CSV 정상: 평균139.1/164.6fps, 1%low11.1/12.4fps(품질 승인 아님). 선택 §9 WAIT_CSV 조기 완료(2프레임)·생성 PS 자기 복사 경고는 Claude 후속. 선택 §10 미실행·HTML 브라우저 렌더 미확인·천장은 점프 대신 trace 등 §11 제한 유지. 모든 수동 관찰을 통과했다고 기록하지 않는다.

기록 뒤:
1. 이 표를 채우고 커밋(`WP-06: PC 검증 결과`). 스크린샷은 `docs/runbooks/` 옆에 `pc-verify-wp06-*.jpg`(작게).
2. `docs/plan/STATUS.md`: WP-06 행을 🟡 → 🟢(또는 🔴 + 막힌 항목), V-04 행 갱신, 세션 로그 표에 한 줄(날짜·PC 세션·모델·"V-04 WP-06 검증"·결과). 고친 API·설계 변경은 인계 메모에 번호(§12)와 커밋 해시로.
3. `docs/plan/WP-06-ue-python-automation.md` "결과"에 PC 검증 한 줄(통과/수정 건수), `docs/ROADMAP.md` 1.1·1.3 진행 표시. 통과하면 `pc-spike.md`(S0 전제)로 넘어간다.

## 12. 에디터 Python이 실패하면 — 불확실 API 표
클라우드 세션이 에디터에서 실행해 보지 못한 호출 목록(설계 §7 그대로, 번호 유지). 코드는 이 표의 API를 전부 `hasattr` 분기 + `unreal.log_warning(… (runbook #n))`으로 감쌌다. 오류 메시지·경고의 `runbook #n`이 이 표의 행이다. `tools/tests/test_ue_python_pure.py::test_no_unreal_api_outside_touchpoint_list`가 이 표의 `unreal.<Name>` 표기를 화이트리스트로 읽으므로, 새 `unreal.*` 호출을 코드에 더하면 이 표에도 행을 더한다.

| # | 파일 | API | 불확실한 점 | 대안 |
|---|---|---|---|---|
| 1 | zone_import | `unreal.AssetImportTask` + `factory=unreal.FbxFactory()` + `unreal.FbxImportUI`(`is_obj_import=True`, `import_materials/import_textures=False`, `mesh_type_to_import=unreal.FBXImportType.FBXIT_STATIC_MESH`, `static_mesh_import_data.build_nanite/combine_meshes`)가 OBJ에 적용되는지 | 5.8에서 OBJ가 레거시 FBX인지 Interchange인지(citations: Interchange 문서에 OBJ 없음, `FbxImportUI.is_obj_import`는 있음); `factory` 지정이 Interchange 라우팅을 우회하는지 | 사다리(D4): 프로브가 비면 `interchange` → 콘솔 `Interchange.FeatureFlags.Import.OBJ 0` 뒤 `legacy_flag`; 옵션이 무시돼도 부산물 삭제·슬롯 재할당으로 결과 동일 `legacy_flag` 경로는 캐시 적중 때도 콘솔 플래그를 다시 보낸다(CVar는 에디터 세션마다 초기화; 그 세션 동안 OBJ CVar가 0으로 남는다) |
| 2 | zone_import | OBJ 임포터 축·단위(Z-up 유지? cm 변환?) | 측정으로 상쇄(프로브) | fit error > 1 cm → `ZoneImportError probe`; 청크 bounds 오류면 `remeasure=True`; 실측 (s, M)·route를 결과 표에 |
| 3 | zone_import | `unreal.InterchangeGenericAssetsPipeline` 하위 `material_pipeline.texture_pipeline.import_udi_ms`, `material_pipeline.import_materials`, `mesh_pipeline.import_static_meshes/build_nanite`, `common_meshes_properties.force_all_mesh_as_type=unreal.InterchangeForceMeshType.IFMT_STATIC_MESH` | 속성 이름은 citations 확인, `AssetImportTask.options`로 전달되는지는 미확인 | hop마다 hasattr; 옵션 None(프로젝트 기본 UDIM 감지) → 병합 판정 → #4 폴백 |
| 4 | zone_import | UDIM 자동 병합·`blueprint_get_size_x()`가 캔버스(512)인지 타일(256)인지(→ [PR #122](https://github.com/wooklym/golmok/pull/122): 먼저 `Dimensions` 태그, #42); 결과 이름이 `T_<base>`(`destination_name`) | T5: 기존 텍스처 로드 직후32×32, 12s 뒤 facade512·ground256 정상화. Python에 UDIM 크기 API 없음; UDIM 접미사 제거 규칙| 크기로 판정하되 런북에 실제 표기 기록; `unreal.UDIMTextureFunctionLibrary.make_udim_virtual_texture_from_texture2_ds(name, textures, [unreal.IntPoint…])` 폴백 — 병합 안 된 앵커 `T_<base>` 위에 **제자리로** 묶는다(삭제하지 않음; `keep_existing_settings`: "if a texture with the same path name exists"), 타일 임포트는 `import_udi_ms=False`; `None`이 돌아오면 ERROR(앵커가 있는 경로를 함수가 거부한 것 — §11에 기록); 이름 다르면 `EditorAssetLibrary.rename_asset`; 최후 첫 타일 + WARNING **V-04b F1(#69)**: 폴백은 `-nullrhi`(#40 `unreal.SystemLibrary.get_command_line()`)이거나 크기 0이면 **부르지 않는다** — `(merged by importer (size unverifiable without RHI))` + WARNING(RHI가 있는데(또는 #40으로 판정 불가) 크기에 0이 있으면 `(merged by importer (size WxH))`, 예 `(size 0x0)`·`(size 512x0)`, R81-7·R87-4·R89-4). 이유: nullrhi에서는 병합된 UDIM도 첫 블록(타일) 크기를 보고하는 것으로 보이고[5.8.3 소스 미확인], 이미 병합된 텍스처나 multi-block 타일을 `make_udim_virtual_texture_from_texture2_ds`에 넘기면 엔진 `check(Source.GetNumLayers() == 1 && Source.GetNumBlocks() == 1)`로 에디터가 끝난다(보완 리뷰 ①의 "중복 팩 1회뿐, 무해"는 틀림). 타일은 원본 `name.1001.png`가 아니라 `<Saved>/Golmok/zone_import/<id>/v<n>/textures/<T_name>_u<u>v<v>.png` 사본(UDIM 규칙 밖 이름, #38)에서 임포트. PC: 헤드리스 `zi.run` 스모크에서 에디터가 끝나지 않고 WARNING 1줄인지, GUI에서 `T_facade` 512×512·3색인지 §11에 → **V-04c PC 확인(2026-10-04, §11 인계 9)**: 헤드리스 `-nullrhi`는 assert 없이 WARNING 1줄과 `done … 1 warnings`로 끝났다. 이때 `blueprint_get_size_x/y`는 256×256(첫 블록, 가설 확인)이고 태그 `Dimensions`는 `512x512`다. GUI에서는 512×512·3색·숫자 정방향이다(로드 직후 32×32, 20 s 뒤 512). `-run=pythonscript` 커맨드릿도 같은 생략. GUI 폴백 팩(`_u<u>v<v>` 타일 사본)은 이 PC가 importer 병합이라 미실행 → **태그 우선([PR #122](https://github.com/wooklym/golmok/pull/122))**: 판정 크기는 먼저 `Dimensions` 태그(#42), 없을 때만 `blueprint_get_size_x/y`다. 5.8.3 소스로 두 값의 차이를 확인했다: 태그는 `UTexture2D::GetAssetRegistryTags` → `GetImportedSize()` → 쿠킹 전 `Source.GetLogicalSize()`(블록 격자 × 최대 블록 크기, 플랫폼 데이터·RHI 무관)이고, `UTexture2D::Blueprint_GetSizeX`는 플랫폼 데이터가 없으면(`GetSizeX() == 0`, `-nullrhi`) `Source.SizeX`(첫 블록)를 쿠킹 LOD 바이어스(`CalculateLODBias(…)`)만큼 줄인 값이다(V-04c의 256). 태그가 있으면 `-nullrhi`에서도 판정을 그대로 한다(병합이면 `size=512x512 … (merged by importer)`, 미병합이면 팩). `(size unverifiable without RHI)` + WARNING은 태그도 없을 때만 나온다. **PC 확인(2026-10-09, §11 인계 10)**: 헤드리스 `-nullrhi`는 `size=512x512 vt=on (merged by importer)`·`0 warnings`(blueprint 256×256, 태그 `512x512`)이다. GUI는 컴파일 뒤 태그 == `blueprint_get_size_x/y`(512×512)이고, 에디터 시작 직후 blueprint만 32×32다. 팩 폴백(`_pack_udim_tiles`, GUI·헤드리스 모두)은 이 PC가 importer 병합이라 여전히 미실행이다(V-04 프로브의 직접 호출만 확인) |
| 5 | zone_import | `Texture2D.set_editor_property("virtual_texture_streaming", True)`·`("srgb", True)` 뒤 재빌드 필요 여부 | 저장으로 충분한지 | `save_loaded_asset` 후 `MaterialEditingLibrary.recompile_material(M_ZoneScan)`; 못 켜면 `M_ZoneScan_NoVT` |
| 6 | zone_import | `EditorAssetLibrary.list_assets(folder, recursive=True)` 반환 형식(`/Game/A/B.B` vs `/Game/A/B`), `imported_object_paths` 형식 | 문자열 형식 | `.split(".")[0]` 정규화(둘 다 처리) |
| 7 | zone_import | `StaticMesh.get_editor_property("static_materials")[i].get_editor_property("material_slot_name")`, `set_material(i, mi)`; 머티리얼 임포트 off일 때 슬롯 이름이 `usemtl`인지 | 슬롯 이름 규약(2차) | 정확 → 대소문자 → usemtl 순서 폴백 + warn; `get_material_index(name)` 병행 |
| 8 | zone_import | `EditorAssetLibrary.rename_asset(old, new)`, `delete_directory`, `duplicate_asset`; 규약 경로의 이전 에셋은 `delete_asset`(강제 삭제 — 참조 확인 없음)으로 지운 뒤 옮긴다(`sz._move_asset`과 같은 규칙) | T5: 월드는 duplicate_asset→load_level에서 GC fatal 재현. 오케스트레이터 08:44Z 정정: 월드는 duplicate_asset 불가 → Save As(§0·§11) | `delete_asset`이 False면 `ERROR …: <path> exists and could not be deleted (referenced?)`; rename 실패 시 `duplicate_asset`+`delete_asset` **V-04b F3(#69)**: 새 에디터 프로세스에서 `delete_asset(target)`이 True를 돌려준 뒤에도 `rename_asset`이 "An asset already exists at this location"으로 실패한 사례 → 삭제 뒤 `does_asset_exist(target)`을 다시 보고, 남아 있으면 rename·duplicate 없이 `zone_import: ERROR replace: <target> still exists after delete_asset returned True (does_asset_exist=True; on disk <…>.uasset: present|absent) …`(`unreal.log_error`) 뒤 실패. **우회**: 에디터 종료 → 디스크에서 `<Project>\Content\Golmok\Zones\<zone>\v<n>` 폴더(그 버전만) 삭제 → 재실행. 텍스처는 제자리 재임포트라 이 경로를 타지 않는다(#37). 재현 카드 §6 3단계. **R69-11**: 텍스처 제자리 임포트가 실패하면(`_pick`·`_ensure_path`) 그 임포트가 만든 에셋 중 규약 경로 밖의 것을 지우고 원래 오류를 다시 던진다; 지우지 못한 Texture2D·Material은 `WARNING texture import failed; could not delete <path> - the next run's cleanup step removes it (runbook #8)`이고, 원래 `ERROR`를 해결한 뒤 재실행하면 cleanup 단계가 지운다(§2). **R87-5**: cleanup 단계(`_cleanup_folder`)가 계획 밖 by-product(Texture2D·Material)를 지우지 못하면 텍스처 실패가 없어도 `zone_import: WARNING cleanup: could not delete <path> (runbook #8)`이 나온다(그 경로에는 `zi.cleanup`의 `deleted` 줄이 없다) — `<path>`와 `LogAssetRegistry` 줄을 §11에 기록한 뒤 에디터를 닫고 손으로 삭제한다. **스크래치 정리(R81 판단 1 후속)**: 같은 WARNING이 임포트 스크래치 폴더 삭제(`_import_moved`의 `delete_directory(<폴더>/_import)` — 메시는 zone 폴더 `…/v<n>/_import`, 마스터 기본 텍스처는 `/Game/Golmok/Materials/_import`)에서도 나온다. `delete_directory`가 False를 돌려주면 그 폴더에 남은 에셋마다 한 줄이고, 남은 에셋이 없으면(폴더만 남음) `<path>`는 폴더 `…/_import` 자체다. `deleted` 줄은 삭제 **뒤에** 지워진 것에만 나온다(전에는 삭제 전에 폴더 안 전부를 `deleted`로 적고 결과를 보지 않았다). 한 실행에서 같은 `<path>`는 한 번만 경고한다(같은 폴더로의 다음 임포트나 cleanup 단계가 그 에셋에서 다시 실패해도 `done`의 warnings는 1). zone 폴더 스크래치에 남은 Texture2D·Material은 같은 실행의 cleanup 단계가 다시 지우려 한다(그때 `deleted` 줄이 뒤따르면 지워진 것이고, 다시 실패하면 WARNING을 더 내지 않는다). 다른 종류(예: StaticMesh)는 cleanup 단계의 `unexpected asset … left in place` WARNING도 함께 나온다. 마스터 스크래치는 cleanup 단계 밖이라 이 줄이 유일한 보고다. 처리는 R87-5와 같다. **V-04c PC 확인(2026-10-04, §11 인계 9)**: 재현 카드(새 GUI 에디터 프로세스에서 §6 3단계 + `it.run`)가 통과했다. `ERROR replace`·`could not rename`·`RenameAsset failed`는 0, `done … 0 warnings`, `moved` 4줄이고 텍스처의 `deleted`·`renamed` 줄은 0이다. 헤드리스 새 프로세스의 `T_room` 재임포트도 같다. 잔존 검사 분기(`delete_asset` True 뒤 잔존)와 R69-11·R87-5 WARNING은 발동하지 않아 PC에서 관찰되지 않았다 |
| 9 | zone_import | `bm._set_nanite`(`unreal.StaticMeshEditorSubsystem.set_nanite_settings`), `bm._complex_collision`(`unreal.CollisionTraceFlag`) | V-02 확인 | 기존 hasattr 분기 |
| 10 | materials·zone_import | `unreal.MaterialExpressionTextureSampleParameter2D.sampler_type = unreal.MaterialSamplerType.SAMPLERTYPE_VIRTUAL_COLOR`; **VT 샘플러의 기본 텍스처는 VT여야 한다**(비VT `DefaultTexture`면 컴파일 오류). 기본 텍스처는 마스터 전용 `/Game/Golmok/Materials/T_ZoneScanDefault`(생성 PNG 256×256 회색, VT on; NoVT 마스터는 `T_ZoneScanDefault_NoVT`, VT off) — zone 텍스처를 기본으로 두면 그 zone 재임포트의 강제 삭제가 기본을 None으로 만들고 커밋할 마스터가 zone 에셋에 묶인다. 이미 있는 마스터는 `unreal.MaterialEditingLibrary.get_material_property_input_node(mat, unreal.MaterialProperty.MP_BASE_COLOR)`로 샘플러를 찾아 `texture`를 제자리에서 고친다(`recompile_material`+저장; 다른 zone의 MI parent 유지) | enum 이름은 citations 확인; 기본 텍스처 제약은 엔진 규칙; `get_material_property_input_node` 노출은 미확인 | enum 없으면 미설정 + warn(수동 설정); `T_ZoneScanDefault`를 VT로 못 켜면 WARNING 후 첫 VT zone 텍스처를 기본으로(이전 동작); 함수가 없거나 샘플러를 못 찾으면 WARNING `… set it by hand` → `M_ZoneScan`을 열어 BaseColor 샘플러의 Texture를 `T_ZoneScanDefault`로 바꾸고 저장 |
| 11 | interior_setup | `AGolmokZone.unload_in_editor()` 뒤 `get_actor_transform()` 유효 | WP-05 동일 | rebuild 직후 transform 취득(현재 순서) |
| 12 | interior_setup | `LevelEditorSubsystem.new_level(path)`가 현재 레벨을 닫으며 저장 프롬프트 | `save_current_level()` 선행 | sz와 동일 |
| 13 | spike_runner | PIE 세계에서 `golmok.tod`가 `AGolmokTimeOfDay`를 찾는지(조명 액터 태그 `GolmokLighting`) | 스크린샷 폴더 `<preset>` | `current` 폴더면 missing 처리·런북 안내 |
| 14 | spike_runner | `unreal.GameplayStatics.get_all_actors_of_class(pie_world, unreal.Actor)`(라벨 스캔)·`(pie_world, unreal.GolmokZone)`·`get_player_controller(world, 0)`·`set_visual_visible` Python 호출 | PIE 액터 접근 | `golmok.zone.unload <id>` 콘솔 폴백(충돌도 사라짐; 재생은 충돌 무관) |
| 15 | spike_runner | `unreal.SystemLibrary.execute_console_command(get_game_world(), cmd)`가 PIE 콘솔에 닿는지 | citations에 시그니처만 | `unreal.UnrealEditorSubsystem.get_game_world()` None이면 `unreal.EditorLevelLibrary.get_pie_worlds(False)`(deprecated) + warn; 최후 `viewpoints.capture` 에디터 모드 |
| 16 | spike_runner | `LevelEditorSubsystem.editor_request_begin_play()/editor_request_end_play()/is_in_play_in_editor()` 뒤 PIE가 뜨는 틱 수 | 비동기. 엔진 소스(`LevelEditorSubsystem.cpp`)상 `DestinationSlateViewport`가 첫 활성 레벨 뷰포트로 고정 — 플레이 모드·새 창 설정은 무시되고, 활성 레벨 뷰포트가 없으면 시작하지 않는다 | 60 s 폴링; 시작 안 되면 `_finish`+런북(레벨 뷰포트를 연 뒤 재시도, 최후 `mode="editor"`) |
| 17 | spike_runner | `-game -ExecCmds` 실행 시점(맵 로드 전이면 `golmok.*` 월드 명령 무효), `-ExitAfterCsvProfiling`이 콘솔 `CsvProfile Stop`에도 종료하는지 | 엔진 동작 | `.ps1` 타임아웃 kill + 로그 `GolmokDebugSubsystem: csv:` 검사; 실패면 PIE `perf_all()` 참고치 (2026-11-29 메모: Mac 에디터 바이너리 `-game`은 [mac-setup](mac-setup.md) §8 #27.) |
| 18 | spike_runner | 현재 맵을 Save As(`unreal.EditorLoadingAndSavingUtils.save_map(world, "/Game/Golmok/Maps/L_Spike_<tag>")`)로 `L_Spike_<tag>`에 저장 → 레이어 적용 → 저장; 태그마다 원본을 다시 연다(`load_level`). 원본은 쓰지 않는다: 에디터 호출 전에 태그와 원본 이름을 검사하고(`L_Spike_*`가 원본이면 오류), 원본(외부 액터·오브젝트 패키지 포함)에 저장 안 된 변경이 있으면(`unreal.EditorLoadingAndSavingUtils.get_dirty_map_packages`) 오류로 멈춘다(`capture_all`이 남긴 레이어 플래그가 사용자 맵에 저장되지 않게, J26). `base_level`은 패키지·객체 경로 모두 받는다. 월드에 `EditorAssetLibrary.duplicate_asset`+`load_level`은 쓰지 않는다 — 5.8.3에서 fatal(`Old world … not cleaned up by garbage collection while loading new map!` → `World Memory Leaks: 2 leaks objects and packages`, EditorServer.cpp:2544; §0 사본에서 PC 재현 2026-09-28; 이 함수는 같은 패턴이라 선제 수정, T5·V-04b PC 확인) | `FEditorFileUtils::SaveMap`이 다른 경로로 저장할 때 열린 월드의 패키지 이름을 바꾸는지(Save As; 엔진 소스 기준 추정. V-07 근거: `pc-verify-wp09.md` §4 사전 단계가 `save_map(world, "/Game/Golmok/Maps/L_ZoneTest09")` 뒤 `load_level` 없이 `L_ZoneTest09`를 열린 맵으로 써서 §4 PIE 발견 ✅, 같은 런북 §11 #35·§12 결과 표) 아니면 사본만 쓰고 원본을 열어 두는지; 그 경우 `load_level(L_Spike_<tag>)`가 메모리 사본 없이 디스크에서 여는지; `get_dirty_map_packages` 노출 여부와 외부 액터 패키지 경로(`/Game/__ExternalActors__/Golmok/Maps/L_ZoneTest06/…`); 월드 파티션·외부 액터. **T5(2026-09-28) 확인**: `save_map`은 열린 맵 이름을 바꾸지 않았다 → ④ 경고 뒤 `load_level(L_Spike_<tag>)` 디스크 재열기가 fatal 없이 b·c·ac 세 맵을 만들었다(§11 인계 2, 리뷰 T9) | 코드가 내는 문구(grep용 그대로): ① `RuntimeError: /Game/Golmok/Maps/L_ZoneTest06 has unsaved changes; save or discard them, then rerun save_layer_levels (runbook #18)` → 아무것도 열거나 저장하지 않고 멈춘 것; §7 레이어 플래그면 저장하지 말고 버리고(File › Open Level로 다시 열기 → Don't Save), 직접 고친 것이면 저장한 뒤 재실행 ② `spike_runner: WARNING cannot check /Game/Golmok/Maps/L_ZoneTest06 for unsaved changes (runbook #18); using its saved state` → dirty 검사 API 없음, 원본은 디스크 상태로 쓰인다(§11에 적는다) ③ `spike_runner: WARNING open map <열린 맵> is not <원본>; its unsaved changes will be discarded by load_level(<원본>) (runbook #18)` → `base_level=`로 열린 맵과 다른 원본을 준 경우, 열린 맵의 저장 안 된 변경은 사라진다 ④ `spike_runner: WARNING save_map left /Game/Golmok/Maps/L_ZoneTest06 open; opening /Game/Golmok/Maps/L_Spike_<tag> from disk (runbook #18)` → 이름을 바꾸지 않는 동작, 뒤이어 `load_level(L_Spike_<tag>)` ⑤ `RuntimeError: <열린 맵> is open instead of /Game/Golmok/Maps/L_Spike_<tag>; layers not applied (runbook #18)` → 레이어를 적용하지 않고 멈춘 것(원본 보호) ⑥ `RuntimeError: /Game/Golmok/Maps/L_Spike_<tag> is a layer level (it would be deleted and overwritten); open the base map or pass base_level=, then rerun save_layer_levels (runbook #18)` → `L_ZoneTest06`을 열고 재실행. `could not save … as …`·`could not open …` 오류나 fatal(④ 뒤 포함)이면 로그를 §11에 붙이고 태그마다 수동: `L_ZoneTest06` 열기 → File › Save Current Level As로 `L_Spike_<tag>` 저장 → `apply_layers("<tag>")` → (b·c) `Zone_*` 디테일 `AutoManaged` 끄기 → 저장 |
| 19 | spike_runner | `set_is_temporarily_hidden_in_editor` / `set_actor_hidden_in_game` on Cesium3DTileset·XGRIDS 액터 | 플러그인 액터 가시성 구현 | `set_editor_property("hidden", True)`; Cesium은 `set_editor_property("enabled", False)`(있으면) |
| 20 | basemap_import | `unreal.GolmokGeoOrigin` 프로퍼티 `latitude/longitude/height_ellipsoidal` | WP-04 sz와 동일 | sz 재사용 |
| 21 | spike_runner | `configure_pie_window()`(선택 도우미, `capture_all`은 쓰지 않음 — #16): `unreal.get_default_object(unreal.LevelEditorPlaySettings)`의 `new_window_width/new_window_height`, `last_executed_play_mode_type=unreal.PlayModeType.PLAY_MODE_IN_EDITOR_FLOATING`(`EPlayModeType::PlayMode_InEditorFloating`) | 클래스·속성·enum 노출(추정) | 크기 실패: Editor Preferences > Level Editor > Play > New Window Size 수동; 모드 enum 없음(`PIE play mode: set 'New Editor Window (PIE)' by hand`): Play 드롭다운에서 수동. 기대 로그 `spike_runner: PIE window 1280x720 x2 (LevelEditorPlaySettings)` |
| 22 | zone_import | `AssetImportTask.save=False` 후 `save_loaded_asset`; `async_` 속성 | 안정 | `save=True`로 전환; `async_`는 hasattr |
| 23 | zone_import | OBJ 사본 임포트 시 `mtllib`·절대경로 `map_Kd` 무시(import_textures=False) | 경고 로그 | 무해; 경고 수 기록. 임포터가 그래도 텍스처/머티리얼을 만들면 부산물 삭제(`zi.cleanup`) |
| 24 | spike_runner | `golmok.path play <name>`이 2샘플 600 s 경로를 받아들이는지(version 1·t 단조) | C++ 파서 | `dwell_path_json`이 FormatPathJson 레이아웃 그대로; 거부되면 `golmok.path play: ERROR …` → 3샘플로 |
| 25 | viewpoints | `capture(..., on_done=)` 추가 | 기존 호출 호환 | 기본 None |
| 26 | zone_import | `unreal.SystemLibrary.get_engine_version()` | 존재(확인에 가까움) | 없으면 캐시 항상 miss(재측정) |
| 27 | zone_import | `unreal.Paths.project_saved_dir/project_content_dir/project_config_dir`, spike: `unreal.Paths.engine_dir()`·`get_project_file_path()` | 앞 3개 확인(WP-04), 뒤 2개 2차 | `os.environ["UE_ROOT"]`(`tools/ue/common.ps1` 규약) + `<ContentDir>/../Golmok.uproject` |
| 28 | zone_import | `StaticMesh.get_bounding_box()`가 Nanite 청크에서 원본 정점 bbox를 주는지 | `ExtendedBounds` 원천 | 허용 오차 `max(5 cm, 0.5 %)`; 반복 초과면 2 %로 올리고 기록 |
| 29 | zone_import | GLB 임포트(`bm._import_glb` 경로, 옵션 없음)의 에셋 이름이 glTF mesh/node 이름을 따르는지(`destination_name`과 함께 둘 다 목표 이름으로) | V-02·WP-04는 mesh 이름으로 확인; 폴더 배치(`<source>/StaticMeshes/`)는 #37 | 이름이 다르면 `rename_asset` + WARNING `renamed to … (importer naming; runbook #29)`; 폴더만 다르면 #37(경고 없음). 관찰(V-04 2026-09-26 `.claude\worktrees\focused-herschel-9c2aa9`, V-04c `adoring-newton-f2023a`): 긴 worktree 경로에서 Interchange가 50자 실내 충돌 메시 `SM_z_synthetic_scan_001_room_collision_c_e000_n000`을 41자 `SM_z_synthetic_scan__ollision_c_e000_n000`으로 줄여 임포트한다. 이 행의 `rename_asset`이 규약 이름으로 되돌리고 WARNING 1줄을 남겨 `interior_setup`은 `warnings` 1개로 끝난다(무해, §4) |
| 30 | spike_runner | `HighResShot 2560x1440 filename="<stem>"`(PIE 캡처)·C++ `golmok.screenshot` 폴백의 파일명 `<stem>00000.png` | 엔진이 다음 빈 카운터를 붙인다(추정: `00000`) | 요청 전에 남은 `<stem>00000.png`를 지우고, 받으면 `<name>.png`로 개명(`<name>.png`로 바로 써도 받음) |
| 31 | spike_runner·zone_import·interior_setup·synthetic_zone·viewpoints | `unreal.Paths.convert_relative_path_to_full(path)`로 `project_saved_dir()`·`engine_dir()`·`get_project_file_path()`를 절대경로화(`.ps1`의 경로) | 에디터가 바이너리 폴더 기준 상대경로를 줄 수 있음; 함수 노출은 추정 | 없으면 `os.path.abspath`(에디터 작업 폴더 기준); `.ps1` 첫 줄의 경로가 틀리면 손으로 고치고 §11에 기록 **V-04b F2(#69)로 확대**: 같은 규칙을 공용 `synthetic_zone.abs_project_path`로 두고 `zone_import._saved_dir/_content_dir`(→ `work_dir`·`importer_mapping.json`·프로브·OBJ/MTL·충돌 GLB 사본·Content 복사), `interior_setup._parent_manifest`, `synthetic_zone._saved_dir/_content_dir`, `viewpoints.capture`에 적용 — V-04b에서 CWD `…\Engine\Binaries\Win64` + `..\..\..\…\Saved\…` 상대 경로의 실내 충돌 GLB 사본이 269자 > MAX_PATH 260으로 실패(정규화 시 197자). 로그의 경로(`cache miss -> …`, `done … -> …`)가 `..` 없는 절대 경로인지 §11에; 긴 worktree 경로에서 §2·§4 재현. `LongPathsEnabled=1`의 효과는 UnrealEditor.exe 매니페스트에 달려 미확인. **V-04c PC 확인(2026-10-04, §11 인계 9)**: 긴 worktree 경로 `C:\Users\user\golmok\.claude\worktrees\adoring-newton-f2023a`(junction 없음, `LongPathsEnabled=0`)에서 §2·§4가 헤드리스와 GUI 모두 통과했다. 로그 경로 줄 43줄에 `..`가 없다. 실내 충돌 GLB 사본은 정규화 경로 193자로 만들어졌다(상대 형식이었다면 265자) |
| 32 | spike_runner | `mode="editor"`: 이전 태그 `viewpoints.capture`의 `on_done`(slate post-tick 콜백 안)에서 다음 태그의 `unreal.register_slate_post_tick_callback`을 다시 등록 | 콜백 안에서의 재등록 허용 여부 | 두 번째 태그가 시작되지 않으면 태그마다 `s.capture_all(tags=("<tag>",), mode="editor")`를 따로 부른다 |
| 33 | spike_runner | 태그 사이 PIE 재시작 간격 `PIE_RESTART_GAP_S = 1.0`(`editor_request_end_play()` 뒤 다음 `editor_request_begin_play()`까지) | 레벨 뷰포트 PIE가 같은 틱 근처에서 다시 시작하는지 | 두 번째 태그의 `PIE begin` 뒤 PIE가 안 뜨면 상수를 3~5 s로 올려 재시도(§11에 기록) |
| 34 | spike_runner | `unreal.SystemLibrary.quit_editor()`(`capture_all(..., quit_editor=True)` / `perf_all(..., quit_editor=True)`): PIE가 끝난 뒤(최대 `QUIT_WAIT_S` 5 s) 에디터를 닫는다 | 헤드리스 `-ExecCmds="py …, Quit"`의 `Quit`은 에디터를 끝내지 않는다(V-03); PIE 종료 직후 호출이 깨끗이 끝나는지 | 함수가 없으면 경고 뒤 콘솔 `QUIT_EDITOR`(pc-setup.md), 그것도 실패하면 `could not quit the editor: close it by hand (runbook #34)` → 수동 종료 |
| 35 | spike_runner | PIE 캡처 `HighResShot <RES_X>x<RES_Y> filename="…"`(`SystemLibrary.execute_console_command(pie_world, …)` → 플레이어 컨트롤러 → PIE `UGameViewportClient`)가 레벨 뷰포트 PIE에서 2560×1440으로 쓰는지; 에디터 창이 뒤에 있을 때 레벨 뷰포트 PIE가 계속 그리는지(V-01: 에디터 뷰포트는 멈췄다) | 엔진 동작 미확인 | 크기가 다르면 `WARNING <path>: WxH, expected 2560x1440 (runbook #35)`(저장은 함); 백그라운드에서 멈추면 창을 앞에 두고 실행. 대안(C++ 재빌드 필요): `golmok.screenshot <tag> <name> <W>x<H>`에 크기 인자 추가 |
| 36 | interior_setup·synthetic_zone | `register=True`(`sz.register_interior_sublevel`): `EditorLevelUtils.add_level_to_world` 뒤 current level이 서브레벨로 바뀐다(V-03) → `LevelEditorSubsystem.set_current_level_by_name(<영속 맵 짧은 이름>)`로 되돌린 뒤 영속 맵은 `EditorLoadingAndSavingUtils.save_map(world, persistent)`로 경로 저장(V-03 `84f33c5`, pc-findings #4); 등록은 `it.run`의 마지막 에디터 단계이고 그 뒤 `save_current_level()`은 부르지 않는다. 재실행(`register=True`)은 기존 Levels 항목을 `GameplayStatics.get_streaming_level`로 재사용한다(`initially_loaded/visible`만 False로 다시 설정 후 `save_map`) | `set_current_level_by_name`이 짧은 패키지 이름으로 영속 레벨을 찾는지(엔진 소스 기준 추정) | 실패하면 경고 `synthetic_zone: <sublevel> is still the current level; double-click <persistent> in Window > Levels …`(저장은 경로로 이미 됨) → Window › Levels에서 영속 레벨을 더블클릭해 current로 만들고 저장, 또는 `LevelEditorSubsystem.load_level(<영속 맵>)`로 다시 연다 |
| 37 | zone_import | Interchange 에셋 배치: glTF는 `<destination_path>/<소스 파일명>/StaticMeshes/<메시명>`, 머티리얼은 형제 `Materials/`(V-03 확인, pc-findings #1); OBJ(fbx·interchange·legacy_flag route)와 PNG 텍스처의 배치는 미확인 | 폴더 규칙은 엔진 동작 | 모든 임포트(청크·충돌·텍스처·`T_ZoneScanDefault`)를 스크래치 `<폴더>/_import`(텍스처 `Textures/_import`)에 → `EditorAssetLibrary.rename_asset`으로 규약 경로(`SM_*`, `Textures/T_*`)로 이동(`zone_import: moved <src> -> <dst> (importer placement; runbook #37)`) → 남은 것(`imported_object_paths`에 없는 머티리얼 등)을 `zi.cleanup`으로 적고 `EditorAssetLibrary.delete_directory(_import)`. `moved` 줄의 `<src>` 형태를 route별로 §11에 기록; `_import`가 남으면 손으로 지우고 기록; 이동 실패면 #8 **V-04b F3(#69)**: PNG는 `<dest>/<name>`에 바로 놓이는 것이 V-04·V-04b 로그로 확인돼 zone 텍스처는 스크래치를 거치지 않고 `Textures/`에 `replace_existing=True`로 제자리 임포트한다(재임포트 시 같은 에셋 객체 — MI 참조 유지, 삭제·rename 없음; 다른 이름으로 놓이면 `WARNING … renamed to … (importer naming; runbook #4)`로 옮김; 옮기지 못해 실패하면 그 실행에서 임포트된 사본을 지우고(`zi.cleanup`), 지우지 못한 것은 `WARNING texture import failed; could not delete <path> - the next run's cleanup step removes it (runbook #8)` 뒤 다음 실행의 cleanup 단계가 지운다 — R69-11). 메시(glTF 하위 폴더)와 `T_ZoneScanDefault`는 스크래치 유지 → 첫 실행 `moved` 5줄, 재실행 4줄. V-04c(2026-10-04): 새 GUI 에디터 §6 3단계에서 제자리 텍스처 재임포트 통과 — `size=512x512 (merged by importer)`, 텍스처 `deleted`·`renamed` 0, `moved` 4줄, `MI_*` BaseColor 유지(§11 인계 9 ②) |
| 38 | zone_import | 엔진 UDIM 이름 규칙: `UTextureFactory::UdimRegexPattern` 기본값 `(.+?)[._](\d{4})$`(API 문서: ".1001 또는 _1001로 끝나는 파일 이름"), 인덱스 ≥ 1001 — 계획 규칙 `BaseName.1001..1999.ext`보다 넓다(`wall_1002.png`·`photo.2048.png`도 UDIM 타일로 본다). 단일 텍스처는 `material_pipeline.texture_pipeline.import_udi_ms=False`로 임포트(계획 UDIM 세트만 True) | `AssetImportTask.options`의 `import_udi_ms=False`가 지켜지는지 미확인(#3) | 계획 경고 `'<file>' matches the engine UDIM name rule …`(이름 바꾸기 권장); 임포트 뒤 단일 텍스처 크기가 파일과 다르면 WARNING `engine imported <file> as a UDIM (… != file …); rename the file (runbook #38)` → 파일 이름에서 `_####`/`.####`를 빼고 MTL을 고친 뒤 재실행. PC에서 한 번 `x_1002.png` 하나로 확인해 결과(크기·UDIM 표시)를 §11에 **V-04b F1(#69)**: UDIM 폴백 타일도 이 규칙에 걸리므로(`facade.1001.png`) `import_udi_ms=False`에 기대지 않고 `<T_name>_u<u>v<v>.<ext>` 사본에서 임포트한다 |
| 39 | spike_runner·런북 §0 | WP-09 zone 인덱스 발견(`Config/DefaultGame.ini` `[/Script/Golmok.GolmokZoneSubsystem]` `bDiscoverFromIndex=True`)을 프로세스 하나에서만 끄는 명령줄 ini 재정의 `-ini:Game:[/Script/Golmok.GolmokZoneSubsystem]:bDiscoverFromIndex=False` — 에디터(§0 실행 줄과 §7 무인 실행 줄; PIE·`capture_all`·`perf_all`)와 `-game`(`s.game_scripts(..., discover_from_index=False)` → `.ps1`의 run마다 `-ExecCmds` 바로 앞) | **증상**: `L_ZoneTest06` PIE/`-game`에서 다른 합성 zone(WP-04/05 `z_synthetic_001` 등)이 WP-06 zone에 겹쳐 로드돼 zone 시각 레이어가 가려지고 레이어 캡처·성능 수치가 섞인다. HUD 존 블록·`golmok.zone.list` 첫 줄 `…, N discovered, …`의 N ≥ 1, 로그 `GolmokZoneSubsystem: zone <id> v<n> discovered from index (cell …)`. **원인**: 발견이 켜진 게임 월드는 `Content/Golmok/Zones/index`의 인덱스(WP-09, 합성 zone 포함)에서 플레이어 주변 zone을 스폰하고, 합성 검증 맵은 같은 원점을 쓴다(설계 밖 동작; V-04 T5 2026-09-28, §11 인계 7) | 합성 검증(이 런북)에서는 에디터·`-game` 모두 위 인자로 격리하고 `0 discovered`를 확인한다(T5가 이 인자로 격리·재측정; 제품 동작·ini 파일은 그대로). `discover_from_index=None`(기본)은 인자를 넣지 않는다 — **실 스파이크(`pc-spike.md`)는 인덱스 발견을 켜 둔다**(인덱스의 실제 zone이 측정 대상). 인자를 줬는데 N > 0이면 섹션·키 철자가 `Config/DefaultGame.ini`와 같은지 확인하고 §11에 |
| 40 | zone_import | `unreal.SystemLibrary.get_command_line()`(UKismetSystemLibrary::GetCommandLine)로 RHI 없음 판정: `-nullrhi` 토큰(대소문자·따옴표 무시), 또는 `-AllowCommandletRendering` 없는 `-run=` 커맨드릿(`UnrealEditor-Cmd … -run=pythonscript`) — V-04b F1 | Python 노출은 추정(BlueprintPure); `-nullrhi`에서 `Texture2D.blueprint_get_size_x()`가 병합 UDIM의 첫 블록 크기를 주는지는 5.8.3 소스 미확인 | 함수가 없으면 `WARNING SystemLibrary.get_command_line unavailable: -nullrhi not detectable; UDIM pack fallback for T_x runs on the size test alone (runbook #4)` 뒤 크기 판정대로(GUI 동작과 같음; 이 경고는 크기가 타일과 같아 팩 폴백을 탈 때만 나온다 — 크기에 0이 있으면 §2의 크기 0 WARNING 한 줄만, R87-4) — 헤드리스에서 이 경고가 나오면 `zi.run`을 GUI 에디터에서 다시. PC: 헤드리스 실행 로그에 `(-nullrhi)` 경고가 나오는지 §11에 → **V-04c PC 확인(2026-10-04, §11 인계 9)**: `get_command_line`은 Python에 노출돼 있다(#40 경고 0). `-nullrhi`에서는 `(-nullrhi)`, `-nullrhi` 없는 `-run=pythonscript` 커맨드릿에서는 `(commandlet -run=pythonscript without -AllowCommandletRendering)`가 나왔다. GUI 에디터에서는 RHI 있음으로 판정됐다(경고 없음, `merged by importer`). [PR #122](https://github.com/wooklym/golmok/pull/122) 뒤로는 크기가 `Dimensions` 태그(#42)에서 오면 이 판정을 쓰지 않는다(#40 WARNING도 없음) |
| 41 | zone_import | `unreal.StaticMeshEditorSubsystem`의 `get_lod_build_settings(mesh, 0)` → `MeshBuildSettings.use_full_precision_u_vs = True` → `set_lod_build_settings(mesh, 0, settings)`(청크 메시마다, Nanite 설정 전; 이미 True면 호출 없음; 충돌 메시는 위치만 쓰므로 제외) — WP-06 2라운드 ②(half-float UV는 u·v 8~16에서 2⁻⁷ 계단 = 8K 타일 64 texel; Nanite 폴백 메시·HWRT·Lumen hit lighting이 읽는다) | [미확인] 5.8 Python 노출·시그니처: `GetLodBuildSettings`의 out 파라미터가 `MeshBuildSettings` 하나로 돌아오는지(코드는 튜플이면 그 안의 구조체를 고른다), 필드 이름 `use_full_precision_u_vs`(`bUseFullPrecisionUVs`의 파이썬 이름 추정 — Interchange `common_meshes_properties.use_full_precision_u_vs`와 같은 규칙), `set_lod_build_settings`가 메시를 다시 빌드하는지(청크당 빌드 1회 추가) | 함수·필드가 없거나 예외·되읽기 실패면 `zone_import: WARNING … chunk meshes keep half-float UVs - set Use Full Precision UVs in the Static Mesh editor (LOD0 Build Settings) by hand (runbook #41)` **임포트당 1줄**, 임포트는 계속(`full precision UVs (LOD0) on 0/N chunks`). 손 폴백: Static Mesh 에디터 → Details › LOD0 › Build Settings › **Use Full Precision UVs** ✔ → Apply Changes → 저장(청크마다; 재실행하면 새 에셋이라 다시). PC: §2 로그 줄·`SM_c_e000_n000`의 체크·청크당 임포트 시간 증가를 §11에, 실 zone은 `pc-spike.md` S7. `set_lod_build_settings`가 빌드하고 이어서 Nanite 설정이 또 빌드하므로 청크당 빌드가 2회일 수 있다 — S7에서 추가 시간이 크면 후속(C): interchange 경로는 임포트 파이프라인 `common_meshes_properties.use_full_precision_u_vs=True`로 넘겨 "already on" 분기(호출·빌드 없음)를 타게 한다(fbx·legacy 경로는 그 옵션이 없어 지금 방식 유지) → **관찰(2026-10-09, §11 인계 10)**: `-run=pythonscript` 커맨드릿에서는 이 API가 없어 WARNING 1줄이 나오고 임포트는 끝났다(`done … 1 warnings`). `-nullrhi` 에디터·GUI에서는 `2/2 chunks (2 set)`이다. 실 zone 임포트는 커맨드릿이 아닌 에디터(GUI 또는 `-ExecCmds`)로 돌린다 |
| 42 | zone_import | `unreal.EditorAssetLibrary.get_tag_values(<패키지 경로>)`(TMap<FName, FString> → `unreal.Map`; 키는 `unreal.Name`. 5.8.3 GUI 측정: Map 자체는 str 키도 받는다(`"Dimensions" in tags`·`tags.get("Dimensions")`·`tags["Dimensions"]` 모두 `512x512`). 그러나 `hash(Name) != hash(str)`라 Python `dict`로 옮기면 str 조회가 빗나간다. 그래서 코드는 `{str(k): str(v) …}`로 읽는다)의 `Dimensions` 태그 `"WxH"`로 텍스처 크기를 정한다(`zone_import._dimensions_tag` → `_texture_size_and_source`, 파싱 `_pure.parse_dimensions_tag`: 앞의 두 수만 읽고 뒤 접미사는 무시, 0이나 다른 형식은 태그 없음) — [PR #122](https://github.com/wooklym/golmok/pull/122) | 측정: V-04 프로브(2026-09-26, `-nullrhi`, `.claude\worktrees\focused-herschel-9c2aa9`) — Interchange가 병합한 `facade.1001.png`(형제 1002·1011, 256 px)의 태그는 임포트 직후·`rename_asset` 뒤·`save_loaded_asset` 뒤 모두 `512x512`였다(그때 `blueprint_get_size_x/y`는 256×256). `make_udim_virtual_texture_from_texture2_ds` 결과도 `512x512`, 단일 256 px는 `256x256`이고, `AssetRegistryHelpers.create_asset_data(tex).get_tag_value("Dimensions")`도 같은 값이다. 5.8.3 소스: `UEditorAssetSubsystem::GetTagValues` → `UAssetRegistryImpl::GetAssetByObjectPath`는 로드된 객체면 `FAssetData(Asset)`로 태그를 그 자리에서 모은다(디스크 값이 아니므로 제자리 재임포트 직후도 현재 값). `Dimensions` = `GetImportedSize()` = 쿠킹 전 `Source.GetLogicalSize()`(#4). **PC 확인(2026-10-09, §11 인계 10)**: 헤드리스 태그 `512x512`·blueprint 256×256. GUI는 시작 직후 태그 `512x512`·blueprint 32×32이고, 제자리 재임포트 뒤에는 둘 다 512×512다(45 s 동안 같음) | 함수가 없거나, 태그가 없거나(다른 형식·0 포함) → `blueprint_get_size_x/y`(종전 규칙: `-nullrhi`면 팩을 생략하고 #4 WARNING). 호출이 예외를 내면 `zone_import: WARNING EditorAssetLibrary.get_tag_values failed (<예외>); texture sizes read from blueprint_get_size_x/y (runbook #42)`를 임포트당 1줄 남기고 같은 대체로 간다. PC 확인은 §11 인계 10. 다음 PC 실행은 §2 텍스처 줄이 헤드리스·GUI 모두 `size=512x512 … (merged by importer)`인지만 본다. 태그가 "미병합"으로 판정한 뒤의 헤드리스 팩(`_pack_udim_tiles`)은 PC 미실행이다(이 PC는 importer 병합) |
