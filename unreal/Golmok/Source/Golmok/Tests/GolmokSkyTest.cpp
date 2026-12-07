// QA6-D. Golmok.Sky.Coverage: no world. Rain and overcast close the sky, a clear day leaves scattered clouds.

#include "CoreMinimal.h"
#include "Misc/AutomationTest.h"
#include "Weather/GolmokSkySubsystem.h"

#if WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FGolmokSkyCoverageTest, "Golmok.Sky.Coverage",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

bool FGolmokSkyCoverageTest::RunTest(const FString& Parameters)
{
	const float Clear = UGolmokSkySubsystem::TargetCoverage(EGolmokWeather::Clear, 0.f, false);
	const float ClearOvercastPreset = UGolmokSkySubsystem::TargetCoverage(EGolmokWeather::Clear, 0.f, true);
	const float Overcast = UGolmokSkySubsystem::TargetCoverage(EGolmokWeather::Overcast, 0.f, false);
	const float Rain = UGolmokSkySubsystem::TargetCoverage(EGolmokWeather::Rain, 1.f, false);
	const float RainEnding = UGolmokSkySubsystem::TargetCoverage(EGolmokWeather::Clear, 0.4f, false);
	TestTrue(TEXT("clear day: scattered clouds"), Clear < 0.f);
	TestTrue(TEXT("overcast preset closes the sky more than a clear day"), ClearOvercastPreset > Clear);
	TestTrue(TEXT("overcast weather closes it further"), Overcast > ClearOvercastPreset);
	TestTrue(TEXT("rain has the most cloud"), Rain >= Overcast);
	TestEqual(TEXT("rain still falling keeps the rain sky"), RainEnding, Rain);
	return true;
}

#endif // WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR
