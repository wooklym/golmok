#pragma once
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "GolmokMapOverlaySubsystem.generated.h"

class SWidget;
class UGameViewportClient;

/** QA17-C: one place on the map (a discovery spot of Config/Golmok/discoveries.json). Plain struct, not a USTRUCT. */
struct FGolmokMapSpot
{
	FString Id;
	FString Name;
	FVector2D Pos = FVector2D::ZeroVector;
	bool bFound = false;
};

/**
 * QA17-C: the alley map. M (pad: D-pad up) opens a panel with the walk line, every discovery spot (the name of a
 * found one, "?" for one still to find) and an arrow where the player stands and looks. The same key closes it;
 * the menu and photo mode close it too. The game keeps running under it. Only on the alley maps.
 */
UCLASS()
class GOLMOK_API UGolmokMapOverlaySubsystem : public UTickableWorldSubsystem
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

	/** Pure: read walk_path and spots of discoveries.json. False (outputs untouched) when the shape is wrong. */
	static bool ParseMap(const FString& Json, TArray<FVector2D>& OutPath, TArray<FGolmokMapSpot>& OutSpots);
	/** Pure: the box round every point. */
	static FBox2D BoundsOf(const TArray<FVector2D>& Path, const TArray<FGolmokMapSpot>& Spots);
	/**
	 * Pure: a level position on a canvas of CanvasSize. The bounds fit inside the canvas less Padding on every
	 * side, at one scale for both axes, centred. Level +X goes right and level +Y goes down, as seen from above.
	 */
	static FVector2D ToCanvas(const FVector2D& Level, const FBox2D& Bounds, const FVector2D& CanvasSize, float Padding);
	/**
	 * Pure (QA18): where the name of each point goes on the canvas. Box i has size Sizes[i] and sits beside
	 * Points[i]: above, below, right, left or on a diagonal, and further out when those are taken. A box never
	 * crosses an earlier box, the marker of any point, or an obstacle (the walk line), and stays on the canvas.
	 * When no place is free the name goes above its point.
	 */
	static TArray<FBox2D> PlaceLabels(const TArray<FVector2D>& Points, const TArray<FVector2D>& Sizes,
		const TArray<FVector2D>& Obstacles, const FVector2D& CanvasSize);

	bool IsOpen() const { return bOpen; }
	/** Open or close the map (what the M key does). */
	UFUNCTION(BlueprintCallable, Category = "Golmok|Map")
	void SetOpen(bool bValue);
	const TArray<FVector2D>& GetPath() const { return Path; }
	const TArray<FGolmokMapSpot>& GetSpots() const { return Spots; }
	const FBox2D& GetBounds() const { return Bounds; }
	FVector2D GetPlayerPos() const { return PlayerPos; }
	float GetPlayerYaw() const { return PlayerYaw; }
	int32 GetFoundCount() const;

private:
	void EnsureWidget();

	TArray<FVector2D> Path;
	TArray<FGolmokMapSpot> Spots;
	FBox2D Bounds = FBox2D(ForceInit);
	FVector2D PlayerPos = FVector2D::ZeroVector;
	float PlayerYaw = 0.f;
	bool bOpen = false;
	TSharedPtr<SWidget> Widget;
	TWeakObjectPtr<UGameViewportClient> ViewportWeak;
};
