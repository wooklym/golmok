# 텍스처 출처 (CC0)

`src/` 의 JPG 는 모두 [ambientCG](https://ambientcg.com) 재질에서 왔다. 라이선스는 Creative Commons CC0 1.0 Universal 이다.

- 라이선스 안내 원문: <https://docs.ambientcg.com/license/> — "All ambientCG assets are provided under the Creative Commons CC0 1.0 Universal License." / "You can copy, modify, distribute and perform the assets, even for commercial purposes, all without asking permission."
- CC0 1.0 법문: <https://creativecommons.org/publicdomain/zero/1.0/legalcode.en>
- 확인일: 2026-12-08 (오케스트레이터가 두 원문을 직접 받아 읽었다). 받는 데 계정·약관 동의는 필요하지 않았다.
- CC0 는 표기 의무가 없다. 이 파일은 출처를 추적하려고 둔다.

| 파일 | 원본 재질 | 받은 파일 (1K-JPG) | zip sha256 |
|---|---|---|---|
| `asphalt_color.jpg`, `asphalt_nr.jpg` | [Asphalt 031](https://ambientcg.com/view?id=Asphalt031) | `https://ambientcg.com/get?file=Asphalt031_1K-JPG.zip` | `f98114b8fb083fc65925c3b4568b131e37c9a23357d432a16e59676dbc69f964` |
| `brick_color.jpg`, `brick_nr.jpg` | [Bricks 051](https://ambientcg.com/view?id=Bricks051) | `https://ambientcg.com/get?file=Bricks051_1K-JPG.zip` | `c23d3d459e1a73f3d8a0b83606571c6172e485f544ff4605d1cb37eb637bfdfd` |
| `plaster_color.jpg`, `plaster_nr.jpg` | [Plaster 001](https://ambientcg.com/view?id=Plaster001) | `https://ambientcg.com/get?file=Plaster001_1K-JPG.zip` | `944b4831016e42ace4a89422e4e7190912ca2f7fed6f561354c48ec7bb54d3a4` |
| `concrete_color.jpg`, `concrete_nr.jpg` | [Concrete 034](https://ambientcg.com/view?id=Concrete034) | `https://ambientcg.com/get?file=Concrete034_1K-JPG.zip` | `5839d284d94ffb8d2a56df742ec522b13dd311c52dbd42b8fd33f0409ceedb81` |
| `tiles_color.jpg`, `tiles_nr.jpg` | [Tiles 139](https://ambientcg.com/view?id=Tiles139) | `https://ambientcg.com/get?file=Tiles139_1K-JPG.zip` | `0ac4f6e094874948027a1477ad4b9e4986d48ccede608ae59874672ab46265db` |
| `wood_color.jpg`, `wood_nr.jpg` | [Wood Floor 051](https://ambientcg.com/view?id=WoodFloor051) | `https://ambientcg.com/get?file=WoodFloor051_1K-JPG.zip` | `3f493484eab1ec5e1c466b90e515003b286fc6d7f84ff8ff6485900bfc26cef5` |
| `paving_color.jpg`, `paving_nr.jpg` | [Paving Stones 036](https://ambientcg.com/view?id=PavingStones036) | `https://ambientcg.com/get?file=PavingStones036_1K-JPG.zip` | `91223aa46aa4275bb30df310fba788d8bfb740f2b1e9796ac0eb9a14f367e9ce` |
| `walltile_color.jpg`, `walltile_nr.jpg` | [Tiles 107](https://ambientcg.com/view?id=Tiles107) | `https://ambientcg.com/get?file=Tiles107_1K-JPG.zip` | `ec41de6439d087cbd4b88ecd373cf240206715a3b3e022c0d556f9eb677940d0` |
| `painted_color.jpg`, `painted_nr.jpg` | [Painted Plaster 017](https://ambientcg.com/view?id=PaintedPlaster017) | `https://ambientcg.com/get?file=PaintedPlaster017_1K-JPG.zip` | `bae0380d82b6ccac8943b4980417cb3c9de5c896218339c108056f1dfb8e886c` |
| `stained_color.jpg`, `stained_nr.jpg` | [Concrete 044 C](https://ambientcg.com/view?id=Concrete044C) | `https://ambientcg.com/get?file=Concrete044C_1K-JPG.zip` | `823dd0a0ae43c5bf9be9c25a26d801b3e3b4e3864964a042b891c7991b245c5d` |
| `corrugated_color.jpg`, `corrugated_nr.jpg` | [Corrugated Steel 005](https://ambientcg.com/view?id=CorrugatedSteel005) | `https://ambientcg.com/get?file=CorrugatedSteel005_1K-JPG.zip` | `4198faced790c75c551750d323ef384ea1ab353463b2067f44f8e5f5ff2d1a09` |
| `sky_overcast.jpg` | [Day Sky HDRI 068 B](https://ambientcg.com/view?id=DaySkyHDRI068B) | `https://ambientcg.com/get?file=DaySkyHDRI068B_2K.zip` | `f1ca88eae1ac1b711597cd1e2fe5c709c1f539e99583f05f4cd4989620e179d6` |

수정 내역: `*_color.jpg` 는 원본 `_Color.jpg` 를 품질 90 으로 다시 저장했다. `*_nr.jpg` 는 원본 `_NormalGL.jpg` 의 R·G 와 `_Roughness.jpg` 를 B 에 합쳐 한 장으로 만들었다(품질 92). 크기는 원본 1K 그대로다.

`paving_*.jpg` 는 2026-12-10 에 같은 방법으로 받았다(QA43). `paving_color.jpg` 는 원본 `_Color.jpg` 의 색을 바꿨다: 블록은 밝기만 남겨 회색으로, 줄눈의 초록 이끼(G 가 R·B 보다 큰 화소)는 밝기의 절반인 어두운 회색으로 바꿨다. `paving_nr.jpg` 는 다른 텍스처와 같은 방법이다. 라이선스 안내 원문은 2026-12-08 에 확인한 것과 같은 쪽이다.

`walltile_*.jpg`, `painted_*.jpg`, `stained_*.jpg` 는 2026-12-10 에 같은 방법으로 받아 다른 텍스처와 같은 방법으로 만들었다(QA44, 색은 바꾸지 않았다). `painted` 는 원본이 1024 x 512 다.

`corrugated_*.jpg` 는 2026-12-10 에 같은 방법으로 받았다(QA66, 셔터용). 골이 가로로 눕도록 두 장 모두 반시계 방향으로 90도 돌렸다. `corrugated_nr.jpg` 는 돌린 방향에 맞게 노멀을 바꿨다(새 R = 255 - 원본 G, 새 G = 원본 R). 색은 바꾸지 않았다. 라이선스 안내 원문은 2026-12-08 에 확인한 것과 같은 쪽이다.

`sky_overcast.jpg` 는 2026-12-10 에 같은 방법으로 받았다(QA73, 흐린 하늘 돔용). 묶음 안의 `DaySkyHDRI068B_2K_TONEMAPPED.jpg`(2048 x 1024, 등장방형)를 바꾸지 않고 이름만 바꿔 넣었다. HDR 원본(.exr)은 넣지 않았다.
