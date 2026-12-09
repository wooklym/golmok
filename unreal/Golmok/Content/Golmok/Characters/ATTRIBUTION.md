# 사람 캐릭터 출처 (MIT)

플레이어 캐릭터 "산책하는 사람"은 [Microsoft Rocketbox Avatar Library](https://github.com/microsoft/Microsoft-Rocketbox) 의 `Male_Adult_04` 이다. 원본 파일은 저장소에 넣지 않는다. `tools/ue/add-human.sh` 가 고정한 커밋에서 받아 sha256 을 확인하고, `golmok.human_character` 가 `/Game/GolmokLocal/Characters/Walker` 에 가져온다(생성물, git 제외).

- 라이선스: MIT. 저장소 README 의 "November 2020 License Update" 가 아바타에 MIT 를 적용한다고 밝힌다: <https://github.com/microsoft/Microsoft-Rocketbox#november-2020-license-update>
- 라이선스 원문: <https://github.com/microsoft/Microsoft-Rocketbox/blob/master/LICENSE.md> (아래에 그대로 옮김)
- 확인일: 2026-12-08 (오케스트레이터가 원문을 직접 받아 읽었다). 받는 데 계정·약관 동의는 필요하지 않았다.
- 받은 커밋: `0943055db6ec570bcef9f2c8b41c9e5467c808f9`, 폴더 `Assets/Avatars/Adults/Male_Adult_04` (`Export/Male_Adult_04.fbx`, `Textures/m006_*.tga` 7장). 파일별 sha256 은 `unreal/Golmok/Content/Python/golmok/human_character.py` 의 `FILES` 에 있다.
- 실존 인물 여부: 제작진 논문(Gonzalez-Franco 외, "The Rocketbox Library and the Utility of Freely Available Rigged Avatars", Frontiers in Virtual Reality 2020, §5)은 아바타가 여러 참조 사진을 합성·변형해 만든 가상의 인물이라고 설명한다: <https://www.frontiersin.org/journals/virtual-reality/articles/10.3389/frvir.2020.561558/full>
- 행인 아바타(QA27): 같은 저장소·같은 커밋·같은 MIT 라이선스의 `Female_Adult_01`, `Female_Adult_05`, `Male_Adult_03`, `Male_Adult_08`(뒤의 둘은 QA28 에 더함) (각 `Export/<이름>.fbx` 와 `Textures/` 의 tga 7장). `tools/ue/add-walkers.sh` 가 받아 주인공 아바타의 뼈대에 메시만 얹는다. 파일별 sha256 은 `unreal/Golmok/Content/Python/golmok/walker_avatars.py` 의 `AVATARS` 에 있다. 확인일 2026-12-09.
- 수정 내역: 메시와 텍스처는 바꾸지 않았다. 엔진 마네킹의 `ABP_Unarmed` 와 그 애니메이션을 IK 리타기터로 이 아바타의 뼈대(3ds Max Biped)에 옮겼다.
- MIT 는 사본에 저작권 표시와 허가 문구를 넣으라고 요구한다. 게임을 배포할 때는 아래 글을 배포물의 라이선스 안내에 넣는다.

```
MIT License

Copyright (c) 2020 Microsoft

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
