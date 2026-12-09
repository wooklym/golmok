// QA27-A: Golmok.Ambient.Walker - 길을 따라 걷는 행인의 순수 부분
// (길의 점 왕복, 플레이어 앞에서 멈춤).
#include "Ambient/GolmokWalker.h"
#include "CoreMinimal.h"
#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FGolmokWalkerTest, "Golmok.Ambient.Walker",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

bool FGolmokWalkerTest::RunTest(const FString& Parameters)
{
	int32 Dir = 1;
	TestEqual(TEXT("한 칸 앞"), AGolmokWalker::NextIndex(0, 4, Dir), 1);

	Dir = 1;
	TestEqual(TEXT("끝에서는 뒤집어 한 칸 물러남"), AGolmokWalker::NextIndex(3, 4, Dir), 2);
	TestEqual(TEXT("방향이 뒤로 바뀜"), Dir, -1);

	Dir = -1;
	TestEqual(TEXT("처음에서는 뒤집어 한 칸 앞"), AGolmokWalker::NextIndex(0, 4, Dir), 1);
	TestEqual(TEXT("방향이 앞으로 바뀜"), Dir, 1);

	Dir = 1;
	TestEqual(TEXT("길이 없으면 제자리"), AGolmokWalker::NextIndex(0, 1, Dir), 0);

	TestTrue(TEXT("플레이어 앞에서는 멈춤"), AGolmokWalker::ShouldWait(100.f));
	TestFalse(TEXT("플레이어가 멀면 걸음"), AGolmokWalker::ShouldWait(200.f));

	return true;
}

#endif
