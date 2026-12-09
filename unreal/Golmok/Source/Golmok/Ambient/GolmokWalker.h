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

	/** QA27-D: 아바타를 갈아입힌다. 메시가 실려 있으면 메시·애님·키를 Variant 로 고른 것으로 바꾼다. */
	void SetLook(int32 Variant);

	/** QA27-D: Variant 를 2 로 나눈 나머지에 해당하는 아바타 메시 경로 (0 은 Female_Adult_01, 1 은 Male_Adult_08; 주인공 메시 SKM_Walker 는 고르지 않는다). 음수는 0 으로 본다. */
	static FString MeshPathFor(int32 Variant);

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

private:
	TArray<FVector2D> Path;
	int32 Target = 0;
	int32 Dir = 1;
};
