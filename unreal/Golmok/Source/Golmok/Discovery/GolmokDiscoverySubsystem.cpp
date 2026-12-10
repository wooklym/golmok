#include "Discovery/GolmokDiscoverySubsystem.h"

#include "Discovery/GolmokDiscoverySubsystem.h"

#include "Audio/GolmokAmbienceSubsystem.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/PointLight.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshActor.h"
#include "Engine/World.h"
#include "Components/LightComponent.h"
#include "Components/LocalLightComponent.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "HAL/IConsoleManager.h"
#include "Lighting/GolmokTimeOfDay.h"
#include "Look/GolmokLookSubsystem.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Photo/GolmokPhotoModeSubsystem.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Stats/Stats.h"
#include "Styling/CoreStyle.h"
#include "Styling/SlateTypes.h"
#include "UI/GolmokMenuSubsystem.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/SOverlay.h"
#include "Widgets/SWidget.h"
#include "Widgets/Text/STextBlock.h"

// QA2-E. Named namespace: this file is part of the unity build.
namespace GolmokDiscoveryDetail
{
	static UWorld* ResolveWorld(UWorld* FromCommand)
	{
		if (IsValid(FromCommand))
		{
			return FromCommand;
		}
		return GEngine ? GEngine->GetCurrentPlayWorld() : nullptr;
	}

	static void ExecDiscoverCommand(const TArray<FString>& Args, UWorld* World)
	{
		UWorld* TargetWorld = ResolveWorld(World);
		if (!IsValid(TargetWorld))
		{
			UE_LOG(LogTemp, Warning, TEXT("golmok.discover: no game world (headless?) — ignored."));
			return;
		}
		UGolmokDiscoverySubsystem* Discovery = TargetWorld->GetSubsystem<UGolmokDiscoverySubsystem>();
		if (!Discovery)
		{
			UE_LOG(LogTemp, Warning, TEXT("golmok.discover: no UGolmokDiscoverySubsystem — ignored."));
			return;
		}

		const FString Name = Args.Num() > 0 ? Args[0].ToLower() : FString();
		if (Name.IsEmpty())
		{
			UE_LOG(LogTemp, Display, TEXT("%s"), *Discovery->Describe());
		}
		else if (Name == TEXT("reset"))
		{
			Discovery->ResetFound();
			UE_LOG(LogTemp, Display, TEXT("golmok.discover: %s"), *Discovery->Describe());
		}
		else
		{
			UE_LOG(LogTemp, Warning, TEXT("golmok.discover: unknown arg '%s' (no arg shows progress, 'reset' clears it)"), *Name);
		}
	}

	static FAutoConsoleCommandWithWorldAndArgs GMDiscoveryCommand(
		TEXT("golmok.discover"),
		TEXT("QA2-E: show walk-up discovery progress. Usage: golmok.discover [reset]"),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&GolmokDiscoveryDetail::ExecDiscoverCommand));
}

bool UGolmokDiscoverySubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	const UWorld* World = Cast<UWorld>(Outer);
	return IsValid(World) && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE);
}

bool UGolmokDiscoverySubsystem::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

void UGolmokDiscoverySubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	LoadSpots();
	LoadSavedState();
	SpawnMarkers();
}

void UGolmokDiscoverySubsystem::Deinitialize()
{
	UGameViewportClient* Viewport = ViewportWeak.Get();
	if (HudWidget.IsValid() && Viewport)
	{
		Viewport->RemoveViewportWidgetContent(HudWidget.ToSharedRef());
	}
	HudWidget.Reset();
	ViewportWeak.Reset();

	// QA3-E: the world tears its actors down itself — only drop our weak handles.
	for (FGolmokDiscoverySpot& Spot : Spots)
	{
		Spot.Marker.Reset();
		Spot.MarkerLight.Reset();
	}

	Super::Deinitialize();
}

void UGolmokDiscoverySubsystem::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);

	if (ToastRemaining > 0.f)
	{
		ToastRemaining = FMath::Max(0.f, ToastRemaining - DeltaTime);
	}

	EnsureWidget();

	CheckAccum += DeltaTime;
	if (CheckAccum < 0.25f)
	{
		return;
	}
	CheckAccum = 0.f;

	UWorld* World = GetWorld();
	if (!IsValid(World))
	{
		return;
	}
	APlayerController* PC = World->GetFirstPlayerController();
	if (!IsValid(PC))
	{
		return;
	}
	APawn* Pawn = PC->GetPawn();
	if (!IsValid(Pawn))
	{
		return;
	}

	const FVector Loc = Pawn->GetActorLocation();
	const FVector2D PawnXY(Loc.X, Loc.Y);
	for (FGolmokDiscoverySpot& Spot : Spots)
	{
		if (Spot.bFound)
		{
			continue;
		}
		if (FVector2D::Distance(PawnXY, Spot.Pos) <= RadiusCm)
		{
			Spot.bFound = true;
			ShowToast(FString::Printf(TEXT("새 발견 · %s"), *Spot.Name), Spot.Desc, ToastSeconds);
			if (UGolmokAmbienceSubsystem* Ambience = World->GetSubsystem<UGolmokAmbienceSubsystem>())
			{
				Ambience->PlayOneShot(TEXT("discover"), 0.5f); // QA17-A: a soft bell with the toast
			}

			// QA3-E: put out the beacon and turn the marker disc grey.
			if (AActor* Light = Spot.MarkerLight.Get())
			{
				Light->Destroy();
			}
			Spot.MarkerLight.Reset();
			if (AStaticMeshActor* Marker = Cast<AStaticMeshActor>(Spot.Marker.Get()))
			{
				if (UStaticMeshComponent* Comp = Marker->GetStaticMeshComponent())
				{
					if (UMaterialInstanceDynamic* Mid = Cast<UMaterialInstanceDynamic>(Comp->GetMaterial(0)))
					{
						Mid->SetVectorParameterValue(TEXT("Color"), FLinearColor(0.25f, 0.25f, 0.25f));
						Marker->SetActorHiddenInGame(true); // QA12-B: a found spot no longer shows its plate
					}
				}
			}

			SaveFoundState();
			UE_LOG(LogTemp, Log, TEXT("discovery: found %s (%d/%d)"), *Spot.Id, GetFoundCount(), GetTotalCount());

			// QA3-E: the last one in gets the completion toast instead of the spot toast.
			if (GetTotalCount() > 0 && GetFoundCount() == GetTotalCount())
			{
				ShowToast(TEXT("골목을 모두 걸었다"),
					FString::Printf(TEXT("발견 %d/%d"), GetFoundCount(), GetTotalCount()), 6.f);
			}
		}
	}

	// QA4-C: guide line to the first unfound spot: an arrow relative to the view, its name and the distance.
	GuideLine.Reset();
	// [QA20 hook] indoors the guide names the way out
	AGolmokTimeOfDay* TimeOfDay = AGolmokTimeOfDay::Find(GetWorld());
	if (TimeOfDay && TimeOfDay->IsInterior())
	{
		GuideLine = TEXT("가게 안 · 문으로 나가면 골목");
		return;
	}
	// [/QA20 hook]
	for (const FGolmokDiscoverySpot& Spot : Spots)
	{
		if (Spot.bFound)
		{
			continue;
		}
		const FVector2D To = Spot.Pos - PawnXY;
		const float ToYaw = FMath::RadiansToDegrees(FMath::Atan2(To.Y, To.X));
		const float Rel = FRotator::NormalizeAxis(ToYaw - PC->GetControlRotation().Yaw);
		static const TCHAR* Arrows[8] = {TEXT("↑"), TEXT("↗"), TEXT("→"), TEXT("↘"), TEXT("↓"), TEXT("↙"), TEXT("←"), TEXT("↖")};
		const int32 Index = (FMath::RoundToInt(Rel / 45.f) % 8 + 8) % 8;
		GuideLine = FString::Printf(TEXT("다음 %s %s %d m"), Arrows[Index], *Spot.Name, FMath::RoundToInt(To.Size() / 100.f));
		break;
	}
}

TStatId UGolmokDiscoverySubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UGolmokDiscoverySubsystem, STATGROUP_Tickables);
}

void UGolmokDiscoverySubsystem::LoadSpots()
{
	const FString Path = FPaths::ProjectConfigDir() / TEXT("Golmok/discoveries.json");
	FString Json;
	if (!FFileHelper::LoadFileToString(Json, *Path))
	{
		UE_LOG(LogTemp, Warning, TEXT("discovery: cannot read %s — no discovery spots this run."), *Path);
		return;
	}
	TSharedPtr<FJsonObject> Root;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Json);
	if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
	{
		UE_LOG(LogTemp, Warning, TEXT("discovery: cannot parse %s — no discovery spots this run."), *Path);
		return;
	}

	double Radius = 0.0;
	if (Root->TryGetNumberField(TEXT("radius_cm"), Radius) && Radius > 0.0)
	{
		RadiusCm = static_cast<float>(Radius);
	}
	double Toast = 0.0;
	if (Root->TryGetNumberField(TEXT("toast_seconds"), Toast) && Toast > 0.0)
	{
		ToastSeconds = static_cast<float>(Toast);
	}
	double MarkerCd = 0.0;
	if (Root->TryGetNumberField(TEXT("marker_light_cd"), MarkerCd) && MarkerCd > 0.0)
	{
		MarkerLightCd = static_cast<float>(MarkerCd);
	}

	const TArray<TSharedPtr<FJsonValue>>* SpotArray = nullptr;
	if (!Root->TryGetArrayField(TEXT("spots"), SpotArray))
	{
		UE_LOG(LogTemp, Warning, TEXT("discovery: %s has no 'spots' array — no discovery spots this run."), *Path);
		return;
	}
	for (const TSharedPtr<FJsonValue>& Value : *SpotArray)
	{
		const TSharedPtr<FJsonObject> Obj = Value.IsValid() ? Value->AsObject() : nullptr;
		if (!Obj.IsValid())
		{
			continue;
		}
		FGolmokDiscoverySpot Spot;
		Obj->TryGetStringField(TEXT("id"), Spot.Id);
		Obj->TryGetStringField(TEXT("name"), Spot.Name);
		Obj->TryGetStringField(TEXT("desc"), Spot.Desc); // QA3-E: empty when the file has none.
		double X = 0.0;
		double Y = 0.0;
		if (Obj->TryGetNumberField(TEXT("x"), X) && Obj->TryGetNumberField(TEXT("y"), Y))
		{
			Spot.Pos = FVector2D(X, Y);
		}
		if (!Spot.Id.IsEmpty())
		{
			Spots.Add(MoveTemp(Spot));
		}
	}
}

void UGolmokDiscoverySubsystem::LoadSavedState()
{
	if (GIsAutomationTesting)
	{
		return;
	}
	const FString Path = FPaths::ProjectSavedDir() / TEXT("Golmok/discoveries_found.json");
	FString Json;
	if (!FFileHelper::LoadFileToString(Json, *Path))
	{
		return; // First run: nothing found yet.
	}
	TSharedPtr<FJsonObject> Root;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Json);
	if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
	{
		UE_LOG(LogTemp, Warning, TEXT("discovery: cannot parse %s — starting unfound."), *Path);
		return;
	}
	const TArray<TSharedPtr<FJsonValue>>* FoundArray = nullptr;
	if (!Root->TryGetArrayField(TEXT("found"), FoundArray))
	{
		return;
	}
	for (const TSharedPtr<FJsonValue>& Value : *FoundArray)
	{
		const FString Id = Value.IsValid() ? Value->AsString() : FString();
		for (FGolmokDiscoverySpot& Spot : Spots)
		{
			if (Spot.Id == Id)
			{
				Spot.bFound = true;
				break;
			}
		}
	}
}

void UGolmokDiscoverySubsystem::SaveFoundState() const
{
	if (GIsAutomationTesting)
	{
		return;
	}
	const FString Path = FPaths::ProjectSavedDir() / TEXT("Golmok/discoveries_found.json");
	IFileManager::Get().MakeDirectory(*FPaths::GetPath(Path), /*Tree=*/true);

	TSharedRef<FJsonObject> Root = MakeShared<FJsonObject>();
	TArray<TSharedPtr<FJsonValue>> Found;
	for (const FGolmokDiscoverySpot& Spot : Spots)
	{
		if (Spot.bFound)
		{
			Found.Add(MakeShared<FJsonValueString>(Spot.Id));
		}
	}
	Root->SetArrayField(TEXT("found"), Found);

	FString Out;
	const TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&Out);
	FJsonSerializer::Serialize(Root, Writer);
	if (!FFileHelper::SaveStringToFile(Out, *Path, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
	{
		UE_LOG(LogTemp, Warning, TEXT("discovery: cannot write %s."), *Path);
	}
}

void UGolmokDiscoverySubsystem::ShowToast(const FString& Line1, const FString& Line2, float Seconds)
{
	ToastLine1 = Line1;
	ToastLine2 = Line2;
	ToastTotal = Seconds;
	ToastRemaining = Seconds;
}

void UGolmokDiscoverySubsystem::EnsureWidget()
{
	if (HudWidget.IsValid() || Spots.Num() == 0)
	{
		return;
	}
	UGameViewportClient* Viewport = GetWorld() ? GetWorld()->GetGameViewport() : nullptr;
	if (!Viewport)
	{
		return; // Headless or not ready yet: try again next tick.
	}

	const TWeakObjectPtr<UGolmokDiscoverySubsystem> WeakThis(this);

	const TSharedRef<SWidget> Counter = SNew(STextBlock)
		.Text_Lambda([WeakThis]()
			{
				const UGolmokDiscoverySubsystem* Self = WeakThis.Get();
				if (!Self)
				{
					return FText::GetEmpty();
				}
				// QA10-A: one line for both counts, each with its name.
				const UWorld* HudWorld = Self->GetWorld();
				const UGolmokLookSubsystem* Look = HudWorld ? HudWorld->GetSubsystem<UGolmokLookSubsystem>() : nullptr;
				const FString Looked = (Look && Look->GetTotalCount() > 0) ? FString::Printf(TEXT(" · 살펴봄 %d/%d"), Look->GetSeenCount(), Look->GetTotalCount()) : FString();
				return FText::FromString(FString::Printf(TEXT("장소 %d/%d%s\n%s"), Self->GetFoundCount(), Self->GetTotalCount(), *Looked, *Self->GuideLine));
			})
		.Font(FCoreStyle::GetDefaultFontStyle("Bold", 18))
		.Justification(ETextJustify::Right)
		.ColorAndOpacity(FLinearColor(1.f, 1.f, 1.f, 0.8f))
		.ShadowOffset(FVector2D(1.f, 1.f))
		.ShadowColorAndOpacity(FLinearColor::Black);

	// QA3-E: fade alpha shared by both toast lines: 0→1 over the first 0.3 s,
	// 1→0 over the last 0.8 s. SVerticalBox has no color attribute in 5.8, so the
	// fade rides on each STextBlock's ColorAndOpacity instead.
	const auto AlphaOf = [WeakThis]() -> float
		{
			const UGolmokDiscoverySubsystem* Self = WeakThis.Get();
			float Alpha = 0.f;
			if (Self && Self->ToastRemaining > 0.f)
			{
				const float FadeIn = FMath::Clamp((Self->ToastTotal - Self->ToastRemaining) / 0.3f, 0.f, 1.f);
				const float FadeOut = FMath::Clamp(Self->ToastRemaining / 0.8f, 0.f, 1.f);
				Alpha = FMath::Min(FadeIn, FadeOut);
			}
			return Alpha;
		};

	// QA3-E: two-line toast — "새 발견 · <이름>" then the spot's desc.
	const TSharedRef<SWidget> ToastText1 = SNew(STextBlock)
		.Text_Lambda([WeakThis]()
			{
				const UGolmokDiscoverySubsystem* Self = WeakThis.Get();
				return FText::FromString(Self ? Self->ToastLine1 : FString());
			})
		.Font(FCoreStyle::GetDefaultFontStyle("Bold", 34))
		.ColorAndOpacity_Lambda([AlphaOf]()
			{
				return FLinearColor(1.f, 1.f, 1.f, AlphaOf());
			})
		.ShadowOffset(FVector2D(1.f, 1.f))
		.ShadowColorAndOpacity(FLinearColor::Black);

	const TSharedRef<SWidget> ToastText2 = SNew(STextBlock)
		.Text_Lambda([WeakThis]()
			{
				const UGolmokDiscoverySubsystem* Self = WeakThis.Get();
				return FText::FromString(Self ? Self->ToastLine2 : FString());
			})
		.Font(FCoreStyle::GetDefaultFontStyle("Regular", 20))
		.ColorAndOpacity_Lambda([AlphaOf]()
			{
				return FLinearColor(1.f, 1.f, 1.f, AlphaOf() * 0.85f);
			})
		.ShadowOffset(FVector2D(1.f, 1.f))
		.ShadowColorAndOpacity(FLinearColor::Black);

	// QA3-E: the two-line block shows while the toast timer runs; the fade itself
	// is on the text colors (AlphaOf above). Widget attributes precede slots.
	const TSharedRef<SWidget> Toast = SNew(SVerticalBox)
		.Visibility_Lambda([WeakThis]()
			{
				const UGolmokDiscoverySubsystem* Self = WeakThis.Get();
				return (Self && Self->ToastRemaining > 0.f) ? EVisibility::Visible : EVisibility::Collapsed;
			})
		+ SVerticalBox::Slot()
		.AutoHeight()
		.HAlign(HAlign_Center)
		[
			ToastText1
		]
		+ SVerticalBox::Slot()
		.AutoHeight()
		.HAlign(HAlign_Center)
		[
			ToastText2
		];

	// QA3-E: hide the whole HUD while the menu or photo mode is up (a null
	// subsystem means neither can be open — stay visible). Attribute precedes slots.
	const TSharedRef<SOverlay> RootWidget = SNew(SOverlay)
		.Visibility_Lambda([WeakThis]()
			{
				const UGolmokDiscoverySubsystem* Self = WeakThis.Get();
				UWorld* World = Self ? Self->GetWorld() : nullptr;
				if (IsValid(World))
				{
					const UGolmokMenuSubsystem* Menu = World->GetSubsystem<UGolmokMenuSubsystem>();
					if (Menu && Menu->IsMenuOpen())
					{
						return EVisibility::Collapsed;
					}
					const UGolmokPhotoModeSubsystem* Photo = World->GetSubsystem<UGolmokPhotoModeSubsystem>();
					if (Photo && Photo->IsActive())
					{
						return EVisibility::Collapsed;
					}
				}
				return EVisibility::HitTestInvisible;
			})
		+ SOverlay::Slot()
		.HAlign(HAlign_Right)
		.VAlign(VAlign_Top)
		.Padding(24.f)
		[
			// [QA19 hook] HUD 글 뒤 바탕 판
			SNew(SBorder)
				.BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
				.BorderBackgroundColor(FLinearColor(0.f, 0.f, 0.f, 0.45f))
				.Padding(FMargin(14.f, 8.f))
				[
					Counter
				]
			// [/QA19 hook]
		]
		+ SOverlay::Slot()
		.HAlign(HAlign_Center)
		.VAlign(VAlign_Top)
		.Padding(0.f, 120.f, 0.f, 0.f)
		[
			Toast
		];

	Viewport->AddViewportWidgetContent(RootWidget, 500); // Below the menu (1000).
	HudWidget = RootWidget;
	ViewportWeak = Viewport;
}

int32 UGolmokDiscoverySubsystem::GetFoundCount() const
{
	int32 Count = 0;
	for (const FGolmokDiscoverySpot& Spot : Spots)
	{
		if (Spot.bFound)
		{
			++Count;
		}
	}
	return Count;
}

int32 UGolmokDiscoverySubsystem::GetTotalCount() const
{
	return Spots.Num();
}

FString UGolmokDiscoverySubsystem::Describe() const
{
	FString Out = FString::Printf(TEXT("discovery: %d/%d"), GetFoundCount(), GetTotalCount());
	FString Names;
	for (const FGolmokDiscoverySpot& Spot : Spots)
	{
		if (Spot.bFound)
		{
			if (!Names.IsEmpty())
			{
				Names += TEXT(" ");
			}
			Names += Spot.Id;
		}
	}
	if (!Names.IsEmpty())
	{
		Out += FString::Printf(TEXT(" found: %s"), *Names);
	}
	return Out;
}

void UGolmokDiscoverySubsystem::SpawnMarkers()
{
	if (GIsAutomationTesting)
	{
		return; // Headless tests: no actors.
	}
	UWorld* World = GetWorld();
	if (!IsValid(World))
	{
		return;
	}

	UStaticMesh* Cylinder = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	if (!Cylinder)
	{
		UE_LOG(LogTemp, Warning, TEXT("discovery: cannot load /Engine/BasicShapes/Cylinder — no markers this run."));
		return;
	}
	UMaterialInterface* BaseMaterial =
		LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));

	for (FGolmokDiscoverySpot& Spot : Spots)
	{
		// Find the floor under the spot; a spot over nothing gets no marker.
		FHitResult Hit;
		const FVector TraceStart(Spot.Pos.X, Spot.Pos.Y, 50000.f);
		const FVector TraceEnd(Spot.Pos.X, Spot.Pos.Y, -50000.f);
		FCollisionQueryParams QueryParams(TEXT("GolmokDiscoveryMarkerTrace"));
		if (!World->LineTraceSingleByChannel(Hit, TraceStart, TraceEnd, ECC_Visibility, QueryParams))
		{
			continue;
		}
		const FVector MarkerLoc(Spot.Pos.X, Spot.Pos.Y, Hit.Location.Z + 2.f);

		FActorSpawnParameters SpawnParams;
		SpawnParams.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;

		AStaticMeshActor* Marker = World->SpawnActor<AStaticMeshActor>(
			AStaticMeshActor::StaticClass(), MarkerLoc, FRotator::ZeroRotator, SpawnParams);
		if (!Marker)
		{
			continue;
		}
		if (UStaticMeshComponent* Comp = Marker->GetStaticMeshComponent())
		{
			Comp->SetMobility(EComponentMobility::Movable); // QA11-A: before the mesh, or the engine warns
			Comp->SetStaticMesh(Cylinder);
			Comp->SetWorldScale3D(FVector(0.6f, 0.6f, 0.004f)); // Thin plate, not a pedestal.
			Comp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			Comp->SetCastShadow(false);
			if (BaseMaterial)
			{
				UMaterialInstanceDynamic* Mid = UMaterialInstanceDynamic::Create(BaseMaterial, Marker);
				Mid->SetVectorParameterValue(TEXT("Color"), Spot.bFound
						? FLinearColor(0.25f, 0.25f, 0.25f)
						: FLinearColor(1.0f, 0.72f, 0.25f));
				Comp->SetMaterial(0, Mid);
			}
		}
		Marker->SetActorHiddenInGame(Spot.bFound); // QA12-B: only spots still to be found show a plate
		Spot.Marker = Marker;

		if (!Spot.bFound)
		{
			// Warm beacon 120 cm above an unfound marker; put out on discovery.
			const FVector LightLoc = MarkerLoc + FVector(0.f, 0.f, 120.f);
			APointLight* Light = World->SpawnActor<APointLight>(
				APointLight::StaticClass(), LightLoc, FRotator::ZeroRotator, SpawnParams);
			if (Light)
			{
				Light->SetLightColor(FLinearColor(1.0f, 0.75f, 0.4f));
				Light->SetCastShadows(false);
				// UE 5.8: SetIntensityUnits/SetAttenuationRadius are on
				// ULocalLightComponent, not ULightComponent.
				if (ULocalLightComponent* LightComp = Cast<ULocalLightComponent>(Light->GetLightComponent()))
				{
					LightComp->SetIntensityUnits(ELightUnits::Candelas);
					LightComp->SetIntensity(MarkerLightCd);
					LightComp->SetAttenuationRadius(700.f);
				}
				Spot.MarkerLight = Light;
			}
		}
	}
}

void UGolmokDiscoverySubsystem::DestroyMarkers()
{
	for (FGolmokDiscoverySpot& Spot : Spots)
	{
		if (AActor* Light = Spot.MarkerLight.Get())
		{
			Light->Destroy();
		}
		if (AActor* Marker = Spot.Marker.Get())
		{
			Marker->Destroy();
		}
		Spot.Marker.Reset();
		Spot.MarkerLight.Reset();
	}
}

void UGolmokDiscoverySubsystem::ResetFound()
{
	for (FGolmokDiscoverySpot& Spot : Spots)
	{
		Spot.bFound = false;
	}
	ToastRemaining = 0.f;
	SaveFoundState();

	// QA3-E: rebuild the markers so every disc is amber and every beacon lit again.
	DestroyMarkers();
	SpawnMarkers();
}
