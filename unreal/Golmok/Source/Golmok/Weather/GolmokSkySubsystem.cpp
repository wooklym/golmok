#include "Weather/GolmokSkySubsystem.h"

#include "Components/VolumetricCloudComponent.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Golmok.h"
#include "Lighting/GolmokTimeOfDay.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Stats/Stats.h"

// QA6-D. Named namespace: this file is part of the unity build.
namespace GolmokSkyDetail
{
	constexpr float ClearCoverage = -0.2f;
	constexpr float OvercastPresetCoverage = 0.12f;
	constexpr float OvercastCoverage = 0.25f;
	constexpr float RainCoverage = 0.3f;
	constexpr float CoveragePerSecond = 0.25f;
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
	bFirstValue = false;
}

TStatId UGolmokSkySubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UGolmokSkySubsystem, STATGROUP_Tickables);
}
