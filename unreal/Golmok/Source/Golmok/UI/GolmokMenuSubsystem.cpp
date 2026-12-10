#include "UI/GolmokMenuSubsystem.h"

#include "UI/SGolmokMenu.h"

#include "Audio/GolmokAmbienceSubsystem.h"
#include "AudioDevice.h"
#include "Engine/Engine.h"
#include "Engine/EngineBaseTypes.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "GameFramework/GameUserSettings.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "HAL/IConsoleManager.h"
#include "InputCoreTypes.h"
#include "Kismet/GameplayStatics.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Lighting/GolmokTimeOfDay.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/ConfigCacheIni.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Misc/PackageName.h"
#include "Misc/Parse.h"
#include "Player/GolmokCharacter.h"
#include "Save/GolmokSaveSubsystem.h"
#include "Stats/Stats.h"
#include "Weather/GolmokWeatherSubsystem.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Widgets/SWidget.h"

// QA1-U. Named namespace: this file is part of the unity build.
namespace GolmokMenuDetail
{
	// QA3-C: the title screen shows once per run — after "시작" travels to the alley level,
	// the new world must not raise it again.
	static bool bTitleShownThisRun = false;

	// QA13-G: the found places live in Saved/Golmok/discoveries_found.json (GolmokDiscoverySubsystem writes it).
	static FString ProgressPath()
	{
		return FPaths::ProjectSavedDir() / TEXT("Golmok/discoveries_found.json");
	}

	/** True when at least one place has been found: the "found" list of the file holds a quoted id. */
	static bool HasProgress()
	{
		FString Text;
		if (!FFileHelper::LoadFileToString(Text, *ProgressPath()))
		{
			return false;
		}
		int32 Open = INDEX_NONE;
		int32 Close = INDEX_NONE;
		if (!Text.FindChar(TEXT('['), Open) || !Text.FindLastChar(TEXT(']'), Close) || Close <= Open)
		{
			return false;
		}
		return Text.Mid(Open, Close - Open).Contains(TEXT("\""));
	}

	static void ClearProgress()
	{
		const bool bDeleted = IFileManager::Get().Delete(*ProgressPath(), /*RequireExists=*/false, /*EvenReadOnly=*/true);
		UE_LOG(LogTemp, Log, TEXT("menu: new game - progress file %s"), bDeleted ? TEXT("deleted") : TEXT("not there"));
	}

	// QA11-B: what the pause menu's time and weather buttons show and do.
	static FString TimeName(UWorld* World)
	{
		const AGolmokTimeOfDay* Tod = World ? AGolmokTimeOfDay::Find(World) : nullptr;
		const FName Preset = Tod ? Tod->CurrentPreset : FName();
		if (Preset == FName(TEXT("overcast_morning")))
		{
			return TEXT("흐린 아침");
		}
		if (Preset == FName(TEXT("clear_noon")))
		{
			return TEXT("맑은 낮");
		}
		if (Preset == FName(TEXT("golden_evening")))
		{
			return TEXT("노을 저녁");
		}
		if (Preset == FName(TEXT("night")))
		{
			return TEXT("밤");
		}
		return TEXT("-");
	}

	static void NextTime(UWorld* World)
	{
		AGolmokTimeOfDay* Tod = World ? AGolmokTimeOfDay::Find(World) : nullptr;
		if (!Tod)
		{
			return;
		}
		Tod->EnsurePresets();
		const TArray<FName>& Cycle = Tod->GetCycle();
		if (Cycle.Num() > 0)
		{
			const int32 At = Cycle.IndexOfByKey(Tod->CurrentPreset);
			Tod->ApplyPreset(Cycle[(At + 1) % Cycle.Num()], true);
			UE_LOG(LogTemp, Log, TEXT("menu: time -> %s"), *Tod->CurrentPreset.ToString());
		}
	}

	static FString WeatherName(const UWorld* World)
	{
		const UGolmokWeatherSubsystem* Weather = UGolmokWeatherSubsystem::Get(World);
		if (!Weather)
		{
			return TEXT("-");
		}
		switch (Weather->GetTargetWeather())
		{
		case EGolmokWeather::Overcast:
			return TEXT("흐림");
		case EGolmokWeather::Rain:
			return TEXT("비");
		default:
			return TEXT("맑음");
		}
	}

	static void NextWeather(const UWorld* World)
	{
		UGolmokWeatherSubsystem* Weather = UGolmokWeatherSubsystem::Get(World);
		if (!Weather)
		{
			return;
		}
		EGolmokWeather Next = EGolmokWeather::Overcast;
		if (Weather->GetTargetWeather() == EGolmokWeather::Overcast)
		{
			Next = EGolmokWeather::Rain;
		}
		else if (Weather->GetTargetWeather() == EGolmokWeather::Rain)
		{
			Next = EGolmokWeather::Clear;
		}
		FString Message;
		Weather->SetWeather(Next, 0.6f, true, Message);
		UE_LOG(LogTemp, Log, TEXT("menu: weather -> %d (%s)"), static_cast<int32>(Next), *Message);
	}

	static UWorld* ResolveWorld(UWorld* FromCommand)
	{
		if (IsValid(FromCommand))
		{
			return FromCommand;
		}
		return GEngine ? GEngine->GetCurrentPlayWorld() : nullptr;
	}

	static void ExecMenuCommand(const TArray<FString>& Args, UWorld* World)
	{
		UWorld* TargetWorld = ResolveWorld(World);
		if (!IsValid(TargetWorld))
		{
			UE_LOG(LogTemp, Warning, TEXT("golmok.menu: no game world (headless?) — ignored."));
			return;
		}
		UGolmokMenuSubsystem* Menu = TargetWorld->GetSubsystem<UGolmokMenuSubsystem>();
		if (!Menu)
		{
			UE_LOG(LogTemp, Warning, TEXT("golmok.menu: no UGolmokMenuSubsystem — ignored."));
			return;
		}

		const FString Name = Args.Num() > 0 ? Args[0].ToLower() : FString(TEXT("pause"));
		if (Name == TEXT("close"))
		{
			Menu->CloseMenu();
		}
		else if (Name == TEXT("title"))
		{
			Menu->ShowMenu(EGolmokMenuMode::Title);
		}
		else if (Name == TEXT("pause"))
		{
			Menu->ShowMenu(EGolmokMenuMode::Pause);
		}
		else
		{
			UE_LOG(LogTemp, Warning, TEXT("golmok.menu: unknown arg '%s' (use title|pause|close)"), *Name);
		}
	}

	static FAutoConsoleCommandWithWorldAndArgs GMMenuCommand(
		TEXT("golmok.menu"),
		TEXT("QA1-U: open or close the game menu. Usage: golmok.menu title|pause|close"),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&GolmokMenuDetail::ExecMenuCommand));
}

bool UGolmokMenuSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	const UWorld* World = Cast<UWorld>(Outer);
	return IsValid(World) && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE);
}

bool UGolmokMenuSubsystem::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

float UGolmokMenuSubsystem::FrameCap(int32 Requested)
{
	return Requested <= 0 ? 0.f : (float)FMath::Clamp(Requested, 30, 240);
}

void UGolmokMenuSubsystem::ApplySettings()
{
	UWorld* World = GetWorld();
	if (!IsValid(World))
	{
		return;
	}
	if (FAudioDeviceHandle Device = World->GetAudioDevice())
	{
		Device->SetTransientPrimaryVolume(FMath::Clamp(MasterVolume, 0.0f, 1.0f));
	}
	// QA7-D
	const APlayerController* PC = World->GetFirstPlayerController();
	if (AGolmokCharacter* Character = PC ? Cast<AGolmokCharacter>(PC->GetPawn()) : nullptr)
	{
		Character->LookSensitivity = FMath::Clamp(LookSensitivity, 0.3f, 2.0f);
	}
	// QA23-C: push the saved camera-follow toggle onto the console variable the menu button flips.
	if (IConsoleVariable* CVar = IConsoleManager::Get().FindConsoleVariable(TEXT("golmok.Cam.AutoFollow")))
	{
		CVar->Set(bCameraAutoFollow ? 1 : 0, ECVF_SetByGameSetting);
	}
	// QA52-B: the same for the two newer toggles.
	if (IConsoleVariable* CVar = IConsoleManager::Get().FindConsoleVariable(TEXT("golmok.Cam.InvertY")))
	{
		CVar->Set(bInvertY ? 1 : 0, ECVF_SetByGameSetting);
	}
	if (IConsoleVariable* CVar = IConsoleManager::Get().FindConsoleVariable(TEXT("r.VSync")))
	{
		CVar->Set(bVSync ? 1 : 0, ECVF_SetByGameSetting);
	}
	// QA42-C: frame rate cap (0 = none); the command line can override the saved value.
	int32 Want = MaxFps;
	FParse::Value(FCommandLine::Get(), TEXT("GolmokMaxFPS="), Want);
	if (GEngine)
	{
		GEngine->SetMaxFPS(FrameCap(Want));
	}
}

void UGolmokMenuSubsystem::ReadAutoFollow()
{
	// QA24-A: re-read the console variable the menu button flips, so callers never write back a stale value.
	if (IConsoleVariable* CVar = IConsoleManager::Get().FindConsoleVariable(TEXT("golmok.Cam.AutoFollow")))
	{
		bCameraAutoFollow = (CVar->GetInt() != 0);
	}
	// QA52-B: the menu flips these two console variables as well.
	if (IConsoleVariable* CVar = IConsoleManager::Get().FindConsoleVariable(TEXT("golmok.Cam.InvertY")))
	{
		bInvertY = (CVar->GetInt() != 0);
	}
	if (IConsoleVariable* CVar = IConsoleManager::Get().FindConsoleVariable(TEXT("r.VSync")))
	{
		bVSync = (CVar->GetInt() != 0);
	}
}

void UGolmokMenuSubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);

	// QA2-G: apply saved settings early.
	ApplySettings();

	if (!bShowTitleAtStart)
	{
		return;
	}
	if (GIsAutomationTesting || FApp::IsUnattended() || IsRunningDedicatedServer())
	{
		return;
	}
	if (InWorld.WorldType == EWorldType::PIE && !bShowTitleInPIE)
	{
		return;
	}
	if (GolmokMenuDetail::bTitleShownThisRun)
	{
		return;
	}
	// Next tick: GameViewport may not be ready yet inside BeginPlay.
	bTitleQueued = true;
}

void UGolmokMenuSubsystem::Deinitialize()
{
	// QA25-C: the run can end without CloseMenu (window close, Cmd+Q), so save the settings here too.
	if (!GIsAutomationTesting)
	{
		ReadAutoFollow();
		SaveConfig();
	}

	UGameViewportClient* Viewport = GetWorld() ? GetWorld()->GetGameViewport() : nullptr;
	if (MenuWidget.IsValid() && Viewport)
	{
		Viewport->RemoveViewportWidgetContent(MenuWidget.ToSharedRef());
	}
	MenuWidget.Reset();
	bOpen = false;
	bTitleQueued = false;

	Super::Deinitialize();
}

void UGolmokMenuSubsystem::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);

	if (bTitleQueued)
	{
		bTitleQueued = false;
		ShowMenu(EGolmokMenuMode::Title);
	}

	if (bOpen)
	{
		return;
	}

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
	if (PC->WasInputKeyJustPressed(EKeys::Escape)
		|| PC->WasInputKeyJustPressed(EKeys::Tab)
		|| PC->WasInputKeyJustPressed(EKeys::Gamepad_Special_Right))
	{
		ShowMenu(EGolmokMenuMode::Pause);
	}
}

TStatId UGolmokMenuSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UGolmokMenuSubsystem, STATGROUP_Tickables);
}

void UGolmokMenuSubsystem::ShowMenu(EGolmokMenuMode Mode)
{
	if (bOpen)
	{
		return;
	}
	UWorld* World = GetWorld();
	UGameViewportClient* Viewport = GetWorld() ? GetWorld()->GetGameViewport() : nullptr;
	if (!IsValid(World) || !Viewport)
	{
		// Headless / commandlet: no viewport to draw the menu into.
		return;
	}

	if (Mode == EGolmokMenuMode::Title)
	{
		// QA3-C: remember that the title screen has been shown for this run.
		GolmokMenuDetail::bTitleShownThisRun = true;

		// [QA6-B] A title screen on another level than the start map must not write its position into the slot.
		const FString TitleLevel = UWorld::RemovePIEPrefix(World->GetOutermost()->GetName());
		if (!StartMap.IsEmpty() && TitleLevel != StartMap)
		{
			if (UGolmokSaveSubsystem* Save = UGolmokSaveSubsystem::Get(World))
			{
				Save->SetTitleLevel(true);
			}
		}
	}

	TSharedRef<SGolmokMenu> Widget = SNew(SGolmokMenu)
		.Mode(Mode)
		.InitialVolume(MasterVolume)
		.InitialSensitivity(LookSensitivity)
		.InitialQuality(GEngine && GEngine->GetGameUserSettings() && GEngine->GetGameUserSettings()->GetOverallScalabilityLevel() >= 0 ? FMath::Min(GEngine->GetGameUserSettings()->GetOverallScalabilityLevel(), 3) : 3)
		.InitialFrameCap(MaxFps)
		.InitialFullscreen(GEngine && GEngine->GetGameUserSettings() ? GEngine->GetGameUserSettings()->GetFullscreenMode() != EWindowMode::Windowed : true)
		.OnStart(FSimpleDelegate::CreateWeakLambda(this, [this]() { StartGame(); }))
		.HasProgress(Mode == EGolmokMenuMode::Title && GolmokMenuDetail::HasProgress())
		.OnNewGame(FSimpleDelegate::CreateWeakLambda(this, [this]()
			{
				GolmokMenuDetail::ClearProgress();
				StartGame();
			}))
		.OnResume(FSimpleDelegate::CreateWeakLambda(this, [this]() { CloseMenu(); }))
		.OnQuit(FSimpleDelegate::CreateWeakLambda(this, [this]()
			{
				// QA24-A: save the menu settings on quit too, not only on CloseMenu.
				// QA25-C: same automation guard as CloseMenu, so test runs never write the config.
				if (!GIsAutomationTesting)
				{
					ReadAutoFollow();
					SaveConfig();
				}
				UWorld* OuterWorld = GetWorld();
				APlayerController* QuitPC = OuterWorld ? OuterWorld->GetFirstPlayerController() : nullptr;
				UKismetSystemLibrary::QuitGame(OuterWorld, QuitPC, EQuitPreference::Quit, false);
			}))
		.OnVolumeChanged(FOnFloatValueChanged::CreateWeakLambda(this, [this](float V)
			{
				// QA24-A: sync the toggle before ApplySettings, so the slider cannot switch it back on.
				ReadAutoFollow();
				MasterVolume = V;
				ApplySettings();
			}))
		.OnSensitivityChanged(FOnFloatValueChanged::CreateWeakLambda(this, [this](float V)
			{
				// QA24-A: sync the toggle before ApplySettings, so the slider cannot switch it back on.
				ReadAutoFollow();
				LookSensitivity = V;
				ApplySettings();
			}))
		.OnQualityChanged(FGolmokMenuStepChanged::CreateWeakLambda(this, [](int32 Level)
			{
				if (UGameUserSettings* Settings = GEngine ? GEngine->GetGameUserSettings() : nullptr)
				{
					Settings->SetOverallScalabilityLevel(FMath::Clamp(Level, 0, 3));
					Settings->ApplyNonResolutionSettings();
					Settings->SaveSettings();
					UE_LOG(LogTemp, Log, TEXT("menu: quality -> %d"), Level);
				}
			}))
		.OnFrameCapChanged(FGolmokMenuStepChanged::CreateWeakLambda(this, [this](int32 Fps)
			{
				// QA43-E: the menu button; saved at once like the other rows
				ReadAutoFollow();
				MaxFps = Fps;
				ApplySettings();
				SaveConfig();
			}))
		.OnFullscreenChanged(FGolmokMenuStepChanged::CreateWeakLambda(this, [](int32 bOn)
			{
				if (UGameUserSettings* Settings = GEngine ? GEngine->GetGameUserSettings() : nullptr)
				{
					Settings->SetFullscreenMode(bOn ? EWindowMode::WindowedFullscreen : EWindowMode::Windowed);
					Settings->ApplyResolutionSettings(false);
					Settings->SaveSettings();
					UE_LOG(LogTemp, Log, TEXT("menu: fullscreen -> %d"), bOn);
				}
			}))
		// QA11-B: time of day and weather buttons (pause menu only).
		.TimeLabel(TAttribute<FText>::CreateLambda([WeakThis = TWeakObjectPtr<UGolmokMenuSubsystem>(this)]()
			{
				return FText::FromString(TEXT("시간: ") + GolmokMenuDetail::TimeName(WeakThis.IsValid() ? WeakThis->GetWorld() : nullptr));
			}))
		.OnNextTime(Mode == EGolmokMenuMode::Pause ? FSimpleDelegate::CreateWeakLambda(this, [this]() { GolmokMenuDetail::NextTime(GetWorld()); }) : FSimpleDelegate())
		.WeatherLabel(TAttribute<FText>::CreateLambda([WeakThis = TWeakObjectPtr<UGolmokMenuSubsystem>(this)]()
			{
				return FText::FromString(TEXT("날씨: ") + GolmokMenuDetail::WeatherName(WeakThis.IsValid() ? WeakThis->GetWorld() : nullptr));
			}))
		.OnNextWeather(Mode == EGolmokMenuMode::Pause ? FSimpleDelegate::CreateWeakLambda(this, [this]() { GolmokMenuDetail::NextWeather(GetWorld()); }) : FSimpleDelegate())
		.OnTitle(Mode == EGolmokMenuMode::Pause ? FSimpleDelegate::CreateWeakLambda(this, [this]() { BackToTitle(); }) : FSimpleDelegate());

	Viewport->AddViewportWidgetContent(Widget, 1000);
	MenuWidget = Widget;
	bOpen = true;

	if (APlayerController* PC = World->GetFirstPlayerController())
	{
		bPausedByMenu = !World->IsPaused();
		bCursorBefore = PC->bShowMouseCursor;
		if (bPausedByMenu)
		{
			PC->SetPause(true);
		}
		PC->bShowMouseCursor = true;

		FInputModeUIOnly InputMode;
		InputMode.SetWidgetToFocus(Widget);
		InputMode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
		PC->SetInputMode(InputMode);
	}
	// QA17-A: a page turn when the menu opens.
	if (UGolmokAmbienceSubsystem* Ambience = World->GetSubsystem<UGolmokAmbienceSubsystem>())
	{
		Ambience->PlayOneShot(TEXT("ui_open"), 0.6f, true);
	}
}

void UGolmokMenuSubsystem::StartGame()
{
	CloseMenu();
	UWorld* World = GetWorld();
	if (!IsValid(World) || StartMap.IsEmpty())
	{
		return;
	}
	// Already there (PIE on the alley level, or travelled before): just play.
	const FString Current = UWorld::RemovePIEPrefix(World->GetOutermost()->GetName());
	if (Current == StartMap || !FPackageName::DoesPackageExist(StartMap))
	{
		return;
	}
	UE_LOG(LogTemp, Log, TEXT("menu: start -> %s"), *StartMap);
	UGameplayStatics::OpenLevel(World, FName(*StartMap));
}

void UGolmokMenuSubsystem::BackToTitle()
{
	CloseMenu();
	UWorld* World = GetWorld();
	FString DefaultMap;
	GConfig->GetString(TEXT("/Script/EngineSettings.GameMapsSettings"), TEXT("GameDefaultMap"), DefaultMap, GEngineIni);
	DefaultMap = FPackageName::ObjectPathToPackageName(DefaultMap);
	if (!IsValid(World) || DefaultMap.IsEmpty() || World->WorldType == EWorldType::PIE)
	{
		return; // PIE has no title level to go back to
	}
	GolmokMenuDetail::bTitleShownThisRun = false;
	UE_LOG(LogTemp, Log, TEXT("menu: back to title -> %s"), *DefaultMap);
	UGameplayStatics::OpenLevel(World, FName(*DefaultMap));
}

void UGolmokMenuSubsystem::CloseMenu()
{
	if (!bOpen)
	{
		return;
	}

	// QA2-G: persist menu settings (never during automation runs).
	if (!GIsAutomationTesting)
	{
		// QA23-C: capture the console variable's current value first, so the toggle persists.
		ReadAutoFollow();
		SaveConfig();
	}

	UGameViewportClient* Viewport = GetWorld() ? GetWorld()->GetGameViewport() : nullptr;
	if (MenuWidget.IsValid() && Viewport)
	{
		Viewport->RemoveViewportWidgetContent(MenuWidget.ToSharedRef());
	}
	MenuWidget.Reset();
	bOpen = false;
	ApplySettings(); // QA7-D: the pawn may not have existed when the world began

	UWorld* World = GetWorld();
	if (!IsValid(World))
	{
		return;
	}
	if (APlayerController* PC = World->GetFirstPlayerController())
	{
		if (bPausedByMenu)
		{
			PC->SetPause(false);
		}
		PC->bShowMouseCursor = bCursorBefore;
		PC->SetInputMode(FInputModeGameOnly());
	}
	// QA17-A: the book closes with the menu.
	if (UGolmokAmbienceSubsystem* Ambience = World->GetSubsystem<UGolmokAmbienceSubsystem>())
	{
		Ambience->PlayOneShot(TEXT("ui_close"), 0.6f, true);
	}
}
