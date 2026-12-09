#include "Player/GolmokCharacter.h"

#include "Golmok.h"

#include "Animation/AnimInstance.h"
#include "Camera/CameraComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/LocalPlayer.h"
#include "Engine/SkeletalMesh.h"
#include "EnhancedInputComponent.h"
#include "EnhancedInputSubsystems.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/SpringArmComponent.h"
#include "InputAction.h"
#include "InputActionValue.h"
#include "InputMappingContext.h"
#include "InputModifiers.h"
// [QA3-B hook]
#include "Camera/PlayerCameraManager.h"
// [QA19 hook]
#include "Player/GolmokFeelComponent.h"
// [/QA19 hook]

AGolmokCharacter::AGolmokCharacter()
{
	PrimaryActorTick.bCanEverTick = false;

	// Roughly a 180 cm adult.
	GetCapsuleComponent()->InitCapsuleSize(42.f, 92.f);

	// Character turns toward movement; camera orbits independently.
	bUseControllerRotationPitch = false;
	bUseControllerRotationYaw = false;
	bUseControllerRotationRoll = false;

	UCharacterMovementComponent* Movement = GetCharacterMovement();
	Movement->bOrientRotationToMovement = true;
	Movement->RotationRate = FRotator(0.f, 540.f, 0.f);
	Movement->MaxWalkSpeed = WalkSpeed;
	Movement->MinAnalogWalkSpeed = 20.f;
	Movement->BrakingDecelerationWalking = 2000.f;
	Movement->JumpZVelocity = 420.f;
	Movement->AirControl = 0.3f;
	// Alleys have curbs and single steps: allow up to ~25 cm, walkable slopes up to 45 degrees.
	Movement->MaxStepHeight = 25.f;
	Movement->SetWalkableFloorAngle(45.f);

	CameraBoom = CreateDefaultSubobject<USpringArmComponent>(TEXT("CameraBoom"));
	CameraBoom->SetupAttachment(RootComponent);
	CameraBoom->TargetArmLength = 320.f;
	CameraBoom->SocketOffset = FVector(0.f, 45.f, 55.f);
	// [WP-18 hook] Fallback pawn without a roster entry frames like the adult manny entry (socket_cm after T23 #108, R108-6).
	CameraBoom->SocketOffset = FVector(0.f, 45.f, 2.f);
	// [/WP-18 hook]
	CameraBoom->bUsePawnControlRotation = true;
	// Narrow alleys: keep the boom collision test on so the camera never clips into walls.
	CameraBoom->bDoCollisionTest = true;
	CameraBoom->ProbeSize = 14.f;
	CameraBoom->bEnableCameraLag = true;
	CameraBoom->CameraLagSpeed = 12.f;

	FollowCamera = CreateDefaultSubobject<UCameraComponent>(TEXT("FollowCamera"));
	FollowCamera->SetupAttachment(CameraBoom, USpringArmComponent::SocketName);
	FollowCamera->bUsePawnControlRotation = false;
	FollowCamera->SetFieldOfView(80.f);
	// [QA22 hook] 플레이 카메라는 모션 블러 없이 (걷는 게임이라 화면 번짐이 필요 없다)
	FollowCamera->PostProcessSettings.bOverride_MotionBlurAmount = true;
	FollowCamera->PostProcessSettings.MotionBlurAmount = 0.f;
	// [/QA22 hook]

	GetMesh()->SetRelativeLocationAndRotation(FVector(0.f, 0.f, -92.f), FRotator(0.f, -90.f, 0.f));
	// [QA3-B hook] walking-game feel: the camera eases into turns.
	CameraBoom->bEnableCameraRotationLag = true;
	CameraBoom->CameraRotationLagSpeed = 16.f;
	// [/QA3-B hook]
	// [QA19 hook] how stopping, turning and the camera in narrow places feel
	CreateDefaultSubobject<UGolmokFeelComponent>(TEXT("Feel"));
	// QA19-D: the same five movement values on the CDO, so the class default matches what BeginPlay sets.
	Movement->MaxAcceleration = UGolmokFeelComponent::Acceleration;
	Movement->BrakingDecelerationWalking = UGolmokFeelComponent::Braking;
	Movement->BrakingFrictionFactor = UGolmokFeelComponent::BrakingFrictionFactor;
	Movement->GroundFriction = UGolmokFeelComponent::Friction;
	Movement->RotationRate = FRotator(0.f, UGolmokFeelComponent::TurnDegreesPerSecond, 0.f);
	// [/QA19 hook]
}

void AGolmokCharacter::PostInitializeComponents()
{
	Super::PostInitializeComponents();

	// Config values are loaded after the constructor ran on the CDO; re-apply the speed.
	GetCharacterMovement()->MaxWalkSpeed = WalkSpeed;
	ApplyCharacterVisuals();
}

void AGolmokCharacter::ApplyCharacterVisuals()
{
	USkeletalMesh* SkeletalMesh = nullptr;
	if (CharacterMeshPath.IsValid())
	{
		SkeletalMesh = Cast<USkeletalMesh>(CharacterMeshPath.TryLoad());
	}

	if (!SkeletalMesh)
	{
		UE_LOG(LogGolmok, Warning,
			TEXT("Character mesh '%s' not found; showing capsule. Add the Third Person content pack or set CharacterMeshPath."),
			*CharacterMeshPath.ToString());
		GetCapsuleComponent()->SetHiddenInGame(false);
		return;
	}

	GetMesh()->SetSkeletalMesh(SkeletalMesh);

	if (AnimClassPath.IsValid())
	{
		if (UClass* AnimClass = AnimClassPath.TryLoadClass<UAnimInstance>())
		{
			GetMesh()->SetAnimInstanceClass(AnimClass);
		}
		else
		{
			UE_LOG(LogGolmok, Warning, TEXT("Anim class '%s' not found; mesh will stay in reference pose."),
				*AnimClassPath.ToString());
		}
	}
}

void AGolmokCharacter::EnsureInputAssets()
{
	if (DefaultMappingContext)
	{
		return;
	}

	MoveAction = NewObject<UInputAction>(this, TEXT("IA_Move"));
	MoveAction->ValueType = EInputActionValueType::Axis2D;

	LookAction = NewObject<UInputAction>(this, TEXT("IA_Look"));
	LookAction->ValueType = EInputActionValueType::Axis2D;

	JumpAction = NewObject<UInputAction>(this, TEXT("IA_Jump"));
	JumpAction->ValueType = EInputActionValueType::Boolean;

	RunAction = NewObject<UInputAction>(this, TEXT("IA_Run"));
	RunAction->ValueType = EInputActionValueType::Boolean;

	DefaultMappingContext = NewObject<UInputMappingContext>(this, TEXT("IMC_Default"));
	UInputMappingContext* Context = DefaultMappingContext;

	// Keyboard keys produce a 1D value on X. Swizzle moves it to Y (forward/back); Negate flips it.
	auto MapMoveKey = [Context, this](const FKey& Key, bool bToY, bool bNegate)
	{
		FEnhancedActionKeyMapping& Mapping = Context->MapKey(MoveAction, Key);
		if (bToY)
		{
			Mapping.Modifiers.Add(NewObject<UInputModifierSwizzleAxis>(Context));
		}
		if (bNegate)
		{
			Mapping.Modifiers.Add(NewObject<UInputModifierNegate>(Context));
		}
	};
	MapMoveKey(EKeys::W, true, false);
	MapMoveKey(EKeys::S, true, true);
	MapMoveKey(EKeys::D, false, false);
	MapMoveKey(EKeys::A, false, true);
	Context->MapKey(MoveAction, EKeys::Gamepad_Left2D);

	// Mouse/right stick Y is positive when pushed up; pitch input is positive when looking down.
	auto MapLookKey = [Context, this](const FKey& Key)
	{
		FEnhancedActionKeyMapping& Mapping = Context->MapKey(LookAction, Key);
		if (!bInvertLookY)
		{
			UInputModifierNegate* Negate = NewObject<UInputModifierNegate>(Context);
			Negate->bX = false;
			Negate->bY = true;
			Negate->bZ = false;
			Mapping.Modifiers.Add(Negate);
		}
	};
	MapLookKey(EKeys::Mouse2D);
	MapLookKey(EKeys::Gamepad_Right2D);

	Context->MapKey(JumpAction, EKeys::SpaceBar);
	Context->MapKey(JumpAction, EKeys::Gamepad_FaceButton_Bottom);

	Context->MapKey(RunAction, EKeys::LeftShift);
	Context->MapKey(RunAction, EKeys::Gamepad_LeftThumbstick);
	// [QA3-B hook] gamepad feel: radial dead zones on both sticks; the look stick is degrees per second
	// (scaled by frame time), so the turn speed no longer depends on the frame rate.
	for (int32 Index = 0; Index < Context->GetMappings().Num(); ++Index)
	{
		FEnhancedActionKeyMapping& Mapping = Context->GetMapping(Index);
		const bool bLookStick = Mapping.Key == EKeys::Gamepad_Right2D;
		if (!bLookStick && Mapping.Key != EKeys::Gamepad_Left2D)
		{
			continue;
		}
		UInputModifierDeadZone* DeadZone = NewObject<UInputModifierDeadZone>(Context);
		DeadZone->LowerThreshold = 0.18f;
		DeadZone->UpperThreshold = 0.95f;
		DeadZone->Type = EDeadZoneType::Radial;
		Mapping.Modifiers.Insert(DeadZone, 0);
		if (bLookStick)
		{
			UInputModifierScalar* Speed = NewObject<UInputModifierScalar>(Context);
			Speed->Scalar = FVector(150.0, 100.0, 1.0); // yaw, pitch in degrees per second at full tilt
			Mapping.Modifiers.Add(Speed);
			Mapping.Modifiers.Add(NewObject<UInputModifierScaleByDeltaTime>(Context));
		}
	}
	// [/QA3-B hook]
}

void AGolmokCharacter::AddMappingContext() const
{
	const APlayerController* PC = Cast<APlayerController>(Controller);
	if (!PC || !DefaultMappingContext)
	{
		return;
	}
	// [QA3-B hook] keep the view off the ground and out of the sky
	if (PC->PlayerCameraManager)
	{
		PC->PlayerCameraManager->ViewPitchMin = -60.f;
		PC->PlayerCameraManager->ViewPitchMax = 35.f;
	}
	// [/QA3-B hook]
	if (UEnhancedInputLocalPlayerSubsystem* Subsystem =
			ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(PC->GetLocalPlayer()))
	{
		Subsystem->AddMappingContext(DefaultMappingContext, 0);
	}
}

void AGolmokCharacter::NotifyControllerChanged()
{
	Super::NotifyControllerChanged();
	EnsureInputAssets();
	AddMappingContext();
}

void AGolmokCharacter::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);
	EnsureInputAssets();

	UEnhancedInputComponent* Input = Cast<UEnhancedInputComponent>(PlayerInputComponent);
	if (!Input)
	{
		UE_LOG(LogGolmok, Error, TEXT("Enhanced Input component missing; check Config/DefaultInput.ini."));
		return;
	}

	Input->BindAction(MoveAction, ETriggerEvent::Triggered, this, &AGolmokCharacter::Move);
	Input->BindAction(LookAction, ETriggerEvent::Triggered, this, &AGolmokCharacter::Look);
	Input->BindAction(JumpAction, ETriggerEvent::Started, this, &ACharacter::Jump);
	Input->BindAction(JumpAction, ETriggerEvent::Completed, this, &ACharacter::StopJumping);
	Input->BindAction(RunAction, ETriggerEvent::Started, this, &AGolmokCharacter::StartRun);
	Input->BindAction(RunAction, ETriggerEvent::Completed, this, &AGolmokCharacter::StopRun);
	// [QA18 hook]
	Input->BindAction(MoveAction, ETriggerEvent::Completed, this, &AGolmokCharacter::EndMove);
	// [/QA18 hook]
}

void AGolmokCharacter::Move(const FInputActionValue& Value)
{
	if (!Controller)
	{
		return;
	}
	const FVector2D Axis = Value.Get<FVector2D>();
	// [QA18 hook] pad running ends when the stick comes back to the middle
	if (bPadRun && Axis.SizeSquared() < 0.09f)
	{
		bPadRun = false;
		GetCharacterMovement()->MaxWalkSpeed = WalkSpeed;
	}
	// [/QA18 hook]
	const FRotator YawRotation(0.f, Controller->GetControlRotation().Yaw, 0.f);
	const FRotationMatrix YawMatrix(YawRotation);
	// [QA19 hook] a sharp turn slows the feet while the body comes round
	// QA22-A: movement is computed from the basis yaw MoveBasis holds while the stick stays put, not from the live
	// camera yaw — otherwise the camera follow turns the walk direction with it and W+D walks an endless circle.
	UGolmokFeelComponent* Feel = FindComponentByClass<UGolmokFeelComponent>();
	const float Stick = FMath::RadiansToDegrees(FMath::Atan2(Axis.X, Axis.Y)); // front 0°, right +90°
	const float NowSeconds = GetWorld()->GetTimeSeconds();
	float BasisYawNow = Controller->GetControlRotation().Yaw;
	if (Feel)
	{
		BasisYawNow = Feel->MoveBasis(BasisYawNow, Stick, NowSeconds); // must come before NoteMoveInput: it overwrites the state MoveBasis reads
	}
	// QA20-B: ease the input in over the first 0.3 s of a start so it carries weight
	float Start = 1.f;
	if (Feel)
	{
		// QA21-L: pass the pressed stick angle (front 0°, right +90°) so the camera follow judges by it, not by velocity
		Start = Feel->NoteMoveInput(NowSeconds, Stick);
	}
	const FRotationMatrix BasisMatrix(FRotator(0.f, BasisYawNow, 0.f));
	const FVector Wanted = BasisMatrix.GetUnitAxis(EAxis::X) * Axis.Y + BasisMatrix.GetUnitAxis(EAxis::Y) * Axis.X;
	const float Turn = UGolmokFeelComponent::TurnScale(
		UGolmokFeelComponent::AngleBetween(FVector2D(GetActorForwardVector()), FVector2D(Wanted)));
	AddMovementInput(BasisMatrix.GetUnitAxis(EAxis::X), Axis.Y * Turn * Start);
	AddMovementInput(BasisMatrix.GetUnitAxis(EAxis::Y), Axis.X * Turn * Start);
	// [/QA19 hook]
}

void AGolmokCharacter::Look(const FInputActionValue& Value)
{
	const FVector2D Axis = Value.Get<FVector2D>();
	// [QA7-D hook]
	AddControllerYawInput(Axis.X * LookSensitivity);
	AddControllerPitchInput(Axis.Y * LookSensitivity);
	// [/QA7-D hook]
	// [QA52 hook]
	if (const IConsoleVariable* InvertY = IConsoleManager::Get().FindConsoleVariable(TEXT("golmok.Cam.InvertY")))
	{
		if (InvertY->GetInt() != 0)
		{
			AddControllerPitchInput(-2.f * Axis.Y * LookSensitivity); // cancels the line above and adds the opposite
		}
	}
	// [/QA52 hook]
}

void AGolmokCharacter::StartRun()
{
	// [QA18 hook] pad: one press of the left stick turns running on, the next turns it off
	const APlayerController* PadPC = Cast<APlayerController>(Controller);
	if (PadPC && PadPC->IsInputKeyDown(EKeys::Gamepad_LeftThumbstick))
	{
		bPadRun = !bPadRun;
		GetCharacterMovement()->MaxWalkSpeed = bPadRun ? RunSpeed : WalkSpeed;
		return;
	}
	// [/QA18 hook]
	GetCharacterMovement()->MaxWalkSpeed = RunSpeed;
}

void AGolmokCharacter::StopRun()
{
	// [QA18 hook]
	if (bPadRun)
	{
		return;
	}
	// [/QA18 hook]
	GetCharacterMovement()->MaxWalkSpeed = WalkSpeed;
}

// [WP-18 hook] 로스터 교체 중 Shift 달리기 상태를 보존한다.
void AGolmokCharacter::SetMovementSpeeds(float InWalkSpeed, float InRunSpeed)
{
	const bool bWasRunning = FMath::IsNearlyEqual(GetCharacterMovement()->MaxWalkSpeed, RunSpeed);
	WalkSpeed = InWalkSpeed;
	RunSpeed = InRunSpeed;
	GetCharacterMovement()->MaxWalkSpeed = bWasRunning ? RunSpeed : WalkSpeed;
}
// [/WP-18 hook]

// [QA18 hook]
void AGolmokCharacter::EndMove(const FInputActionValue& Value)
{
	if (bPadRun)
	{
		bPadRun = false;
		GetCharacterMovement()->MaxWalkSpeed = WalkSpeed;
	}
}
// [/QA18 hook]

// [QA20 hook] Editor Python move-recording path: routes raw stick axes through Move so feel effects are recorded.
void AGolmokCharacter::QaMoveInput(float Right, float Forward)
{
	Move(FInputActionValue(FVector2D(Right, Forward)));
}
// [/QA20 hook]
