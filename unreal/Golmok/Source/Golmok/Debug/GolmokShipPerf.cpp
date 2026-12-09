// QA39-A: -GolmokPerfLog=<초> 를 주면 프레임 시간을 재어 Saved/Golmok/ship_perf.json 을 쓴다 (Shipping 에서도 돈다).
#include "Debug/GolmokShipPerf.h"

#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"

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

	if (Elapsed >= 5.f + WantSeconds)
	{
		float AvgFps = 0.f;
		float LowFps = 0.f;
		float MaxMs = 0.f;
		Summarize(Frames, AvgFps, LowFps, MaxMs);

		const FString Json = FString::Printf(
			TEXT("{\"seconds\": %.1f, \"frames\": %d, \"avg_fps\": %.1f, \"low1_fps\": %.1f, ")
			TEXT("\"max_ms\": %.1f, \"note\": \"player idle at spawn\"}"),
			WantSeconds,
			Frames.Num(),
			AvgFps,
			LowFps,
			MaxMs);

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

bool UGolmokShipPerfSubsystem::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}
