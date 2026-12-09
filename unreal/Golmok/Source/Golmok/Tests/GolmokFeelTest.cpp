// QA19: Golmok.Feel.Math - the pure parts of UGolmokFeelComponent.
#include "CoreMinimal.h"
#include "Misc/AutomationTest.h"
#include "Player/GolmokFeelComponent.h"

#if WITH_DEV_AUTOMATION_TESTS && WITH_EDITOR

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FGolmokFeelMathTest, "Golmok.Feel.Math", EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

bool FGolmokFeelMathTest::RunTest(const FString& Parameters)
{
	TestEqual(TEXT("straight ahead keeps full speed"), UGolmokFeelComponent::TurnScale(0.f), 1.f);
	TestEqual(TEXT("60 degrees keeps full speed"), UGolmokFeelComponent::TurnScale(60.f), 1.f);
	TestEqual(TEXT("turning back slows to 0.35"), UGolmokFeelComponent::TurnScale(180.f), 0.35f);
	TestTrue(TEXT("105 degrees is half way"), FMath::IsNearlyEqual(UGolmokFeelComponent::TurnScale(105.f), 0.675f, 1e-3f));
	TestEqual(TEXT("left and right are the same"), UGolmokFeelComponent::TurnScale(-120.f), UGolmokFeelComponent::TurnScale(120.f));

	TestTrue(TEXT("angle of a right turn"), FMath::IsNearlyEqual(UGolmokFeelComponent::AngleBetween(FVector2D(1, 0), FVector2D(0, 1)), 90.f, 1e-3f));
	TestTrue(TEXT("angle of turning back"), FMath::IsNearlyEqual(UGolmokFeelComponent::AngleBetween(FVector2D(1, 0), FVector2D(-3, 0)), 180.f, 1e-3f));
	TestEqual(TEXT("no input, no angle"), UGolmokFeelComponent::AngleBetween(FVector2D(1, 0), FVector2D::ZeroVector), 0.f);

	TestEqual(TEXT("open street: full boom"), UGolmokFeelComponent::ArmShare(false, false, false), 1.f);
	TestEqual(TEXT("one wall: full boom"), UGolmokFeelComponent::ArmShare(true, false, false), 1.f);
	TestEqual(TEXT("two walls: shorter boom"), UGolmokFeelComponent::ArmShare(true, true, false), 0.8f);
	TestEqual(TEXT("inside: shortest boom"), UGolmokFeelComponent::ArmShare(false, false, true), 0.72f);

	TestEqual(TEXT("room on both sides: stays right"), UGolmokFeelComponent::ShoulderSide(1.f, 170.f, 170.f), 1.f);
	TestEqual(TEXT("wall on the right, room on the left: goes left"), UGolmokFeelComponent::ShoulderSide(1.f, 170.f, 80.f), -1.f);
	TestEqual(TEXT("walls on both sides: stays"), UGolmokFeelComponent::ShoulderSide(1.f, 90.f, 80.f), 1.f);
	TestEqual(TEXT("on the left with room: stays left"), UGolmokFeelComponent::ShoulderSide(-1.f, 170.f, 170.f), -1.f);
	TestEqual(TEXT("on the left, wall on the left: goes right"), UGolmokFeelComponent::ShoulderSide(-1.f, 70.f, 170.f), 1.f);

	const float Walk = UGolmokFeelComponent::StopSeconds(180.f);
	const float Run = UGolmokFeelComponent::StopSeconds(500.f);
	TestTrue(FString::Printf(TEXT("a walk stops in 0.2 to 0.35 s (%.3f)"), Walk), Walk > 0.2f && Walk < 0.35f);
	TestTrue(FString::Printf(TEXT("a run stops in 0.4 to 0.65 s (%.3f)"), Run), Run > 0.4f && Run < 0.65f);
	TestEqual(TEXT("standing still stops at once"), UGolmokFeelComponent::StopSeconds(0.f), 0.f);

	TestEqual(TEXT("start begins at 40 percent"), UGolmokFeelComponent::StartScale(0.f), 0.4f);
	TestTrue(TEXT("half way through the ramp is 0.7"), FMath::IsNearlyEqual(UGolmokFeelComponent::StartScale(0.15f), 0.7f, 1e-3f));
	TestEqual(TEXT("the ramp is full at 0.3 s"), UGolmokFeelComponent::StartScale(0.3f), 1.f);
	TestEqual(TEXT("long after the start is full"), UGolmokFeelComponent::StartScale(5.f), 1.f);

	TestEqual(TEXT("a fresh view does not follow yet"), UGolmokFeelComponent::FollowYawStep(0.f, 90.f, 0.5f, 180.f, 0.1f), 0.f);
	TestEqual(TEXT("standing still does not follow"), UGolmokFeelComponent::FollowYawStep(0.f, 90.f, 2.f, 50.f, 0.1f), 0.f);
	TestTrue(TEXT("idle and walking turns 2.5 degrees a tick"), FMath::IsNearlyEqual(UGolmokFeelComponent::FollowYawStep(0.f, 45.f, 2.f, 180.f, 0.1f), 2.5f, 1e-3f));
	TestTrue(TEXT("the same to the left"), FMath::IsNearlyEqual(UGolmokFeelComponent::FollowYawStep(0.f, -45.f, 2.f, 180.f, 0.1f), -2.5f, 1e-3f));
	TestEqual(TEXT("70 degrees is left alone"), UGolmokFeelComponent::FollowYawStep(0.f, 70.f, 2.f, 180.f, 0.1f), 0.f);
	TestEqual(TEXT("walking back toward the camera does not follow"), UGolmokFeelComponent::FollowYawStep(0.f, 180.f, 2.f, 180.f, 0.1f), 0.f);
	TestEqual(TEXT("옆걸음은 따라 돌지 않는다"), UGolmokFeelComponent::FollowYawStep(0.f, 90.f, 2.f, 180.f, 0.1f), 0.f);
	TestTrue(TEXT("a small gap does not overshoot"), FMath::IsNearlyEqual(UGolmokFeelComponent::FollowYawStep(0.f, 3.f, 2.f, 180.f, 1.f), 3.f, 1e-3f));

	// QA25-D: walking back toward the camera turns the view around slowly.
	TestEqual(TEXT("under 2.5 s of back-walking does not turn yet"), UGolmokFeelComponent::BackFollowStep(0.f, 180.f, 1.0f, 0.1f), 0.f);
	TestTrue(TEXT("back-follow turns 6 degrees a tick"), FMath::IsNearlyEqual(FMath::Abs(UGolmokFeelComponent::BackFollowStep(0.f, 180.f, 3.0f, 0.1f)), 6.f, 1e-3f));
	TestTrue(TEXT("the same to the left"), FMath::IsNearlyEqual(UGolmokFeelComponent::BackFollowStep(0.f, -170.f, 3.0f, 0.1f), -6.f, 1e-3f));
	TestEqual(TEXT("a 1 degree gap is left alone"), UGolmokFeelComponent::BackFollowStep(0.f, 1.f, 3.0f, 0.1f), 0.f);

	// QA25-E: the body faces where it moves while a wall slides it sideways.
	TestTrue("43 deg off the pressed direction at a walk is a wall slide", UGolmokFeelComponent::IsWallSlide(0.f, 43.f, 168.f));
	TestFalse("10 deg off is steering, not a wall slide", UGolmokFeelComponent::IsWallSlide(0.f, 10.f, 168.f));
	TestFalse("50 cm/s is too slow to be a wall slide", UGolmokFeelComponent::IsWallSlide(0.f, 43.f, 50.f));
	TestFalse("170 deg off is turning around, not a wall slide", UGolmokFeelComponent::IsWallSlide(0.f, 170.f, 168.f));

	// QA26-B: the back-follow turn rests while the spring arm is pressed against a wall.
	TestTrue("an arm at 100 cm under a 320 cm target is squashed", UGolmokFeelComponent::IsArmSquashed(100.f, 320.f));
	TestFalse("an arm at 250 cm under a 320 cm target is not squashed", UGolmokFeelComponent::IsArmSquashed(250.f, 320.f));
	TestFalse("an unset boom (0 cm target) is not squashed", UGolmokFeelComponent::IsArmSquashed(0.f, 0.f));

	// QA26-C: a back-follow turn pressed against a wall goes round the open side instead of stalling.
	TestEqual(TEXT("sign 0 turns the nearest way 6 degrees a tick"), UGolmokFeelComponent::BackTurnStep(0.f, 170.f, 0.f, 0.1f), 6.f, 0.01f);
	TestEqual(TEXT("sign -1 turns the far way 6 degrees a tick"), UGolmokFeelComponent::BackTurnStep(0.f, 170.f, -1.f, 0.1f), -6.f, 0.01f);
	TestEqual(TEXT("sign -1 stops at the remaining 3 degrees"), UGolmokFeelComponent::BackTurnStep(0.f, -3.f, -1.f, 0.1f), -3.f, 0.01f);
	TestEqual(TEXT("a 1 degree gap is left alone"), UGolmokFeelComponent::BackTurnStep(0.f, 1.f, 1.f, 0.1f), 0.f, 0.01f);
	// QA29-B: a 170 deg/s rate turns 17 degrees in a 0.1 s tick.
	TestEqual(TEXT("rate 170 turns 17 degrees a tick"), UGolmokFeelComponent::BackTurnStep(0.f, 90.f, 1.f, 0.1f, 170.f), 17.f, 0.01f);
	// QA30-A: the back-around picks the open side up front; an equal tie goes to +1 (yaw increases, camera left).
	TestEqual(TEXT("300 cm left vs 100 right picks +1"), UGolmokFeelComponent::OpenSideSign(300.f, 100.f), 1.f, 0.01f);
	TestEqual(TEXT("100 cm left vs 300 right picks -1"), UGolmokFeelComponent::OpenSideSign(100.f, 300.f), -1.f, 0.01f);
	TestEqual(TEXT("200 cm both sides picks +1"), UGolmokFeelComponent::OpenSideSign(200.f, 200.f), 1.f, 0.01f);
	return true;
}

#endif
