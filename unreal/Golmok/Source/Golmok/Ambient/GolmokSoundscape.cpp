#include "Ambient/GolmokSoundscape.h"

#include "Audio/GolmokAmbienceSubsystem.h"
#include "Components/AudioComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/World.h"
#include "Golmok.h"
#include "Kismet/GameplayStatics.h"
#include "Lighting/GolmokTimeOfDay.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Sound/SoundBase.h"

AGolmokSoundSpot::AGolmokSoundSpot()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickInterval = 0.1f;
	Audio = CreateDefaultSubobject<UAudioComponent>(TEXT("Audio"));
	Audio->bAutoActivate = false;
	Audio->bAllowSpatialization = true;
	RootComponent = Audio;
}

float AGolmokSoundSpot::TargetGain(EGolmokSpotWhere Where, bool bListenerInterior, bool bPresetOk)
{
	if (!bPresetOk)
	{
		return 0.f;
	}
	if (Where == EGolmokSpotWhere::Both)
	{
		return 1.f;
	}
	return (Where == EGolmokSpotWhere::Interior) == bListenerInterior ? 1.f : 0.12f;
}

void AGolmokSoundSpot::BeginPlay()
{
	Super::BeginPlay();
	if (!Sound)
	{
		UE_LOG(LogGolmok, Warning, TEXT("sound spot %s (%s) has no sound"), *GetName(), *Kind.ToString());
		SetActorTickEnabled(false);
		return;
	}
	Audio->SetSound(Sound);
	Audio->bOverrideAttenuation = true;
	FSoundAttenuationSettings& Settings = Audio->AttenuationOverrides;
	Settings.bAttenuate = true;
	Settings.bSpatialize = true;
	Settings.AttenuationShape = EAttenuationShape::Sphere;
	Settings.AttenuationShapeExtents = FVector(InnerCm, 0.f, 0.f);
	Settings.FalloffDistance = FMath::Max(1.f, OuterCm - InnerCm);
	Settings.DistanceAlgorithm = EAttenuationDistanceModel::NaturalSound;
	Audio->SetVolumeMultiplier(0.001f);
	Audio->Play();
}

void AGolmokSoundSpot::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const UGolmokSoundscapeSubsystem* Scape = GetWorld()->GetSubsystem<UGolmokSoundscapeSubsystem>();
	if (!Scape)
	{
		return;
	}
	const bool bPresetOk = Presets.Num() == 0 || Presets.Contains(Scape->GetPreset());
	Level = FMath::FInterpConstantTo(Level, TargetGain(Where, Scape->IsInterior(), bPresetOk), DeltaSeconds, 1.f);
	Audio->SetVolumeMultiplier(FMath::Max(0.001f, Gain * Level * Scape->GetBusVolume()));
}

bool UGolmokSoundscapeSubsystem::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

TStatId UGolmokSoundscapeSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UGolmokSoundscapeSubsystem, STATGROUP_Tickables);
}

bool UGolmokSoundscapeSubsystem::ParseLayers(const FString& Json, TArray<FGolmokSoundLayer>& Out, FString& Error)
{
	Out.Reset();
	TSharedPtr<FJsonObject> Root;
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Json), Root) || !Root.IsValid())
	{
		Error = TEXT("soundscape.json: not a JSON object");
		return false;
	}
	const TSharedPtr<FJsonObject>* Assets = nullptr;
	const TArray<TSharedPtr<FJsonValue>>* Items = nullptr;
	if (!Root->TryGetObjectField(TEXT("assets"), Assets) || !Root->TryGetArrayField(TEXT("layers"), Items))
	{
		Error = TEXT("soundscape.json: expected assets and layers");
		return false;
	}
	for (const TSharedPtr<FJsonValue>& Value : *Items)
	{
		const TSharedPtr<FJsonObject>* Item = nullptr;
		FGolmokSoundLayer Layer;
		FString AssetId;
		const TSharedPtr<FJsonObject>* Asset = nullptr;
		const TArray<TSharedPtr<FJsonValue>>* Names = nullptr;
		double Gain = 0, Fade = 0, Interior = 0;
		if (!Value->TryGetObject(Item) || !(*Item)->TryGetStringField(TEXT("id"), Layer.Id) || !(*Item)->TryGetStringField(TEXT("asset"), AssetId)
			|| !(*Assets)->TryGetObjectField(AssetId, Asset) || !(*Asset)->TryGetStringField(TEXT("asset"), Layer.AssetPath)
			|| !(*Item)->TryGetArrayField(TEXT("presets"), Names) || Names->Num() == 0
			|| !(*Item)->TryGetNumberField(TEXT("gain"), Gain) || Gain < 0 || Gain > 2
			|| !(*Item)->TryGetNumberField(TEXT("fade_seconds"), Fade) || Fade < 0 || Fade > 30
			|| !(*Item)->TryGetNumberField(TEXT("interior_gain"), Interior) || Interior < 0 || Interior > 1)
		{
			Error = FString::Printf(TEXT("soundscape.json layers[%d]: expected id, a known asset, presets, gain 0..2, fade_seconds 0..30, interior_gain 0..1"), Out.Num());
			Out.Reset();
			return false;
		}
		for (const TSharedPtr<FJsonValue>& Name : *Names)
		{
			Layer.Presets.Add(FName(*Name->AsString()));
		}
		Layer.Gain = static_cast<float>(Gain);
		Layer.FadeSeconds = static_cast<float>(Fade);
		Layer.InteriorGain = static_cast<float>(Interior);
		Out.Add(MoveTemp(Layer));
	}
	return true;
}

float UGolmokSoundscapeSubsystem::LayerTarget(const FGolmokSoundLayer& Layer, FName InPreset, bool bInInterior)
{
	if (!Layer.Presets.Contains(InPreset))
	{
		return 0.f;
	}
	return bInInterior ? Layer.InteriorGain : 1.f;
}

void UGolmokSoundscapeSubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	FString Text;
	if (!FFileHelper::LoadFileToString(Text, *(FPaths::ProjectConfigDir() / TEXT("Golmok/soundscape.json"))))
	{
		LoadError = TEXT("soundscape.json missing");
	}
	else
	{
		ParseLayers(Text, Layers, LoadError);
	}
	if (!LoadError.IsEmpty())
	{
		UE_LOG(LogGolmok, Warning, TEXT("soundscape: %s"), *LoadError);
	}
	Levels.Init(0.f, Layers.Num());
	Channels.SetNum(Layers.Num());
	LastRealTime = InWorld.GetRealTimeSeconds();
}

void UGolmokSoundscapeSubsystem::Tick(float DeltaTime)
{
	UWorld* World = GetWorld();
	if (!World || !World->HasBegunPlay())
	{
		return;
	}
	const double Now = World->GetRealTimeSeconds();
	const float Dt = static_cast<float>(FMath::Clamp(Now - LastRealTime, 0.0, 0.25));
	LastRealTime = Now;

	if (!Lighting.IsValid())
	{
		Lighting = AGolmokTimeOfDay::Find(World);
	}
	Preset = Lighting.IsValid() ? Lighting->CurrentPreset : NAME_None;
	bInterior = Lighting.IsValid() && Lighting->IsInterior();

	Bus = 1.f;
	if (const UGolmokAmbienceSubsystem* Ambience = World->GetSubsystem<UGolmokAmbienceSubsystem>())
	{
		Bus = Ambience->IsMuted() ? 0.f : static_cast<float>(Ambience->GetConfig().MasterVolume * Ambience->GetPhotoGain());
	}

	for (int32 Index = 0; Index < Layers.Num(); ++Index)
	{
		const FGolmokSoundLayer& Layer = Layers[Index];
		const float Target = LayerTarget(Layer, Preset, bInterior);
		Levels[Index] = Layer.FadeSeconds <= 0.f ? Target : FMath::FInterpConstantTo(Levels[Index], Target, Dt, 1.f / Layer.FadeSeconds);
		const float Volume = Layer.Gain * Levels[Index] * Bus;
		if (!Channels[Index] && Volume > 0.f)
		{
			if (USoundBase* Sound = LoadObject<USoundBase>(nullptr, *Layer.AssetPath))
			{
				Channels[Index] = UGameplayStatics::SpawnSound2D(World, Sound, 0.001f, 1.f, 0.f, nullptr, false, false);
			}
			else if (LoadError.IsEmpty())
			{
				LoadError = FString::Printf(TEXT("layer %s: %s not found"), *Layer.Id, *Layer.AssetPath);
				UE_LOG(LogGolmok, Warning, TEXT("soundscape: %s"), *LoadError);
			}
		}
		if (Channels[Index])
		{
			Channels[Index]->SetVolumeMultiplier(FMath::Max(0.001f, Volume));
		}
	}
}

FString UGolmokSoundscapeSubsystem::Describe() const
{
	FString Text = FString::Printf(TEXT("soundscape: preset %s%s bus %.2f"), *Preset.ToString(), bInterior ? TEXT(" interior") : TEXT(""), Bus);
	for (int32 Index = 0; Index < Layers.Num(); ++Index)
	{
		Text += FString::Printf(TEXT(" %s %.2f"), *Layers[Index].Id, Levels[Index]);
	}
	return LoadError.IsEmpty() ? Text : Text + TEXT(" error: ") + LoadError;
}
