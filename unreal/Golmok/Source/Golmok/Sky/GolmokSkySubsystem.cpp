#include "Sky/GolmokSkySubsystem.h"

#include "Components/SkyAtmosphereComponent.h"
#include "Components/VolumetricCloudComponent.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Golmok.h"
#include "Lighting/GolmokTimeOfDay.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Stats/Stats.h"

// QA6-D, QA7-B. Named namespace: this file is part of the unity build.
namespace GolmokSkyDetail
{
	constexpr float ClearCoverage = -0.08f;
	constexpr float OvercastPresetCoverage = 0.05f;
	constexpr float OvercastCoverage = 0.25f;
	constexpr float RainCoverage = 0.3f;
	constexpr float CoveragePerSecond = 0.25f;
	constexpr float RainGreyness = 1.f;
	constexpr float OvercastGreyness = 0.75f;
	constexpr float OvercastPresetGreyness = 0.5f;
	constexpr float GreyRayleigh = 0.004f;
	constexpr float GreyMie = 0.03f;
	constexpr float GreynessPerSecond = 0.5f;
} // namespace GolmokSkyDetail

bool UGolmokSkySubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	const UWorld* World = Cast<UWorld>(Outer);
	return IsValid(World) && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE);
}

bool UGolmokSkySubsystem::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

float UGolmokSkySubsystem::TargetCoverage(EGolmokWeather Weather, float RainIntensity, bool bOvercastPreset)
{
	using namespace GolmokSkyDetail;
	if (Weather == EGolmokWeather::Rain || RainIntensity > 0.01f)
	{
		return RainCoverage;
	}
	if (Weather == EGolmokWeather::Overcast)
	{
		return OvercastCoverage;
	}
	return bOvercastPreset ? OvercastPresetCoverage : ClearCoverage;
}

float UGolmokSkySubsystem::TargetGreyness(EGolmokWeather Weather, float RainIntensity, bool bOvercastPreset)
{
	using namespace GolmokSkyDetail;
	if (Weather == EGolmokWeather::Rain || RainIntensity > 0.01f)
	{
		return RainGreyness;
	}
	if (Weather == EGolmokWeather::Overcast)
	{
		return OvercastGreyness;
	}
	return bOvercastPreset ? OvercastPresetGreyness : 0.f;
}

float UGolmokSkySubsystem::RayleighFor(const float BaseScale, const float InGreyness)
{
	return FMath::Lerp(BaseScale, FMath::Min(BaseScale, GolmokSkyDetail::GreyRayleigh), FMath::Clamp(InGreyness, 0.f, 1.f));
}

float UGolmokSkySubsystem::MieFor(const float BaseScale, const float InGreyness)
{
	return FMath::Lerp(BaseScale, FMath::Max(BaseScale, GolmokSkyDetail::GreyMie), FMath::Clamp(InGreyness, 0.f, 1.f));
}

void UGolmokSkySubsystem::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);
	using namespace GolmokSkyDetail;
	UWorld* World = GetWorld();
	if (!IsValid(World))
	{
		return;
	}
	if (!CloudMid)
	{
		SearchAccum += DeltaTime;
		if (SearchAccum < 1.f)
		{
			return;
		}
		SearchAccum = 0.f;
		TActorIterator<AVolumetricCloud> It(World);
		if (It)
		{
			UVolumetricCloudComponent* Cloud = It->FindComponentByClass<UVolumetricCloudComponent>();
			UMaterialInterface* Base = Cloud ? Cloud->GetMaterial() : nullptr;
			if (Base)
			{
				CloudMid = UMaterialInstanceDynamic::Create(Base, this);
				Cloud->SetMaterial(CloudMid);
				UE_LOG(LogGolmok, Log, TEXT("GolmokSky: cloud coverage now follows the weather (%s)"), *Base->GetName());
			}
		}
		TActorIterator<ASkyAtmosphere> AtmoIt(World);
		if (CloudMid && AtmoIt)
		{
			Atmosphere = AtmoIt->FindComponentByClass<USkyAtmosphereComponent>();
			if (Atmosphere)
			{
				BaseRayleigh = Atmosphere->RayleighScatteringScale;
				BaseMie = Atmosphere->MieScatteringScale;
			}
		}
		if (!CloudMid)
		{
			return;
		}
	}

	const UGolmokWeatherSubsystem* Weather = UGolmokWeatherSubsystem::Get(World);
	const AGolmokTimeOfDay* Tod = AGolmokTimeOfDay::Find(World);
	const bool bOvercastPreset = Tod && Tod->CurrentPreset.ToString().Contains(TEXT("overcast"));
	const float Target = Weather ? TargetCoverage(Weather->GetTargetWeather(), Weather->GetRainIntensity(), bOvercastPreset)
								 : TargetCoverage(EGolmokWeather::Clear, 0.f, bOvercastPreset);
	const float Before = Coverage;
	Coverage = bFirstValue ? Target : FMath::FInterpConstantTo(Coverage, Target, DeltaTime, CoveragePerSecond);
	if (bFirstValue || !FMath::IsNearlyEqual(Before, Coverage, 0.0005f))
	{
		CloudMid->SetScalarParameterValue(TEXT("Cloud_GlobalCoverage"), Coverage);
	}
	if (Atmosphere)
	{
		const float GreyTarget = Weather ? TargetGreyness(Weather->GetTargetWeather(), Weather->GetRainIntensity(), bOvercastPreset)
										 : TargetGreyness(EGolmokWeather::Clear, 0.f, bOvercastPreset);
		const float GreyBefore = Greyness;
		Greyness = bFirstValue ? GreyTarget : FMath::FInterpConstantTo(Greyness, GreyTarget, DeltaTime, GreynessPerSecond);
		if (bFirstValue || !FMath::IsNearlyEqual(GreyBefore, Greyness, 0.0005f))
		{
			Atmosphere->SetRayleighScatteringScale(RayleighFor(BaseRayleigh, Greyness));
			Atmosphere->SetMieScatteringScale(MieFor(BaseMie, Greyness));
		}
	}
	bFirstValue = false;
}

TStatId UGolmokSkySubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UGolmokSkySubsystem, STATGROUP_Tickables);
}
