#include "Characters/SlashAnimInstance.h"

#include "Characters/SlashCharacter.h"
#include "GameFramework/CharacterMovementComponent.h"

void USlashAnimInstance::NativeInitializeAnimation()
{
	Super::NativeInitializeAnimation();
	GatherCharacterSnapshot();
	UpdateDerivedAnimationData();
}

void USlashAnimInstance::NativeUpdateAnimation(float DeltaSeconds)
{
	Super::NativeUpdateAnimation(DeltaSeconds);
	GatherCharacterSnapshot();
}

void USlashAnimInstance::NativeThreadSafeUpdateAnimation(float DeltaSeconds)
{
	Super::NativeThreadSafeUpdateAnimation(DeltaSeconds);
	UpdateDerivedAnimationData();
}

void USlashAnimInstance::NativeUninitializeAnimation()
{
	Super::NativeUninitializeAnimation();
	CachedCharacter = nullptr;
	ResetCharacterData();
}

void USlashAnimInstance::GatherCharacterSnapshot()
{
	APawn* Pawn = TryGetPawnOwner();
	if (!IsValid(CachedCharacter) || CachedCharacter.Get() != Pawn)
	{
		CachedCharacter = Cast<ASlashCharacter>(Pawn);
	}

	if (!IsValid(CachedCharacter))
	{
		SnapshotVelocity = FVector::ZeroVector;
		bSnapshotIsFalling = false;
		SnapshotEquipState = ESlashCharacterEquipState::Unequiped;
		SnapshotAttackState = ESlashCharacteAttackState::NoAttacking;
		return;
	}

	const UCharacterMovementComponent* Movement = CachedCharacter->GetCharacterMovement();
	SnapshotVelocity = IsValid(Movement) ? Movement->Velocity : FVector::ZeroVector;
	bSnapshotIsFalling = IsValid(Movement) && Movement->IsFalling();
	SnapshotEquipState = CachedCharacter->GetEquipState();
	SnapshotAttackState = CachedCharacter->GetAttackState();
}

void USlashAnimInstance::UpdateDerivedAnimationData()
{
	Speed = SnapshotVelocity.Size2D();
	isFalling = bSnapshotIsFalling;
	EquipState = SnapshotEquipState;

	bShouldMove = Speed > MoveSpeedThreshold;
	bIsIdle = !bShouldMove;
	bIsGrounded = !isFalling;
	bIsAttacking = SnapshotAttackState == ESlashCharacteAttackState::Attacking;
	bEnableFootIK = bIsGrounded && bIsIdle;
	FootIKAlpha = bEnableFootIK ? 1.0f : 0.0f;
}

void USlashAnimInstance::ResetCharacterData()
{
	SnapshotVelocity = FVector::ZeroVector;
	bSnapshotIsFalling = false;
	SnapshotEquipState = ESlashCharacterEquipState::Unequiped;
	SnapshotAttackState = ESlashCharacteAttackState::NoAttacking;
	UpdateDerivedAnimationData();
}
