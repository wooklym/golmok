#include "Discovery/GolmokDiscoverySubsystem.h"

#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "HAL/IConsoleManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Stats/Stats.h"
#include "Styling/CoreStyle.h"
#include "Styling/SlateTypes.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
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
			ShowToast(Spot.Name);
			SaveFoundState();
			UE_LOG(LogTemp, Log, TEXT("discovery: found %s (%d/%d)"), *Spot.Id, GetFoundCount(), GetTotalCount());
		}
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

void UGolmokDiscoverySubsystem::ShowToast(const FString& SpotName)
{
	ToastName = SpotName;
	ToastRemaining = ToastSeconds;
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
				return FText::FromString(FString::Printf(TEXT("발견 %d/%d"), Self->GetFoundCount(), Self->GetTotalCount()));
			})
		.Font(FCoreStyle::GetDefaultFontStyle("Bold", 18))
		.ColorAndOpacity(FLinearColor(1.f, 1.f, 1.f, 0.8f))
		.ShadowOffset(FVector2D(1.f, 1.f))
		.ShadowColorAndOpacity(FLinearColor::Black);

	const TSharedRef<SWidget> Toast = SNew(STextBlock)
		.Text_Lambda([WeakThis]()
			{
				const UGolmokDiscoverySubsystem* Self = WeakThis.Get();
				return FText::FromString(Self ? Self->ToastName : FString());
			})
		.Visibility_Lambda([WeakThis]()
			{
				const UGolmokDiscoverySubsystem* Self = WeakThis.Get();
				return (Self && Self->ToastRemaining > 0.f) ? EVisibility::Visible : EVisibility::Collapsed;
			})
		.Font(FCoreStyle::GetDefaultFontStyle("Bold", 34))
		.ColorAndOpacity(FLinearColor::White)
		.ShadowOffset(FVector2D(1.f, 1.f))
		.ShadowColorAndOpacity(FLinearColor::Black);

	const TSharedRef<SOverlay> RootWidget = SNew(SOverlay)
		+ SOverlay::Slot()
		.HAlign(HAlign_Right)
		.VAlign(VAlign_Top)
		.Padding(24.f)
		[
			Counter
		]
		+ SOverlay::Slot()
		.HAlign(HAlign_Center)
		.VAlign(VAlign_Top)
		.Padding(0.f, 120.f, 0.f, 0.f)
		[
			Toast
		];

	RootWidget->SetVisibility(EVisibility::HitTestInvisible);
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

void UGolmokDiscoverySubsystem::ResetFound()
{
	for (FGolmokDiscoverySpot& Spot : Spots)
	{
		Spot.bFound = false;
	}
	ToastRemaining = 0.f;
	SaveFoundState();
}
