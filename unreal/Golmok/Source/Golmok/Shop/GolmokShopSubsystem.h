#pragma once
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "GolmokShopSubsystem.generated.h"

/**
 * QA6-A: tells the rest of the game when the player stands inside the corner shop
 * (Content/Python/golmok/corner_shop.py builds it; its floor actor carries the tag GolmokShopFloor).
 * Inside: AGolmokTimeOfDay::EnterInterior("corner_shop") (interior lighting overlay, interior ambience, quieter
 * rain, no screen rain) and a shorter camera boom so the walls do not fill the screen. Outside: both are put back.
 * A level without a tagged floor (L_Dev, the test levels) never activates it.
 */
UCLASS()
class GOLMOK_API UGolmokShopSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;

	bool IsPlayerInside() const { return bInside; }
	/** Pure: the room box of a floor slab (XY inset by the walls, Z from just under the floor top to the ceiling). */
	static FBox RoomFromFloor(const FBox& Floor);
	/** Pure: is Point inside Room (borders count as inside)? */
	static bool IsInsideRoom(const FBox& Room, const FVector& Point);

private:
	FBox Room = FBox(ForceInit);
	bool bHasRoom = false;
	bool bInside = false;
	/** Boom length to go back to after leaving; 0 while the boom is not ours to drive. */
	float OutsideArmLength = 0.f;
	float CheckAccum = 0.f;
};
