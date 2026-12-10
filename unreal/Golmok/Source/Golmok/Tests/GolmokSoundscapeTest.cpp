// QA19: Golmok.Soundscape.Math - the pure parts of the soundscape (layers by time of day, spots by side of the door)
// and the committed Config/Golmok/soundscape.json.
#include "Ambient/GolmokSoundscape.h"
#include "CoreMinimal.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

#if WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FGolmokSoundscapeMathTest, "Golmok.Soundscape.Math",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

bool FGolmokSoundscapeMathTest::RunTest(const FString& Parameters)
{
	TestEqual(TEXT("a spot for both sides is always full"), AGolmokSoundSpot::TargetGain(EGolmokSpotWhere::Both, true, true), 1.f);
	TestEqual(TEXT("the fridge inside, heard inside"), AGolmokSoundSpot::TargetGain(EGolmokSpotWhere::Interior, true, true), 1.f);
	TestEqual(TEXT("the fridge inside, heard from the street"), AGolmokSoundSpot::TargetGain(EGolmokSpotWhere::Interior, false, true), 0.12f);
	TestEqual(TEXT("the air conditioner outside, heard inside"), AGolmokSoundSpot::TargetGain(EGolmokSpotWhere::Outdoor, true, true), 0.12f);
	TestEqual(TEXT("a night sign by day is silent"), AGolmokSoundSpot::TargetGain(EGolmokSpotWhere::Outdoor, false, false), 0.f);

	FString Text, Error;
	TArray<FGolmokSoundLayer> Layers;
	TestTrue(TEXT("soundscape.json is there"), FFileHelper::LoadFileToString(Text, *(FPaths::ProjectConfigDir() / TEXT("Golmok/soundscape.json"))));
	TestTrue(FString::Printf(TEXT("soundscape.json parses (%s)"), *Error), UGolmokSoundscapeSubsystem::ParseLayers(Text, Layers, Error));
	TestTrue(TEXT("there is an evening layer"), Layers.Num() >= 1 && Layers[0].Id == TEXT("evening"));
	if (Layers.Num() >= 1)
	{
		const FGolmokSoundLayer& Evening = Layers[0];
		TestEqual(TEXT("evening layer in the evening"), UGolmokSoundscapeSubsystem::LayerTarget(Evening, FName(TEXT("golden_evening")), false), 1.f);
		TestEqual(TEXT("evening layer at noon"), UGolmokSoundscapeSubsystem::LayerTarget(Evening, FName(TEXT("clear_noon")), false), 0.f);
		TestEqual(TEXT("evening layer inside the shop"), UGolmokSoundscapeSubsystem::LayerTarget(Evening, FName(TEXT("golden_evening")), true), Evening.InteriorGain);
		TestTrue(TEXT("evening layer asset path"), Evening.AssetPath.StartsWith(TEXT("/Game/Golmok/Soundscape/SW_")));
	}

	TestFalse(TEXT("text that is not JSON is refused"), UGolmokSoundscapeSubsystem::ParseLayers(TEXT("nope"), Layers, Error));
	TestFalse(TEXT("a layer with an unknown asset is refused"), UGolmokSoundscapeSubsystem::ParseLayers(
		TEXT("{\"assets\":{},\"layers\":[{\"id\":\"x\",\"asset\":\"none\",\"presets\":[\"night\"],\"gain\":1,\"fade_seconds\":1,\"interior_gain\":0.3}]}"), Layers, Error));
	TestEqual(TEXT("a refused file leaves no layers"), Layers.Num(), 0);
	TestFalse(TEXT("a gain above 2 is refused"), UGolmokSoundscapeSubsystem::ParseLayers(
		TEXT("{\"assets\":{\"a\":{\"asset\":\"/Game/Golmok/Soundscape/SW_a.SW_a\"}},\"layers\":[{\"id\":\"x\",\"asset\":\"a\",\"presets\":[\"night\"],\"gain\":3,\"fade_seconds\":1,\"interior_gain\":0.3}]}"), Layers, Error));
	return true;
}

#endif
