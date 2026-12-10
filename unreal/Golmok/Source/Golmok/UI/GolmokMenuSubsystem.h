#pragma once
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "UI/SGolmokMenu.h"
#include "GolmokMenuSubsystem.generated.h"

/**
 * QA1-U: per-world owner of the title/pause menu (UI/SGolmokMenu).
 * The game shipped with no menu at all (only Cmd+Q), so this subsystem opens the
 * title screen at startup and the pause menu on Esc/Tab/gamepad-start.
 */
UCLASS(Config = Game)
class GOLMOK_API UGolmokMenuSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	/** Show the title screen once at world begin play (off for automation/unattended runs). */
	UPROPERTY(Config)
	bool bShowTitleAtStart = true;

	/** Title screen in PIE too (off by default: editor tools that start PIE would run in a paused world). */
	UPROPERTY(Config)
	bool bShowTitleInPIE = false;

	/** QA2-G: master volume (0..1) for the menu settings row. Saved with SaveConfig(). */
	UPROPERTY(Config)
	float MasterVolume = 1.0f;

	/** QA7-D: look sensitivity (0.3..2, 1 = as tuned) for the menu settings row. Saved with SaveConfig(). */
	UPROPERTY(Config)
	float LookSensitivity = 1.0f;

	/** QA23-C: camera auto-follow on/off for the menu settings row. Saved with SaveConfig(). */
	UPROPERTY(Config)
	bool bCameraAutoFollow = true;

	/** QA52-B: invert looking up and down (console variable golmok.Cam.InvertY). Saved with SaveConfig(). */
	UPROPERTY(Config)
	bool bInvertY = false;

	/** QA52-B: vertical sync (console variable r.VSync). Saved with SaveConfig(). */
	UPROPERTY(Config)
	bool bVSync = false;

	/** QA42-C: frame rate cap (0 = none). Uncapped, the game hitches every 0.17 s on the test Mac. Saved with SaveConfig(). */
	UPROPERTY(Config)
	int32 MaxFps = 60;

	/** QA3-C: the level "시작" travels to when the game booted somewhere else; empty = stay. */
	UPROPERTY(Config)
	FString StartMap = TEXT("/Game/Golmok/Maps/L_Alley");

	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Deinitialize() override;
	virtual void Tick(float DeltaTime) override;
	virtual bool IsTickableWhenPaused() const override { return false; }
	virtual TStatId GetStatId() const override;

	UFUNCTION(BlueprintPure, Category = "Golmok|Menu")
	bool IsMenuOpen() const { return bOpen; }

	void ShowMenu(EGolmokMenuMode Mode);
	void CloseMenu();

	/** QA42-C: 0 or less = no cap; otherwise clamped to 30..240. */
	static float FrameCap(int32 Requested);

private:
	/** QA2-G, QA7-D: push MasterVolume onto the audio device and LookSensitivity onto the player's character. */
	void ApplySettings();

	/** QA24-A: refresh bCameraAutoFollow from the console variable, so ApplySettings cannot revert the toggle. */
	void ReadAutoFollow();

	/** QA3-C: "시작" — close the menu and travel to StartMap unless we are already there. */
	void StartGame();

	/** QA7-D: pause menu "처음 화면으로" — back to the game's default map and its title screen. */
	void BackToTitle();

	bool bOpen = false;
	bool bPausedByMenu = false;
	bool bCursorBefore = false;
	/** Title display is deferred one tick so the viewport exists when we add the widget. */
	bool bTitleQueued = false;
	TSharedPtr<SWidget> MenuWidget;
};
