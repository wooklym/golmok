// QA8-A. Golmok.Look.Points: no world. looks.json parsing and the nearest-point pick.

#include "CoreMinimal.h"
#include "Look/GolmokLookSubsystem.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

#if WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FGolmokLookPointsTest, "Golmok.Look.Points",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

bool FGolmokLookPointsTest::RunTest(const FString& Parameters)
{
	const TArray<FVector2D> Points = {FVector2D(0.0, 0.0), FVector2D(300.0, 0.0), FVector2D(1000.0, 0.0)};
	TestEqual(TEXT("standing on the first point"), UGolmokLookSubsystem::NearestIndex(Points, FVector2D(10.0, 0.0), 220.f), 0);
	TestEqual(TEXT("between two points the nearer wins"), UGolmokLookSubsystem::NearestIndex(Points, FVector2D(200.0, 0.0), 220.f), 1);
	TestEqual(TEXT("out of reach of every point"), UGolmokLookSubsystem::NearestIndex(Points, FVector2D(600.0, 0.0), 220.f), static_cast<int32>(INDEX_NONE));
	TestEqual(TEXT("no points"), UGolmokLookSubsystem::NearestIndex(TArray<FVector2D>(), FVector2D::ZeroVector, 220.f), static_cast<int32>(INDEX_NONE));

	TArray<FGolmokLookPoint> Parsed;
	float Radius = 220.f;
	float Seconds = 7.f;
	TestFalse(TEXT("not json"), UGolmokLookSubsystem::ParsePoints(TEXT("nope"), Parsed, Radius, Seconds));
	TestFalse(TEXT("a point without lines is refused"),
		UGolmokLookSubsystem::ParsePoints(TEXT("{\"points\":[{\"id\":\"a\",\"name\":\"b\",\"x\":1,\"y\":2,\"lines\":[]}]}"), Parsed, Radius, Seconds));
	TestEqual(TEXT("a refused file leaves the output alone"), Parsed.Num(), 0);
	TestTrue(TEXT("a good file"),
		UGolmokLookSubsystem::ParsePoints(TEXT("{\"radius_cm\":180,\"card_seconds\":5,\"points\":[{\"id\":\"a\",\"name\":\"b\",\"x\":1,\"y\":2,\"lines\":[\"c\",\"d\"]}]}"), Parsed, Radius, Seconds));
	TestEqual(TEXT("one point"), Parsed.Num(), 1);
	TestEqual(TEXT("radius read"), Radius, 180.f);
	TestEqual(TEXT("seconds read"), Seconds, 5.f);
	if (Parsed.Num() == 1)
	{
		TestEqual(TEXT("two lines"), Parsed[0].Lines.Num(), 2);
		TestEqual(TEXT("position"), Parsed[0].Pos, FVector2D(1.0, 2.0));
	}

	// The shipped file parses, and every point has a name and at least two lines.
	FString Text;
	const FString Path = FPaths::Combine(FPaths::ProjectConfigDir(), TEXT("Golmok/looks.json"));
	TestTrue(TEXT("Config/Golmok/looks.json exists"), FFileHelper::LoadFileToString(Text, *Path));
	TArray<FGolmokLookPoint> Shipped;
	TestTrue(TEXT("Config/Golmok/looks.json parses"), UGolmokLookSubsystem::ParsePoints(Text, Shipped, Radius, Seconds));
	TestTrue(TEXT("at least eight things to look at"), Shipped.Num() >= 8);
	// QA16-A: the points load on the kit alley as well as on the basemap alley, and nowhere else.
	TestTrue(TEXT("the kit alley is an alley map"), UGolmokLookSubsystem::IsAlleyMap(TEXT("UEDPIE_0_L_Alley")));
	TestTrue(TEXT("the basemap alley is an alley map"), UGolmokLookSubsystem::IsAlleyMap(TEXT("L_Basemap_Yeonnam")));
	TestFalse(TEXT("the dev level is not an alley map"), UGolmokLookSubsystem::IsAlleyMap(TEXT("L_Dev")));
	for (const FGolmokLookPoint& Point : Shipped)
	{
		TestTrue(*FString::Printf(TEXT("%s has a name and two lines"), *Point.Id), !Point.Name.IsEmpty() && Point.Lines.Num() >= 2);
	}
	return true;
}

#endif // WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR
