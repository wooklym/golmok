#pragma once
#include "Components/ActorComponent.h"
#include "CoreMinimal.h"
#include "GolmokFeelComponent.generated.h"

class UPointLightComponent;
class USpringArmComponent;

/**
 * QA19: how walking and the camera feel.
 * Movement: the character takes about a quarter of a second to stop from a walk and half a second from a run
 * (it used to stop in two frames), and a sharp turn slows the feet down while the body comes round.
 * Camera: between two close walls and inside a shop the boom shortens; when a wall is close on the camera's
 * shoulder side the camera moves to the other shoulder. Values set by someone else (the roster) are kept as the base.
 */
UCLASS()
class GOLMOK_API UGolmokFeelComponent : public UActorComponent
{
	GENERATED_BODY()
public:
	UGolmokFeelComponent();
	virtual void BeginPlay() override;
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

	/** Pure: 1 while the wanted direction is within 60 degrees of where the body faces, down to 0.35 at 150 degrees and more. */
	static float TurnScale(float AngleDegrees);
	/** Pure: the angle in degrees between two flat directions (0 when either is too short to tell). */
	static float AngleBetween(const FVector2D& Facing, const FVector2D& Wanted);
	/** Pure: boom length as a share of the base length. */
	static float ArmShare(bool bWallLeft, bool bWallRight, bool bInterior);
	/**
	 * Pure: which shoulder the camera sits on (+1 right, -1 left). It changes only when the wall on the current
	 * side is nearer than NearCm and the other side has at least 60 cm more room.
	 */
	static float ShoulderSide(float Current, float LeftCm, float RightCm, float NearCm = 110.f);
	/** Pure: seconds to stop from Speed with the values BeginPlay sets. */
	static float StopSeconds(float Speed);
	/** Pure: move-input scale that gives the start weight — 0.4 at 0 s, 1.0 from 0.3 s, straight between. */
	static float StartScale(float SecondsSinceStart);
	/** Pure: camera yaw one tick later while walking toward MoveYaw without touching the view for IdleSeconds at SpeedCm.
	 *  QA21-J: follows only within 60 deg of the view — sidesteps (90 deg) and backsteps (180 deg) must not rotate the camera, or the path bends and pushes the character off the alley center.
	 *  QA21-K: the limit is 60, not 80 — velocity lags the input, so a sidestep's angle shrinks just under 90 deg; past a higher limit the camera starts turning, the input turns with it, velocity keeps lagging, and the rotation never stops. */
	static float FollowYawStep(float ViewYaw, float MoveYaw, float IdleSeconds, float SpeedCm, float DeltaSeconds);
	/** QA25-D: Pure: camera yaw one tick later while the player walks back toward the camera.
	 *  FollowYawStep's 60 deg gate (QA21-J/K) never turns the view on a backstep, so QA saw the character walk
	 *  toward its own camera. This turns at 60 deg/s toward MoveYaw, but only once BackSeconds (the time spent
	 *  walking toward the view with the view left alone, kept by TickComponent) reaches 2.5 s, and stops within
	 *  2 deg of MoveYaw. */
	static float BackFollowStep(float ViewYaw, float MoveYaw, float BackSeconds, float DeltaSeconds);
	/** QA25-E: Pure: true while the body slides along a wall — moving at least 80 cm/s and the velocity yaw sits 25
	 *  to 80 deg away from the pressed yaw (the wall blocks the pressed direction and the feet slide along it).
	 *  Past 80 deg the player is turning around, not sliding. */
	static bool IsWallSlide(float InputYaw, float VelocityYaw, float SpeedCm);
	/** QA26-B: Pure: true while the spring arm is squashed against a wall — the actual arm length is under 60%
	 *  of the target length while the target is over 1 cm. TickComponent rests the QA25-D back-follow turn for a
	 *  tick when this is true, so the camera is not driven into the character while the arm is compressed. */
	static bool IsArmSquashed(float ActualCm, float TargetCm);
	/** QA26-C: Pure: camera yaw one tick later on the QA25-D back-around. Sign 0 turns the nearest way at 60 deg/s
	 *  (what BackFollowStep does). Sign +1/-1 turns only that way at 60 deg/s, taking the long way round when that
	 *  is the only way left, so a camera pressed against a wall turns to the open side instead of stalling at 30 deg
	 *  on the character's face (QA26-C: QA saw the turn stop at 30 deg and stay there while the arm stayed squashed).
	 *  QA29-B: RateDegPerSec is the turn speed; Tick passes 170 while the arm is squashed so the pressed-in moment
	 *  passes quickly instead of lingering about a second close to the character's face. Default 60 keeps the old way. */
	static float BackTurnStep(float ViewYaw, float MoveYaw, float Sign, float DeltaSeconds, float RateDegPerSec = 60.f);
	/** QA30-A: Pure: which side the QA25-D back-around should open to. LeftFreeCm/RightFreeCm are the traced free
	 *  distances to the character's left and right; the wider side wins and an equal tie goes to +1. Sign +1 turns
	 *  the yaw in the increasing direction and the camera then passes to the character's left. */
	static float OpenSideSign(float LeftFreeCm, float RightFreeCm);
	/** Pure-ish: scales the move input; a gap over 0.15 s between calls starts a new ramp.
	 *  QA21-L: also remembers the stick angle (deg, front 0, right +90) so the camera follow judges by the pressed direction, not by velocity. */
	float NoteMoveInput(float NowSeconds, float StickAngleDegrees = 0.f);
	/** QA22-A: the yaw movement is computed from while the stick is held. Re-captured from ControlYaw when a new
	 *  press starts (gap over 0.15 s since the last input), the pressed direction moves more than 6 deg away from
	 *  the stick angle the basis was captured at (QA23-A), or the player just moved the view
	 *  (ViewIdleSeconds <= 0). Calling it while the stick stays put breaks the follow feedback loop: the camera
	 *  turns toward the fixed walk direction and stops there.
	 *  ORDER: call BEFORE NoteMoveInput — NoteMoveInput overwrites LastInputSeconds and LastStickAngle, which this reads. */
	float MoveBasis(float ControlYaw, float StickAngleDegrees, float NowSeconds);

	// Engine default: at lower values (900/1200) the character climbs a 40 cm block and
	// Golmok.Character.Locomotion fails with "40 cm block is not climbed" reversed. The weight
	// of stopping comes from Braking and BrakingFrictionFactor, not from Acceleration.
	static constexpr float Acceleration = 2048.f;
	static constexpr float Braking = 500.f;
	static constexpr float BrakingFrictionFactor = 0.3f;
	static constexpr float Friction = 8.f;
	static constexpr float TurnDegreesPerSecond = 420.f;
	/*  QA21-M: the camera follow turns at 25 deg/s, not 60 — at 60 deg/s holding W+D (stick at 45 deg)
	 *  walks a 1.7 m radius circle; at 25 deg/s the same input bends through a ~4 m radius arc. */
	static constexpr float FollowDegreesPerSecond = 25.f;
	static constexpr float ProbeCm = 170.f;

	float GetArmShare() const { return Share; }
	float GetShoulder() const { return Side; }
	FString Describe() const;

private:
	float Probe(const FVector& From, const FVector& Direction) const;

	float LastInputSeconds = -100.f, StartSeconds = -100.f;
	float LastStickAngle = 0.f; // QA21-L: the direction the player is pressing (deg from forward)
	float BasisYaw = 0.f; // QA22-A: the yaw movement is computed from while the stick is held (set by MoveBasis)
	float BasisStickAngle = 0.f; // QA23-A: the stick angle (deg) at the moment the basis was captured (set by MoveBasis)

	UPROPERTY(Transient)
	TObjectPtr<USpringArmComponent> Boom;
	UPROPERTY()
	TObjectPtr<UPointLightComponent> BodyLight; // QA26-E: a weak warm light at the body, on only at night outdoors
	float BaseArm = 320.f, AppliedArm = 320.f;
	FVector BaseOffset = FVector(0.f, 45.f, 2.f), AppliedOffset = FVector(0.f, 45.f, 2.f);
	float Share = 1.f, Side = 1.f, SideNow = 1.f, SideHold = 0.f, LeftCm = ProbeCm, RightCm = ProbeCm;
	float LastViewYaw = 0.f, ViewIdleSeconds = 0.f;
	float BackSeconds = 0.f; // QA25-D: seconds walked toward the camera with the view left alone
	bool bBackFollowing = false; // QA25-D: the slow turn-around is running
	float BackSign = 0.f; // QA26-C: forced turn direction (+1/-1) chosen after a 0.3 s squash, 0 = nearest way
	float SquashSeconds = 0.f; // QA26-C: seconds the arm has been squashed while the back-follow turn is running
	float SlideSeconds = 0.f; // QA25-E: seconds the body has been sliding along a wall
	bool bSlideFacing = false; // QA25-E: the body faces where it actually moves while sliding
};
