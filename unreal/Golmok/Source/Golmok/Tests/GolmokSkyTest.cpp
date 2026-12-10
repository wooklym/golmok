// QA6-D. Golmok.Sky.Coverage: no world. Rain and overcast close the sky, a clear day leaves scattered clouds.

#include "CoreMinimal.h"
#include "Misc/AutomationTest.h"
#include "Sky/GolmokSkySubsystem.h"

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
	// QA7-B: the atmosphere greys with the same weather.
	TestEqual(TEXT("clear day keeps the level's blue sky"), UGolmokSkySubsystem::TargetGreyness(EGolmokWeather::Clear, 0.f, false), 0.f);
	TestEqual(TEXT("rain is fully grey"), UGolmokSkySubsystem::TargetGreyness(EGolmokWeather::Rain, 1.f, false), 1.f);
	TestTrue(TEXT("overcast is between"), UGolmokSkySubsystem::TargetGreyness(EGolmokWeather::Overcast, 0.f, false) > UGolmokSkySubsystem::TargetGreyness(EGolmokWeather::Clear, 0.f, true));
	TestEqual(TEXT("greyness 0 keeps the Rayleigh scale"), UGolmokSkySubsystem::RayleighFor(0.0331f, 0.f), 0.0331f);
	TestTrue(TEXT("rain cuts Rayleigh (less blue)"), UGolmokSkySubsystem::RayleighFor(0.0331f, 1.f) < 0.006f);
	TestTrue(TEXT("rain raises Mie (haze)"), UGolmokSkySubsystem::MieFor(0.003996f, 1.f) > 0.02f);
	return true;
}

#endif // WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR
