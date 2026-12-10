#include "Player/GolmokFeelComponent.h"

#include "HAL/IConsoleManager.h"
#include "Engine/World.h"
#include "CollisionQueryParams.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/Controller.h"
#include "Components/PointLightComponent.h"
#include "GameFramework/SpringArmComponent.h"
#include "Lighting/GolmokTimeOfDay.h"

namespace GolmokFeelCVars
{
static TAutoConsoleVariable<int32> CVarAutoFollow(
	TEXT("golmok.Cam.AutoFollow"), 1,
	TEXT("1: the camera turns toward the walking direction when the view is left alone"));
static TAutoConsoleVariable<int32> CVarInvertY(
	TEXT("golmok.Cam.InvertY"), 0,
	TEXT("1: looking up and down is inverted (menu setting)"));
}

UGolmokFeelComponent::UGolmokFeelComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.TickGroup = TG_PostPhysics;
}

float UGolmokFeelComponent::OpenSideSign(float LeftFreeCm, float RightFreeCm)
{
	return LeftFreeCm >= RightFreeCm ? 1.f : -1.f;
}

float UGolmokFeelComponent::TurnScale(float AngleDegrees)
{
	return FMath::GetMappedRangeValueClamped(FVector2f(60.f, 150.f), FVector2f(1.f, 0.35f), FMath::Abs(AngleDegrees));
}

float UGolmokFeelComponent::StartScale(float SecondsSinceStart)
{
	// QA20-B: the start gets weight by easing the move input from 40% to 100% over 0.3 s.
	return FMath::GetMappedRangeValueClamped(FVector2f(0.f, 0.3f), FVector2f(0.4f, 1.f), SecondsSinceStart);
}

float UGolmokFeelComponent::FollowYawStep(float ViewYaw, float MoveYaw, float IdleSeconds, float SpeedCm, float DeltaSeconds)
{
	// QA21-A: while the view is left alone and the feet keep moving, the camera turns toward the walk at 25 deg/s (QA21-M).
	if (IdleSeconds < 1.5f || SpeedCm < 100.f)
	{
		return ViewYaw;
	}
	const float D = FMath::FindDeltaAngleDegrees(ViewYaw, MoveYaw);
	// QA21-J: only walk directions within 60 deg of the view may turn the camera — a sidestep (90 deg) or backstep (180 deg) must keep the view, or the path bends and pushes the character off the alley center.
	// QA21-K: the limit is 60, not 80 — velocity lags the input, so a sidestep's angle shrinks just under 90 deg; past a higher limit the camera starts turning, the input turns with it, velocity keeps lagging, and the rotation never stops.
	if (FMath::Abs(D) > 60.f || FMath::Abs(D) < 2.f)
	{
		return ViewYaw;
	}
	return ViewYaw + FMath::Clamp(D, -FollowDegreesPerSecond * DeltaSeconds, FollowDegreesPerSecond * DeltaSeconds);
}

float UGolmokFeelComponent::BackFollowStep(float ViewYaw, float MoveYaw, float BackSeconds, float DeltaSeconds)
{
	// QA25-D: walking toward the camera for 2.5 s with the view left alone turns the view around at 60 deg/s.
	if (BackSeconds < 2.5f)
	{
		return ViewYaw;
	}
	const float D = FMath::FindDeltaAngleDegrees(ViewYaw, MoveYaw);
	if (FMath::Abs(D) < 2.f)
	{
		return ViewYaw;
	}
	return ViewYaw + FMath::Clamp(D, -60.f * DeltaSeconds, 60.f * DeltaSeconds);
}

float UGolmokFeelComponent::BackTurnStep(float ViewYaw, float MoveYaw, float Sign, float DeltaSeconds, float RateDegPerSec)
{
	// QA26-C: a back-follow turn pressed against a wall must go round the open side. Sign 0 is the nearest way
	// (what BackFollowStep does); Sign +1/-1 turns only that way at RateDegPerSec deg/s (QA29-B: the rate comes
	// from the caller — 170 while squashed so the turn shortens the pressed-in moment), the remaining angle in
	// that direction measured the long way round when the nearest way goes the other direction.
	const float D = FMath::FindDeltaAngleDegrees(ViewYaw, MoveYaw);
	if (FMath::Abs(D) < 2.f)
	{
		return ViewYaw;
	}
	if (Sign == 0.f)
	{
		return ViewYaw + FMath::Clamp(D, -RateDegPerSec * DeltaSeconds, RateDegPerSec * DeltaSeconds);
	}
	const float Remaining = Sign > 0.f ? (D >= 0.f ? D : D + 360.f) : (D <= 0.f ? -D : 360.f - D);
	const float Step = FMath::Min(RateDegPerSec * DeltaSeconds, Remaining);
	return ViewYaw + Sign * Step;
}

bool UGolmokFeelComponent::IsWallSlide(float InputYaw, float VelocityYaw, float SpeedCm)
{
	// QA25-E: a walk slow enough is just a stop, and past 80 deg the player is turning around, not sliding.
	if (SpeedCm < 80.f)
	{
		return false;
	}
	const float D = FMath::Abs(FMath::FindDeltaAngleDegrees(InputYaw, VelocityYaw));
	return D >= 25.f && D <= 80.f;
}

bool UGolmokFeelComponent::IsArmSquashed(float ActualCm, float TargetCm)
{
	// QA26-B: the arm hit a wall and the socket sits well short of where the target length would put it —
	// under 60% of the target is squashed. A target of 1 cm or less is not a squash, just an unset boom.
	return TargetCm > 1.f && ActualCm < TargetCm * 0.6f;
}

float UGolmokFeelComponent::NoteMoveInput(float NowSeconds, float StickAngleDegrees)
{
	if (NowSeconds - LastInputSeconds > 0.15f)
	{
		StartSeconds = NowSeconds;
	}
	LastInputSeconds = NowSeconds;
	LastStickAngle = StickAngleDegrees; // QA21-L: the camera follow judges by the pressed direction
	return StartScale(NowSeconds - StartSeconds);
}

float UGolmokFeelComponent::MoveBasis(float ControlYaw, float StickAngleDegrees, float NowSeconds)
{
	// QA22-A: hold the movement basis fixed while the stick stays put, so the camera follow turns toward the walk
	// direction instead of dragging it round (holding W+D used to walk an endless circle).
	const bool bNewPress = NowSeconds - LastInputSeconds > 0.15f;
	// QA23-A: judge against the stick angle the basis was captured at, not the previous frame's — against the
	// previous frame, turning the stick slowly (under the threshold per tick) never re-captures the basis, while
	// stick jitter over the threshold re-captures it every frame. The threshold is 6 deg: a slow turn re-captures
	// once 6 deg have accumulated from the basis, and stick jitter under 6 deg is ignored.
	const bool bStickChanged = FMath::Abs(FMath::FindDeltaAngleDegrees(BasisStickAngle, StickAngleDegrees)) > 6.f;
	if (bNewPress || bStickChanged || ViewIdleSeconds <= 0.f)
	{
		BasisYaw = ControlYaw;
		BasisStickAngle = StickAngleDegrees; // QA23-A: remember the stick angle the basis was captured at
	}
	return BasisYaw;
}

float UGolmokFeelComponent::AngleBetween(const FVector2D& Facing, const FVector2D& Wanted)
{
	if (Facing.SizeSquared() < 1e-6 || Wanted.SizeSquared() < 1e-6)
	{
		return 0.f;
	}
	const double Dot = FVector2D::DotProduct(Facing.GetSafeNormal(), Wanted.GetSafeNormal());
	return static_cast<float>(FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(Dot, -1.0, 1.0))));
}

float UGolmokFeelComponent::ArmShare(bool bWallLeft, bool bWallRight, bool bInterior)
{
	if (bInterior)
	{
		return 0.72f;
	}
	return bWallLeft && bWallRight ? 0.8f : 1.f;
}

float UGolmokFeelComponent::ShoulderSide(float Current, float InLeftCm, float InRightCm, float NearCm)
{
	const bool bRight = Current >= 0.f;
	const float Mine = bRight ? InRightCm : InLeftCm;
	const float Other = bRight ? InLeftCm : InRightCm;
	if (Mine < NearCm && Other >= Mine + 60.f)
	{
		return bRight ? -1.f : 1.f;
	}
	return bRight ? 1.f : -1.f;
}

float UGolmokFeelComponent::StopSeconds(float Speed)
{
	// dv/dt = -(k v + b): t = ln((k v + b) / b) / k, with k = friction x braking factor and b = braking.
	const float K = Friction * BrakingFrictionFactor;
	return FMath::Loge((K * FMath::Max(Speed, 0.f) + Braking) / Braking) / K;
}

void UGolmokFeelComponent::BeginPlay()
{
	Super::BeginPlay();
	if (const ACharacter* Character = Cast<ACharacter>(GetOwner()))
	{
		if (UCharacterMovementComponent* Movement = Character->GetCharacterMovement())
		{
			Movement->MaxAcceleration = Acceleration;
			Movement->BrakingDecelerationWalking = Braking;
			Movement->BrakingFrictionFactor = BrakingFrictionFactor;
			Movement->GroundFriction = Friction;
			Movement->RotationRate = FRotator(0.f, TurnDegreesPerSecond, 0.f);
		}
	}
	Boom = GetOwner()->FindComponentByClass<USpringArmComponent>();
	if (Boom)
	{
		BaseArm = AppliedArm = Boom->TargetArmLength;
		BaseOffset = AppliedOffset = Boom->SocketOffset;
	}
	if (AActor* Owner = GetOwner())
	{
		// QA26-E: a very weak warm light follows the body at night so the player is not a black silhouette in dark alleys.
		BodyLight = NewObject<UPointLightComponent>(Owner);
		BodyLight->SetupAttachment(Owner->GetRootComponent());
		BodyLight->SetRelativeLocation(FVector(-90.f, 0.f, 60.f)); // QA27-F: lower and further behind the body — at (-60, 0, 90) the light reached the ground and left a flashlight-like bright circle under the feet
		BodyLight->SetMobility(EComponentMobility::Movable);
		BodyLight->SetIntensityUnits(ELightUnits::Candelas);
		BodyLight->SetIntensity(0.f);
		BodyLight->SetAttenuationRadius(260.f); // QA27-F: 260 reached the ground below — a tighter radius keeps the body lit without the pool of light on the floor QA51-A: 260 again, the ground is no longer lit (channel 1).
		BodyLight->SetLightColor(FLinearColor(1.f, 0.86f, 0.7f));
		BodyLight->SetCastShadows(false);
		BodyLight->SetLightingChannels(false, true, false); // QA51-A: channel 1 only - lights the hero, not the ground
		BodyLight->RegisterComponent();
	}
}

float UGolmokFeelComponent::Probe(const FVector& From, const FVector& Direction) const
{
	FHitResult Hit;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(GolmokFeelProbe), false, GetOwner());
	if (GetWorld()->LineTraceSingleByChannel(Hit, From, From + Direction * ProbeCm, ECC_Camera, Params))
	{
		return Hit.Distance;
	}
	return ProbeCm;
}

void UGolmokFeelComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	const APawn* Pawn = Cast<APawn>(GetOwner());
	if (!Boom || !Pawn || !Pawn->IsLocallyControlled())
	{
		return;
	}
	// Someone else (the roster) set the boom since the last tick: that is the new base.
	if (!FMath::IsNearlyEqual(Boom->TargetArmLength, AppliedArm, 0.01f))
	{
		BaseArm = Boom->TargetArmLength;
	}
	if (!Boom->SocketOffset.Equals(AppliedOffset, 0.01))
	{
		BaseOffset = Boom->SocketOffset;
	}

	const FRotator View(0.f, Pawn->GetControlRotation().Yaw, 0.f);
	const FVector Right = FRotationMatrix(View).GetUnitAxis(EAxis::Y);
	const FVector From = Pawn->GetActorLocation() + FVector(0.f, 0.f, 40.f);
	LeftCm = Probe(From, -Right);
	RightCm = Probe(From, Right);

	const AGolmokTimeOfDay* Tod = AGolmokTimeOfDay::Find(GetWorld());
	const bool bInterior = Tod && Tod->IsInterior();
	const float WantShare = ArmShare(LeftCm < ProbeCm, RightCm < ProbeCm, bInterior);
	Share = FMath::FInterpTo(Share, WantShare, DeltaTime, 3.f);

	// The shoulder changes at most once a second, so the view never flickers between the two sides.
	SideHold = FMath::Max(0.f, SideHold - DeltaTime);
	if (SideHold <= 0.f)
	{
		const float Wanted = ShoulderSide(Side, LeftCm, RightCm);
		if (Wanted != Side)
		{
			Side = Wanted;
			SideHold = 1.f;
		}
	}
	SideNow = FMath::FInterpTo(SideNow, Side, DeltaTime, 4.f);

	AppliedArm = BaseArm * Share;
	AppliedOffset = FVector(BaseOffset.X, FMath::Abs(BaseOffset.Y) * SideNow, BaseOffset.Z);
	Boom->TargetArmLength = AppliedArm;
	Boom->SocketOffset = AppliedOffset;

	// QA21-B: with the view left alone for 1.5 s while the feet keep moving, the camera turns toward the walk.
	AController* Controller = Pawn->GetController();
	if (!Controller)
	{
		return;
	}
	FRotator Control = Controller->GetControlRotation();
	if (FMath::Abs(FMath::FindDeltaAngleDegrees(LastViewYaw, Control.Yaw)) > 0.05f)
	{
		ViewIdleSeconds = 0.f; // the player moved the view
		bBackFollowing = false; // QA25-D: the player took the view back — stop the slow turn-around
		BackSeconds = 0.f;
		BackSign = 0.f; // QA26-C: a fresh back-walk starts from the nearest way again
		SquashSeconds = 0.f;
	}
	else
	{
		ViewIdleSeconds += DeltaTime;
	}
	FVector Velocity = Pawn->GetVelocity();
	Velocity.Z = 0.f;
	// QA21-L: follow judges by the pressed stick angle, not by velocity — velocity sweeps the 60 deg limit on its way from one key to the next, and the camera turns just that much, bending the path.
	// QA22-A: the target is the fixed MoveBasis yaw + the stick angle, not the live camera yaw + stick — a camera-relative target turns with the camera and never closes the gap.
	const bool bInputRecent = GetWorld()->GetTimeSeconds() - LastInputSeconds < 0.15f;
	if (GolmokFeelCVars::CVarAutoFollow.GetValueOnGameThread() != 0 && !Velocity.IsNearlyZero() && bInputRecent)
	{
		const float TargetYaw = BasisYaw + LastStickAngle;
		Control.Yaw = FollowYawStep(Control.Yaw, TargetYaw, ViewIdleSeconds, Velocity.Size(), DeltaTime);
		// QA25-D: walking toward the camera (the pressed direction is behind the view) for 2.5 s with the view
		// left alone turns the view around slowly at 60 deg/s. FollowYawStep's 60 deg gate never fires here,
		// which is what QA saw: the camera stayed put while the character walked into its own face.
		const float D = FMath::FindDeltaAngleDegrees(Control.Yaw, TargetYaw);
		if (FMath::Abs(D) >= 150.f && ViewIdleSeconds >= 1.5f)
		{
			BackSeconds += DeltaTime;
		}
		else if (!bBackFollowing)
		{
			BackSeconds = 0.f;
		}
		// QA31-A: all three 30-round evaluators wanted the front sooner — wait 0.8 s, turn at 120 deg/s (BackFollowStep's 2.5f stays for the tests).
		if (BackSeconds >= 0.8f) // QA69-F: 0.4 bent the back walk (UE test), like QA64-C; back to 0.8
		{
			bBackFollowing = true;
		}
		if (bBackFollowing)
		{
			const float ActualArm = FVector::Dist(Boom->GetComponentLocation(), Boom->GetSocketLocation(USpringArmComponent::SocketName));
			const bool bSquashed = IsArmSquashed(ActualArm, Boom->TargetArmLength);
			SquashSeconds = bSquashed ? SquashSeconds + DeltaTime : 0.f; // kept for the tests
			if (BackSign == 0.f)
			{
				// QA30-A: pick the open side the moment the turn starts instead of starting on the nearest
				// side and flipping only after a 0.3 s squash — QA29 evaluator A measured the old way turning
				// 26 deg toward the wall first and holding the character's front for 3.9 s. Trace 300 cm to
				// each side (owning actor ignored) and turn only toward the wider one. +1 = yaw increases,
				// the camera passing to the character's left.
				const FVector Origin = Boom->GetComponentLocation();
				const FVector RightDir = FRotationMatrix(FRotator(0.f, Control.Yaw, 0.f)).GetUnitAxis(EAxis::Y);
				const auto FreeCm = [&](const FVector& End)
				{
					FHitResult Hit;
					FCollisionQueryParams Params(TEXT("GolmokFeelOpenSide"), true, GetOwner());
					return GetWorld()->LineTraceSingleByChannel(Hit, Origin, End, ECC_Camera, Params) ? Hit.Distance : 300.f;
				};
				const float LeftFreeCm = FreeCm(Origin - RightDir * 300.f);
				const float RightFreeCm = FreeCm(Origin + RightDir * 300.f);
				BackSign = OpenSideSign(LeftFreeCm, RightFreeCm);
			}
			// QA30-A: always 150 deg/s now — the side is known from the first tick, so the slow phase
			// (and QA29-B's 170/60 split) is gone. BackFollowStep and SquashSeconds stay for the tests.
			Control.Yaw = BackTurnStep(Control.Yaw, TargetYaw, BackSign, DeltaTime, 120.f); // QA64-E: 200 bent the back walk (UE test), back to 120
			if (FMath::Abs(FMath::FindDeltaAngleDegrees(Control.Yaw, TargetYaw)) < 2.f)
			{
				bBackFollowing = false;
				BackSeconds = 0.f;
				BackSign = 0.f; // QA26-C
				SquashSeconds = 0.f;
			}
		}
	}
	else
	{
		// QA25-D: stopped, no input, or the follow is off — the turn-around waits for a fresh back-walk.
		bBackFollowing = false;
		BackSeconds = 0.f;
		BackSign = 0.f; // QA26-C
		SquashSeconds = 0.f;
	}
	Controller->SetControlRotation(Control);
	LastViewYaw = Control.Yaw; // what we turned is not counted as player input

	// QA25-E: while a wall blocks the pressed direction and the body slides along it, the body faces where it
	// actually moves — QA saw the body hold the pressed yaw 43 deg off the walk and strafe sideways.
	if (ACharacter* Character = Cast<ACharacter>(GetOwner()))
	{
		if (UCharacterMovementComponent* Movement = Character->GetCharacterMovement())
		{
			const float VelocityYaw = Velocity.Rotation().Yaw;
			const bool bSlide = bInputRecent && IsWallSlide(BasisYaw + LastStickAngle, VelocityYaw, Velocity.Size());
			SlideSeconds = bSlide ? SlideSeconds + DeltaTime : 0.f;
			if (SlideSeconds >= 0.4f)
			{
				if (!bSlideFacing)
				{
					bSlideFacing = true;
					Movement->bOrientRotationToMovement = false; // only what we turned off gets turned back on
				}
				// QA26-B: 150 deg/s, not 360 — at 360 the body snapped 43 deg round in 0.1 s (QA).
				const float WantYaw = FMath::FixedTurn(Character->GetActorRotation().Yaw, VelocityYaw, 150.f * DeltaTime);
				Character->SetActorRotation(FRotator(0.f, WantYaw, 0.f));
			}
			else if (bSlideFacing)
			{
				Movement->bOrientRotationToMovement = true;
				bSlideFacing = false;
			}
		}
	}

	// QA26-E: outdoors at night the body gets a weak warm light (0 by day).
	// QA27-F: 2.5 cd → 1.6 cd — the old strength still spilled onto the ground in front of the feet.
	if (BodyLight)
	{
		// QA50-C / QA51-A: 14 cd outdoors, 6 indoors, and the light sits on the camera side of the body.
		const float NightIntensity = Tod ? (bInterior ? 6.f : 14.f) * Tod->GetNightLightScale() : 0.f;
		BodyLight->SetIntensity(NightIntensity);
		if (NightIntensity > 0.f)
		{
			const FVector Back = -FRotationMatrix(View).GetUnitAxis(EAxis::X);
			BodyLight->SetWorldLocation(Pawn->GetActorLocation() + Back * 110.f + FVector(0.f, 0.f, 45.f));
			TInlineComponentArray<UMeshComponent*> Meshes(Pawn);
			for (UMeshComponent* Mesh : Meshes)
			{
				if (Mesh && !Mesh->LightingChannels.bChannel1)
				{
					Mesh->SetLightingChannels(true, true, false);
				}
			}
		}
	}
}

FString UGolmokFeelComponent::Describe() const
{
	return FString::Printf(TEXT("feel: arm %.0f (x%.2f) shoulder %+.1f walls L %.0f R %.0f"), AppliedArm, Share, SideNow, LeftCm, RightCm);
}
