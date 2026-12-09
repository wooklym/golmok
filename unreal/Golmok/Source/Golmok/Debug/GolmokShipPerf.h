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

	/** Pure: avg fps = count / sum, low-1% fps from the slowest max(1, Num/100) frames, max frame time in ms. Zeros when empty. */
	static void Summarize(const TArray<float>& FrameSeconds, float& OutAvgFps, float& OutLowFps, float& OutMaxMs);

private:
	TArray<float> Frames;
	float Elapsed = 0.f;
	float WantSeconds = -1.f;
	bool bDone = false;
	bool bParsed = false;
};
