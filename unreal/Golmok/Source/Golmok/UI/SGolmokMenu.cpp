#include "UI/SGolmokMenu.h"

#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SCheckBox.h"
#include "Widgets/Input/SSlider.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Text/STextBlock.h"
#include "Styling/CoreStyle.h"
#include "InputCoreTypes.h"

// QA1-U. Named namespace: this file is part of the unity build.
namespace GolmokMenuUi
{
	static TSharedRef<SWidget> MakeMenuButton(const TCHAR* Label, const FSimpleDelegate& Action)
	{
		const FSimpleDelegate Bound = Action;
		return SNew(SButton)
			.HAlign(HAlign_Center)
			.OnClicked_Lambda([Bound]()
				{
					Bound.ExecuteIfBound();
					return FReply::Handled();
				})
			[
				SNew(STextBlock)
					.Text(FText::FromString(FString(Label)))
					.Font(FCoreStyle::GetDefaultFontStyle("Regular", 24))
			];
	}
}

void SGolmokMenu::Construct(const FArguments& InArgs)
{
	Mode = InArgs._Mode;
	OnStart = InArgs._OnStart;
	OnResume = InArgs._OnResume;
	OnQuit = InArgs._OnQuit;
	OnVolumeChanged = InArgs._OnVolumeChanged;
	OnInvertYChanged = InArgs._OnInvertYChanged;
	const float InitialVolume = InArgs._InitialVolume;
	const bool bInitialInvertY = InArgs._bInitialInvertY;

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
					.Text(FText::FromString(TEXT("연남동 산책")))
					.Font(FCoreStyle::GetDefaultFontStyle("Regular", 20))
			];

	if (Mode == EGolmokMenuMode::Title)
	{
		MenuBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 8.f)
		[
			GolmokMenuUi::MakeMenuButton(TEXT("시작"), OnStart)
		];
	}
	else
	{
		MenuBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 8.f)
		[
			GolmokMenuUi::MakeMenuButton(TEXT("계속"), OnResume)
		];
	}
	MenuBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 8.f)
	[
		GolmokMenuUi::MakeMenuButton(TEXT("끝내기"), OnQuit)
	];

	// QA2-G: settings row 1 — master volume slider (0..1).
	MenuBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 16.f, 0.f, 0.f)
	[
		SNew(SHorizontalBox)
		+ SHorizontalBox::Slot()
			.AutoWidth()
			.VAlign(VAlign_Center)
			.Padding(0.f, 0.f, 8.f, 0.f)
			[
				SNew(STextBlock)
					.Text(FText::FromString(TEXT("음량")))
					.Font(FCoreStyle::GetDefaultFontStyle("Regular", 16))
			]
		+ SHorizontalBox::Slot()
			.AutoWidth()
			.VAlign(VAlign_Center)
			[
				SNew(SBox)
					.WidthOverride(260.f)
					[
						SNew(SSlider)
							.MinValue(0.f)
							.MaxValue(1.f)
							.Value(InitialVolume)
							.OnValueChanged_Lambda([this](float NewValue)
								{
									OnVolumeChanged.ExecuteIfBound(NewValue);
								})
					]
			]
	];

	// QA2-G: settings row 2 — invert vertical look.
	MenuBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 8.f, 0.f, 0.f)
	[
		SNew(SHorizontalBox)
		+ SHorizontalBox::Slot()
			.AutoWidth()
			.VAlign(VAlign_Center)
			[
				SNew(SCheckBox)
					.IsChecked(bInitialInvertY ? ECheckBoxState::Checked : ECheckBoxState::Unchecked)
					.OnCheckStateChanged_Lambda([this](ECheckBoxState NewState)
						{
							OnInvertYChanged.ExecuteIfBound(NewState);
						})
			]
		+ SHorizontalBox::Slot()
			.AutoWidth()
			.VAlign(VAlign_Center)
			.Padding(8.f, 0.f, 0.f, 0.f)
			[
				SNew(STextBlock)
					.Text(FText::FromString(TEXT("시점 위아래 반전")))
					.Font(FCoreStyle::GetDefaultFontStyle("Regular", 16))
			]
	];

	MenuBox->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, 24.f, 0.f, 0.f)
	[
		SNew(STextBlock)
			.Text(FText::FromString(TEXT("이동 WASD / 왼쪽 스틱    시점 마우스 / 오른쪽 스틱\n달리기 Shift    점프 Space\n사진 모드 P    메뉴 Esc 또는 Tab")))
			.Font(FCoreStyle::GetDefaultFontStyle("Regular", 16))
	];

	ChildSlot
	[
		SNew(SBorder)
			.BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
			.BorderBackgroundColor(FLinearColor(0.f, 0.f, 0.f, 0.55f))
			[
				SNew(SBox)
					.HAlign(HAlign_Center)
					.VAlign(VAlign_Center)
					[
						MenuBox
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
	return FReply::Unhandled();
}

FReply SGolmokMenu::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	// Clicking the backdrop keeps keyboard focus on the menu (otherwise Esc / Enter stop working).
	return FReply::Handled().SetUserFocus(SharedThis(this), EFocusCause::Mouse);
}
