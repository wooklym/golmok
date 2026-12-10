#include "Look/GolmokLookSubsystem.h"

#include "Audio/GolmokAmbienceSubsystem.h"
#include "Dom/JsonObject.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Golmok.h"
#include "InputCoreTypes.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Photo/GolmokPhotoModeSubsystem.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Stats/Stats.h"
#include "Styling/CoreStyle.h"
#include "UI/GolmokMenuSubsystem.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SOverlay.h"
#include "Widgets/Text/STextBlock.h"

// QA8-A. Named namespace: this file is part of the unity build.
namespace GolmokLookDetail
{
	const TCHAR* ConfigFile = TEXT("Golmok/looks.json");
	constexpr int32 ViewportZOrder = 40;
} // namespace GolmokLookDetail

bool UGolmokLookSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	const UWorld* World = Cast<UWorld>(Outer);
	return IsValid(World) && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE);
}

bool UGolmokLookSubsystem::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

int32 UGolmokLookSubsystem::NearestIndex(const TArray<FVector2D>& InPoints, const FVector2D& From, const float InRadiusCm)
{
	int32 Best = INDEX_NONE;
	double BestSq = static_cast<double>(InRadiusCm) * InRadiusCm;
	for (int32 i = 0; i < InPoints.Num(); ++i)
	{
		const double Sq = FVector2D::DistSquared(InPoints[i], From);
		if (Sq <= BestSq)
		{
			BestSq = Sq;
			Best = i;
		}
	}
	return Best;
}

bool UGolmokLookSubsystem::ParsePoints(const FString& Json, TArray<FGolmokLookPoint>& Out, float& OutRadiusCm, float& OutCardSeconds)
{
	TSharedPtr<FJsonObject> Root;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Json);
	if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
	{
		return false;
	}
	const TArray<TSharedPtr<FJsonValue>>* Items = nullptr;
	if (!Root->TryGetArrayField(TEXT("points"), Items) || !Items)
	{
		return false;
	}
	TArray<FGolmokLookPoint> Parsed;
	for (const TSharedPtr<FJsonValue>& Item : *Items)
	{
		const TSharedPtr<FJsonObject>* Object = nullptr;
		if (!Item.IsValid() || !Item->TryGetObject(Object) || !Object || !Object->IsValid())
		{
			return false;
		}
		FGolmokLookPoint Point;
		double X = 0.0;
		double Y = 0.0;
		const TArray<TSharedPtr<FJsonValue>>* Lines = nullptr;
		if (!(*Object)->TryGetStringField(TEXT("id"), Point.Id) || !(*Object)->TryGetStringField(TEXT("name"), Point.Name)
			|| !(*Object)->TryGetNumberField(TEXT("x"), X) || !(*Object)->TryGetNumberField(TEXT("y"), Y)
			|| !(*Object)->TryGetArrayField(TEXT("lines"), Lines) || !Lines || Lines->Num() == 0)
		{
			return false;
		}
		Point.Pos = FVector2D(X, Y);
		for (const TSharedPtr<FJsonValue>& Line : *Lines)
		{
			Point.Lines.Add(Line.IsValid() ? Line->AsString() : FString());
		}
		Parsed.Add(MoveTemp(Point));
	}
	double Number = 0.0;
	if (Root->TryGetNumberField(TEXT("radius_cm"), Number) && Number > 0.0)
	{
		OutRadiusCm = static_cast<float>(Number);
	}
	if (Root->TryGetNumberField(TEXT("card_seconds"), Number) && Number > 0.0)
	{
		OutCardSeconds = static_cast<float>(Number);
	}
	Out = MoveTemp(Parsed);
	return true;
}

bool UGolmokLookSubsystem::IsAlleyMap(const FString& MapName)
{
	return MapName.Contains(TEXT("L_Alley")) || MapName.Contains(TEXT("L_Basemap"));
}

void UGolmokLookSubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	if (!IsAlleyMap(InWorld.GetMapName()))
	{
		return; // the points are level coordinates of the alley map
	}
	FString Text;
	const FString Path = FPaths::Combine(FPaths::ProjectConfigDir(), GolmokLookDetail::ConfigFile);
	if (!FFileHelper::LoadFileToString(Text, *Path) || !ParsePoints(Text, Points, RadiusCm, CardSeconds))
	{
		UE_LOG(LogGolmok, Warning, TEXT("GolmokLook: %s missing or malformed - nothing to look at"), *Path);
		return;
	}
	UE_LOG(LogGolmok, Log, TEXT("GolmokLook: %d look points, radius %.0f cm"), Points.Num(), RadiusCm);
}

void UGolmokLookSubsystem::Deinitialize()
{
	if (HudWidget.IsValid() && ViewportWeak.IsValid())
	{
		ViewportWeak->RemoveViewportWidgetContent(HudWidget.ToSharedRef());
	}
	HudWidget.Reset();
	Super::Deinitialize();
}

int32 UGolmokLookSubsystem::GetSeenCount() const
{
	int32 Count = 0;
	for (const FGolmokLookPoint& Point : Points)
	{
		Count += Point.bSeen ? 1 : 0;
	}
	return Count;
}

bool UGolmokLookSubsystem::LookAtNearest()
{
	if (!Points.IsValidIndex(Near))
	{
		return false;
	}
	FGolmokLookPoint& Point = Points[Near];
	Point.bSeen = true;
	CardTitle = Point.Name;
	CardBody = FString::Join(Point.Lines, TEXT("\n"));
	CardRemaining = CardSeconds;
	if (UGolmokAmbienceSubsystem* Ambience = GetWorld() ? GetWorld()->GetSubsystem<UGolmokAmbienceSubsystem>() : nullptr)
	{
		Ambience->PlayOneShot(TEXT("look"), 0.7f); // QA17-A: a page turn with the card
	}
	UE_LOG(LogGolmok, Log, TEXT("GolmokLook: looked at %s (%d/%d)"), *Point.Id, GetSeenCount(), Points.Num());
	return true;
}

void UGolmokLookSubsystem::EnsureWidget()
{
	UWorld* World = GetWorld();
	UGameViewportClient* Viewport = World ? World->GetGameViewport() : nullptr;
	if (HudWidget.IsValid() || !Viewport || GIsAutomationTesting)
	{
		return;
	}
	const TWeakObjectPtr<UGolmokLookSubsystem> Weak(this);
	const TSharedRef<SWidget> Root = SNew(SOverlay)
		.Visibility(EVisibility::HitTestInvisible)
		// QA36-C: 카드가 주인공을 가리지 않게 왼쪽 아래로.
		+ SOverlay::Slot()
			.HAlign(HAlign_Left)
			.VAlign(VAlign_Bottom)
			.Padding(64.f, 0.f, 0.f, 96.f)
			[
				SNew(SBorder)
					.BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
					.BorderBackgroundColor(FLinearColor(0.02f, 0.02f, 0.03f, 0.82f))
					.Padding(FMargin(28.f, 18.f))
					.Visibility_Lambda([Weak]()
						{
							const UGolmokLookSubsystem* Self = Weak.Get();
							return (Self && Self->CardRemaining > 0.f) ? EVisibility::HitTestInvisible : EVisibility::Collapsed;
						})
					[
						SNew(SVerticalBox)
						+ SVerticalBox::Slot()
							.AutoHeight()
							[
								SNew(STextBlock)
									.Font(FCoreStyle::GetDefaultFontStyle("Bold", 22))
									.ColorAndOpacity(FLinearColor(1.f, 0.93f, 0.75f, 1.f))
									.Text_Lambda([Weak]()
										{
											const UGolmokLookSubsystem* Self = Weak.Get();
											return FText::FromString(Self ? Self->CardTitle : FString());
										})
							]
						+ SVerticalBox::Slot()
							.AutoHeight()
							.Padding(0.f, 8.f, 0.f, 0.f)
							[
								SNew(STextBlock)
									.Font(FCoreStyle::GetDefaultFontStyle("Regular", 17))
									.ColorAndOpacity(FLinearColor(0.93f, 0.93f, 0.9f, 1.f))
									.Text_Lambda([Weak]()
										{
											const UGolmokLookSubsystem* Self = Weak.Get();
											return FText::FromString(Self ? Self->CardBody : FString());
										})
							]
					]
			]
		+ SOverlay::Slot()
			.HAlign(HAlign_Center)
			.VAlign(VAlign_Bottom)
			.Padding(0.f, 0.f, 0.f, 96.f)
			[
				SNew(STextBlock)
					.Font(FCoreStyle::GetDefaultFontStyle("Regular", 18))
					.ColorAndOpacity(FLinearColor(1.f, 1.f, 1.f, 0.95f))
					.ShadowOffset(FVector2D(1.f, 1.f))
					.ShadowColorAndOpacity(FLinearColor(0.f, 0.f, 0.f, 0.8f))
					.Text_Lambda([Weak]()
						{
							const UGolmokLookSubsystem* Self = Weak.Get();
							return FText::FromString(Self ? Self->Hint : FString());
						})
			];
	Viewport->AddViewportWidgetContent(Root, GolmokLookDetail::ViewportZOrder);
	HudWidget = Root;
	ViewportWeak = Viewport;
}

void UGolmokLookSubsystem::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);
	UWorld* World = GetWorld();
	if (Points.Num() == 0 || !IsValid(World))
	{
		return;
	}
	EnsureWidget();
	CardRemaining = FMath::Max(0.f, CardRemaining - DeltaTime);

	APlayerController* PC = World->GetFirstPlayerController();
	const APawn* Pawn = IsValid(PC) ? PC->GetPawn() : nullptr;
	if (!IsValid(Pawn))
	{
		Near = INDEX_NONE;
		Hint.Reset();
		return;
	}
	TArray<FVector2D> Positions;
	Positions.Reserve(Points.Num());
	for (const FGolmokLookPoint& Point : Points)
	{
		Positions.Add(Point.Pos);
	}
	const int32 Now = NearestIndex(Positions, FVector2D(Pawn->GetActorLocation()), RadiusCm);
	if (Now != Near)
	{
		Near = Now;
		if (Near == INDEX_NONE)
		{
			CardRemaining = FMath::Min(CardRemaining, 1.f); // walked away: the card goes soon
		}
	}
	Hint = (Points.IsValidIndex(Near) && CardRemaining <= 0.f)
		? FString::Printf(TEXT("E / 패드 X  살펴보기 · %s%s"), *Points[Near].Name, Points[Near].bSeen ? TEXT("") : TEXT("  ●"))
		: FString();
	// QA9-A: photo mode and the menu use the same keys; no hint, no card and no look while either is up.
	const UGolmokMenuSubsystem* Menu = World->GetSubsystem<UGolmokMenuSubsystem>();
	if (UGolmokPhotoModeSubsystem::IsActiveIn(World) || (Menu && Menu->IsMenuOpen()))
	{
		Hint.Reset();
		CardRemaining = 0.f;
	}
	else if (Points.IsValidIndex(Near) && (PC->WasInputKeyJustPressed(EKeys::E) || PC->WasInputKeyJustPressed(EKeys::Gamepad_FaceButton_Left)))
	{
		LookAtNearest();
	}
}

TStatId UGolmokLookSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UGolmokLookSubsystem, STATGROUP_Tickables);
}
