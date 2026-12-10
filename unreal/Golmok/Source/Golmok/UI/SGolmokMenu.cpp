#include "UI/SGolmokMenu.h"

#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SSlider.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Text/STextBlock.h"
#include "Styling/CoreStyle.h"
#include "InputCoreTypes.h"
// QA21-C: the credits header reads the project version from the game ini instead of a literal.
#include "Misc/ConfigCacheIni.h"
// QA22-C: the camera auto-follow toggle reads and writes a console variable.
#include "HAL/IConsoleManager.h"

// QA1-U, QA7-D. Named namespace: this file is part of the unity build.
namespace GolmokMenuUi
{
	constexpr float ButtonWidth = 320.f;
	constexpr float LabelWidth = 96.f;
	constexpr float SliderWidth = 224.f;

	/** One look for every button: same width, dark face, lighter on hover, text centred. */
	static TSharedRef<SWidget> MakeMenuButton(const TAttribute<FText>& Label, const FSimpleDelegate& Action, const int32 FontSize = 24, TSharedPtr<SWidget>* OutButton = nullptr)
	{
		const FSimpleDelegate Bound = Action;
		TSharedPtr<SButton> Button;
		TSharedRef<SWidget> Row = SNew(SBox)
			.WidthOverride(ButtonWidth)
			[
				SAssignNew(Button, SButton)
					.HAlign(HAlign_Center)
					.VAlign(VAlign_Center)
					.ContentPadding(FMargin(12.f, 8.f))
					.ButtonColorAndOpacity(FLinearColor(0.16f, 0.17f, 0.2f, 1.f))
					.OnClicked_Lambda([Bound]()
						{
							Bound.ExecuteIfBound();
							return FReply::Handled();
						})
					[
						SNew(STextBlock)
							.Text(Label)
							.ColorAndOpacity(FLinearColor(0.95f, 0.95f, 0.92f, 1.f))
							.Font(FCoreStyle::GetDefaultFontStyle("Regular", FontSize))
					]
			];
		// QA14-B: the button that has keyboard / pad focus is amber, so the selection is visible.
		Button->SetBorderBackgroundColor(TAttribute<FSlateColor>::CreateLambda([Weak = TWeakPtr<SButton>(Button)]()
			{
				const TSharedPtr<SButton> Pinned = Weak.Pin();
				return FSlateColor(Pinned.IsValid() && Pinned->HasKeyboardFocus() ? FLinearColor(0.5f, 0.36f, 0.1f, 1.f) : FLinearColor(0.16f, 0.17f, 0.2f, 1.f));
			}));
		if (OutButton)
		{
			*OutButton = Button;
		}
		return Row;
	}

	static TSharedRef<SWidget> MakeMenuButton(const TCHAR* Label, const FSimpleDelegate& Action, TSharedPtr<SWidget>* OutButton = nullptr)
	{
		return MakeMenuButton(TAttribute<FText>(FText::FromString(FString(Label))), Action, 24, OutButton);
	}

	/** A settings row: label on the left, slider on the right, as wide as a button. */
	static TSharedRef<SWidget> MakeSliderRow(const TCHAR* Label, const float Min, const float Max, const float Value, const FOnFloatValueChanged& Changed)
	{
		// QA25-B: the current value shows as text right of the slider, so the setting is readable.
		const TSharedRef<float> Current = MakeShared<float>(FMath::Clamp(Value, Min, Max));
		return SNew(SBox)
			.WidthOverride(ButtonWidth)
			[
				SNew(SHorizontalBox)
				+ SHorizontalBox::Slot()
					.AutoWidth()
					.VAlign(VAlign_Center)
					[
						SNew(SBox)
							.WidthOverride(LabelWidth)
							[
								SNew(STextBlock)
									.Text(FText::FromString(FString(Label)))
									.Font(FCoreStyle::GetDefaultFontStyle("Regular", 16))
							]
					]
				+ SHorizontalBox::Slot()
					.AutoWidth()
					.VAlign(VAlign_Center)
					[
						SNew(SBox)
							.WidthOverride(SliderWidth)
							[
								SNew(SSlider)
									.MinValue(Min)
									.MaxValue(Max)
									.Value(FMath::Clamp(Value, Min, Max))
									.RequiresControllerLock(false) // QA14-B: left / right move it at once, up / down leave it
									.OnValueChanged_Lambda([Current, Changed](float NewValue)
										{
											*Current = NewValue;
											Changed.ExecuteIfBound(NewValue);
										})
							]
					]
				+ SHorizontalBox::Slot()
					.AutoWidth()
					.VAlign(VAlign_Center)
					[
						// Fixed width so the slider never shifts when the digits change.
						SNew(SBox)
							.WidthOverride(60.f)
							[
								SNew(STextBlock)
									.Font(FCoreStyle::GetDefaultFontStyle("Regular", 16))
									.Text_Lambda([Current, Max]()
										{
											if (Max <= 1.f)
											{
												return FText::FromString(
													FString::Printf(TEXT("%d%%"), FMath::RoundToInt(*Current * 100.f)));
											}
											return FText::FromString(FString::Printf(TEXT("%.1fx"), *Current));
										})
							]
					]
			];
	}
}

FString SGolmokMenu::QualityLabel(const int32 Level)
{
	static const TCHAR* Names[] = {TEXT("낮음"), TEXT("보통"), TEXT("높음"), TEXT("최고")};
	return Names[FMath::Clamp(Level, 0, 3)];
}

int32 SGolmokMenu::NextQuality(const int32 Level)
{
	return (FMath::Clamp(Level, 0, 3) + 1) % 4;
}

FString SGolmokMenu::FrameCapLabel(const int32 Fps)
{
	if (Fps <= 0)
	{
		return FString(TEXT("제한 없음"));
	}
	return FString::FromInt(Fps);
}

int32 SGolmokMenu::NextFrameCap(const int32 Fps)
{
	if (Fps == 30)
	{
		return 60;
	}
	if (Fps == 60)
	{
		return 120;
	}
	if (Fps == 120)
	{
		return 0;
	}
	if (Fps <= 0)
	{
		return 30;
	}
	return 60;
}

FText SGolmokMenu::NewGameLabel() const
{
	return FText::FromString(bConfirmNewGame ? TEXT("정말 지우고 시작?") : TEXT("새로 시작"));
}

void SGolmokMenu::PressNewGame()
{
	if (!bConfirmNewGame)
	{
		bConfirmNewGame = true; // the label now asks; nothing is deleted yet
		return;
	}
	OnNewGame.ExecuteIfBound();
}

// QA20: the credits replace the control hints in the same text block while shown.
FText SGolmokMenu::HintOrCredits() const
{
	if (!bShowCredits)
	{
		return FText::FromString(TEXT("이동 WASD / 왼쪽 스틱    시점 마우스 / 오른쪽 스틱\n달리기 Shift / 왼쪽 스틱 누르기(L3)    점프 Space / 패드 A\n살펴보기 E / 패드 X    지도 M / 십자키 위\n사진 모드 P    메뉴 Esc 또는 Tab"));
	}
	// QA21-C: the version comes from the project settings, not a literal in this text.
	FString Version;
	GConfig->GetString(
		TEXT("/Script/EngineSettings.GeneralProjectSettings"), TEXT("ProjectVersion"), Version, GGameIni);
	const FString Header = FString::Printf(TEXT("골목 %s · 지어낸 골목을 걷는 산책 게임"), *Version);
	const FString Lines = TEXT(
		"건물: Quaternius Downtown City MegaKit (CC0)\n"
		"소품·재질: Poly Haven, ambientCG, Kenney (CC0)\n"
		"소리: Freesound 의 CC0 녹음 (RyanKingArt, TRP, Ornitorrinco, Greaseball, kyles 외)\n"
		"캐릭터: Microsoft Rocketbox Avatar Library (MIT, Copyright Microsoft)\n"
		"엔진: Unreal Engine 5.8\n"
		"모든 건물·소품·소리는 CC0, 캐릭터는 MIT 라이선스입니다");
	return FText::FromString(Header + TEXT("\n") + Lines);
}

void SGolmokMenu::ToggleCredits()
{
	bShowCredits = !bShowCredits;
}

// QA21-C: the button says what pressing it will show, so the current side is visible.
FText SGolmokMenu::CreditsButtonText() const
{
	return FText::FromString(bShowCredits ? TEXT("조작 안내 보기") : TEXT("만든 것들 보기"));
}

void SGolmokMenu::Construct(const FArguments& InArgs)
{
	Mode = InArgs._Mode;
	OnStart = InArgs._OnStart;
	OnNewGame = InArgs._OnNewGame;
	OnResume = InArgs._OnResume;
	OnQuit = InArgs._OnQuit;
	OnVolumeChanged = InArgs._OnVolumeChanged;
	OnSensitivityChanged = InArgs._OnSensitivityChanged;
	OnQualityChanged = InArgs._OnQualityChanged;
	OnFrameCapChanged = InArgs._OnFrameCapChanged;
	OnFullscreenChanged = InArgs._OnFullscreenChanged;
	OnTitle = InArgs._OnTitle;
	Quality = FMath::Clamp(InArgs._InitialQuality, 0, 3);
	FrameCap = InArgs._InitialFrameCap;
	bFullscreen = InArgs._InitialFullscreen;
	const float InitialVolume = InArgs._InitialVolume;

	TSharedRef<SVerticalBox> MenuBox = SNew(SVerticalBox)
		+ SVerticalBox::Slot()
			.AutoHeight()
			.HAlign(HAlign_Center)
			[
				SNew(STextBlock)
					.Text(FText::FromString(TEXT("골목")))
					.Font(FCoreStyle::GetDefaultFontStyle("Bold", 56))
			]
		+ SVerticalBox::Slot()
			.AutoHeight()
			.HAlign(HAlign_Center)
			.Padding(0.f, 4.f, 0.f, 24.f)
			[
				SNew(STextBlock)
					.Text(FText::FromString(TEXT("골목 산책")))
					.Font(FCoreStyle::GetDefaultFontStyle("Regular", 20))
			];

	if (Mode == EGolmokMenuMode::Title)
	{
		MenuBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 8.f)
		[
			GolmokMenuUi::MakeMenuButton(InArgs._HasProgress ? TEXT("이어하기") : TEXT("시작"), OnStart, &FirstButton)
		];
		// QA13-G: start over (the found places are forgotten) - only when there is progress to lose.
		if (InArgs._HasProgress && InArgs._OnNewGame.IsBound())
		{
			MenuBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 8.f)
			[
				GolmokMenuUi::MakeMenuButton(TAttribute<FText>::CreateSP(this, &SGolmokMenu::NewGameLabel), FSimpleDelegate::CreateSP(this, &SGolmokMenu::PressNewGame))
			];
		}
	}
	else
	{
		MenuBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 8.f)
		[
			GolmokMenuUi::MakeMenuButton(TEXT("계속"), OnResume, &FirstButton)
		];
	}
	if (Mode == EGolmokMenuMode::Pause && OnTitle.IsBound())
	{
		MenuBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 8.f)
		[
			GolmokMenuUi::MakeMenuButton(TEXT("처음 화면으로"), OnTitle)
		];
	}
	MenuBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 8.f)
	[
		GolmokMenuUi::MakeMenuButton(TEXT("끝내기"), OnQuit)
	];

	// QA58-A: the settings rows live in their own box, folded away in the pause menu until asked for.
	bShowSettings = Mode == EGolmokMenuMode::Title;
	TSharedRef<SVerticalBox> SettingsBox = SNew(SVerticalBox);
	// QA70-B: settings in three tabs (screen, sound, controls)
	TSharedRef<SVerticalBox> ScreenBox = SNew(SVerticalBox);
	TSharedRef<SVerticalBox> SoundBox = SNew(SVerticalBox);
	TSharedRef<SVerticalBox> ControlBox = SNew(SVerticalBox);
	auto MakeTab = [this](const TCHAR* Label, const int32 Index) -> TSharedRef<SWidget>
	{
		const FString TabLabel(Label);
		return SNew(SButton)
			.ContentPadding(FMargin(18.f, 6.f))
			.ButtonColorAndOpacity_Lambda([this, Index]()
				{
					return FSlateColor(SettingsTab == Index ? FLinearColor(0.55f, 0.42f, 0.18f, 1.f) : FLinearColor(0.12f, 0.13f, 0.15f, 1.f)); // QA71-B: amber = the chosen tab
				})
			.OnClicked_Lambda([this, Index]()
				{
					SettingsTab = Index;
					return FReply::Handled();
				})
			[
				SNew(STextBlock)
					.Text(FText::FromString(TabLabel))
					.ColorAndOpacity(FLinearColor(0.95f, 0.95f, 0.92f, 1.f))
					.Font(FCoreStyle::GetDefaultFontStyle("Regular", 16))
			];
	};
	SettingsBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 2.f, 0.f, 6.f)
	[
		SNew(SHorizontalBox)
		+ SHorizontalBox::Slot().AutoWidth().Padding(3.f)
		[
			MakeTab(TEXT("화면"), 0)
		]
		+ SHorizontalBox::Slot().AutoWidth().Padding(3.f)
		[
			MakeTab(TEXT("소리"), 1)
		]
		+ SHorizontalBox::Slot().AutoWidth().Padding(3.f)
		[
			MakeTab(TEXT("조작"), 2)
		]
	];
	// QA71-D: how to step the tabs
	SettingsBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 0.f, 0.f, 4.f)
	[
		SNew(STextBlock)
			.Text(FText::FromString(TEXT("탭 넘기기  Q / E  ·  패드 LB / RB")))
			.ColorAndOpacity(FLinearColor(0.6f, 0.6f, 0.58f, 1.f))
			.Font(FCoreStyle::GetDefaultFontStyle("Regular", 11))
	];
	SettingsBox->AddSlot().AutoHeight().HAlign(HAlign_Center)
	[
		SNew(SBox)
			.Visibility_Lambda([this]()
				{
					return SettingsTab == 0 ? EVisibility::Visible : EVisibility::Collapsed;
				})
		[
			ScreenBox
		]
	];
	SettingsBox->AddSlot().AutoHeight().HAlign(HAlign_Center)
	[
		SNew(SBox)
			.Visibility_Lambda([this]()
				{
					return SettingsTab == 1 ? EVisibility::Visible : EVisibility::Collapsed;
				})
		[
			SoundBox
		]
	];
	SettingsBox->AddSlot().AutoHeight().HAlign(HAlign_Center)
	[
		SNew(SBox)
			.Visibility_Lambda([this]()
				{
					return SettingsTab == 2 ? EVisibility::Visible : EVisibility::Collapsed;
				})
		[
			ControlBox
		]
	];
	// QA2-G, QA7-D: settings — volume, look sensitivity, picture quality, fullscreen.
	MenuBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 20.f, 0.f, 4.f)
	[
		SNew(STextBlock)
			.Text(FText::FromString(TEXT("설정")))
			.ColorAndOpacity(FLinearColor(0.7f, 0.7f, 0.68f, 1.f))
			.Font(FCoreStyle::GetDefaultFontStyle("Regular", 14))
	];
	SoundBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 4.f)
	[
		GolmokMenuUi::MakeSliderRow(TEXT("음량"), 0.f, 1.f, InitialVolume, OnVolumeChanged)
	];
	ControlBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 4.f)
	[
		GolmokMenuUi::MakeSliderRow(TEXT("시점 감도"), 0.3f, 2.f, InArgs._InitialSensitivity, OnSensitivityChanged)
	];
	ScreenBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 6.f, 0.f, 4.f)
	[
		GolmokMenuUi::MakeMenuButton(
			TAttribute<FText>::CreateLambda([this]() { return FText::FromString(FString::Printf(TEXT("화질: %s"), *QualityLabel(Quality))); }),
			FSimpleDelegate::CreateLambda([this]()
				{
					Quality = NextQuality(Quality);
					OnQualityChanged.ExecuteIfBound(Quality);
				}),
			16)
	];
	ScreenBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 6.f, 0.f, 4.f)
	[
		GolmokMenuUi::MakeMenuButton(
			TAttribute<FText>::CreateLambda([this]() { return FText::FromString(FString::Printf(TEXT("프레임 상한: %s"), *FrameCapLabel(FrameCap))); }),
			FSimpleDelegate::CreateLambda([this]()
				{
					FrameCap = NextFrameCap(FrameCap);
					OnFrameCapChanged.ExecuteIfBound(FrameCap);
				}),
			16)
	];
	// QA52-C: invert looking up and down (console variable; saved by UGolmokMenuSubsystem::bInvertY).
	auto FindInvertYCVar = []() { return IConsoleManager::Get().FindConsoleVariable(TEXT("golmok.Cam.InvertY")); };
	ControlBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 4.f)
	[
		GolmokMenuUi::MakeMenuButton(
			TAttribute<FText>::CreateLambda([FindInvertYCVar]()
				{
					const IConsoleVariable* CVar = FindInvertYCVar();
					const bool bOn = CVar && CVar->GetInt() != 0;
					return FText::FromString(bOn ? TEXT("시점 세로 반전: 켬") : TEXT("시점 세로 반전: 끔"));
				}),
			FSimpleDelegate::CreateLambda([FindInvertYCVar]()
				{
					if (IConsoleVariable* CVar = FindInvertYCVar())
					{
						CVar->Set(CVar->GetInt() == 0 ? 1 : 0, ECVF_SetByGameSetting);
					}
				}),
			16)
	];
	// QA52-C: vertical sync (console variable r.VSync; saved by UGolmokMenuSubsystem::bVSync).
	auto FindVSyncCVar = []() { return IConsoleManager::Get().FindConsoleVariable(TEXT("r.VSync")); };
	ScreenBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 4.f)
	[
		GolmokMenuUi::MakeMenuButton(
			TAttribute<FText>::CreateLambda([FindVSyncCVar]()
				{
					const IConsoleVariable* CVar = FindVSyncCVar();
					const bool bOn = CVar && CVar->GetInt() != 0;
					return FText::FromString(bOn ? TEXT("수직 동기화: 켬") : TEXT("수직 동기화: 끔"));
				}),
			FSimpleDelegate::CreateLambda([FindVSyncCVar]()
				{
					if (IConsoleVariable* CVar = FindVSyncCVar())
					{
						CVar->Set(CVar->GetInt() == 0 ? 1 : 0, ECVF_SetByGameSetting);
					}
				}),
			16)
	];
	// QA22-C: camera auto-follow on/off, wired to the console variable only (saved by UGolmokMenuSubsystem::bCameraAutoFollow).
	auto FindAutoFollowCVar = []() { return IConsoleManager::Get().FindConsoleVariable(TEXT("golmok.Cam.AutoFollow")); };
	ControlBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 4.f)
	[
		GolmokMenuUi::MakeMenuButton(
			TAttribute<FText>::CreateLambda([FindAutoFollowCVar]()
				{
					const IConsoleVariable* CVar = FindAutoFollowCVar();
					const bool bOn = !CVar || CVar->GetInt() != 0;
					return FText::FromString(bOn ? TEXT("카메라 따라가기: 켬") : TEXT("카메라 따라가기: 끔"));
				}),
			FSimpleDelegate::CreateLambda([FindAutoFollowCVar]()
				{
					if (IConsoleVariable* CVar = FindAutoFollowCVar())
					{
						CVar->Set(CVar->GetInt() == 0 ? 1 : 0, ECVF_SetByGameSetting);
					}
				}),
			16)
	];
	ScreenBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 4.f)
	[
		GolmokMenuUi::MakeMenuButton(
			TAttribute<FText>::CreateLambda([this]() { return FText::FromString(bFullscreen ? TEXT("화면: 전체 화면") : TEXT("화면: 창")); }),
			FSimpleDelegate::CreateLambda([this]()
				{
					bFullscreen = !bFullscreen;
					OnFullscreenChanged.ExecuteIfBound(bFullscreen ? 1 : 0);
				}),
			16)
	];
	// QA11-B: time of day and weather, one step per press (pause menu only).
	if (Mode == EGolmokMenuMode::Pause && InArgs._OnNextTime.IsBound() && InArgs._OnNextWeather.IsBound())
	{
		MenuBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 4.f)
		[
			GolmokMenuUi::MakeMenuButton(InArgs._TimeLabel, InArgs._OnNextTime, 16)
		];
		MenuBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 4.f)
		[
			GolmokMenuUi::MakeMenuButton(InArgs._WeatherLabel, InArgs._OnNextWeather, 16)
		];
	}

	MenuBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 2.f)
	[
		GolmokMenuUi::MakeMenuButton(
			TAttribute<FText>::CreateLambda([this]() { return FText::FromString(bShowSettings ? TEXT("설정 접기") : TEXT("설정 펼치기")); }),
			FSimpleDelegate::CreateLambda([this]() { bShowSettings = !bShowSettings; }),
			16)
	];
	MenuBox->AddSlot().AutoHeight().HAlign(HAlign_Center)
	[
		SNew(SBox)
			.Visibility_Lambda([this]() { return bShowSettings ? EVisibility::Visible : EVisibility::Collapsed; })
			[
				SettingsBox
			]
	];
	MenuBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 24.f, 0.f, 0.f)
	[
		SNew(STextBlock)
			.Text(this, &SGolmokMenu::HintOrCredits)
			.Font(FCoreStyle::GetDefaultFontStyle("Regular", 16))
	];

	// QA20: the credits button — pressing it swaps the hint text and back.
	MenuBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 8.f)
	[
		GolmokMenuUi::MakeMenuButton(TAttribute<FText>::CreateSP(this, &SGolmokMenu::CreditsButtonText), FSimpleDelegate::CreateSP(this, &SGolmokMenu::ToggleCredits), 16)
	];

	ChildSlot
	[
		SNew(SBorder)
			.BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
			.BorderBackgroundColor(FLinearColor(0.f, 0.f, 0.f, 0.35f))
			[
				SNew(SBox)
					.HAlign(HAlign_Center)
					.VAlign(VAlign_Center)
					[
						// QA4-D: an opaque-enough panel behind the menu, so the text never sits on the scene.
						SNew(SBorder)
							.BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
							.BorderBackgroundColor(FLinearColor(0.02f, 0.02f, 0.03f, 0.86f))
							.Padding(FMargin(72.f, 18.f)) // QA57-C: 44 -> 18, the pause list was cut at the bottom
							[
								// QA53-A: the list scrolls when the panel is taller than the window.
								SNew(SScrollBox)
								+ SScrollBox::Slot()
								[
									MenuBox
								]
							]
					]
			]
	];
}

FReply SGolmokMenu::OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	const FKey Key = InKeyEvent.GetKey();
	if (Key == EKeys::Escape || Key == EKeys::Tab || Key == EKeys::Gamepad_Special_Right || Key == EKeys::Gamepad_FaceButton_Right)
	{
		if (Mode == EGolmokMenuMode::Pause)
		{
			OnResume.ExecuteIfBound();
		}
		// Title mode: swallow the key so it does not fall through to other handlers.
		return FReply::Handled();
	}
	if (Key == EKeys::Enter || Key == EKeys::Gamepad_FaceButton_Bottom || Key == EKeys::SpaceBar)
	{
		if (Mode == EGolmokMenuMode::Title)
		{
			OnStart.ExecuteIfBound();
		}
		else
		{
			OnResume.ExecuteIfBound();
		}
		return FReply::Handled();
	}
	// QA71-C: Q/E and LB/RB step through the settings tabs; folded = not handled (QA72-C)
	if (Key == EKeys::Q || Key == EKeys::Gamepad_LeftShoulder)
	{
		if (bShowSettings)
		{
			SettingsTab = (SettingsTab + 2) % 3;
			return FReply::Handled();
		}
	}
	if (Key == EKeys::E || Key == EKeys::Gamepad_RightShoulder)
	{
		if (bShowSettings)
		{
			SettingsTab = (SettingsTab + 1) % 3;
			return FReply::Handled();
		}
	}
	return FReply::Unhandled();
}

FReply SGolmokMenu::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	// Clicking the backdrop keeps keyboard focus on the menu (otherwise Esc / Enter stop working).
	return FReply::Handled().SetUserFocus(SharedThis(this), EFocusCause::Mouse);
}

FReply SGolmokMenu::OnFocusReceived(const FGeometry& MyGeometry, const FFocusEvent& InFocusEvent)
{
	// QA14-B: focus goes on to the first button, so the D-pad and the arrow keys walk the menu from there.
	if (FirstButton.IsValid())
	{
		return FReply::Handled().SetUserFocus(FirstButton.ToSharedRef(), EFocusCause::Navigation);
	}
	return FReply::Unhandled();
}
