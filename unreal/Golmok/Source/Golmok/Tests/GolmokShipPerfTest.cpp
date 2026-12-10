// QA41-B: Golmok.Debug.ShipPerf - 출시 빌드 프레임 기록의 순수 계산 부분
// (평균 fps, 느린 1% fps, 최대 프레임 시간, 걸음 부호).
#include "Debug/GolmokShipPerf.h"
#include "UI/GolmokMenuSubsystem.h"
#include "UI/SGolmokMenu.h"
#include "CoreMinimal.h"
#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FGolmokShipPerfTest, "Golmok.Debug.ShipPerf",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

bool FGolmokShipPerfTest::RunTest(const FString& Parameters)
{
	float Avg = -1.f;
	float Low = -1.f;
	float MaxMs = -1.f;

	// (가) 빈 배열이면 평균·느린 1%·최대가 모두 0
	UGolmokShipPerfSubsystem::Summarize(TArray<float>(), Avg, Low, MaxMs);
	TestTrue(TEXT("빈 배열: 평균 fps 0"), FMath::IsNearlyEqual(Avg, 0.f));
	TestTrue(TEXT("빈 배열: 느린 1% fps 0"), FMath::IsNearlyEqual(Low, 0.f));
	TestTrue(TEXT("빈 배열: 최대 0"), FMath::IsNearlyEqual(MaxMs, 0.f));

	// (나) 0.01초 프레임 99개와 0.05초 프레임 1개
	TArray<float> Frames;
	for (int32 i = 0; i < 99; ++i)
	{
		Frames.Add(0.01f);
	}
	Frames.Add(0.05f);
	UGolmokShipPerfSubsystem::Summarize(Frames, Avg, Low, MaxMs);
	TestTrue(TEXT("평균 fps = 100 / 1.04"), FMath::IsNearlyEqual(Avg, 100.f / 1.04f, 0.01f));
	TestTrue(TEXT("느린 1% fps = 20"), FMath::IsNearlyEqual(Low, 20.f, 0.01f));
	TestTrue(TEXT("최대 프레임 = 50ms"), FMath::IsNearlyEqual(MaxMs, 50.f, 0.01f));

	// (다) 0.02초 프레임 10개
	TArray<float> Even;
	for (int32 i = 0; i < 10; ++i)
	{
		Even.Add(0.02f);
	}
	UGolmokShipPerfSubsystem::Summarize(Even, Avg, Low, MaxMs);
	TestTrue(TEXT("평균 fps = 50"), FMath::IsNearlyEqual(Avg, 50.f, 0.01f));
	TestTrue(TEXT("느린 1% fps = 50"), FMath::IsNearlyEqual(Low, 50.f, 0.01f));
	TestTrue(TEXT("최대 프레임 = 20ms"), FMath::IsNearlyEqual(MaxMs, 20.f, 0.01f));

	// (라) 걸음 부호: 16초 주기마다 첫 8초는 +1, 그 다음 8초는 -1
	TestTrue(TEXT("WalkSign(0) = 1"),
		FMath::IsNearlyEqual(UGolmokShipPerfSubsystem::WalkSign(0.f), 1.f));
	TestTrue(TEXT("WalkSign(7.9) = 1"),
		FMath::IsNearlyEqual(UGolmokShipPerfSubsystem::WalkSign(7.9f), 1.f));
	TestTrue(TEXT("WalkSign(8.1) = -1"),
		FMath::IsNearlyEqual(UGolmokShipPerfSubsystem::WalkSign(8.1f), -1.f));
	TestTrue(TEXT("WalkSign(16.5) = 1"),
		FMath::IsNearlyEqual(UGolmokShipPerfSubsystem::WalkSign(16.5f), 1.f));

	// (마) 긴 프레임 사이의 평균 간격
	TestTrue(TEXT("빈 배열: 간격 평균 0"),
		FMath::IsNearlyEqual(UGolmokShipPerfSubsystem::MeanGap(TArray<float>()), 0.f));
	TestTrue(TEXT("하나만: 간격 평균 0"),
		FMath::IsNearlyEqual(UGolmokShipPerfSubsystem::MeanGap({3.f}), 0.f));
	TestTrue(TEXT("{1,2,4}: 간격 평균 1.5"),
		FMath::IsNearlyEqual(UGolmokShipPerfSubsystem::MeanGap({1.f, 2.f, 4.f}), 1.5f, 0.001f));

	// (바) 프레임 상한: 0 이하는 끔, 그 밖은 30~240
	TestTrue(TEXT("FrameCap(0) = 0"),
		FMath::IsNearlyEqual(UGolmokMenuSubsystem::FrameCap(0), 0.f));
	TestTrue(TEXT("FrameCap(-5) = 0"),
		FMath::IsNearlyEqual(UGolmokMenuSubsystem::FrameCap(-5), 0.f));
	TestTrue(TEXT("FrameCap(60) = 60"),
		FMath::IsNearlyEqual(UGolmokMenuSubsystem::FrameCap(60), 60.f));
	TestTrue(TEXT("FrameCap(10) = 30"),
		FMath::IsNearlyEqual(UGolmokMenuSubsystem::FrameCap(10), 30.f));
	TestTrue(TEXT("FrameCap(1000) = 240"),
		FMath::IsNearlyEqual(UGolmokMenuSubsystem::FrameCap(1000), 240.f));

	// (사) 설정 화면의 프레임 상한 단추: 30 -> 60 -> 120 -> 제한 없음 -> 30
	TestEqual(TEXT("NextFrameCap(30) = 60"), SGolmokMenu::NextFrameCap(30), 60);
	TestEqual(TEXT("NextFrameCap(60) = 120"), SGolmokMenu::NextFrameCap(60), 120);
	TestEqual(TEXT("NextFrameCap(120) = 0"), SGolmokMenu::NextFrameCap(120), 0);
	TestEqual(TEXT("NextFrameCap(0) = 30"), SGolmokMenu::NextFrameCap(0), 30);
	TestEqual(TEXT("NextFrameCap(75) = 60"), SGolmokMenu::NextFrameCap(75), 60);
	TestEqual(TEXT("FrameCapLabel(0) = 제한 없음"),
		SGolmokMenu::FrameCapLabel(0), FString(TEXT("제한 없음")));
	TestEqual(TEXT("FrameCapLabel(60) = 60"),
		SGolmokMenu::FrameCapLabel(60), FString(TEXT("60")));

	return true;
}

#endif // WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR
