// QA27-B: 골목에 행인을 세우는 월드 서브시스템.
// discoveries.json 의 길을 읽어 골목길에 행인을 나누어 세운다.
#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "GolmokWalkerSubsystem.generated.h"

UCLASS()
class GOLMOK_API UGolmokWalkerSubsystem : public UWorldSubsystem
{
	GENERATED_BODY()

public:
	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;

	/**
	 * 순수: 점 PathCount 개의 길에 행인 Walkers 명을 고르게 나누어 시작 지수를 만든다.
	 * PathCount < 4 이거나 Walkers <= 0 이면 빈 배열. 아니면 i = 0..Walkers-1 에 대해 (i + 1) * PathCount / (Walkers + 1).
	 */
	static TArray<int32> StartIndices(int32 PathCount, int32 Walkers);
};
