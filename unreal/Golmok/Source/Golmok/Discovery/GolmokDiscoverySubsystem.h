#pragma once
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "GolmokDiscoverySubsystem.generated.h"

class SWidget;
class UGameViewportClient;
class AActor;

/**
 * QA2-E: one walk-up "discovery spot" loaded from Config/Golmok/discoveries.json.
 * Plain struct (not USTRUCT): never referenced from blueprint/config.
 */
struct FGolmokDiscoverySpot
{
	FString Id;
	FString Name;
	/** QA3-E: one-line flavour text shown as the toast's second line. */
	FString Desc;
	FVector2D Pos = FVector2D::ZeroVector;
	bool bFound = false;
	/** QA3-E: floor marker disc (grey once found). */
	TWeakObjectPtr<AActor> Marker;
	/** QA3-E: warm point light above an unfound marker; destroyed on discovery. */
	TWeakObjectPtr<AActor> MarkerLight;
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

	/** QA3-E: strength (candelas) of the light above an unfound marker (marker_light_cd). */
	float MarkerLightCd = 3.0f;

	int32 GetFoundCount() const;
	int32 GetTotalCount() const;
	/** One-line console report: "discovery: 3/10 found: alley_gate first_bend ..." */
	FString Describe() const;
	/** Mark every spot unfound again and rewrite the saved file. */
	void ResetFound();
	/** QA17-C: for the map. True once the spot with this id has been found. */
	bool IsSpotFound(const FString& Id) const
	{
		for (const FGolmokDiscoverySpot& Spot : Spots)
		{
			if (Spot.Id == Id)
			{
				return Spot.bFound;
			}
		}
		return false;
	}

private:
	/** Read Config/Golmok/discoveries.json; missing/bad file leaves Spots empty. */
	void LoadSpots();
	/** Read Saved/Golmok/discoveries_found.json (never under automation). */
	void LoadSavedState();
	/** Rewrite Saved/Golmok/discoveries_found.json as {"found": ["id", ...]} (never under automation). */
	void SaveFoundState() const;
	void ShowToast(const FString& Line1, const FString& Line2, float Seconds);
	/** Build the HUD widget once the viewport exists. No widget when Spots is empty. */
	void EnsureWidget();
	/**
	 * QA3-E: place one floor disc per spot (line trace from Z=50000 down; a spot with no
	 * floor hit is skipped) plus a warm point light above every unfound one. No-op under
	 * automation. Called at world begin play and again after ResetFound.
	 */
	void SpawnMarkers();
	/** QA3-E: destroy every spawned marker/light and clear the weak pointers. */
	void DestroyMarkers();

	TArray<FGolmokDiscoverySpot> Spots;
	float RadiusCm = 700.f;
	float ToastSeconds = 4.f;
	float ToastRemaining = 0.f;
	/** QA3-E: full toast duration, so the fade lambda can compute both ramps. */
	float ToastTotal = 0.f;
	/** QA3-E: toast line 1 ("새 발견 · <이름>") and line 2 (desc). */
	FString ToastLine1;
	FString ToastLine2;
	/** QA4-C: "다음 ↗ <이름> 42 m" for the first unfound spot; empty when all are found. */
	FString GuideLine;
	/** Spot/proximity check runs only every 0.25 s of accumulated tick time. */
	float CheckAccum = 0.f;

	TSharedPtr<SWidget> HudWidget;
	TWeakObjectPtr<UGameViewportClient> ViewportWeak;
};
