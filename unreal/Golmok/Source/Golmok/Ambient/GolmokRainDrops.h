#pragma once
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "GolmokRainDrops.generated.h"

class AActor;
class AGolmokTimeOfDay;
class UInstancedStaticMeshComponent;
class UMaterialInstanceDynamic;

/**
 * QA19: rain you can see in the street. Thin streaks fall around the camera and rings open where they land.
 * Both are instanced meshes whose materials (golmok/rain_drops.py) do all the moving: every instance keeps a place
 * in the world and wraps round the camera, so walking through the rain does not drag it along. How many show
 * follows RainIntensity of MPC_GolmokWeather inside the materials; this class only keeps the box at the camera,
 * tells the materials where the ground is, and hides the rain indoors.
 * Nothing is spawned when the two materials are missing (run golmok.rain_drops.ensure() in the editor).
 */
UCLASS()
class GOLMOK_API UGolmokRainDropsSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;

	static constexpr int32 Streaks = 2600;
	static constexpr int32 Rings = 700;
	/** The side of the square the rain wraps in, cm (the same number is in the materials). */
	static constexpr float BoxCm = 2000.f;

	/** Pure: the three numbers an instance carries (place in the box 0..1, 0..1, and when in its cycle it starts 0..1). */
	static FVector InstanceData(int32 Index, int32 Count);
	/** Pure: rain is drawn when there is some and the player is outdoors. */
	static bool ShouldShow(float RainIntensity, bool bInterior);

	bool IsReady() const { return Box != nullptr; }
	bool IsShown() const { return bShown; }
	FString Describe() const;

private:
	UInstancedStaticMeshComponent* AddLayer(const TCHAR* Name, const TCHAR* MeshPath, const TCHAR* MaterialPath, int32 Count, const FVector& Scale,
		TObjectPtr<UMaterialInstanceDynamic>& OutMid);

	UPROPERTY(Transient)
	TObjectPtr<AActor> Box;
	UPROPERTY(Transient)
	TObjectPtr<UInstancedStaticMeshComponent> StreakMesh;
	UPROPERTY(Transient)
	TObjectPtr<UInstancedStaticMeshComponent> RingMesh;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> StreakMid;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> RingMid;
	TWeakObjectPtr<AGolmokTimeOfDay> Lighting;
	float GroundZ = 0.f, GroundAccum = 1.f;
	bool bShown = false;
	FString Missing;
};
