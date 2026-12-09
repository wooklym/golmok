// QA27-A: 길을 따라 걷는 행인 액터.
// 경로는 2D 점 목록이고 그 위를 왕복한다. 플레이어 앞(160cm 미만)에서는 멈춰 선다.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "GolmokWalker.generated.h"

UCLASS()
class GOLMOK_API AGolmokWalker : public ACharacter
{
	GENERATED_BODY()

public:
	AGolmokWalker();

	/** 길의 점을 왕복한다. Count < 2 이면 0. 끝에서는 Dir 를 뒤집고 한 칸 물러선다. */
	static int32 NextIndex(int32 Index, int32 Count, int32& Dir);

	/** 플레이어 앞에서는 멈춰 선다. */
	static bool ShouldWait(float DistToPlayerCm);

	/** 걷는 길을 심는다. Target 은 0..Num-1 로 Clamp. */
	void SetRoute(const TArray<FVector2D>& InPath, int32 StartIndex, int32 InDir);

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

private:
	TArray<FVector2D> Path;
	int32 Target = 0;
	int32 Dir = 1;
};
