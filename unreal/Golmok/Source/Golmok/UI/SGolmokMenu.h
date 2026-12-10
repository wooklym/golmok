#pragma once
#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"
// QA2-G: delegate types for the settings row (FOnFloatValueChanged).
#include "Widgets/Input/SSlider.h"

/**
 * QA1-U: title / pause menu widget (Slate).
 * The game had no in-game menu at all — quitting was only Cmd+Q — so this is the
 * single full-screen overlay used for both the start title and the Esc/Tab pause menu.
 */
enum class EGolmokMenuMode : uint8 { Title, Pause };

/** QA7-D: a settings value that is a step, not a slider (quality level, fullscreen on/off). */
DECLARE_DELEGATE_OneParam(FGolmokMenuStepChanged, int32);

class SGolmokMenu : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SGolmokMenu) {}
		SLATE_ARGUMENT(EGolmokMenuMode, Mode)
		SLATE_EVENT(FSimpleDelegate, OnStart)
		/** QA13-G: title only. With saved progress the start button reads "이어하기" and "새로 시작" appears under it. */
		SLATE_ARGUMENT(bool, HasProgress)
		SLATE_EVENT(FSimpleDelegate, OnNewGame)
		SLATE_EVENT(FSimpleDelegate, OnResume)
		SLATE_EVENT(FSimpleDelegate, OnQuit)
		/** QA2-G: settings row — master volume (0..1). */
		SLATE_ARGUMENT(float, InitialVolume)
		SLATE_EVENT(FOnFloatValueChanged, OnVolumeChanged)
		/** QA7-D: look sensitivity (0.3..2), picture quality (0..3), fullscreen (0/1), pause-only "back to title". */
		SLATE_ARGUMENT(float, InitialSensitivity)
		SLATE_EVENT(FOnFloatValueChanged, OnSensitivityChanged)
		SLATE_ARGUMENT(int32, InitialQuality)
		SLATE_EVENT(FGolmokMenuStepChanged, OnQualityChanged)
		/** QA43-D: frame-rate cap in fps; 0 means "제한 없음". */
		SLATE_ARGUMENT(int32, InitialFrameCap)
		SLATE_EVENT(FGolmokMenuStepChanged, OnFrameCapChanged)
		SLATE_ARGUMENT(bool, InitialFullscreen)
		SLATE_EVENT(FGolmokMenuStepChanged, OnFullscreenChanged)
		SLATE_EVENT(FSimpleDelegate, OnTitle)
		/** QA11-B: pause-only buttons that step the time of day and the weather; the labels say what is on now. */
		SLATE_ATTRIBUTE(FText, TimeLabel)
		SLATE_EVENT(FSimpleDelegate, OnNextTime)
		SLATE_ATTRIBUTE(FText, WeatherLabel)
		SLATE_EVENT(FSimpleDelegate, OnNextWeather)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	/** Pure: the label of a quality level 0..3 (out of range clamps). */
	static FString QualityLabel(int32 Level);
	/** Pure: the level after Level, wrapping 3 -> 0. */
	static int32 NextQuality(int32 Level);
	/** QA43-D: the label of a frame cap; 0 or less = "제한 없음". */
	static FString FrameCapLabel(int32 Fps);
	/** QA43-D: 30 -> 60 -> 120 -> 0 -> 30; any other value -> 60. */
	static int32 NextFrameCap(int32 Fps);

	virtual bool SupportsKeyboardFocus() const override { return true; }
	virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnFocusReceived(const FGeometry& MyGeometry, const FFocusEvent& InFocusEvent) override;

private:
	EGolmokMenuMode Mode = EGolmokMenuMode::Title;
	FSimpleDelegate OnStart;
	/** QA14-A: "새로 시작" asks first; the second press starts over. */
	FSimpleDelegate OnNewGame;
	bool bConfirmNewGame = false;
	FText NewGameLabel() const;
	void PressNewGame();
	// QA20: the credits take the place of the control hints while shown
	bool bShowCredits = false;
	bool bShowSettings = true; // QA58-A: the settings rows fold away in the pause menu
	int32 SettingsTab = 0; // QA70-B: 0 = 화면, 1 = 소리, 2 = 조작
	FText HintOrCredits() const;
	/** QA21-C: the credits button names what it will show next, not both at once. */
	FText CreditsButtonText() const;
	void ToggleCredits();
	FSimpleDelegate OnResume;
	FSimpleDelegate OnQuit;
	// QA2-G
	FOnFloatValueChanged OnVolumeChanged;
	// QA7-D
	FOnFloatValueChanged OnSensitivityChanged;
	FGolmokMenuStepChanged OnQualityChanged;
	// QA43-D
	FGolmokMenuStepChanged OnFrameCapChanged;
	FGolmokMenuStepChanged OnFullscreenChanged;
	FSimpleDelegate OnTitle;
	int32 Quality = 3;
	int32 FrameCap = 60;
	bool bFullscreen = true;
	/** QA14-B: the button that gets focus when the menu opens (start or resume). */
	TSharedPtr<SWidget> FirstButton;
};
