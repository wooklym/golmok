#pragma once
#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"

/**
 * QA1-U: title / pause menu widget (Slate).
 * The game had no in-game menu at all — quitting was only Cmd+Q — so this is the
 * single full-screen overlay used for both the start title and the Esc/Tab pause menu.
 */
enum class EGolmokMenuMode : uint8 { Title, Pause };

class SGolmokMenu : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SGolmokMenu) {}
		SLATE_ARGUMENT(EGolmokMenuMode, Mode)
		SLATE_EVENT(FSimpleDelegate, OnStart)
		SLATE_EVENT(FSimpleDelegate, OnResume)
		SLATE_EVENT(FSimpleDelegate, OnQuit)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	virtual bool SupportsKeyboardFocus() const override { return true; }
	virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;

private:
	EGolmokMenuMode Mode = EGolmokMenuMode::Title;
	FSimpleDelegate OnStart;
	FSimpleDelegate OnResume;
	FSimpleDelegate OnQuit;
};
