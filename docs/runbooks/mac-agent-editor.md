# 런북: 에이전트 에디터 (Unreal MCP, Mac)

Claude 세션이 **두 번째 Unreal Editor**를 띄워 Epic이 UE 5.8.4에 동봉한 실험 플러그인 **Unreal MCP**(`ModelContextProtocol`)로 레벨을 열고, 뷰포트를 캡처하고, PIE·로그·자동화 테스트를 돌리는 방법이다. 소유자 에디터와 소유자 작업 트리는 건드리지 않는다.

- 스크립트: [`tools/mac/agent-editor.sh`](../../tools/mac/agent-editor.sh)(start/status/stop/args), 클라이언트: [`tools/mac/uemcp.py`](../../tools/mac/uemcp.py)(표준 라이브러리만), 프로젝트 툴셋: [`golmok/mcp_toolset.py`](../../unreal/Golmok/Content/Python/golmok/mcp_toolset.py)·[`mcp_pure.py`](../../unreal/Golmok/Content/Python/golmok/mcp_pure.py)·[`init_unreal.py`](../../unreal/Golmok/Content/Python/init_unreal.py), 시험: [`tools/tests/test_agent_editor.py`](../../tools/tests/test_agent_editor.py).
- 근거 규칙: **MCP로 본 화면·테스트 결과는 반복용 관찰이다.** 카드·런북의 🟢 판정과 증거는 지금처럼 `./tools/ue/test.sh`와 런북 캡처(HighResShot)로 남긴다. GPU를 로컬 LLM과 같이 쓰므로 fps·GPU 수치는 근거가 아니다.

## 1. 구조와 가드레일

| 항목 | 값 | 근거 |
|---|---|---|
| 작업 트리 | `~/projects/golmok-ue-agent`(별도 git worktree). 소유자 체크아웃·`golmok-jaehwan`은 쓰지 않는다 | |
| 플러그인 | **명령줄로만** `-EnablePlugins=ModelContextProtocol,EditorToolset,AutomationTestToolset`. `Golmok.uproject`·`Config/Default*.ini`는 그대로라 소유자 에디터에는 로드되지 않는다 | 시험의 회귀 가드 |
| 서버 | `-ModelContextProtocolStartServer -ModelContextProtocolPort=18765` → `http://127.0.0.1:18765/mcp`. 바인드 주소는 엔진 기본값("localhost")에 맡기지 않고 `-ini:Engine:[HTTPServer.Listeners]:DefaultBindAddress=127.0.0.1`로 못박는다(`HttpServerConfig.cpp`). `status`는 `lsof -Fn`의 주소가 `127.0.0.1:18765`가 아니면 실패한다 | 확인(2026-12-02): 로그 `Created new HttpListener on 127.0.0.1:18765`, `lsof`가 127.0.0.1 LISTEN. 다만 엔진 기본값도 같은 주소라 이 인자가 실제로 읽혔는지는 결과로 구분되지 않는다(명령줄에는 그대로 도착함) |
| 사용자 폴더 | `-UserDir=<worktree>/unreal/Golmok/Saved/AgentUser` → Saved 전체가 그 밑으로 간다. 로그 `…/AgentUser/Saved/Logs/Golmok.log`(Mac 기본 `~/Library/Logs/…`가 아님), PIE 세이브 `…/AgentUser/Saved/SaveGames/golmok_auto.sav`, 설정 `…/Saved/Config/MacEditor/` | 확인(2026-12-02) |
| 창 | `-RenderOffscreen`(창 없음, 포커스 안 뺏음). 이 상태에서도 `CaptureViewport`가 그린다 | 확인(2026-12-02) |
| 원격 측정 | `-ExecCmds=ModelContextProtocol.EnableAnalytics 0` | 확인: `SearchCVars`가 `false`를 돌려줌. 서버 리슨보다 2~4 s 늦게 적용되지만(실행 두 번의 로그) 세션·도구 호출 이벤트는 클라이언트 연결 뒤에만 생긴다 |
| 인증 | 없음(엔진 설계). 대신 `uemcp.py`가 **URL을 `http://127.0.0.1:18765/mcp`로 고정**하고, **매 요청 전에** 포트의 LISTEN PID가 `agent-editor.sh`가 기록한 PID(`AgentUser/agent-editor.pid`)와 같은지 확인한다. 프록시 환경 변수(`HTTP_PROXY` 등)는 쓰지 않는다(`build_opener(ProxyHandler({}))`) | 시험 |
| 종료 | `stop`은 기록한 PID에만, 그 명령줄에 이 worktree의 `-UserDir`가 있을 때만 SIGTERM을 보낸다(PID 재사용 방지). `pkill`·`kill -9` 없음 | 확인: 4초 안에 `Engine exit requested (reason: Mac GracefulTerminationHandler)` |
| 도구 차단 | 아래 §4 | 확인 |
| MCP 클라이언트 등록 | **하지 않는다.** `.mcp.json`·`~/.claude.json`을 쓰지 않는다(같은 프로젝트 경로를 쓰는 로컬 LLM 세션도 읽기 때문). 세션은 `uemcp.py`를 Bash로 부른다. 엔진의 `ModelContextProtocol.GenerateClientConfig`도 쓰지 않는다 | 시험: 저장소에 `.mcp.json` 없음 |

## 2. 준비 (처음 한 번)

```bash
git -C ~/projects/golmok fetch origin
git -C ~/projects/golmok worktree add ~/projects/golmok-ue-agent -b <브랜치> origin/main   # 이미 있으면 생략
cd ~/projects/golmok-ue-agent
git lfs pull
/usr/bin/timeout 1800 ./tools/ue/build.sh        # 2026-12-02: 새 worktree 전체 빌드 200 s, Result: Succeeded
# gitignore된 생성 에셋(베이스맵·마네킹)은 소유자 체크아웃에서 복사한다. 추적되지 않으므로 git status에 안 나온다.
M=~/projects/golmok/unreal/Golmok/Content; W=~/projects/golmok-ue-agent/unreal/Golmok/Content
cp -R "$M/Golmok/Basemap" "$M/Golmok/Maps" "$M/Golmok/Materials" "$W/Golmok/" && cp -R "$M/Characters" "$W/"
git status --porcelain   # 빈 출력이어야 한다
```

## 3. 쓰기

```bash
cd ~/projects/golmok-ue-agent
./tools/mac/agent-editor.sh start     # 포트 18765가 이미 쓰이면 시작하지 않는다
./tools/mac/agent-editor.sh status    # recorded PID == port listener, "uemcp: OK"가 나오면 준비 끝(2026-12-02: 로그 첫 줄에서 리슨까지 약 9 s)
U="python3 tools/mac/uemcp.py"        # 시스템 python3 3.9.6에서도 동작 확인
$U toolsets                                                    # 툴셋 목록(차단된 것은 안 보인다)
$U describe EditorToolset.EditorAppToolset                     # 도구 이름·입력 스키마
$U call editor_toolset.toolsets.scene.SceneTools.load_level '{"level_path":"/Game/Golmok/Maps/L_Basemap_Yeonnam"}'
$U call golmok.mcp_toolset.GolmokTools.apply_lighting '{"preset":"overcast_morning"}'
$U capture /tmp/look.png                                       # 현재 뷰포트 카메라, 그리드·라벨 끔
$U capture /tmp/look.png --camera '{"location":{"x":1105.86,"y":0,"z":296.31},"rotation":{"pitch":-15,"yaw":-180,"roll":0},"scale":{"x":1,"y":1,"z":1}}'
$U call EditorToolset.LogsToolset.GetLogEntries '{"category":"LogGolmok","pattern":"","maxEntries":50}'
$U call EditorToolset.EditorAppToolset.StartPIE '{"options":{"bSimulate":false,"playMode":"PlayMode_InViewPort"}}'
$U call EditorToolset.EditorAppToolset.StopPIE
$U call AutomationTestToolset.AutomationTestToolset.DiscoverTests '{"bForceRediscover":false}'
$U call AutomationTestToolset.AutomationTestToolset.RunTestsByFilter '{"filterExpression":"StartsWith:Golmok.Weather"}'
$U call golmok.mcp_toolset.GolmokTools.console '{"command":"golmok.weather rain heavy"}'
./tools/mac/agent-editor.sh stop
```

- `call <Toolset.Tool>`은 서버의 `call_tool` 메타 도구로 보낸다(`bEnableToolSearch` 기본값 true라 `tools/list`에는 `list_toolsets`·`describe_toolset`·`call_tool` 3개만 있다).
- 이미지는 `CaptureViewport` 결과의 JSON 텍스트 안(`returnValue.image`, base64 PNG)에 온다. `--save-image`·`capture`가 꺼내 저장하고 출력에서는 길이만 보인다. 2026-12-02 크기 2038×1265.
- 5.8.4의 `CaptureViewport`는 `captureTransform`과 `annotations`를 **생략하면 거절**한다("needs a default value"). `uemcp.py capture`가 채운다.
- 명령의 인자는 JSON이다. 필수 인자를 빠뜨리면 서버가 스키마와 함께 오류를 돌려준다(예: `ListTests`는 `nameFilter`·`tagFilter` 필수).

### 캡처를 볼 때 (2026-12-02 관찰)
- **레벨을 연 직후나 조명을 바꾼 직후의 첫 캡처는 안정되지 않았다.** 같은 카메라에서 `load_level` 직후 캡처는 가까운 건물이 빠지고 평균 밝기 69였고, 몇 초 뒤 캡처 3장은 148.4·148.0·148.1로 같았다. 수정판 실행에서도 `load_level` 6 s 뒤 127.4, 다시 5 s 뒤 45.0으로 달랐다. **두 장을 몇 초 간격으로 찍어 같을 때만 본다.**
- 에디터 아이콘(PlayerStart·라이트 빌보드)이 그대로 찍힌다(`bShowUI=false`는 기즈모·선택 외곽선만 숨긴다).
- PIE 중 `CaptureViewport`는 PIE 플레이어 시점이 아니라 **에디터 뷰포트 카메라**를 찍었다.
- 오프스크린 에디터 뷰포트의 노출·Lumen이 게임(-game)과 같은지는 모른다. 룩 판정 증거는 런북 캡처로 남긴다.

## 4. 도구 차단 (BlockedNames)

`ToolsetRegistrySettings.BlockedNames`(엔진 `ToolsetRegistrySubsystem.h`)에 맞는 툴셋·도구는 `list_toolsets`·`describe_toolset`에서 사라지고, `call_tool`이 **거절**한다("Toolset not found"/"Tool not found").

**`ProgrammaticToolset`은 통째로 막는다.** `execute_tool_script`는 Python 스크립트를 돌리는데, 샌드박스가 builtins에서 exec·eval·compile만 빼고 import 문만 검사한다. `().__class__.__base__.__subclasses__()`로 `os.system`에 닿는다(PR #275 리뷰가 재현). 그래서 차단 목록을 거치지 않고 저장·삭제·셸 실행이 된다. 첫 판의 "스크립트 안에서 불러도 거절된다"는 등록된 도구 호출에만 맞는 말이었다.

패턴은 `agent-editor.sh`의 `AgentBlockedNames`에 있고, 패턴마다 `-ini:EditorPerProjectUserSettings:[/Script/ToolsetRegistry.ToolsetRegistrySettings]:+BlockedNames=<패턴>` 인자 하나로 넘긴다. 대소문자 무시 부분 문자열로 툴셋 이름과 전체 도구 이름(`Toolset.Tool`)에 맞춘다.

| 패턴 | 막는 것 |
|---|---|
| `FabToolset` | Fab 로그인·검색·설치(소유자 Epic 계정, 서드파티 콘텐츠 다운로드). 플러그인을 켜지 않았는데도 엔진 기본으로 나타났다 |
| `AgentSkillToolset` | 스킬 파일 생성·수정(`CreateSkill`·`UpdateSkill`) |
| `ProgrammaticToolset` | 샌드박스를 벗어나는 Python 실행(위) |
| `AssetTools.read_file` | `/Game`·플러그인 Content·Saved 아래 텍스트 파일을 읽어 LLM에 보낸다. 프로젝트 Content만으로 좁혀져 있지 않아 막는다 |
| `LiveCoding`·`MCPClient`·`ConfigSettings` | 지금은 켜지 않음. 나중에 켜져도 막히게 |
| `AssetTools.save_assets`·`.delete`·`.move`·`.duplicate`·`.write_file`·`.create_folder`·`.update_metadata_tags`, `SceneTools.save_actor`·`.commit_level_instance`·`.create_level_instance`·`.merge_actors`, `.import_file` | 디스크에 저장·삭제·이동·쓰기·가져오기, 새 패키지 생성 |

- **확인값(2026-12-02)**: 차단 전 툴셋 21개·도구 268개 → 차단 뒤 **툴셋 19개·도구 243개**(엔진 도구 30개 숨김, Golmok 도구 5개 추가). `execute_tool_script`·`get_execution_environment` 호출 → "Toolset not found", `read_file` → "Tool not found".
- 도구 목록을 한 번 더 훑었다(설명에 script·Python·console·shell·file·disk가 든 것). 스크립트·Python·셸을 실행하는 것은 `ProgrammaticToolset`뿐이었다. 콘솔 명령·커맨드렛을 실행하는 엔진 도구는 없다(`SearchCVars`는 읽기만). 남겨 둔 것: `BlueprintTools.write_graph_dsl`(블루프린트 노드 DSL, Python 아님, 메모리), `AutomationTestToolset.RunTests*`(등록된 테스트 코드를 돌린다. 엔진 테스트 중 파일을 쓰는 것이 있을 수 있다 — `Golmok.` 필터로만 쓴다), `ObjectTools.set_properties`(메모리의 오브젝트 속성. 에디터 설정 오브젝트도 바꿀 수 있다). 전체 이름 목록은 [`tools/tests/fixtures/agent_editor/tools-ue-5.8.4.txt`](../../tools/tests/fixtures/agent_editor/tools-ue-5.8.4.txt).
- 남은 도구는 에디터 **메모리**만 바꾼다(액터 이동, 머티리얼 그래프 편집, 레벨 열기 등). 저장 도구가 없으므로 끄면 사라진다. 혹시 무언가 저장돼도 별도 worktree라 `git status`에 드러나고 소유자 작업 트리와 무관하다.
- **Saved 사용자 ini에 같은 줄을 넣는 방법은 5.8.4에서 적용되지 않았다**(확인: `…/Saved/Config/MacEditor/EditorPerProjectUserSettings.ini`에 `+BlockedNames=FabToolset` 등을 넣고 시작 → Fab이 그대로 보임. 같은 실행의 `-ini:` 인자 `TextureTools`는 적용됨).
- **`-ini:`의 한계**: 값은 쉼표에서 잘린다(`ConfigCacheIni.cpp`). 그리고 macOS에서 인자 속 `$`가 에디터에는 `"`로 도착했다(확인: 로그의 `LogInit: Command Line`). 그래서 `/정규식/` 대신 부분 문자열만 쓴다. 스크립트가 `, $ " \` 공백이 든 패턴을 거부하고, 시험이 검사한다.

## 5. Golmok 툴셋 (`golmok.mcp_toolset.GolmokTools`)

| 도구 | 하는 일 |
|---|---|
| `list_lighting_presets` | `Config/Golmok/lighting_presets.json` 이름(2026-12-02: overcast_morning, clear_noon, golden_evening, night, interior) |
| `apply_lighting(preset)` | `golmok.lighting.apply` — 열린 레벨의 해·하늘·안개·노출을 메모리에서만 바꾼다 |
| `list_viewpoints` / `goto_viewpoint(name)` | `golmok.viewpoints`의 저장 위치(Yeonnam에는 아직 없음: 빈 목록) |
| `console(command)` | **정확한 이름 목록만**(`golmok.mcp_pure.CONSOLE_COMMANDS`): `golmok.tod`·`golmok.weather`·`golmok.hud`·`golmok.stats`·`golmok.zone.list`, 몇몇 `r.*` 렌더 설정과 `ShowFlag.*`(숫자 값 하나), `stat fps|unit|gpu|none`. 인자는 짧은 단어·숫자만이고 `/` `\` `~` 따옴표 `$` `;` `|` 줄바꿈은 거절한다. 그래서 `r.DumpGPU*`·`r.DumpingMovie`·`r.DumpShaderDebugInfo`·`stat startfile/stopfile`·`golmok.save/load/screenshot/photo*`·경로 인자는 모두 거절(확인: 살아 있는 에디터에서 `r.DumpGPU.Root /Users/…`, `stat startfile`, `golmok.save reset` 거절) |

- **저장 도구와 임의 Python 실행 도구는 일부러 없다.** 있으면 §4 차단을 우회할 수 있다(엔진의 `ProgrammaticToolset`도 같은 이유로 막았다). 에디터 Python 반복이 꼭 필요하면 별도 결정으로 다룬다.
- 등록: 에디터가 `Content/Python/init_unreal.py`를 시작할 때 실행한다. 이 파일은 `GOLMOK_AGENT_EDITOR=1`(스크립트가 넣는다)일 때만 `golmok.mcp_toolset`을 import한다. 확인(2026-12-02): 에이전트 에디터 로그 `LogToolsetRegistry: Display: Registering Toolset golmok.mcp_toolset.GolmokTools`.
- **소유자 에디터에서는 아무것도 하지 않는다.** 확인(2026-12-02): 플러그인·환경 변수 없이 이 worktree를 `UnrealEditor-Cmd … -nullrhi`로 열어 `Golmok.Weather.Config`를 돌렸을 때 `init_unreal.py`가 376 µs에 끝났고(Python 플러그인이 모든 시작 스크립트에 남기는 Display 시간 줄 하나뿐) 경고·오류·Toolset 로그가 없었으며 테스트는 Success. 시험도 환경 변수가 없으면 아무 모듈도 import하지 않는 것을 확인한다.

## 6. 확인한 것 (2026-12-02, UE 5.8.4 CL 58902052, macOS 27.2)

| 항목 | 결과 |
|---|---|
| Launcher 5.8.4에서 플러그인 로드 | 됨. `InternalLoadLibrary: 'ModelContextProtocol'…`, 엔진 수정·플러그인 빌드 없음 |
| 리슨 | `127.0.0.1:18765`, LISTEN PID == 기록 PID(`lsof -nP -iTCP:18765 -sTCP:LISTEN`) |
| `initialize` | 프로토콜 `2025-11-25`, `Mcp-Session-Id` 헤더, 응답은 `application/json`(SSE 아님). `serverInfo` 이름·버전은 빈 문자열 |
| 오프스크린 캡처 | 됨(`-RenderOffscreen`), PNG 2038×1265, Yeonnam 레벨 |
| 레벨 열기 | `SceneTools.load_level` → `get_current_level`이 `/Game/Golmok/Maps/L_Basemap_Yeonnam` |
| 로그 | `LogsToolset.GetLogEntries`(카테고리·정규식) |
| PIE | `StartPIE` → `IsPIERunning` true, `LogGolmok` 존 로드 줄 확인 → `StopPIE` → false |
| 자동화 테스트 | `RunTestsByFilter StartsWith:Golmok.Weather` 3/3 Success(약 2.9 s) |
| 조명 프리셋 | `apply_lighting` overcast_morning·golden_evening 전후 캡처가 눈에 띄게 다름 |
| 차단 | §4 값. 차단 도구 직접 호출 거절, `ProgrammaticToolset` 자체가 거절 |
| 종료 | `stop` SIGTERM → 4~6 s에 정상 종료 |
| 소유자 프로세스 | 작업 전후 `pgrep -lf UnrealEditor`의 PID가 같다(작업 보고서에 기록) |

## 7. 확인하지 못한 것

1. **UE EULA §6(e)**: 서버가 시작할 때 이렇게 경고한다. `Data transmitted via this plugin to your connected LLM service is Licensed Technology under the UE EULA. You are responsible for ensuring your LLM provider does not use it as training input. See Section 6(e) of the UE EULA for full terms.` 이 조건을 지금의 Claude 사용이 충족하는지는 확인하지 않았다(EULA 원문·제공자 약관 미확인). **라이선스 사실 확인 항목이다.**
2. `--window` 모드(`open -g -n -a … --env …`): 실행하지 않았다.
3. PIE 플레이어 시점 캡처: `CaptureViewport`로는 안 됐다. `HighResShot` 등 다른 길은 시험하지 않았다.
4. 오프스크린 뷰포트의 노출·Lumen이 `-game` 캡처와 같은지.
5. Mac Live Coding(차단해 둠), 도구 접근 모드: 5.8.4의 `tools/list`·`describe_toolset` 결과에 `readOnlyHint`가 없다(그래서 이름으로 차단한다).
6. 에이전트 에디터가 엔진 사용자 설정(`~/Library/Application Support/Epic/UnrealEngine/5.8/…`, 소유자 에디터와 공용)에 무엇을 쓰는지. `-UserDir`는 프로젝트 Saved만 옮긴다(`Paths.cpp` `EngineUserDir`).
7. 같은 Content를 소유자 에디터와 동시에 다른 worktree에서 여는 것 말고, 소유자 체크아웃을 직접 여는 구성은 하지 않는다(시험하지 않음, 하지 말 것).

## 8. 되돌리기

`./tools/mac/agent-editor.sh stop` 뒤 이 파일들을 지우면 끝이다. 엔진·`.uproject`·`Config/Default*.ini`·Claude 설정은 바꾸지 않았다. worktree는 `git worktree remove ~/projects/golmok-ue-agent`(gitignore된 복사본 때문에 `--force`가 필요할 수 있다. 지우기 전 확인).
