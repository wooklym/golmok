// QA39-A: -GolmokPerfLog=<초> 를 주면 프레임 시간을 재어 Saved/Golmok/ship_perf.json 을 쓴다 (Shipping 에서도 돈다).
#include "Debug/GolmokShipPerf.h"

#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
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
	}

	if (WantSeconds <= 0.f)
	{
		bDone = true;
		return;
	}

	Elapsed += DeltaTime;
	if (Elapsed <= 5.f)
	{
		return; // 로딩 직후는 버린다.
	}

	Frames.Add(DeltaTime);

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

		const FString Json = FString::Printf(
			TEXT("{\"seconds\": %.1f, \"frames\": %d, \"avg_fps\": %.1f, \"low1_fps\": %.1f, ")
			TEXT("\"max_ms\": %.1f, \"walk\": %s, \"menu_closed\": %s, \"moved_cm\": %.0f}"),
			WantSeconds,
			Frames.Num(),
			AvgFps,
			LowFps,
			MaxMs,
			bWalk ? TEXT("true") : TEXT("false"),
			bMenuClosed ? TEXT("true") : TEXT("false"),
			MovedCm);

		const FString Path = FPaths::Combine(FPaths::ProjectSavedDir(), TEXT("Golmok/ship_perf.json"));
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

bool UGolmokShipPerfSubsystem::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}
