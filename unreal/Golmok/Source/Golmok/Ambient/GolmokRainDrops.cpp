#include "Ambient/GolmokRainDrops.h"

#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/Actor.h"
#include "GameFramework/PlayerController.h"
#include "Golmok.h"
#include "Lighting/GolmokTimeOfDay.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Weather/GolmokWeatherSubsystem.h"

bool UGolmokRainDropsSubsystem::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

TStatId UGolmokRainDropsSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UGolmokRainDropsSubsystem, STATGROUP_Tickables);
}

FVector UGolmokRainDropsSubsystem::InstanceData(int32 Index, int32 Count)
{
	// A low-discrepancy pattern: even over the square at any count, and the same every run.
	const double A = FMath::Frac(0.5 + 0.7548776662466927 * Index);
	const double B = FMath::Frac(0.5 + 0.5698402909980532 * Index);
	const double C = FMath::Frac(0.6180339887498949 * Index + (Count > 0 ? 0.5 / Count : 0.0));
	return FVector(A, B, C);
}

bool UGolmokRainDropsSubsystem::ShouldShow(float RainIntensity, bool bInterior)
{
	return RainIntensity > 0.01f && !bInterior;
}

UInstancedStaticMeshComponent* UGolmokRainDropsSubsystem::AddLayer(const TCHAR* Name, const TCHAR* MeshPath, const TCHAR* MaterialPath, int32 Count,
	const FVector& Scale, TObjectPtr<UMaterialInstanceDynamic>& OutMid)
{
	UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, MeshPath);
	UMaterialInterface* Material = LoadObject<UMaterialInterface>(nullptr, MaterialPath, nullptr, LOAD_NoWarn);
	if (!Mesh || !Material)
	{
		Missing = FString::Printf(TEXT("%s missing"), Material ? MeshPath : MaterialPath);
		return nullptr;
	}
	UInstancedStaticMeshComponent* Layer = NewObject<UInstancedStaticMeshComponent>(Box, Name);
	Layer->SetStaticMesh(Mesh);
	Layer->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Layer->SetCastShadow(false);
	Layer->bAffectDistanceFieldLighting = false;
	Layer->bAffectDynamicIndirectLighting = false;
	Layer->SetNumCustomDataFloats(3);
	Layer->SetMobility(EComponentMobility::Movable);
	Layer->SetBoundsScale(2.f);
	OutMid = UMaterialInstanceDynamic::Create(Material, Layer);
	Layer->SetMaterial(0, OutMid);
	Layer->SetupAttachment(Box->GetRootComponent());
	Layer->RegisterComponent();
	TArray<FTransform> Transforms;
	Transforms.Reserve(Count);
	for (int32 Index = 0; Index < Count; ++Index)
	{
		const FVector Data = InstanceData(Index, Count);
		// The spread only gives the component bounds that reach round the camera; the materials place each instance.
		Transforms.Emplace(FRotator::ZeroRotator, FVector((Data.X - 0.5) * BoxCm, (Data.Y - 0.5) * BoxCm, (Data.Z - 0.5) * 600.0), Scale);
	}
	Layer->AddInstances(Transforms, false, false, false);
	for (int32 Index = 0; Index < Count; ++Index)
	{
		const FVector Data = InstanceData(Index, Count);
		Layer->SetCustomData(Index, {static_cast<float>(Data.X), static_cast<float>(Data.Y), static_cast<float>(Data.Z)}, Index == Count - 1);
	}
	return Layer;
}

void UGolmokRainDropsSubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	FActorSpawnParameters Params;
	Params.ObjectFlags |= RF_Transient;
	Box = InWorld.SpawnActor<AActor>(AActor::StaticClass(), FTransform::Identity, Params);
	if (!Box)
	{
		return;
	}
	USceneComponent* Root = NewObject<USceneComponent>(Box, TEXT("Root"));
	Root->SetMobility(EComponentMobility::Movable);
	Box->SetRootComponent(Root);
	Root->RegisterComponent();
	StreakMesh = AddLayer(TEXT("Streaks"), TEXT("/Engine/BasicShapes/Cube.Cube"), TEXT("/Game/Golmok/Weather/M_GolmokRainDrop.M_GolmokRainDrop"),
		Streaks, FVector(0.006, 0.006, 0.42), StreakMid);
	RingMesh = AddLayer(TEXT("Rings"), TEXT("/Engine/BasicShapes/Plane.Plane"), TEXT("/Game/Golmok/Weather/M_GolmokRainSplash.M_GolmokRainSplash"),
		Rings, FVector(0.16, 0.16, 1.0), RingMid);
	if (!StreakMesh || !RingMesh)
	{
		UE_LOG(LogGolmok, Log, TEXT("rain drops: %s (golmok.rain_drops.ensure() makes it)"), *Missing);
		Box->Destroy();
		Box = nullptr;
		StreakMesh = nullptr;
		RingMesh = nullptr;
		return;
	}
	Box->SetActorHiddenInGame(true);
}

void UGolmokRainDropsSubsystem::Tick(float DeltaTime)
{
	UWorld* World = GetWorld();
	if (!Box || !World)
	{
		return;
	}
	const UGolmokWeatherSubsystem* Weather = World->GetSubsystem<UGolmokWeatherSubsystem>();
	if (!Lighting.IsValid())
	{
		Lighting = AGolmokTimeOfDay::Find(World);
	}
	const float Rain = Weather && Weather->IsEnabled() ? Weather->GetRainIntensity() : 0.f;
	const bool bShow = ShouldShow(Rain, Lighting.IsValid() && Lighting->IsInterior());
	if (bShow != bShown)
	{
		bShown = bShow;
		Box->SetActorHiddenInGame(!bShow);
	}
	if (!bShow)
	{
		return;
	}
	const APlayerController* PC = World->GetFirstPlayerController();
	if (!PC || !PC->PlayerCameraManager)
	{
		return;
	}
	const FVector Camera = PC->PlayerCameraManager->GetCameraLocation();
	GroundAccum += DeltaTime;
	if (GroundAccum >= 0.25f)
	{
		GroundAccum = 0.f;
		FHitResult Hit;
		const APawn* Pawn = PC->GetPawn();
		const FVector From = Pawn ? Pawn->GetActorLocation() : Camera;
		FCollisionQueryParams Params(SCENE_QUERY_STAT(GolmokRainGround), false, Pawn);
		if (World->LineTraceSingleByChannel(Hit, From, From - FVector(0.0, 0.0, 600.0), ECC_Visibility, Params))
		{
			GroundZ = static_cast<float>(Hit.ImpactPoint.Z);
		}
		StreakMid->SetScalarParameterValue(TEXT("GroundZ"), GroundZ);
		RingMid->SetScalarParameterValue(TEXT("GroundZ"), GroundZ);
	}
	Box->SetActorLocation(FVector(Camera.X, Camera.Y, GroundZ + 300.0));
}

FString UGolmokRainDropsSubsystem::Describe() const
{
	if (!Box)
	{
		return FString::Printf(TEXT("rain drops: off (%s)"), Missing.IsEmpty() ? TEXT("not started") : *Missing);
	}
	return FString::Printf(TEXT("rain drops: %s, %d streaks, %d rings, ground %.0f"), bShown ? TEXT("shown") : TEXT("hidden"), Streaks, Rings, GroundZ);
}
