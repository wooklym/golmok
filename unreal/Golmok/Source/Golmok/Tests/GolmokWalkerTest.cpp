// QA27-A: Golmok.Ambient.Walker - 길을 따라 걷는 행인의 순수 부분
// (길의 점 왕복, 플레이어 앞에서 멈춤).
#include "Ambient/GolmokWalker.h"
#include "Ambient/GolmokWalkerSubsystem.h"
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

	// QA27-B: 행인을 길에 고르게 나누어 세우는 시작 지수.
	const TArray<int32> Indices = UGolmokWalkerSubsystem::StartIndices(56, 3);
	TestEqual(TEXT("길 56·행인 3 → 세 개"), Indices.Num(), 3);
	if (Indices.Num() == 3)
	{
		TestEqual(TEXT("첫째 지수"), Indices[0], 14);
		TestEqual(TEXT("둘째 지수"), Indices[1], 28);
		TestEqual(TEXT("셋째 지수"), Indices[2], 42);
	}
	TestEqual(TEXT("길이 3이면 빈 배열"), UGolmokWalkerSubsystem::StartIndices(3, 3).Num(), 0);
	TestEqual(TEXT("행인 0이면 빈 배열"), UGolmokWalkerSubsystem::StartIndices(56, 0).Num(), 0);

	// QA27-J: 행인은 주인공과 같은 아바타를 쓰지 않는다 — Variant 를 2 로 나눈 나머지로 메시 경로를 고른다.
	TestEqual(TEXT("0 과 2 는 같은 메시"), AGolmokWalker::MeshPathFor(0), AGolmokWalker::MeshPathFor(2));
	TestTrue(TEXT("1 은 Male_Adult_08"), AGolmokWalker::MeshPathFor(1).Contains(TEXT("Male_Adult_08")));
	for (int32 Variant = 0; Variant <= 5; ++Variant)
	{
		TestFalse(*FString::Printf(TEXT("Variant %d 는 SKM_Walker 아님"), Variant),
			AGolmokWalker::MeshPathFor(Variant).Contains(TEXT("SKM_Walker")));
	}
	TestEqual(TEXT("음수는 0 과 같다"), AGolmokWalker::MeshPathFor(-1), AGolmokWalker::MeshPathFor(0));

	// QA28-B: 우측 통행 — 목표 점을 가는 방향의 오른쪽으로 70cm 비킨다.
	TestEqual(TEXT("+X 진행의 오른쪽은 +Y"),
		AGolmokWalker::LanePoint(FVector2D(0, 0), FVector2D(100, 0), 70.f), FVector2D(100, 70));
	TestEqual(TEXT("-X 진행의 오른쪽은 -Y"),
		AGolmokWalker::LanePoint(FVector2D(100, 0), FVector2D(0, 0), 70.f), FVector2D(0, -70));
	TestEqual(TEXT("From 과 To 가 같으면 To"),
		AGolmokWalker::LanePoint(FVector2D(5, 5), FVector2D(5, 5), 70.f), FVector2D(5, 5));

	return true;
}

#endif
