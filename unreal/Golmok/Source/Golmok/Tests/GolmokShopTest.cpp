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
	return true;
}

#endif // WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR
