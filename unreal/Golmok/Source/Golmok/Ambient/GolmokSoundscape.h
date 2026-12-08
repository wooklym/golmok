#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Subsystems/WorldSubsystem.h"
#include "GolmokSoundscape.generated.h"

class AGolmokTimeOfDay;
class UAudioComponent;
class USoundBase;

/** Which side of a door a sound spot belongs to. */
UENUM(BlueprintType)
enum class EGolmokSpotWhere : uint8
{
	Both,
	Outdoor,
	Interior,
};

/**
 * QA19: a sound with a place - the shop fridge, an air conditioner on a wall, the clocks in a shop window, a sign that
 * buzzes after dark. Editor Python (golmok/soundscape.py) puts these in the level from Config/Golmok/soundscape.json;
 * the sound gets quieter with distance and comes from its side of the screen.
 */
UCLASS()
class GOLMOK_API AGolmokSoundSpot : public AActor
{
	GENERATED_BODY()
public:
	AGolmokSoundSpot();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	/** Pure: 1 when the listener is on the spot's side of the door, 0.12 through the wall, 0 when the time of day is not one of Presets. */
	static float TargetGain(EGolmokSpotWhere Where, bool bListenerInterior, bool bPresetOk);

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Golmok|Sound")
	FName Kind;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Golmok|Sound")
	TObjectPtr<USoundBase> Sound;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Golmok|Sound", meta = (ClampMin = "0.0", ClampMax = "2.0"))
	float Gain = 1.f;
	/** Full volume inside this radius. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Golmok|Sound", meta = (ClampMin = "0.0"))
	float InnerCm = 150.f;
	/** Silent from this radius on. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Golmok|Sound", meta = (ClampMin = "1.0"))
	float OuterCm = 800.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Golmok|Sound")
	EGolmokSpotWhere Where = EGolmokSpotWhere::Both;
	/** Lighting presets the spot is heard in; empty = always. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Golmok|Sound")
	TArray<FName> Presets;

	UPROPERTY(VisibleAnywhere, Category = "Golmok|Sound")
	TObjectPtr<UAudioComponent> Audio;

	float GetLevel() const { return Level; }

private:
	float Level = 0.f;
};

/** One sound bed that plays over the whole street in some lighting presets (the evening). */
struct FGolmokSoundLayer
{
	FString Id, AssetPath;
	TArray<FName> Presets;
	float Gain = 1.f, FadeSeconds = 3.f, InteriorGain = 0.3f;
};

/**
 * QA19: what the street sounds like besides the three beds of UGolmokAmbienceSubsystem: layers from
 * Config/Golmok/soundscape.json (the evening has its own) and the volume the sound spots share.
 */
UCLASS()
class GOLMOK_API UGolmokSoundscapeSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Tick(float DeltaTime) override;
	virtual bool IsTickableWhenPaused() const override { return true; }
	virtual TStatId GetStatId() const override;

	/** Pure: the "layers" of a soundscape.json text. False with a message when the text is not valid. */
	static bool ParseLayers(const FString& Json, TArray<FGolmokSoundLayer>& Out, FString& Error);
	/** Pure: 0..1 where a layer should be heading. */
	static float LayerTarget(const FGolmokSoundLayer& Layer, FName Preset, bool bInterior);

	bool IsInterior() const { return bInterior; }
	FName GetPreset() const { return Preset; }
	/** Master volume x photo-mode fade, 0 when the game audio is muted. */
	float GetBusVolume() const { return Bus; }
	int32 GetLayerCount() const { return Layers.Num(); }
	float GetLayerLevel(int32 Index) const { return Levels.IsValidIndex(Index) ? Levels[Index] : 0.f; }
	FString Describe() const;

private:
	TArray<FGolmokSoundLayer> Layers;
	TArray<float> Levels;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UAudioComponent>> Channels;
	TWeakObjectPtr<AGolmokTimeOfDay> Lighting;
	FName Preset;
	bool bInterior = false;
	float Bus = 1.f;
	double LastRealTime = 0.0;
	FString LoadError;
};
