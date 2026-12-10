#pragma once

// QA39-A: -GolmokPerfLog=<초> 를 주면 프레임 시간을 재어 Saved/Golmok/ship_perf.json 을 쓴다 (Shipping 에서도 돈다).

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "GolmokShipPerf.generated.h"

/**
 * QA39-A: command-line driven frame-time recorder.
 *
 * With -GolmokPerfLog=<seconds> the subsystem drops the first 5 seconds (level load),
 * counts frame deltas for the requested window, then writes one small JSON report to
 * Saved/Golmok/ship_perf.json. Works in Shipping builds: it uses no logs and no profiler.
 */
UCLASS()
class GOLMOK_API UGolmokShipPerfSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UGolmokShipPerfSubsystem, STATGROUP_Tickables); }
	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;

	/** QA41-A: the recorder keeps ticking even while the game is paused (e.g. the menu). */
	virtual bool IsTickableWhenPaused() const override { return true; }

	/** Pure: avg fps = count / sum, low-1% fps from the slowest max(1, Num/100) frames, max frame time in ms. Zeros when empty. */
	static void Summarize(const TArray<float>& FrameSeconds, float& OutAvgFps, float& OutLowFps, float& OutMaxMs);

	/** QA41-A: +1 for the first 8 s of every 16 s, then -1: the walk goes out and comes back. */
	static float WalkSign(float RecordedSeconds);

	/** QA42-A: mean gap in seconds between consecutive spike times; 0 with fewer than two. */
	static float MeanGap(const TArray<float>& Times);

private:
	bool bWalk = false;
	bool bMenuClosed = false;
	FVector WalkAxis = FVector::ZeroVector;
	FVector LastPos = FVector::ZeroVector;
	float MovedCm = 0.f;
	TArray<float> Frames;
	TArray<float> SpikeTimes;
	TArray<float> SpikeMs;
	int32 SpikeCount = 0;
	float Elapsed = 0.f;
	float WantSeconds = -1.f;
	bool bDone = false;
	bool bParsed = false;
	FString WantPreset; // QA67-A: -GolmokPerfPreset=<name>
	bool bPresetApplied = false;
	bool bPresetOk = false; // QA68-F: ApplyPreset returned true
};
