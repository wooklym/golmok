#include "Shop/GolmokShopSubsystem.h"

#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Actor.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/SpringArmComponent.h"
#include "Golmok.h"
#include "Lighting/GolmokTimeOfDay.h"
#include "Stats/Stats.h"

// QA6-A. Named namespace: this file is part of the unity build.
namespace GolmokShopDetail
{
	constexpr float WallInsetCm = 25.f;
	constexpr float RoomHeightCm = 320.f;
	constexpr float InsideArmCm = 170.f;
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

void UGolmokShopSubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	static const FName FloorTag(TEXT("GolmokShopFloor"));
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
			}
			UE_LOG(LogGolmok, Log, TEXT("GolmokShop: player %s"), bInside ? TEXT("inside") : TEXT("outside"));
		}
	}

	if (Boom && OutsideArmLength > 0.f)
	{
		const float Target = bInside ? FMath::Min(InsideArmCm, OutsideArmLength) : OutsideArmLength;
		Boom->TargetArmLength = FMath::FInterpTo(Boom->TargetArmLength, Target, DeltaTime, ArmInterpSpeed);
		if (!bInside && FMath::IsNearlyEqual(Boom->TargetArmLength, Target, 1.f))
		{
			Boom->TargetArmLength = Target;
			OutsideArmLength = 0.f; // back outside at full length: the boom is the character's again
		}
	}
}

TStatId UGolmokShopSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UGolmokShopSubsystem, STATGROUP_Tickables);
}
