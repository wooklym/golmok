#pragma once
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "GolmokLookSubsystem.generated.h"

class SWidget;
class UGameViewportClient;

/** QA8-A: one thing the player can stop at and look at (Config/Golmok/looks.json). Plain struct, not a USTRUCT. */
struct FGolmokLookPoint
{
	FString Id;
	FString Name;
	FVector2D Pos = FVector2D::ZeroVector;
	/** Two or three short sentences shown on the card. */
	TArray<FString> Lines;
	bool bSeen = false;
};

/**
 * QA8-A: "살펴보기". Near a look point (radius_cm, 2D) a hint shows at the bottom of the screen; E (pad: X / Square)
 * opens a small card with the point's name and its lines for card_seconds. Discovery spots mark places walked past;
 * look points are things to stop at: the shop's shelves, fridge and counter, and a few things along the alley.
 * A level whose looks.json is missing or empty never shows anything.
 */
UCLASS()
class GOLMOK_API UGolmokLookSubsystem : public UTickableWorldSubsystem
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

	/** Pure: index of the point nearest to From within RadiusCm, or INDEX_NONE. */
	static int32 NearestIndex(const TArray<FVector2D>& Points, const FVector2D& From, float RadiusCm);
	/** Pure: read looks.json text. False (and Out untouched) when it is not the expected shape. */
	static bool ParsePoints(const FString& Json, TArray<FGolmokLookPoint>& Out, float& OutRadiusCm, float& OutCardSeconds);
	/** Pure: true for the maps the look points belong to (the kit alley L_Alley and the basemap alley L_Basemap_*). */
	static bool IsAlleyMap(const FString& MapName);

	/** Open the card of the point the player stands at (what the E key does). False when none is near. */
	UFUNCTION(BlueprintCallable, Category = "Golmok|Look")
	bool LookAtNearest();

	UFUNCTION(BlueprintPure, Category = "Golmok|Look")
	int32 GetSeenCount() const;

	UFUNCTION(BlueprintPure, Category = "Golmok|Look")
	int32 GetTotalCount() const { return Points.Num(); }

private:
	void EnsureWidget();

	TArray<FGolmokLookPoint> Points;
	float RadiusCm = 220.f;
	float CardSeconds = 7.f;
	float CardRemaining = 0.f;
	int32 Near = INDEX_NONE;
	FString Hint;
	FString CardTitle;
	FString CardBody;
	TSharedPtr<SWidget> HudWidget;
	TWeakObjectPtr<UGameViewportClient> ViewportWeak;
};
