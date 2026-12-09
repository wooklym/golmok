// QA27-B: 골목에 행인 세 명.
// 골목 레벨이 시작할 때 discoveries.json 의 길을 읽어 지수마다 행인을 한 명씩 세운다.
#include "Ambient/GolmokWalkerSubsystem.h"

#include "Ambient/GolmokWalker.h"
#include "CoreGlobals.h"
#include "Engine/World.h"
#include "HAL/IConsoleManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "UI/GolmokMapOverlaySubsystem.h"

// QA27-B. 파일 범위 도움글은 이름 붙은 namespace 안에 둔다(unity build).
namespace GolmokWalkerSubsystemDetail
{
	TAutoConsoleVariable<int32> CVarWalkers(
		TEXT("golmok.Walkers"),
		5, // QA27-F: 셋은 긴 골목에 드물다 — 기본값을 다섯으로.
		TEXT("골목 길에 세우는 행인의 수. 0 이하이면 세우지 않는다."),
		ECVF_Default);
}

bool UGolmokWalkerSubsystem::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

TArray<int32> UGolmokWalkerSubsystem::StartIndices(const int32 PathCount, const int32 Walkers)
{
	TArray<int32> Out;
	if (PathCount < 4 || Walkers <= 0)
	{
		return Out;
	}
	Out.Reserve(Walkers);
	for (int32 i = 0; i < Walkers; ++i)
	{
		Out.Add((i + 1) * PathCount / (Walkers + 1));
	}
	return Out;
}

void UGolmokWalkerSubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	if (GIsAutomationTesting)
	{
		return; // 자동 시험은 건드리지 않는다
	}
	if (!InWorld.GetMapName().Contains(TEXT("L_Alley")))
	{
		return; // 다른 레벨의 길이 아니다
	}
	const int32 Walkers = GolmokWalkerSubsystemDetail::CVarWalkers.GetValueOnGameThread();
	if (Walkers <= 0)
	{
		return;
	}
	FString Text;
	const FString File = FPaths::Combine(FPaths::ProjectConfigDir(), TEXT("Golmok/discoveries.json"));
	TArray<FVector2D> Path;
	TArray<FGolmokMapSpot> Spots;
	if (!FFileHelper::LoadFileToString(Text, *File) || !UGolmokMapOverlaySubsystem::ParseMap(Text, Path, Spots))
	{
		return; // 길이 없다
	}
	const TArray<int32> Indices = StartIndices(Path.Num(), Walkers);
	for (int32 i = 0; i < Indices.Num(); ++i)
	{
		const int32 K = Indices[i];
		const FVector2D& Point = Path[K];
		FHitResult Hit;
		if (!InWorld.LineTraceSingleByChannel(Hit, FVector(Point.X, Point.Y, 2000.0),
				FVector(Point.X, Point.Y, -2000.0), ECC_WorldStatic))
		{
			continue; // 바닥을 찾지 못한 자리는 건너뛴다
		}
		FActorSpawnParameters Params;
		Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AdjustIfPossibleButAlwaysSpawn;
		AGolmokWalker* Walker = InWorld.SpawnActor<AGolmokWalker>(
			FVector(Point.X, Point.Y, Hit.Location.Z + 90.0), FRotator::ZeroRotator, Params);
		if (Walker)
		{
			Walker->SetRoute(Path, K, (i % 2 == 0) ? 1 : -1);
			Walker->SetLook(i); // QA27-D: 행인마다 다른 아바타
		}
	}
}
