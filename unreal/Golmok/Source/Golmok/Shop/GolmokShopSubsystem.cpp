#include "Shop/GolmokShopSubsystem.h"

#include "Audio/GolmokAmbienceSubsystem.h"
#include "Camera/CameraComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Actor.h"
#include "GameFramework/Character.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/SpringArmComponent.h"
#include "Kismet/GameplayStatics.h"
#include "Sound/ReverbEffect.h"
#include "Golmok.h"
#include "Lighting/GolmokTimeOfDay.h"
#include "Stats/Stats.h"

// QA6-A, QA7-A, QA8-B. Named namespace: this file is part of the unity build.
namespace GolmokShopDetail
{
	constexpr float WallInsetCm = 25.f;
	constexpr float RoomHeightCm = 320.f;
	constexpr float InsideArmCm = 230.f;
	constexpr float InsideFov = 88.f;
	constexpr float HideBodyCm = 85.f;
	constexpr float ShowBodyCm = 110.f;
	constexpr float InsidePitchMaxDeg = 12.f; // QA16-B: looking up indoors drops the camera under the tables
	constexpr float OutsidePitchMaxDeg = 35.f; // the same limit GolmokCharacter sets when it is possessed
	const FVector InsideSocketOffset(0.0, 58.0, 36.0); // QA45-A: 28 kept the body in the middle of the screen
	constexpr float DoorOpenWithinCm = 260.f;
	constexpr float DoorOpenDeg = 85.f;
	constexpr float DoorDegPerSecond = 200.f;
	constexpr float ArmInterpSpeed = 5.f;
	constexpr float CheckSeconds = 0.1f;
} // namespace GolmokShopDetail

bool UGolmokShopSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	const UWorld* World = Cast<UWorld>(Outer);
	return IsValid(World) && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE);
}

bool UGolmokShopSubsystem::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

FBox UGolmokShopSubsystem::RoomFromFloor(const FBox& Floor)
{
	using namespace GolmokShopDetail;
	return FBox(FVector(Floor.Min.X + WallInsetCm, Floor.Min.Y + WallInsetCm, Floor.Max.Z - 20.0),
		FVector(Floor.Max.X - WallInsetCm, Floor.Max.Y - WallInsetCm, Floor.Max.Z + RoomHeightCm));
}

bool UGolmokShopSubsystem::IsInsideRoom(const FBox& InRoom, const FVector& Point)
{
	return InRoom.IsValid && InRoom.IsInsideOrOn(Point);
}

float UGolmokShopSubsystem::InsideArmLength(const float Outside)
{
	return FMath::Min(GolmokShopDetail::InsideArmCm, Outside);
}

bool UGolmokShopSubsystem::ShouldHideBody(const float CameraDistanceCm, const bool bCurrentlyHidden)
{
	using namespace GolmokShopDetail;
	return CameraDistanceCm < (bCurrentlyHidden ? ShowBodyCm : HideBodyCm);
}

bool UGolmokShopSubsystem::BlocksCamera(const FBox& Prop, const FVector& Camera, const FVector& Chest)
{
	if (!Prop.IsValid)
	{
		return false;
	}
	if (Prop.GetExtent().GetMax() > 150.0)
	{
		return false;
	}
	if (Prop.IsInsideOrOn(Chest))
	{
		return false;
	}
	return FMath::LineBoxIntersection(Prop.ExpandBy(10.0), Camera, Chest, Chest - Camera);
}

float UGolmokShopSubsystem::DoorTargetAngle(const float DistanceCm)
{
	using namespace GolmokShopDetail;
	return DistanceCm <= DoorOpenWithinCm ? DoorOpenDeg : 0.f;
}

FVector UGolmokShopSubsystem::DoorCentre(const FVector& Hinge, const float HalfWidthCm, const float AngleDeg)
{
	const float Radians = FMath::DegreesToRadians(AngleDeg);
	return Hinge + FVector(FMath::Cos(Radians) * HalfWidthCm, FMath::Sin(Radians) * HalfWidthCm, 0.0);
}

void UGolmokShopSubsystem::UpdateDoor(const APawn* Pawn, const float DeltaTime)
{
	using namespace GolmokShopDetail;
	AActor* DoorActor = Door.Get();
	if (!DoorActor)
	{
		return;
	}
	const float Target = DoorTargetAngle(FVector::Dist2D(Pawn->GetActorLocation(), DoorClosedCentre));
	const float Before = DoorAngle;
	DoorAngle = FMath::FInterpConstantTo(DoorAngle, Target, DeltaTime, DoorDegPerSecond);
	if (!FMath::IsNearlyEqual(Before, DoorAngle, 0.01f))
	{
		const FVector Hinge = DoorClosedCentre - FVector(DoorHalfWidth, 0.0, 0.0);
		DoorActor->SetActorLocationAndRotation(DoorCentre(Hinge, DoorHalfWidth, DoorAngle), FRotator(0.0, DoorAngle, 0.0));
		if ((Before <= 0.01f) != (DoorAngle <= 0.01f))
		{
			UE_LOG(LogGolmok, Log, TEXT("GolmokShop: door %s"), Before <= 0.01f ? TEXT("opening") : TEXT("closed"));
			if (UGolmokAmbienceSubsystem* Ambience = GetWorld()->GetSubsystem<UGolmokAmbienceSubsystem>())
			{
				Ambience->PlayOneShot(Before <= 0.01f ? TEXT("door_open") : TEXT("door_close"));
			}
		}
	}
}

void UGolmokShopSubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	static const FName FloorTag(TEXT("GolmokShopFloor"));
	static const FName DoorTag(TEXT("GolmokShopDoor"));
	for (TActorIterator<AActor> It(&InWorld); It; ++It)
	{
		if (It->ActorHasTag(DoorTag))
		{
			Door = *It;
			DoorClosedCentre = It->GetActorLocation();
			// QA17-B: the leaf has no collision, so the box must count non-colliding components too
			DoorHalfWidth = FMath::Max(10.f, static_cast<float>(It->GetComponentsBoundingBox(true).GetExtent().X));
			break;
		}
	}
	for (TActorIterator<AActor> It(&InWorld); It; ++It)
	{
		if (It->ActorHasTag(FloorTag))
		{
			Room = RoomFromFloor(It->GetComponentsBoundingBox());
			bHasRoom = true;
			UE_LOG(LogGolmok, Log, TEXT("GolmokShop: room %s"), *Room.ToString());
			break;
		}
	}
}

void UGolmokShopSubsystem::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);
	using namespace GolmokShopDetail;
	UWorld* World = GetWorld();
	if (!bHasRoom || !IsValid(World))
	{
		return;
	}
	APlayerController* PC = World->GetFirstPlayerController();
	APawn* Pawn = IsValid(PC) ? PC->GetPawn() : nullptr;
	if (!IsValid(Pawn))
	{
		return;
	}
	USpringArmComponent* Boom = Pawn->FindComponentByClass<USpringArmComponent>();
	UCameraComponent* Camera = Pawn->FindComponentByClass<UCameraComponent>();

	CheckAccum += DeltaTime;
	if (CheckAccum >= CheckSeconds)
	{
		CheckAccum = 0.f;
		const bool bNow = IsInsideRoom(Room, Pawn->GetActorLocation());
		if (bNow != bInside)
		{
			bInside = bNow;
			static const FName Source(TEXT("corner_shop"));
			if (AGolmokTimeOfDay* Tod = AGolmokTimeOfDay::Find(World))
			{
				if (bInside)
				{
					Tod->EnterInterior(Source);
				}
				else
				{
					Tod->ExitInterior(Source);
				}
			}
			if (bInside && Boom && OutsideArmLength <= 0.f)
			{
				OutsideArmLength = Boom->TargetArmLength;
				OutsideSocketOffset = Boom->SocketOffset;
				OutsideFov = Camera ? Camera->FieldOfView : 0.f;
			}
			// QA53-B: a small-room reverb while inside the shop.
			static const FName ReverbTag(TEXT("corner_shop"));
			if (bInside)
			{
				if (!ShopReverb)
				{
					ShopReverb = NewObject<UReverbEffect>(this);
					ShopReverb->DecayTime = 0.7f;
					ShopReverb->Density = 0.8f;
					ShopReverb->Diffusion = 0.9f;
					ShopReverb->Gain = 0.45f;
				}
				UGameplayStatics::ActivateReverbEffect(World, ShopReverb, ReverbTag, 1.f, 0.6f, 0.4f);
			}
			else
			{
				UGameplayStatics::DeactivateReverbEffect(World, ReverbTag);
			}
			UE_LOG(LogGolmok, Log, TEXT("GolmokShop: player %s"), bInside ? TEXT("inside") : TEXT("outside"));
		}
	}

	UpdateBody(PC, Pawn);
	UpdateOccluders(PC, Pawn);
	UpdateDoor(Pawn, DeltaTime);
	if (Boom && OutsideArmLength > 0.f)
	{
		const float Target = bInside ? InsideArmLength(OutsideArmLength) : OutsideArmLength;
		Boom->TargetArmLength = FMath::FInterpTo(Boom->TargetArmLength, Target, DeltaTime, ArmInterpSpeed);
		Boom->SocketOffset = FMath::VInterpTo(Boom->SocketOffset, bInside ? InsideSocketOffset : OutsideSocketOffset, DeltaTime, ArmInterpSpeed);
		if (Camera && OutsideFov > 0.f)
		{
			Camera->SetFieldOfView(FMath::FInterpTo(Camera->FieldOfView, bInside ? InsideFov : OutsideFov, DeltaTime, ArmInterpSpeed));
		}
		if (!bInside && FMath::IsNearlyEqual(Boom->TargetArmLength, Target, 1.f))
		{
			Boom->TargetArmLength = Target;
			Boom->SocketOffset = OutsideSocketOffset;
			if (Camera && OutsideFov > 0.f)
			{
				Camera->SetFieldOfView(OutsideFov);
			}
			OutsideArmLength = 0.f; // back outside at full length: the boom is the character's again
		}
	}
}

void UGolmokShopSubsystem::UpdateBody(APlayerController* PC, APawn* Pawn)
{
	// QA26-A: a wall right behind the player pushes the camera into the body: hide the body then, indoors and outdoors alike.
	const ACharacter* Character = Cast<ACharacter>(Pawn);
	USkeletalMeshComponent* Mesh = Character ? Character->GetMesh() : nullptr;
	if (!Mesh || !PC->PlayerCameraManager)
	{
		return;
	}
	const float Distance = FVector::Dist(PC->PlayerCameraManager->GetCameraLocation(), Pawn->GetActorLocation() + FVector(0.0, 0.0, 40.0));
	// QA17-B: the limit eases over, so a camera looking up does not snap when the player crosses the door
	const float PitchMax = bInside ? GolmokShopDetail::InsidePitchMaxDeg : GolmokShopDetail::OutsidePitchMaxDeg;
	PC->PlayerCameraManager->ViewPitchMax =
		FMath::FInterpTo(PC->PlayerCameraManager->ViewPitchMax, PitchMax, GetWorld() ? GetWorld()->GetDeltaSeconds() : 0.f, 4.f);
	const bool bHide = ShouldHideBody(Distance, bBodyHidden);
	if (bHide != bBodyHidden)
	{
		bBodyHidden = bHide;
		Mesh->SetVisibility(!bHide, true);
	}
}

void UGolmokShopSubsystem::UpdateOccluders(APlayerController* PC, const APawn* Pawn)
{
	// QA47-C: indoors a prop between the camera and the player (the fridge door in shot 19) filled the screen: hide it while it is in the way.
	if (!bInside)
	{
		for (const TWeakObjectPtr<UStaticMeshComponent>& Weak : HiddenProps)
		{
			if (UStaticMeshComponent* Comp = Weak.Get())
			{
				Comp->SetVisibility(true);
			}
		}
		HiddenProps.Reset();
		RoomProps.Reset();
		bPropsScanned = false;
		return;
	}
	if (!bPropsScanned && GetWorld())
	{
		// QA48-A: once per visit, also when the room holds no props
		bPropsScanned = true;
		for (TActorIterator<AActor> It(GetWorld()); It; ++It)
		{
			if (*It == Pawn)
			{
				continue;
			}
			TInlineComponentArray<UStaticMeshComponent*> Comps(*It);
			for (UStaticMeshComponent* Comp : Comps)
			{
				if (Room.IsInsideOrOn(Comp->Bounds.Origin) && Comp->Bounds.BoxExtent.GetMax() <= 150.0)
				{
					RoomProps.Add(Comp);
				}
			}
		}
	}
	if (!PC->PlayerCameraManager)
	{
		return;
	}
	const FVector Camera = PC->PlayerCameraManager->GetCameraLocation();
	const FVector Chest = Pawn->GetActorLocation() + FVector(0.0, 0.0, 40.0);
	for (const TWeakObjectPtr<UStaticMeshComponent>& Weak : RoomProps)
	{
		UStaticMeshComponent* Comp = Weak.Get();
		if (!Comp)
		{
			continue;
		}
		const bool bBlock = BlocksCamera(Comp->Bounds.GetBox(), Camera, Chest);
		const bool bHidden = HiddenProps.Contains(Weak);
		if (bBlock && !bHidden)
		{
			Comp->SetVisibility(false);
			HiddenProps.Add(Weak);
		}
		else if (!bBlock && bHidden)
		{
			Comp->SetVisibility(true);
			HiddenProps.Remove(Weak);
		}
	}
}

TStatId UGolmokShopSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UGolmokShopSubsystem, STATGROUP_Tickables);
}
