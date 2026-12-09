// QA27-A: 길을 따라 걷는 행인 액터.
#include "Ambient/GolmokWalker.h"

#include "Animation/AnimInstance.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/CapsuleComponent.h"
#include "Engine/SkeletalMesh.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Kismet/GameplayStatics.h"
#include "Sound/SoundAttenuation.h"
#include "Sound/SoundBase.h"

AGolmokWalker::AGolmokWalker()
{
	PrimaryActorTick.bCanEverTick = true;

	GetCapsuleComponent()->InitCapsuleSize(34.f, 88.f);
	GetMesh()->SetRelativeLocation(FVector(0, 0, -88));
	GetMesh()->SetRelativeRotation(FRotator(0, -90, 0));

	bUseControllerRotationYaw = false;
	AutoPossessAI = EAutoPossessAI::Disabled;

	UCharacterMovementComponent* Move = GetCharacterMovement();
	Move->MaxWalkSpeed = 125.f;
	Move->bOrientRotationToMovement = true;
	Move->RotationRate = FRotator(0, 360, 0);
	Move->bRunPhysicsWithNoController = true;

	// QA28-A: 행인은 카메라 채널을 무시해 주인공 카메라의 스프링암을 막지 않는다.
	GetCapsuleComponent()->SetCollisionResponseToChannel(ECC_Camera, ECR_Ignore);
	GetMesh()->SetCollisionResponseToChannel(ECC_Camera, ECR_Ignore);
}

int32 AGolmokWalker::NextIndex(int32 Index, int32 Count, int32& Dir)
{
	if (Count < 2)
	{
		return 0;
	}
	int32 Next = Index + Dir;
	if (Next < 0 || Next >= Count)
	{
		Dir = -Dir;
		Next = Index + Dir;
	}
	return Next;
}

// QA28-C: 가까이 지나가는 것까지는 멈추지 않고, 앞이 정말로 막혔을 때만 멈춘다.
bool AGolmokWalker::ShouldWait(float DistToPlayerCm, float FrontDot)
{
	return DistToPlayerCm < 110.f && FrontDot > 0.6f;
}

// QA37-B: 멈춰 서지 않고 주인공 반대쪽 옆으로 돌아 나가는 방향.
FVector2D AGolmokWalker::AroundStep(const FVector2D& Dir, const FVector2D& ToPlayer)
{
	FVector2D Perp(-Dir.Y, Dir.X);
	if (FVector2D::DotProduct(Perp, ToPlayer) > 0.f)
	{
		Perp = -Perp;
	}
	return (Perp + Dir * 0.3f).GetSafeNormal();
}

// QA28-C: 가까이 지나갈 때는 멈추지 않고 속도만 늦춘다.
float AGolmokWalker::PassSpeed(float DistToPlayerCm)
{
	return DistToPlayerCm < 250.f ? 90.f : 125.f;
}

// QA36-B: 주인공이 220cm 안에서 옆이나 뒤에 있으면 60 cm/s 로 늦춰 주인공이 앞서게 한다. 아니면 PassSpeed.
float AGolmokWalker::BesideSpeed(float DistToPlayerCm, float FrontDot)
{
	if (DistToPlayerCm < 220.f && FrontDot <= 0.2f)
	{
		return 60.f;
	}
	return PassSpeed(DistToPlayerCm);
}

// QA34-B: 주인공이 앞쪽 가까이에 있으면 주인공 반대쪽으로 약 42도 비킨 방향을 돌려준다.
FVector2D AGolmokWalker::Sidestep(const FVector2D& Dir, const FVector2D& ToPlayer)
{
	if (ToPlayer.Size() >= 260.f)
	{
		return Dir;
	}
	const float Dot = FVector2D::DotProduct(Dir, ToPlayer.GetSafeNormal());
	if (Dot <= 0.2f)
	{
		// QA35-B: 220cm 안에서 나란하거나 뒤에 있어도 주인공 반대쪽으로 밀려 비킨다. (QA36-B: 150cm → 220cm, 0.6 → 1.2)
		if (ToPlayer.Size() < 220.f)
		{
			const FVector2D Pushed = (Dir - ToPlayer.GetSafeNormal() * 1.2f).GetSafeNormal();
			return Pushed.IsNearlyZero() ? Dir : Pushed;
		}
		return Dir;
	}
	// 주인공 방향에서 걷는 방향 성분을 뺀 옆 성분. 거의 0 이면 오른쪽을 쓴다.
	FVector2D Side = ToPlayer.GetSafeNormal() - Dir * Dot;
	if (Side.IsNearlyZero())
	{
		Side = FVector2D(-Dir.Y, Dir.X);
	}
	return (Dir - Side.GetSafeNormal() * 0.9f).GetSafeNormal();
}

void AGolmokWalker::SetRoute(const TArray<FVector2D>& InPath, int32 StartIndex, int32 InDir)
{
	Path = InPath;
	Target = FMath::Clamp(StartIndex, 0, FMath::Max(0, InPath.Num() - 1));
	Dir = InDir;
}

FString AGolmokWalker::MeshPathFor(int32 Variant)
{
	// QA28-E: 종류는 넷이다 — 주인공 메시 SKM_Walker 는 고르지 않는다.
	const int32 Kind = (Variant < 0) ? 0 : Variant % 4;
	switch (Kind)
	{
	case 0:
		return TEXT("/Game/GolmokLocal/Characters/Female_Adult_01/SKM_Female_Adult_01.SKM_Female_Adult_01");
	case 1:
		return TEXT("/Game/GolmokLocal/Characters/Male_Adult_08/SKM_Male_Adult_08.SKM_Male_Adult_08");
	case 2:
		return TEXT("/Game/GolmokLocal/Characters/Female_Adult_05/SKM_Female_Adult_05.SKM_Female_Adult_05");
	default:
		return TEXT("/Game/GolmokLocal/Characters/Male_Adult_03/SKM_Male_Adult_03.SKM_Male_Adult_03");
	}
}

void AGolmokWalker::SetLook(int32 Variant)
{
	// QA27-L: BeginPlay 전에 불리면 값만 기억한다 — 겉모습은 BeginPlay 의 ApplyLook 가 한 곳에서 입힌다.
	Look = Variant;
	if (HasActorBegunPlay())
	{
		ApplyLook();
	}
}

void AGolmokWalker::ApplyLook()
{
	// QA27-L: 겉모습(메시·애님·키)은 이 한 곳에서만 정한다. 주인공 메시 SKM_Walker 는 쓰지 않는다.
	// 두 후보 메시는 주인공 아바타와 같은 뼈대이므로 주인공 애님을 그대로 쓴다.
	USkeletalMesh* SkeletalMesh = Cast<USkeletalMesh>(FSoftObjectPath(MeshPathFor(Look)).TryLoad());
	const TCHAR* AnimPath = TEXT("/Game/GolmokLocal/Characters/Walker/Anim/ABP_Unarmed_Walker.ABP_Unarmed_Walker_C");
	if (!SkeletalMesh)
	{
		// QA27-C: 사람 아바타가 실려 없으면 기존 마네킹(Quinn)을 쓴다.
		SkeletalMesh = Cast<USkeletalMesh>(FSoftObjectPath(
			TEXT("/Game/Characters/Mannequins/Meshes/SKM_Quinn_Simple.SKM_Quinn_Simple")).TryLoad());
		AnimPath = TEXT("/Game/Characters/Mannequins/Anims/Unarmed/ABP_Unarmed.ABP_Unarmed_C");
	}
	if (!SkeletalMesh)
	{
		Destroy();
		return;
	}

	GetMesh()->SetSkeletalMesh(SkeletalMesh);

	if (UClass* AnimClass = FSoftClassPath(AnimPath).TryLoadClass<UAnimInstance>())
	{
		GetMesh()->SetAnimInstanceClass(AnimClass);
	}

	// QA27-J: 키는 Look 을 5 로 나눈 나머지로 고른다 — 같은 아바타라도 키가 다르게.
	const int32 HeightIndex = (Look < 0) ? 0 : Look % 5;
	const float HeightScales[] = { 0.96f, 1.02f, 0.99f, 1.04f, 0.94f };
	GetMesh()->SetRelativeScale3D(FVector(HeightScales[HeightIndex]));
}

// QA28-B: 진행 방향 From→To 의 오른쪽으로 OffsetCm 만큼 비킨 점 (우측 통행).
FVector2D AGolmokWalker::LanePoint(const FVector2D& From, const FVector2D& To, float OffsetCm)
{
	const FVector2D D = (To - From).GetSafeNormal();
	if (D.IsNearlyZero())
	{
		return To;
	}
	// 언리얼 좌표에서 진행 방향의 오른쪽은 (-D.Y, D.X).
	return To + FVector2D(-D.Y, D.X) * OffsetCm;
}

void AGolmokWalker::BeginPlay()
{
	Super::BeginPlay();

	// QA27-L: 겉모습은 ApplyLook 한 곳에서만 입힌다 — 서브시스템의 SetLook 이 먼저 불렸어도 Look 에 기억되어 있다.
	ApplyLook();

	// QA35-A: 발소리 다섯 개를 싣는다 — 실제로 없는 경로는 빼고 넣는다.
	const TCHAR* StepPaths[] = {
		TEXT("/Game/Golmok/Audio/footsteps/SW_asphalt.SW_asphalt"),
		TEXT("/Game/Golmok/Audio/footsteps/SW_asphalt_2.SW_asphalt_2"),
		TEXT("/Game/Golmok/Audio/footsteps/SW_asphalt_3.SW_asphalt_3"),
		TEXT("/Game/Golmok/Audio/footsteps/SW_asphalt_4.SW_asphalt_4"),
		TEXT("/Game/Golmok/Audio/footsteps/SW_asphalt_5.SW_asphalt_5"),
	};
	for (const TCHAR* StepPath : StepPaths)
	{
		if (USoundBase* Sound = Cast<USoundBase>(FSoftObjectPath(StepPath).TryLoad()))
		{
			StepSounds.Add(Sound);
		}
	}

	// QA36-A: 발소리에 공간 감쇠를 붙인다 — 소리가 나는 자리가 들려야 좌우와 거리가 구분된다.
	StepAttenuation = NewObject<USoundAttenuation>(this);
	FSoundAttenuationSettings& A = StepAttenuation->Attenuation;
	A.bAttenuate = true;
	A.bSpatialize = true;
	A.AttenuationShape = EAttenuationShape::Sphere;
	A.AttenuationShapeExtents = FVector(150.f);
	A.FalloffDistance = 1400.f;
	A.DistanceAlgorithm = EAttenuationDistanceModel::NaturalSound;
}

// QA34-A: 선분 Camera→Player 와 Walker 사이의 거리가 70cm 미만이면 가림. QA34-D: 또는 카메라에서 240cm 안 (QA35-B: 160cm → 240cm).
bool AGolmokWalker::BlocksView(const FVector& Camera, const FVector& Player, const FVector& Walker)
{
	return FMath::PointDistToSegment(Walker, Camera, Player) < 70.f || FVector::Dist(Walker, Camera) < 240.f;
}

// QA35-A: 카메라까지 1500cm 이상이면 0, 아니면 A = 1 - Dist/1500 으로 0.35 * A * A (거리 0 에서 0.35).
float AGolmokWalker::StepGain(float DistCm)
{
	if (DistCm >= 1500.f)
	{
		return 0.f;
	}
	const float A = 1.f - DistCm / 1500.f;
	return 0.35f * A * A;
}

void AGolmokWalker::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	// QA34-A: 카메라와 주인공 사이에 든 행인은 그리지 않는다.
	if (APlayerCameraManager* CamMgr = UGameplayStatics::GetPlayerCameraManager(this, 0))
	{
		if (const APawn* PlayerPawn = UGameplayStatics::GetPlayerPawn(this, 0))
		{
			const bool bHide = BlocksView(CamMgr->GetCameraLocation(), PlayerPawn->GetActorLocation(), GetActorLocation());
			if (GetMesh()->IsVisible() == bHide)
			{
				GetMesh()->SetVisibility(!bHide);
			}
		}
	}

	// QA35-A: 걸음 수 — 멈춰 서서 일찍 return 하는 경우에도 세도록 Super::Tick 바로 아래에서 센다.
	const FVector Now = GetActorLocation();
	if (!bHasLastStep)
	{
		LastStepLoc = Now;
		bHasLastStep = true;
	}
	else
	{
		StepAccumCm += FVector::Dist2D(Now, LastStepLoc);
		LastStepLoc = Now;
	}
	if (StepAccumCm >= 68.f)
	{
		StepAccumCm = 0.f;
		if (StepSounds.Num() > 0)
		{
			if (APlayerCameraManager* CamMgr = UGameplayStatics::GetPlayerCameraManager(this, 0))
			{
				const float Gain = StepGain(FVector::Dist(Now, CamMgr->GetCameraLocation()));
				if (Gain > 0.01f)
				{
					// QA36-A: 크기는 감쇠 설정이 거리로 줄인다(안쪽 150cm, 1400cm 에 걸쳐), 좌우도 들린다.
					UGameplayStatics::PlaySoundAtLocation(this,
						StepSounds[FMath::RandHelper(StepSounds.Num())], Now, 0.35f,
						FMath::FRandRange(0.92f, 1.08f), 0.f, StepAttenuation);
				}
			}
		}
	}

	if (Path.Num() < 2)
	{
		return;
	}

	const FVector Here = GetActorLocation();
	// QA28-B: 목표는 가장자리 점이 아니라 그 점으로 가는 방향의 오른쪽으로 70cm 비킨 곳 (우측 통행).
	const int32 Prev = FMath::Clamp(Target - Dir, 0, Path.Num() - 1);
	const FVector2D Goal = LanePoint(Path[Prev], Path[Target], 70.f);
	const FVector2D To(Goal.X - Here.X, Goal.Y - Here.Y);
	if (To.Size() < 60.f)
	{
		Target = NextIndex(Target, Path.Num(), Dir);
		return;
	}

	const FVector2D Dir2D = To.GetSafeNormal();
	// QA34-B: 주인공 때문에 비킬 수 있는 걷기 방향 (Dir2D 는 const 이므로 복사본을 쓴다).
	FVector2D Step = Dir2D;

	// QA28-C: 앞이 정말로 막혔을 때만 멈추고, 가까이 지나갈 때는 속도만 늦춘다.
	const APawn* PlayerPawn = UGameplayStatics::GetPlayerPawn(this, 0);
	if (PlayerPawn)
	{
		const FVector PlayerLoc = PlayerPawn->GetActorLocation();
		const FVector2D ToPlayer(PlayerLoc.X - Here.X, PlayerLoc.Y - Here.Y);
		const float Dist = ToPlayer.Size();
		const float FrontDot = FVector2D::DotProduct(Dir2D, ToPlayer.GetSafeNormal());
		if (ShouldWait(Dist, FrontDot))
		{
			// QA37-B: 멈춰 서지 않고 옆으로 돌아 나간다.
			Step = AroundStep(Dir2D, ToPlayer);
			GetCharacterMovement()->MaxWalkSpeed = 70.f;
		}
		else
		{
			// QA34-B: 앞쪽 가까이에 주인공이 있으면 비킨 방향을 걷기 입력에 쓴다.
			Step = Sidestep(Dir2D, ToPlayer);
			GetCharacterMovement()->MaxWalkSpeed = BesideSpeed(Dist, FrontDot);
		}
	}
	else
	{
		GetCharacterMovement()->MaxWalkSpeed = 125.f;
	}

	AddMovementInput(FVector(Step.X, Step.Y, 0.f), 1.f);
}
