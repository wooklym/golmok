#pragma once
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "Weather/GolmokWeatherSubsystem.h"
#include "GolmokSkySubsystem.generated.h"

class UMaterialInstanceDynamic;
class USkyAtmosphereComponent;

/**
 * QA6-D: the weather closes the sky. The level's VolumetricCloud actor (golmok/sky_clouds.py) gets a dynamic
 * instance of its material, and Cloud_GlobalCoverage follows the weather and the time-of-day preset:
 * scattered clouds on a clear day, a closed grey deck under overcast and rain (so rain never falls from a blue sky).
 * QA7-B: a closed deck alone still looked blue (the deck is lit by the blue sky), so the SkyAtmosphere's
 * Rayleigh scattering goes down and Mie haze goes up with the same weather (values tried in PIE under heavy rain).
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
	 * (-0.08 scattered clouds, 0.3 a closed deck; checked in PIE on L_Basemap_Yeonnam).
	 */
	static float TargetCoverage(EGolmokWeather Weather, float RainIntensity, bool bOvercastPreset);
	float GetCoverage() const { return Coverage; }
	/** Pure: 0 = the level's own blue sky, 1 = the grey rain sky. */
	static float TargetGreyness(EGolmokWeather Weather, float RainIntensity, bool bOvercastPreset);
	/** Pure: Rayleigh scale for a greyness, starting from the level's own scale. */
	static float RayleighFor(float BaseScale, float Greyness);
	/** Pure: Mie scale for a greyness, starting from the level's own scale. */
	static float MieFor(float BaseScale, float Greyness);

private:
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> CloudMid;
	UPROPERTY(Transient)
	TObjectPtr<USkyAtmosphereComponent> Atmosphere;
	float BaseRayleigh = 0.0331f;
	float BaseMie = 0.003996f;
	float Greyness = 0.f;
	float Coverage = -0.2f;
	float SearchAccum = 1.f;
	bool bFirstValue = true;
};
