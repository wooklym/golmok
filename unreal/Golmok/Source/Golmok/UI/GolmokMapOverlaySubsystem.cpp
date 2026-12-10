#include "UI/GolmokMapOverlaySubsystem.h"

#include "Audio/GolmokAmbienceSubsystem.h"
#include "Discovery/GolmokDiscoverySubsystem.h"
#include "Dom/JsonObject.h"
#include "Dom/JsonValue.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "Fonts/FontMeasure.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Golmok.h"
#include "InputCoreTypes.h"
#include "Look/GolmokLookSubsystem.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Photo/GolmokPhotoModeSubsystem.h"
#include "Rendering/DrawElements.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Stats/Stats.h"
#include "Styling/CoreStyle.h"
#include "UI/GolmokMenuSubsystem.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/SOverlay.h"
#include "Widgets/Text/STextBlock.h"

// QA17-C. Named namespace: this file is part of the unity build.
namespace GolmokMapOverlayDetail
{
	const TCHAR* ConfigFile = TEXT("Golmok/discoveries.json");
	constexpr int32 ViewportZOrder = 45;
	constexpr float CanvasWidth = 1100.f;
	constexpr float CanvasHeight = 560.f;
	constexpr float CanvasPadding = 70.f;
	const FLinearColor Amber(1.f, 0.72f, 0.25f, 1.f);
	const FLinearColor Pale(0.93f, 0.93f, 0.9f, 1.f);
	const FLinearColor Dim(0.55f, 0.56f, 0.6f, 1.f);

	/** The drawing itself: walk line, spots, player arrow. */
	class SGolmokMapCanvas : public SLeafWidget
	{
	public:
		SLATE_BEGIN_ARGS(SGolmokMapCanvas) {}
		SLATE_END_ARGS()

		void Construct(const FArguments& InArgs, TWeakObjectPtr<UGolmokMapOverlaySubsystem> InOwner)
		{
			Owner = InOwner;
		}

		virtual FVector2D ComputeDesiredSize(float) const override
		{
			return FVector2D(CanvasWidth, CanvasHeight);
		}

		virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
			FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override
		{
			const UGolmokMapOverlaySubsystem* Map = Owner.Get();
			if (!Map || Map->GetPath().Num() < 2)
			{
				return LayerId;
			}
			const FVector2D Size = AllottedGeometry.GetLocalSize();
			const FBox2D& Box = Map->GetBounds();
			const FSlateBrush* White = FCoreStyle::Get().GetBrush("WhiteBrush");
			const auto At = [&](const FVector2D& Level)
			{
				return FVector2f(UGolmokMapOverlaySubsystem::ToCanvas(Level, Box, Size, CanvasPadding));
			};

			// the lane: a wide dark band with a thin pale line along its middle
			TArray<FVector2f> Line;
			Line.Reserve(Map->GetPath().Num());
			for (const FVector2D& Point : Map->GetPath())
			{
				Line.Add(At(Point));
			}
			FSlateDrawElement::MakeLines(OutDrawElements, LayerId, AllottedGeometry.ToPaintGeometry(), Line,
				ESlateDrawEffect::None, FLinearColor(0.2f, 0.21f, 0.24f, 1.f), true, 16.f);
			FSlateDrawElement::MakeLines(OutDrawElements, LayerId + 1, AllottedGeometry.ToPaintGeometry(), Line,
				ESlateDrawEffect::None, FLinearColor(0.62f, 0.63f, 0.66f, 1.f), true, 2.f);

			// the spots: a filled amber square with its name once found, a hollow ring and "?" before
			const FSlateFontInfo Font = FCoreStyle::GetDefaultFontStyle("Regular", 12);
			const TSharedRef<FSlateFontMeasure> Measure = FSlateApplication::Get().GetRenderer()->GetFontMeasureService();
			TArray<FVector2D> Points;
			TArray<FVector2D> Sizes;
			TArray<FString> Labels;
			for (const FGolmokMapSpot& Spot : Map->GetSpots())
			{
				Labels.Add(Spot.bFound ? Spot.Name : FString(TEXT("?")));
				Points.Add(FVector2D(At(Spot.Pos)));
				Sizes.Add(FVector2D(Measure->Measure(Labels.Last(), Font)) + FVector2D(6.0, 2.0));
			}
			TArray<FVector2D> Lane;
			for (const FVector2f& L : Line)
			{
				Lane.Add(FVector2D(L));
			}
			// QA18: names are placed so that none covers another name, a marker or the walk line
			const TArray<FBox2D> Boxes = UGolmokMapOverlaySubsystem::PlaceLabels(Points, Sizes, Lane, FVector2D(Size));
			for (int32 i = 0; i < Map->GetSpots().Num(); ++i)
			{
				const FGolmokMapSpot& Spot = Map->GetSpots()[i];
				const FVector2f P(Points[i]);
				if (Spot.bFound)
				{
					FSlateDrawElement::MakeBox(OutDrawElements, LayerId + 2,
						AllottedGeometry.ToPaintGeometry(FVector2f(12.f, 12.f), FSlateLayoutTransform(P - FVector2f(6.f, 6.f))),
						White, ESlateDrawEffect::None, Amber);
				}
				else
				{
					TArray<FVector2f> Ring;
					for (int32 k = 0; k <= 16; ++k)
					{
						const float A = 2.f * PI * k / 16.f;
						Ring.Add(P + FVector2f(FMath::Cos(A), FMath::Sin(A)) * 7.f);
					}
					FSlateDrawElement::MakeLines(OutDrawElements, LayerId + 2, AllottedGeometry.ToPaintGeometry(), Ring,
						ESlateDrawEffect::None, Dim, true, 2.f);
				}
				const FBox2D& NameBox = Boxes[i];
				const FVector2D Near(FMath::Clamp(Points[i].X, NameBox.Min.X, NameBox.Max.X), FMath::Clamp(Points[i].Y, NameBox.Min.Y, NameBox.Max.Y));
				if (FVector2D::Distance(Near, Points[i]) > 22.0) // a name that had to move away keeps a thin line to its marker
				{
					TArray<FVector2f> Leader;
					Leader.Add(P);
					Leader.Add(FVector2f(Near));
					FSlateDrawElement::MakeLines(OutDrawElements, LayerId + 2, AllottedGeometry.ToPaintGeometry(), Leader,
						ESlateDrawEffect::None, Dim, true, 1.f);
				}
				FSlateDrawElement::MakeText(OutDrawElements, LayerId + 3,
					AllottedGeometry.ToPaintGeometry(FVector2f(NameBox.GetSize()), FSlateLayoutTransform(FVector2f(NameBox.Min) + FVector2f(3.f, 1.f))),
					Labels[i], Font, ESlateDrawEffect::None, Spot.bFound ? Pale : Dim);
			}

			// QA18: a 50 m scale bar bottom left, and which way is north top right (level -Y is up the canvas)
			const float Bar = static_cast<float>(UGolmokMapOverlaySubsystem::ToCanvas(FVector2D(5000.0, 0.0), Box, FVector2D(Size), CanvasPadding).X
				- UGolmokMapOverlaySubsystem::ToCanvas(FVector2D(0.0, 0.0), Box, FVector2D(Size), CanvasPadding).X);
			const FVector2f BarAt(24.f, Size.Y - 22.f);
			TArray<FVector2f> BarLine;
			BarLine.Add(BarAt + FVector2f(0.f, -6.f));
			BarLine.Add(BarAt);
			BarLine.Add(BarAt + FVector2f(Bar, 0.f));
			BarLine.Add(BarAt + FVector2f(Bar, -6.f));
			FSlateDrawElement::MakeLines(OutDrawElements, LayerId + 3, AllottedGeometry.ToPaintGeometry(), BarLine,
				ESlateDrawEffect::None, Pale, true, 2.f);
			FSlateDrawElement::MakeText(OutDrawElements, LayerId + 3,
				AllottedGeometry.ToPaintGeometry(FVector2f(80.f, 20.f), FSlateLayoutTransform(BarAt + FVector2f(Bar + 10.f, -15.f))),
				FString(TEXT("50 m")), Font, ESlateDrawEffect::None, Pale);
			const FVector2f North(Size.X - 40.f, 44.f);
			TArray<FVector2f> NorthLine;
			NorthLine.Add(North + FVector2f(-7.f, -14.f));
			NorthLine.Add(North + FVector2f(0.f, -28.f));
			NorthLine.Add(North + FVector2f(7.f, -14.f));
			NorthLine.Add(North + FVector2f(0.f, -28.f));
			NorthLine.Add(North + FVector2f(0.f, -2.f));
			FSlateDrawElement::MakeLines(OutDrawElements, LayerId + 3, AllottedGeometry.ToPaintGeometry(), NorthLine,
				ESlateDrawEffect::None, Pale, true, 2.f);
			FSlateDrawElement::MakeText(OutDrawElements, LayerId + 3,
				AllottedGeometry.ToPaintGeometry(FVector2f(30.f, 20.f), FSlateLayoutTransform(North + FVector2f(-7.f, 0.f))),
				FString(TEXT("북")), Font, ESlateDrawEffect::None, Pale);

			// the player: an arrow head pointing where the character looks
			const FVector2f Me = At(Map->GetPlayerPos());
			const float Yaw = FMath::DegreesToRadians(Map->GetPlayerYaw());
			const FVector2f Ahead(FMath::Cos(Yaw), FMath::Sin(Yaw));
			const FVector2f Side(-Ahead.Y, Ahead.X);
			TArray<FVector2f> Arrow;
			Arrow.Add(Me + Ahead * 13.f);
			Arrow.Add(Me - Ahead * 8.f + Side * 8.f);
			Arrow.Add(Me - Ahead * 3.f);
			Arrow.Add(Me - Ahead * 8.f - Side * 8.f);
			Arrow.Add(Me + Ahead * 13.f);
			FSlateDrawElement::MakeLines(OutDrawElements, LayerId + 4, AllottedGeometry.ToPaintGeometry(), Arrow,
				ESlateDrawEffect::None, FLinearColor::White, true, 3.f);
			return LayerId + 4;
		}

	private:
		TWeakObjectPtr<UGolmokMapOverlaySubsystem> Owner;
	};
} // namespace GolmokMapOverlayDetail

bool UGolmokMapOverlaySubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	const UWorld* World = Cast<UWorld>(Outer);
	return IsValid(World) && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE);
}

bool UGolmokMapOverlaySubsystem::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

bool UGolmokMapOverlaySubsystem::ParseMap(const FString& Json, TArray<FVector2D>& OutPath, TArray<FGolmokMapSpot>& OutSpots)
{
	TSharedPtr<FJsonObject> Root;
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Json);
	if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
	{
		return false;
	}
	const TArray<TSharedPtr<FJsonValue>>* PathValues = nullptr;
	const TArray<TSharedPtr<FJsonValue>>* SpotValues = nullptr;
	if (!Root->TryGetArrayField(TEXT("walk_path"), PathValues) || !Root->TryGetArrayField(TEXT("spots"), SpotValues))
	{
		return false;
	}
	TArray<FVector2D> ParsedPath;
	for (const TSharedPtr<FJsonValue>& Value : *PathValues)
	{
		const TArray<TSharedPtr<FJsonValue>>* Pair = nullptr;
		if (!Value.IsValid() || !Value->TryGetArray(Pair) || Pair->Num() != 2)
		{
			return false;
		}
		ParsedPath.Add(FVector2D((*Pair)[0]->AsNumber(), (*Pair)[1]->AsNumber()));
	}
	TArray<FGolmokMapSpot> ParsedSpots;
	for (const TSharedPtr<FJsonValue>& Value : *SpotValues)
	{
		const TSharedPtr<FJsonObject>* Object = nullptr;
		FGolmokMapSpot Spot;
		double X = 0.0;
		double Y = 0.0;
		if (!Value.IsValid() || !Value->TryGetObject(Object) || !(*Object)->TryGetStringField(TEXT("id"), Spot.Id)
			|| !(*Object)->TryGetStringField(TEXT("name"), Spot.Name) || !(*Object)->TryGetNumberField(TEXT("x"), X)
			|| !(*Object)->TryGetNumberField(TEXT("y"), Y))
		{
			return false;
		}
		Spot.Pos = FVector2D(X, Y);
		ParsedSpots.Add(MoveTemp(Spot));
	}
	if (ParsedPath.Num() < 2)
	{
		return false;
	}
	OutPath = MoveTemp(ParsedPath);
	OutSpots = MoveTemp(ParsedSpots);
	return true;
}

FBox2D UGolmokMapOverlaySubsystem::BoundsOf(const TArray<FVector2D>& InPath, const TArray<FGolmokMapSpot>& InSpots)
{
	FBox2D Box(ForceInit);
	for (const FVector2D& Point : InPath)
	{
		Box += Point;
	}
	for (const FGolmokMapSpot& Spot : InSpots)
	{
		Box += Spot.Pos;
	}
	return Box;
}

FVector2D UGolmokMapOverlaySubsystem::ToCanvas(const FVector2D& Level, const FBox2D& InBounds, const FVector2D& CanvasSize, const float Padding)
{
	const FVector2D Extent = InBounds.GetSize();
	const FVector2D Room(FMath::Max(1.0, CanvasSize.X - 2.0 * Padding), FMath::Max(1.0, CanvasSize.Y - 2.0 * Padding));
	const double Scale = FMath::Min(Room.X / FMath::Max(1.0, Extent.X), Room.Y / FMath::Max(1.0, Extent.Y));
	return CanvasSize / 2.0 + (Level - InBounds.GetCenter()) * Scale;
}

TArray<FBox2D> UGolmokMapOverlaySubsystem::PlaceLabels(const TArray<FVector2D>& Points, const TArray<FVector2D>& Sizes,
	const TArray<FVector2D>& Obstacles, const FVector2D& CanvasSize)
{
	static const FVector2D Dirs[] = {FVector2D(0, -1), FVector2D(0, 1), FVector2D(1, 0), FVector2D(-1, 0),
		FVector2D(1, -1), FVector2D(-1, -1), FVector2D(1, 1), FVector2D(-1, 1)};
	const double Marker = 9.0;	 // half of the clear square round a point
	const double LaneHalf = 5.0; // half of the clear square round a point of the walk line
	const FBox2D Canvas(FVector2D::ZeroVector, CanvasSize);
	TArray<FBox2D> Out;
	const int32 Count = FMath::Min(Points.Num(), Sizes.Num());
	for (int32 i = 0; i < Count; ++i)
	{
		const FVector2D Half = Sizes[i] / 2.0;
		const auto BoxAt = [&](const FVector2D& Dir, const int32 Ring)
		{
			const double Gap = Marker + 5.0 + 18.0 * Ring;
			const FVector2D Centre = Points[i] + FVector2D(Dir.X * (Gap + Half.X), Dir.Y * (Gap + Half.Y));
			return FBox2D(Centre - Half, Centre + Half);
		};
		const auto Free = [&](const FBox2D& Box)
		{
			if (!Canvas.IsInside(Box.Min) || !Canvas.IsInside(Box.Max))
			{
				return false;
			}
			for (const FBox2D& Other : Out)
			{
				// QA33-B: 4 px of air between labels
				if (Box.Intersect(Other.ExpandBy(4.0)))
				{
					return false;
				}
			}
			for (const FVector2D& Point : Points)
			{
				if (Box.Intersect(FBox2D(Point - FVector2D(Marker, Marker), Point + FVector2D(Marker, Marker))))
				{
					return false;
				}
			}
			for (const FVector2D& Point : Obstacles)
			{
				if (Box.Intersect(FBox2D(Point - FVector2D(LaneHalf, LaneHalf), Point + FVector2D(LaneHalf, LaneHalf))))
				{
					return false;
				}
			}
			return true;
		};
		FBox2D Chosen = BoxAt(Dirs[0], 0);
		bool bPlaced = false;
		for (int32 Ring = 0; Ring < 4 && !bPlaced; ++Ring)
		{
			for (const FVector2D& Dir : Dirs)
			{
				const FBox2D Box = BoxAt(Dir, Ring);
				if (Free(Box))
				{
					Chosen = Box;
					bPlaced = true;
					break;
				}
			}
		}
		Out.Add(Chosen);
	}
	return Out;
}

void UGolmokMapOverlaySubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	if (!UGolmokLookSubsystem::IsAlleyMap(InWorld.GetMapName()))
	{
		return; // the map is a drawing of the alley
	}
	FString Text;
	const FString File = FPaths::Combine(FPaths::ProjectConfigDir(), GolmokMapOverlayDetail::ConfigFile);
	if (!FFileHelper::LoadFileToString(Text, *File) || !ParseMap(Text, Path, Spots))
	{
		UE_LOG(LogGolmok, Warning, TEXT("GolmokMap: %s missing or malformed - no map"), *File);
		return;
	}
	Bounds = BoundsOf(Path, Spots);
	UE_LOG(LogGolmok, Log, TEXT("GolmokMap: %d path points, %d spots"), Path.Num(), Spots.Num());
}

void UGolmokMapOverlaySubsystem::Deinitialize()
{
	if (Widget.IsValid() && ViewportWeak.IsValid())
	{
		ViewportWeak->RemoveViewportWidgetContent(Widget.ToSharedRef());
	}
	Widget.Reset();
	Super::Deinitialize();
}

int32 UGolmokMapOverlaySubsystem::GetFoundCount() const
{
	int32 Count = 0;
	for (const FGolmokMapSpot& Spot : Spots)
	{
		Count += Spot.bFound ? 1 : 0;
	}
	return Count;
}

void UGolmokMapOverlaySubsystem::SetOpen(const bool bValue)
{
	if (bOpen == bValue || (bValue && Path.Num() < 2))
	{
		return;
	}
	bOpen = bValue;
	UE_LOG(LogGolmok, Log, TEXT("GolmokMap: %s (%d/%d found)"), bOpen ? TEXT("open") : TEXT("closed"), GetFoundCount(), Spots.Num());
	if (UGolmokAmbienceSubsystem* Ambience = GetWorld() ? GetWorld()->GetSubsystem<UGolmokAmbienceSubsystem>() : nullptr)
	{
		Ambience->PlayOneShot(bOpen ? TEXT("ui_open") : TEXT("ui_close"), 0.6f, true);
	}
}

void UGolmokMapOverlaySubsystem::EnsureWidget()
{
	UWorld* World = GetWorld();
	UGameViewportClient* Viewport = World ? World->GetGameViewport() : nullptr;
	if (Widget.IsValid() || !Viewport || GIsAutomationTesting)
	{
		return;
	}
	const TWeakObjectPtr<UGolmokMapOverlaySubsystem> Weak(this);
	const TSharedRef<SWidget> Root = SNew(SOverlay)
		.Visibility_Lambda([Weak]()
			{
				const UGolmokMapOverlaySubsystem* Self = Weak.Get();
				return (Self && Self->IsOpen()) ? EVisibility::HitTestInvisible : EVisibility::Collapsed;
			})
		+ SOverlay::Slot()
			.HAlign(HAlign_Center)
			.VAlign(VAlign_Center)
			[
				SNew(SBorder)
					.BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
					.BorderBackgroundColor(FLinearColor(0.03f, 0.03f, 0.04f, 0.9f))
					.Padding(FMargin(28.f, 20.f))
					[
						SNew(SVerticalBox)
						+ SVerticalBox::Slot()
							.AutoHeight()
							[
								SNew(SHorizontalBox)
								+ SHorizontalBox::Slot()
									.FillWidth(1.f)
									[
										SNew(STextBlock)
											.Font(FCoreStyle::GetDefaultFontStyle("Bold", 24))
											.ColorAndOpacity(FLinearColor(1.f, 0.93f, 0.75f, 1.f))
											.Text(FText::FromString(TEXT("골목 지도")))
									]
								+ SHorizontalBox::Slot()
									.AutoWidth()
									.VAlign(VAlign_Bottom)
									[
										SNew(STextBlock)
											.Font(FCoreStyle::GetDefaultFontStyle("Regular", 16))
											.ColorAndOpacity(GolmokMapOverlayDetail::Pale)
											.Text_Lambda([Weak]()
												{
													const UGolmokMapOverlaySubsystem* Self = Weak.Get();
													return FText::FromString(Self
														? FString::Printf(TEXT("찾은 장소 %d / %d"), Self->GetFoundCount(), Self->GetSpots().Num())
														: FString());
												})
									]
							]
						+ SVerticalBox::Slot()
							.AutoHeight()
							.Padding(0.f, 10.f, 0.f, 10.f)
							[
								SNew(SBox)
									.WidthOverride(GolmokMapOverlayDetail::CanvasWidth)
									.HeightOverride(GolmokMapOverlayDetail::CanvasHeight)
									[
										SNew(GolmokMapOverlayDetail::SGolmokMapCanvas, Weak)
									]
							]
						+ SVerticalBox::Slot()
							.AutoHeight()
							[
								SNew(STextBlock)
									.Font(FCoreStyle::GetDefaultFontStyle("Regular", 14))
									.ColorAndOpacity(GolmokMapOverlayDetail::Dim)
									.Text(FText::FromString(TEXT("■ 찾은 장소    ○ 아직 못 찾은 장소    ➤ 지금 있는 곳        M / 십자키 위: 닫기")))
							]
					]
			];
	Viewport->AddViewportWidgetContent(Root, GolmokMapOverlayDetail::ViewportZOrder);
	Widget = Root;
	ViewportWeak = Viewport;
}

void UGolmokMapOverlaySubsystem::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);
	UWorld* World = GetWorld();
	if (Path.Num() < 2 || !IsValid(World))
	{
		return;
	}
	EnsureWidget();
	APlayerController* PC = World->GetFirstPlayerController();
	const APawn* Pawn = IsValid(PC) ? PC->GetPawn() : nullptr;
	if (!IsValid(Pawn))
	{
		SetOpen(false);
		return;
	}
	PlayerPos = FVector2D(Pawn->GetActorLocation());
	PlayerYaw = static_cast<float>(PC->GetControlRotation().Yaw);
	if (const UGolmokDiscoverySubsystem* Discovery = World->GetSubsystem<UGolmokDiscoverySubsystem>())
	{
		for (FGolmokMapSpot& Spot : Spots)
		{
			Spot.bFound = Discovery->IsSpotFound(Spot.Id);
		}
	}
	// the menu and photo mode use the whole screen: the map gives way to them
	const UGolmokMenuSubsystem* Menu = World->GetSubsystem<UGolmokMenuSubsystem>();
	if (UGolmokPhotoModeSubsystem::IsActiveIn(World) || (Menu && Menu->IsMenuOpen()))
	{
		SetOpen(false);
	}
	else if (PC->WasInputKeyJustPressed(EKeys::M) || PC->WasInputKeyJustPressed(EKeys::Gamepad_DPad_Up))
	{
		SetOpen(!bOpen);
	}
}

TStatId UGolmokMapOverlaySubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UGolmokMapOverlaySubsystem, STATGROUP_Tickables);
}
