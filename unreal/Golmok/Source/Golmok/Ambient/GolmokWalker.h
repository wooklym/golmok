// QA27-A: 길을 따라 걷는 행인 액터.
// 경로는 2D 점 목록이고 그 위를 왕복한다. QA28-C: 주인공이 앞을 막았을 때(110cm 미만이고 앞쪽)만 멈추고, 가까이 지나갈 때는 속도만 늦춘다.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "GolmokWalker.generated.h"

class USoundBase;
class USoundAttenuation;

UCLASS()
class GOLMOK_API AGolmokWalker : public ACharacter
{
	GENERATED_BODY()

public:
	AGolmokWalker();

	/** 길의 점을 왕복한다. Count < 2 이면 0. 끝에서는 Dir 를 뒤집고 한 칸 물러선다. */
	static int32 NextIndex(int32 Index, int32 Count, int32& Dir);

	/** QA28-C: 주인공이 정말 앞을 막았을 때만 true — 110cm 미만이고 FrontDot(진행 방향과 주인공 방향의 내적)가 0.6 초과일 때. */
	static bool ShouldWait(float DistToPlayerCm, float FrontDot);

	/** QA28-C: 가까이 지나갈 때 늦추는 걷기 속도 — 250cm 미만이면 90, 아니면 125. */
	static float PassSpeed(float DistToPlayerCm);

	/** QA36-B: 주인공이 220cm 안에서 옆이나 뒤에 있으면 60 cm/s 로 늦춰 주인공이 앞서게 한다. 아니면 PassSpeed. */
	static float BesideSpeed(float DistToPlayerCm, float FrontDot);

	/** QA34-A: Walker 에서 선분 Camera→Player 까지의 거리가 70cm 미만이면 true — 카메라와 주인공 사이에 든 행인. QA34-D: 또는 카메라에서 240cm 안 (QA35-B: 160cm → 240cm). */
	static bool BlocksView(const FVector& Camera, const FVector& Player, const FVector& Walker);

	/** QA28-B: 진행 방향 From→To 의 오른쪽으로 OffsetCm 만큼 비킨 점. From 과 To 가 거의 같으면 To 를 그대로 돌려준다. */
	static FVector2D LanePoint(const FVector2D& From, const FVector2D& To, float OffsetCm);

	/** QA34-B: 주인공이 앞쪽 가까이에 있으면(거리 260cm 미만이고 Dir · ToPlayer.GetSafeNormal() 내적이 0.2 초과) 주인공 반대쪽으로 약 42도 비킨 방향을 돌려준다. 아니면 Dir 을 그대로 돌려준다. Dir 은 걷는 방향 단위 벡터, ToPlayer 는 행인에서 주인공까지의 벡터(cm). QA35-B: 220cm 안에서 나란하거나 뒤에 있으면 주인공 반대쪽으로 민다 (QA36-B: 150cm → 220cm). */
	static FVector2D Sidestep(const FVector2D& Dir, const FVector2D& ToPlayer);

	/** QA37-B: 앞이 주인공으로 막혔을 때 걷는 방향: 주인공 반대쪽 옆으로 돌아 나간다. */
	static FVector2D AroundStep(const FVector2D& Dir, const FVector2D& ToPlayer);

	/** QA35-A: 걷는 행인의 발소리 크기. 듣는 곳(카메라)까지 거리가 1500cm 이상이면 0, 아니면 A = 1 - Dist/1500 으로 0.35f * A * A 를 돌려준다 (거리 0 에서 0.35). QA36-A: 이제 소리를 낼지 말지만 정한다. */
	static float StepGain(float DistCm);

	/** 걷는 길을 심는다. Target 은 0..Num-1 로 Clamp. */
	void SetRoute(const TArray<FVector2D>& InPath, int32 StartIndex, int32 InDir);

	/** QA27-D: 아바타를 갈아입힌다. QA27-L: Variant 를 Look 에 기억하고, BeginPlay 이후라면 곧바로 ApplyLook 을 부른다. */
	void SetLook(int32 Variant);

	/** QA27-D: QA28-E: Variant 를 4 로 나눈 나머지에 해당하는 아바타 메시 경로 (0 은 Female_Adult_01, 1 은 Male_Adult_08, 2 는 Female_Adult_05, 3 은 Male_Adult_03; 주인공 메시 SKM_Walker 는 고르지 않는다). 음수는 0 으로 본다. */
	static FString MeshPathFor(int32 Variant);

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

private:
	TArray<FVector2D> Path;
	int32 Target = 0;
	int32 Dir = 1;

	/** QA27-L: SetLook 가 기억한 아바타 종류. 겉모습은 ApplyLook 한 곳에서만 입힌다. */
	int32 Look = 0;

	/** QA27-L: Look 에 따른 메시·애님·키를 액터에 입힌다. 메시가 없으면 마네킹, 그것도 없으면 Destroy. */
	void ApplyLook();

	/** QA35-A: 지난 발소리부터 지금까지 이동한 거리 (cm). 68 이상이면 소리를 내고 0 으로 돌린다. */
	float StepAccumCm = 0.f;

	/** QA35-A: 걸음 거리를 재기 위해 기억한 지난 프레임의 위치. */
	FVector LastStepLoc = FVector::ZeroVector;

	/** QA35-A: LastStepLoc 에 유효한 값이 들어 있는지. */
	bool bHasLastStep = false;

	/** QA35-A: BeginPlay 에서 실은 발소리 (실제로 없는 경로는 빼고 넣는다). */
	UPROPERTY(Transient)
	TArray<TObjectPtr<USoundBase>> StepSounds;

	/** QA36-A: 발소리의 공간 감쇠 설정 — 좌우와 거리가 들리게 한다. */
	UPROPERTY(Transient)
	TObjectPtr<USoundAttenuation> StepAttenuation;
};
