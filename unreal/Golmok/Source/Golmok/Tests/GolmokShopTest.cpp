// QA6-A. Golmok.Shop.Room: no world. The room box derived from a floor slab keeps the walls and the doorway
// outside, and reaches from the floor to the ceiling.

#include "CoreMinimal.h"
#include "Misc/AutomationTest.h"
#include "Shop/GolmokShopSubsystem.h"

#if WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FGolmokShopRoomTest, "Golmok.Shop.Room",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

bool FGolmokShopRoomTest::RunTest(const FString& Parameters)
{
	// Floor slab of corner_shop.py at ground 0: 900 x 700 x 10 cm, top at z = 10.
	const FBox Floor(FVector(-7000.0, 11500.0, 0.0), FVector(-6100.0, 12200.0, 10.0));
	const FBox Room = UGolmokShopSubsystem::RoomFromFloor(Floor);
	TestTrue(TEXT("room centre at capsule height is inside"), UGolmokShopSubsystem::IsInsideRoom(Room, FVector(-6550.0, 11850.0, 106.0)));
	TestFalse(TEXT("the doorway (10 cm into the wall line) is outside"), UGolmokShopSubsystem::IsInsideRoom(Room, FVector(-6805.0, 11510.0, 106.0)));
	TestFalse(TEXT("in front of the shop is outside"), UGolmokShopSubsystem::IsInsideRoom(Room, FVector(-6805.0, 11400.0, 106.0)));
	TestFalse(TEXT("on the roof is outside"), UGolmokShopSubsystem::IsInsideRoom(Room, FVector(-6550.0, 11850.0, 420.0)));
	TestFalse(TEXT("an empty box holds nothing"), UGolmokShopSubsystem::IsInsideRoom(FBox(ForceInit), FVector::ZeroVector));
	// QA7-A: the indoor camera.
	TestEqual(TEXT("indoor boom is 230 cm for the 320 cm outdoor boom"), UGolmokShopSubsystem::InsideArmLength(320.f), 230.f);
	TestEqual(TEXT("a boom already shorter stays as it is"), UGolmokShopSubsystem::InsideArmLength(150.f), 150.f);
	TestTrue(TEXT("camera 60 cm from the chest hides the body"), UGolmokShopSubsystem::ShouldHideBody(60.f, false));
	TestFalse(TEXT("camera 100 cm away leaves a visible body visible"), UGolmokShopSubsystem::ShouldHideBody(100.f, false));
	TestTrue(TEXT("and keeps a hidden body hidden (hysteresis)"), UGolmokShopSubsystem::ShouldHideBody(100.f, true));
	TestFalse(TEXT("camera 120 cm away shows it again"), UGolmokShopSubsystem::ShouldHideBody(120.f, true));
	// QA47-B: props between the camera and the player.
	const FBox Fridge(FVector(90.0, -40.0, 0.0), FVector(150.0, 40.0, 180.0));
	TestTrue(TEXT("a fridge between the camera and the chest blocks the view"), UGolmokShopSubsystem::BlocksCamera(Fridge, FVector(0.0, 0.0, 120.0), FVector(250.0, 0.0, 100.0)));
	TestFalse(TEXT("a camera off to the side of the fridge sees the chest"), UGolmokShopSubsystem::BlocksCamera(Fridge, FVector(0.0, 200.0, 120.0), FVector(250.0, 200.0, 100.0)));
	TestFalse(TEXT("a wall-sized box never counts as a prop"), UGolmokShopSubsystem::BlocksCamera(FBox(FVector(90.0, -400.0, 0.0), FVector(110.0, 400.0, 300.0)), FVector(0.0, 0.0, 120.0), FVector(250.0, 0.0, 100.0)));
	TestFalse(TEXT("the player standing inside the fridge is not blocking"), UGolmokShopSubsystem::BlocksCamera(Fridge, FVector(0.0, 0.0, 120.0), FVector(120.0, 0.0, 100.0)));
	// QA8-B: the door.
	TestEqual(TEXT("far away the door is closed"), UGolmokShopSubsystem::DoorTargetAngle(600.f), 0.f);
	TestTrue(TEXT("at the doorstep it opens"), UGolmokShopSubsystem::DoorTargetAngle(120.f) > 80.f);
	TestTrue(TEXT("closed leaf lies along +X from the hinge"), UGolmokShopSubsystem::DoorCentre(FVector(100.0, 50.0, 10.0), 75.f, 0.f).Equals(FVector(175.0, 50.0, 10.0), 0.01));
	TestTrue(TEXT("open leaf points into the room (+Y)"), UGolmokShopSubsystem::DoorCentre(FVector(100.0, 50.0, 10.0), 75.f, 90.f).Equals(FVector(100.0, 125.0, 10.0), 0.01));
	return true;
}

#endif // WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR
