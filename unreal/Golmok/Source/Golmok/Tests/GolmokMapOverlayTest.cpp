// QA17-C. Golmok.Map.Overlay: no world. discoveries.json parsing for the map and the level-to-canvas fit.

#include "CoreMinimal.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "UI/GolmokMapOverlaySubsystem.h"

#if WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FGolmokMapOverlayTest, "Golmok.Map.Overlay",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

bool FGolmokMapOverlayTest::RunTest(const FString& Parameters)
{
	TArray<FVector2D> Path;
	TArray<FGolmokMapSpot> Spots;
	TestFalse(TEXT("not json"), UGolmokMapOverlaySubsystem::ParseMap(TEXT("nope"), Path, Spots));
	TestFalse(TEXT("a path of one point is refused"),
		UGolmokMapOverlaySubsystem::ParseMap(TEXT("{\"walk_path\":[[0,0]],\"spots\":[]}"), Path, Spots));
	TestFalse(TEXT("a spot without a name is refused"),
		UGolmokMapOverlaySubsystem::ParseMap(TEXT("{\"walk_path\":[[0,0],[100,0]],\"spots\":[{\"id\":\"a\",\"x\":1,\"y\":2}]}"), Path, Spots));
	TestEqual(TEXT("a refused file leaves the outputs alone"), Path.Num() + Spots.Num(), 0);
	TestTrue(TEXT("a good file"),
		UGolmokMapOverlaySubsystem::ParseMap(TEXT("{\"walk_path\":[[0,0],[1000,0]],\"spots\":[{\"id\":\"a\",\"name\":\"b\",\"x\":500,\"y\":200}]}"), Path, Spots));
	TestEqual(TEXT("two path points"), Path.Num(), 2);
	TestEqual(TEXT("one spot"), Spots.Num(), 1);

	// 1000 x 200 level units into 600 x 400 with 50 of padding: the width decides, scale 0.5, centred.
	const FBox2D Box = UGolmokMapOverlaySubsystem::BoundsOf(Path, Spots);
	TestEqual(TEXT("bounds min"), Box.Min, FVector2D(0.0, 0.0));
	TestEqual(TEXT("bounds max"), Box.Max, FVector2D(1000.0, 200.0));
	const FVector2D Canvas(600.0, 400.0);
	TestEqual(TEXT("the centre of the bounds is the centre of the canvas"),
		UGolmokMapOverlaySubsystem::ToCanvas(FVector2D(500.0, 100.0), Box, Canvas, 50.f), FVector2D(300.0, 200.0));
	TestEqual(TEXT("the west end sits on the left padding"),
		UGolmokMapOverlaySubsystem::ToCanvas(FVector2D(0.0, 100.0), Box, Canvas, 50.f), FVector2D(50.0, 200.0));
	TestEqual(TEXT("level +Y goes down the canvas at the same scale"),
		UGolmokMapOverlaySubsystem::ToCanvas(FVector2D(500.0, 200.0), Box, Canvas, 50.f), FVector2D(300.0, 250.0));

	// The shipped file parses and every spot lies inside the canvas.
	FString Text;
	const FString File = FPaths::Combine(FPaths::ProjectConfigDir(), TEXT("Golmok/discoveries.json"));
	TestTrue(TEXT("Config/Golmok/discoveries.json exists"), FFileHelper::LoadFileToString(Text, *File));
	TArray<FVector2D> ShippedPath;
	TArray<FGolmokMapSpot> ShippedSpots;
	TestTrue(TEXT("Config/Golmok/discoveries.json parses"), UGolmokMapOverlaySubsystem::ParseMap(Text, ShippedPath, ShippedSpots));
	TestTrue(TEXT("a walk line and at least ten spots"), ShippedPath.Num() >= 10 && ShippedSpots.Num() >= 10);
	const FBox2D Shipped = UGolmokMapOverlaySubsystem::BoundsOf(ShippedPath, ShippedSpots);
	const FVector2D Screen(1100.0, 560.0);
	for (const FGolmokMapSpot& Spot : ShippedSpots)
	{
		const FVector2D P = UGolmokMapOverlaySubsystem::ToCanvas(Spot.Pos, Shipped, Screen, 70.f);
		TestTrue(*FString::Printf(TEXT("%s is on the canvas"), *Spot.Id), P.X >= 69.0 && P.X <= 1031.0 && P.Y >= 69.0 && P.Y <= 491.0);
	}
	return true;
}

#endif // WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR
