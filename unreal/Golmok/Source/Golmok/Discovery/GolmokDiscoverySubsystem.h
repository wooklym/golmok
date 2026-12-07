#pragma once
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "GolmokDiscoverySubsystem.generated.h"

class SWidget;
class UGameViewportClient;

/**
 * QA2-E: one walk-up "discovery spot" loaded from Config/Golmok/discoveries.json.
 * Plain struct (not USTRUCT): never referenced from blueprint/config.
 */
struct FGolmokDiscoverySpot
{
	FString Id;
	FString Name;
	FVector2D Pos = FVector2D::ZeroVector;
	bool bFound = false;
};

/**
 * QA2-E: gives the player a reason to walk the alley. Within radius_cm of a spot the
 * spot is marked found: a toast with its name shows top-center for toast_seconds and a
 * "발견 n/10" counter stays visible top-right. Found ids persist to
 * Saved/Golmok/discoveries_found.json (skipped under automation).
 */
UCLASS()
class GOLMOK_API UGolmokDiscoverySubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Deinitialize() override;
	virtual void Tick(float DeltaTime) override;
	virtual bool IsTickableWhenPaused() const override { return false; }
	virtual TStatId GetStatId() const override;

	int32 GetFoundCount() const;
	int32 GetTotalCount() const;
	/** One-line console report: "discovery: 3/10 found: alley_gate first_bend ..." */
	FString Describe() const;
	/** Mark every spot unfound again and rewrite the saved file. */
	void ResetFound();

private:
	/** Read Config/Golmok/discoveries.json; missing/bad file leaves Spots empty. */
	void LoadSpots();
	/** Read Saved/Golmok/discoveries_found.json (never under automation). */
	void LoadSavedState();
	/** Rewrite Saved/Golmok/discoveries_found.json as {"found": ["id", ...]} (never under automation). */
	void SaveFoundState() const;
	void ShowToast(const FString& SpotName);
	/** Build the HUD widget once the viewport exists. No widget when Spots is empty. */
	void EnsureWidget();

	TArray<FGolmokDiscoverySpot> Spots;
	float RadiusCm = 700.f;
	float ToastSeconds = 4.f;
	float ToastRemaining = 0.f;
	FString ToastName;
	/** Spot/proximity check runs only every 0.25 s of accumulated tick time. */
	float CheckAccum = 0.f;

	TSharedPtr<SWidget> HudWidget;
	TWeakObjectPtr<UGameViewportClient> ViewportWeak;
};
