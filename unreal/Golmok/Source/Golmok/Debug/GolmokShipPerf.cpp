// QA39-A: -GolmokPerfLog=<초> 를 주면 프레임 시간을 재어 Saved/Golmok/ship_perf.json 을 쓴다 (Shipping 에서도 돈다).
#include "Debug/GolmokShipPerf.h"

#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Lighting/GolmokTimeOfDay.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "UI/GolmokMenuSubsystem.h"

void UGolmokShipPerfSubsystem::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);

	if (bDone)
	{
		return;
	}

	if (!bParsed)
	{
		bParsed = true;
		FParse::Value(FCommandLine::Get(), TEXT("GolmokPerfLog="), WantSeconds);
		bWalk = FParse::Param(FCommandLine::Get(), TEXT("GolmokPerfWalk"));
		FParse::Value(FCommandLine::Get(), TEXT("GolmokPerfPreset="), WantPreset);
	}

	if (WantSeconds <= 0.f)
	{
		bDone = true;
		return;
	}

	Elapsed += DeltaTime;

	// QA67-A: measure under a chosen lighting preset (night lights on)
	if (Elapsed > 2.f && !bPresetApplied && !WantPreset.IsEmpty())
	{
		bPresetApplied = true;
		for (TActorIterator<AGolmokTimeOfDay> It(GetWorld()); It; ++It)
		{
			bPresetOk = It->ApplyPreset(FName(*WantPreset), true) || bPresetOk;
		}
	}
	if (Elapsed <= 5.f)
	{
		return; // 로딩 직후는 버린다.
	}

	Frames.Add(DeltaTime);

	// QA42-A: 25ms 를 넘긴 프레임은 시각과 함께 따로 세어 둔다 (끊김이 언제 나는지 보기 위해).
	if (DeltaTime > 0.025f)
	{
		++SpikeCount;
		if (SpikeTimes.Num() < 60)
		{
			SpikeTimes.Add(Elapsed - 5.f);
			SpikeMs.Add(DeltaTime * 1000.f);
		}
	}

	if (bWalk)
	{
		// (가) 메뉴가 열려 있으면 닫고 주인공이 움직이게 한다.
		if (UGolmokMenuSubsystem* Menu = GetWorld()->GetSubsystem<UGolmokMenuSubsystem>())
		{
			if (Menu->IsMenuOpen())
			{
				Menu->CloseMenu();
				bMenuClosed = true;
			}
		}

		// (나) 앞뒤로 걷기: 처음엔 진행 방향과 시작 위치를 잡는다.
		APlayerController* PC = GetWorld()->GetFirstPlayerController();
		APawn* Pawn = PC ? PC->GetPawn() : nullptr;
		if (Pawn)
		{
			if (WalkAxis.IsZero())
			{
				WalkAxis = Pawn->GetActorForwardVector();
				LastPos = Pawn->GetActorLocation();
			}
			Pawn->AddMovementInput(WalkAxis, WalkSign(Elapsed - 5.f));
			MovedCm += FVector::Dist2D(Pawn->GetActorLocation(), LastPos);
			LastPos = Pawn->GetActorLocation();
		}
	}

	if (Elapsed >= 5.f + WantSeconds)
	{
		float AvgFps = 0.f;
		float LowFps = 0.f;
		float MaxMs = 0.f;
		Summarize(Frames, AvgFps, LowFps, MaxMs);

		// QA42-A: 끊긴 프레임 목록을 "[시각, ms]" 쌍으로 이어 붙인다.
		FString SpikePairs;
		for (int32 Index = 0; Index < SpikeTimes.Num(); ++Index)
		{
			if (Index > 0)
			{
				SpikePairs += TEXT(", ");
			}
			SpikePairs += FString::Printf(TEXT("[%.2f, %.1f]"), SpikeTimes[Index], SpikeMs[Index]);
		}

		// QA42-A: 걷기 모드가 아니어도, 기록을 끝내는 시점에 메뉴가 열려 있으면 적는다.
		UGolmokMenuSubsystem* MenuAtEnd = GetWorld()->GetSubsystem<UGolmokMenuSubsystem>();
		const bool bMenuOpenAtEnd = MenuAtEnd && MenuAtEnd->IsMenuOpen();

		const FString Json = FString::Printf(
			TEXT("{\"preset\": \"%s\", \"preset_applied\": %s, \"seconds\": %.1f, \"frames\": %d, \"avg_fps\": %.1f, \"low1_fps\": %.1f, ")
			TEXT("\"max_ms\": %.1f, \"walk\": %s, \"menu_closed\": %s, \"menu_open_at_end\": %s, ")
			TEXT("\"moved_cm\": %.0f, \"spike_over_25ms\": %d, \"spike_mean_gap_s\": %.2f, ")
			TEXT("\"spikes\": [%s]}"),
			*WantPreset,
			bPresetOk ? TEXT("true") : TEXT("false"),
			WantSeconds,
			Frames.Num(),
			AvgFps,
			LowFps,
			MaxMs,
			bWalk ? TEXT("true") : TEXT("false"),
			bMenuClosed ? TEXT("true") : TEXT("false"),
			bMenuOpenAtEnd ? TEXT("true") : TEXT("false"),
			MovedCm,
			SpikeCount,
			MeanGap(SpikeTimes),
			*SpikePairs);

		const FString FileName = WantPreset.IsEmpty() ? FString(TEXT("Golmok/ship_perf.json")) : FString::Printf(TEXT("Golmok/ship_perf_%s.json"), *WantPreset); // QA67-B
		const FString Path = FPaths::Combine(FPaths::ProjectSavedDir(), FileName);
		FFileHelper::SaveStringToFile(Json, *Path);

		bDone = true;
	}
}

void UGolmokShipPerfSubsystem::Summarize(const TArray<float>& FrameSeconds, float& OutAvgFps, float& OutLowFps, float& OutMaxMs)
{
	OutAvgFps = 0.f;
	OutLowFps = 0.f;
	OutMaxMs = 0.f;

	const int32 Num = FrameSeconds.Num();
	if (Num <= 0)
	{
		return;
	}

	float Sum = 0.f;
	float MaxValue = 0.f;
	for (const float Seconds : FrameSeconds)
	{
		Sum += Seconds;
		if (Seconds > MaxValue)
		{
			MaxValue = Seconds;
		}
	}

	if (Sum > 0.f)
	{
		OutAvgFps = static_cast<float>(Num) / Sum;
	}

	TArray<float> Sorted = FrameSeconds;
	Sorted.Sort([](const float& A, const float& B) { return A > B; }); // 큰 것부터

	const int32 SlowCount = FMath::Max(1, Num / 100);
	float SlowSum = 0.f;
	for (int32 Index = 0; Index < SlowCount; ++Index)
	{
		SlowSum += Sorted[Index];
	}

	const float SlowMean = SlowSum / static_cast<float>(SlowCount);
	if (SlowMean > 0.f)
	{
		OutLowFps = 1.f / SlowMean;
	}

	OutMaxMs = MaxValue * 1000.f;
}

float UGolmokShipPerfSubsystem::WalkSign(float RecordedSeconds)
{
	return FMath::Fmod(RecordedSeconds, 16.f) < 8.f ? 1.f : -1.f;
}

float UGolmokShipPerfSubsystem::MeanGap(const TArray<float>& Times)
{
	if (Times.Num() < 2)
	{
		return 0.f;
	}

	return (Times.Last() - Times[0]) / static_cast<float>(Times.Num() - 1);
}

bool UGolmokShipPerfSubsystem::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}
