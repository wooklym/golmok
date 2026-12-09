// QA27-A: 길을 따라 걷는 행인 액터.
#include "Ambient/GolmokWalker.h"

#include "Animation/AnimInstance.h"
#include "Components/CapsuleComponent.h"
#include "Engine/SkeletalMesh.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Kismet/GameplayStatics.h"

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

bool AGolmokWalker::ShouldWait(float DistToPlayerCm)
{
	return DistToPlayerCm < 160.f;
}

void AGolmokWalker::SetRoute(const TArray<FVector2D>& InPath, int32 StartIndex, int32 InDir)
{
	Path = InPath;
	Target = FMath::Clamp(StartIndex, 0, FMath::Max(0, InPath.Num() - 1));
	Dir = InDir;
}

FString AGolmokWalker::MeshPathFor(int32 Variant)
{
	// QA27-J: 종류는 두 개뿐이다 — 주인공 메시 SKM_Walker 는 고르지 않는다.
	const int32 Kind = (Variant < 0) ? 0 : Variant % 2;
	switch (Kind)
	{
	case 0:
		return TEXT("/Game/GolmokLocal/Characters/Female_Adult_01/SKM_Female_Adult_01.SKM_Female_Adult_01");
	default:
		return TEXT("/Game/GolmokLocal/Characters/Male_Adult_08/SKM_Male_Adult_08.SKM_Male_Adult_08");
	}
}

void AGolmokWalker::SetLook(int32 Variant)
{
	// QA27-D: 메시가 실려 있지 않으면 아무것도 하지 않는다 — BeginPlay 가 고른 모습 그대로.
	USkeletalMesh* SkeletalMesh = Cast<USkeletalMesh>(FSoftObjectPath(MeshPathFor(Variant)).TryLoad());
	if (!SkeletalMesh)
	{
		return;
	}
	GetMesh()->SetSkeletalMesh(SkeletalMesh);

	// 두 후보 메시는 주인공 아바타와 같은 뼈대이므로 주인공 애님을 그대로 쓴다.
	if (UClass* AnimClass = FSoftClassPath(
			TEXT("/Game/GolmokLocal/Characters/Walker/Anim/ABP_Unarmed_Walker.ABP_Unarmed_Walker_C"))
			.TryLoadClass<UAnimInstance>())
	{
		GetMesh()->SetAnimInstanceClass(AnimClass);
	}

	// QA27-J: 키는 Variant 를 5 로 나눈 나머지로 고른다 — 같은 아바타라도 키가 다르게.
	const int32 HeightIndex = (Variant < 0) ? 0 : Variant % 5;
	const float HeightScales[] = { 0.96f, 1.02f, 0.99f, 1.04f, 0.94f };
	GetMesh()->SetRelativeScale3D(FVector(HeightScales[HeightIndex]));
}

void AGolmokWalker::BeginPlay()
{
	Super::BeginPlay();

	// Player/GolmokCharacter.cpp 의 ApplyCharacterVisuals 와 같은 일이다 (100~126줄 본보기).
	// QA27-C: 사람 아바타 후보를 먼저 시도하고, 없으면 기존 마네킹(Quinn)을 쓴다.
	struct FVisualCandidate
	{
		const TCHAR* MeshPath;
		const TCHAR* AnimPath;
	};
	const FVisualCandidate Candidates[] = {
		{ TEXT("/Game/GolmokLocal/Characters/Walker/SKM_Walker.SKM_Walker"),
		  TEXT("/Game/GolmokLocal/Characters/Walker/Anim/ABP_Unarmed_Walker.ABP_Unarmed_Walker_C") },
		{ TEXT("/Game/Characters/Mannequins/Meshes/SKM_Quinn_Simple.SKM_Quinn_Simple"),
		  TEXT("/Game/Characters/Mannequins/Anims/Unarmed/ABP_Unarmed.ABP_Unarmed_C") },
	};

	USkeletalMesh* SkeletalMesh = nullptr;
	const FVisualCandidate* Picked = nullptr;
	for (const FVisualCandidate& Candidate : Candidates)
	{
		SkeletalMesh = Cast<USkeletalMesh>(FSoftObjectPath(Candidate.MeshPath).TryLoad());
		if (SkeletalMesh)
		{
			Picked = &Candidate;
			break;
		}
	}

	if (!SkeletalMesh)
	{
		Destroy();
		return;
	}

	GetMesh()->SetSkeletalMesh(SkeletalMesh);

	if (UClass* AnimClass = FSoftClassPath(Picked->AnimPath).TryLoadClass<UAnimInstance>())
	{
		GetMesh()->SetAnimInstanceClass(AnimClass);
	}

	// QA27-C: 행인마다 키를 조금 다르게 한다 — 액터 이름 해시로 3단 중 하나를 고른다.
	const float HeightScales[] = { 0.94f, 0.98f, 1.03f };
	const uint32 HashIndex = GetTypeHash(GetFName()) % 3u;
	GetMesh()->SetRelativeScale3D(FVector(HeightScales[HashIndex]));
}

void AGolmokWalker::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	if (Path.Num() < 2)
	{
		return;
	}

	const APawn* PlayerPawn = UGameplayStatics::GetPlayerPawn(this, 0);
	if (PlayerPawn && ShouldWait(FVector::Dist2D(GetActorLocation(), PlayerPawn->GetActorLocation())))
	{
		return;
	}

	const FVector Here = GetActorLocation();
	const FVector2D To(Path[Target].X - Here.X, Path[Target].Y - Here.Y);
	if (To.Size() < 60.f)
	{
		Target = NextIndex(Target, Path.Num(), Dir);
		return;
	}

	const FVector2D Dir2D = To.GetSafeNormal();
	AddMovementInput(FVector(Dir2D.X, Dir2D.Y, 0.f), 1.f);
}
