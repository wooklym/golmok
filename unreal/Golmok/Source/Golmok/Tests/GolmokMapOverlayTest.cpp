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

	// QA18: the names of the shipped spots, at 14 px a letter, cover neither each other nor a marker.
	TArray<FVector2D> Points;
	TArray<FVector2D> Sizes;
	TArray<FVector2D> Lane;
	for (const FGolmokMapSpot& Spot : ShippedSpots)
	{
		Points.Add(UGolmokMapOverlaySubsystem::ToCanvas(Spot.Pos, Shipped, Screen, 70.f));
		Sizes.Add(FVector2D(Spot.Name.Len() * 14.0 + 6.0, 20.0));
	}
	for (const FVector2D& Point : ShippedPath)
	{
		Lane.Add(UGolmokMapOverlaySubsystem::ToCanvas(Point, Shipped, Screen, 70.f));
	}
	const TArray<FBox2D> Boxes = UGolmokMapOverlaySubsystem::PlaceLabels(Points, Sizes, Lane, Screen);
	TestEqual(TEXT("one name box per spot"), Boxes.Num(), Points.Num());
	int32 Clashes = 0;
	for (int32 i = 0; i < Boxes.Num(); ++i)
	{
		for (int32 k = i + 1; k < Boxes.Num(); ++k)
		{
			Clashes += Boxes[i].Intersect(Boxes[k]) ? 1 : 0;
		}
		for (const FVector2D& Point : Points)
		{
			Clashes += Boxes[i].IsInside(Point) ? 1 : 0;
		}
		TestTrue(*FString::Printf(TEXT("the name of %s is on the canvas"), *ShippedSpots[i].Id),
			Boxes[i].Min.X >= 0.0 && Boxes[i].Min.Y >= 0.0 && Boxes[i].Max.X <= Screen.X && Boxes[i].Max.Y <= Screen.Y);
	}
	TestEqual(TEXT("no name covers another name or a marker"), Clashes, 0);
	const TArray<FVector2D> Two = {FVector2D(100.0, 100.0), FVector2D(110.0, 100.0)};
	const TArray<FVector2D> TwoSizes = {FVector2D(60.0, 20.0), FVector2D(60.0, 20.0)};
	const TArray<FBox2D> TwoBoxes = UGolmokMapOverlaySubsystem::PlaceLabels(Two, TwoSizes, TArray<FVector2D>(), FVector2D(400.0, 300.0));
	TestFalse(TEXT("two points side by side get names that do not touch"), TwoBoxes[0].Intersect(TwoBoxes[1]));
	return true;
}

#endif // WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR
