#pragma once
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "Weather/GolmokWeatherSubsystem.h"
#include "GolmokSkySubsystem.generated.h"

class UMaterialInstanceDynamic;

/**
 * QA6-D: the weather closes the sky. The level's VolumetricCloud actor (golmok/sky_clouds.py) gets a dynamic
 * instance of its material, and Cloud_GlobalCoverage follows the weather and the time-of-day preset:
 * scattered clouds on a clear day, a closed grey deck under overcast and rain (so rain never falls from a blue sky).
 * A level without a cloud actor is left alone.
 */
UCLASS()
class GOLMOK_API UGolmokSkySubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;

	/**
	 * Pure: the coverage the sky should have, on the scale of the engine's simple cloud material
	 * (-0.2 scattered clouds, 0.3 a closed deck; checked in PIE on L_Basemap_Yeonnam).
	 */
	static float TargetCoverage(EGolmokWeather Weather, float RainIntensity, bool bOvercastPreset);
	float GetCoverage() const { return Coverage; }

private:
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> CloudMid;
	float Coverage = -0.2f;
	float SearchAccum = 1.f;
	bool bFirstValue = true;
};
