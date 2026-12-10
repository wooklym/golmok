#pragma once
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "GolmokShopSubsystem.generated.h"

/**
 * QA6-A: tells the rest of the game when the player stands inside the corner shop
 * (Content/Python/golmok/corner_shop.py builds it; its floor actor carries the tag GolmokShopFloor).
 * Inside: AGolmokTimeOfDay::EnterInterior("corner_shop") (interior lighting overlay, interior ambience, quieter
 * rain, no screen rain) and an indoor camera (QA7-A: shorter boom, raised over the shoulder, wider view; the body is
 * hidden while a wall pushes the camera right up to it). Outside: all of it is put back.
 * QA8-B: the shop door (actor tagged GolmokShopDoor) swings inwards while the player is near it.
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
	/** Pure: boom length indoors for a boom that is Outside cm long outdoors (never longer than outdoors). */
	static float InsideArmLength(float Outside);
	/** Pure, with hysteresis: hide the body when the camera is this close to the chest (cm)? */
	static bool ShouldHideBody(float CameraDistanceCm, bool bCurrentlyHidden);
	/** Pure: the angle (degrees) the door wants for a player this far (2D cm) from the closed door's centre. */
	static float DoorTargetAngle(float DistanceCm);
	/** Pure: centre of a door leaf HalfWidthCm from its hinge, swung AngleDeg inwards (+Y) from closed (+X). */
	static FVector DoorCentre(const FVector& Hinge, float HalfWidthCm, float AngleDeg);
	/** Pure (QA47-B): does a prop with these bounds stand between Camera and Chest? Big boxes (walls, floor: any half extent over 150 cm) never count. */
	static bool BlocksCamera(const FBox& Prop, const FVector& Camera, const FVector& Chest);

private:
	void UpdateBody(class APlayerController* PC, class APawn* Pawn);
	void UpdateDoor(const class APawn* Pawn, float DeltaTime);
	void UpdateOccluders(class APlayerController* PC, const class APawn* Pawn);
	FBox Room = FBox(ForceInit);
	bool bHasRoom = false;
	bool bInside = false;
	/** QA53-B: the small-room reverb that is on while the player is inside. */
	UPROPERTY(Transient)
	TObjectPtr<class UReverbEffect> ShopReverb;
	/** Boom length to go back to after leaving; 0 while the boom is not ours to drive. */
	float OutsideArmLength = 0.f;
	FVector OutsideSocketOffset = FVector::ZeroVector;
	float OutsideFov = 0.f;
	bool bBodyHidden = false;
	TWeakObjectPtr<AActor> Door;
	/** QA47-C: the room's small props (found on entering) and the ones hidden right now. */
	TArray<TWeakObjectPtr<class UStaticMeshComponent>> RoomProps;
	TArray<TWeakObjectPtr<class UStaticMeshComponent>> HiddenProps;
	bool bPropsScanned = false;
	FVector DoorClosedCentre = FVector::ZeroVector;
	float DoorHalfWidth = 75.f;
	float DoorAngle = 0.f;
	float CheckAccum = 0.f;
};
