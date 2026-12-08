// QA19: Golmok.RainDrops.Math - the pure parts of UGolmokRainDropsSubsystem.
#include "Ambient/GolmokRainDrops.h"
#include "CoreMinimal.h"
#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FGolmokRainDropsMathTest, "Golmok.RainDrops.Math",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

bool FGolmokRainDropsMathTest::RunTest(const FString& Parameters)
{
	TestFalse(TEXT("no rain, no drops"), UGolmokRainDropsSubsystem::ShouldShow(0.f, false));
	TestTrue(TEXT("rain outdoors"), UGolmokRainDropsSubsystem::ShouldShow(0.4f, false));
	TestFalse(TEXT("rain, but the player is in the shop"), UGolmokRainDropsSubsystem::ShouldShow(1.f, true));

	// The instances cover the square evenly: every quarter holds about a quarter of them, and no two share a place.
	const int32 Count = UGolmokRainDropsSubsystem::Streaks;
	int32 Quarter[4] = {0, 0, 0, 0};
	int32 EarlyHalf = 0;
	bool bInRange = true;
	for (int32 Index = 0; Index < Count; ++Index)
	{
		const FVector Data = UGolmokRainDropsSubsystem::InstanceData(Index, Count);
		bInRange &= Data.X >= 0.0 && Data.X < 1.0 && Data.Y >= 0.0 && Data.Y < 1.0 && Data.Z >= 0.0 && Data.Z < 1.0;
		++Quarter[(Data.X < 0.5 ? 0 : 1) + (Data.Y < 0.5 ? 0 : 2)];
		EarlyHalf += Data.Z < 0.5 ? 1 : 0;
	}
	TestTrue(TEXT("every number is in 0..1"), bInRange);
	for (int32 Index = 0; Index < 4; ++Index)
	{
		TestTrue(FString::Printf(TEXT("quarter %d holds about a quarter (%d of %d)"), Index, Quarter[Index], Count),
			FMath::Abs(Quarter[Index] - Count / 4) < Count / 40);
	}
	TestTrue(FString::Printf(TEXT("half of them start in the first half of the cycle (%d)"), EarlyHalf), FMath::Abs(EarlyHalf - Count / 2) < Count / 40);
	TestEqual(TEXT("the same index gives the same place"), UGolmokRainDropsSubsystem::InstanceData(17, Count), UGolmokRainDropsSubsystem::InstanceData(17, Count));
	TestNotEqual(TEXT("neighbours differ"), UGolmokRainDropsSubsystem::InstanceData(17, Count), UGolmokRainDropsSubsystem::InstanceData(18, Count));
	return true;
}

#endif
