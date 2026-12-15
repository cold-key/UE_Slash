#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "Characters/SlashCharacterEnum.h"
#include "SlashAnimInstance.generated.h"

class ASlashCharacter;

/**
 * Character animation instance with a strict one-way data flow:
 * 1. NativeUpdateAnimation (Game Thread): samples a plain-data snapshot from Gameplay objects.
 * 2. NativeThreadSafeUpdateAnimation (Worker Thread): derives AnimGraph-ready semantic flags without UObject access.
 * 3. AnimBlueprint (AnimGraph only): reads derived properties via Fast Path; EventGraph remains empty.
 */
UCLASS()
class SLASH_API USlashAnimInstance : public UAnimInstance
{
	GENERATED_BODY()

public:
	virtual void NativeInitializeAnimation() override;
	virtual void NativeUpdateAnimation(float DeltaSeconds) override;
	virtual void NativeThreadSafeUpdateAnimation(float DeltaSeconds) override;
	virtual void NativeUninitializeAnimation() override;

protected:
	// Preserved reflection property names for existing AnimGraph / LinkedAnimGraph bindings.
	UPROPERTY(Transient, BlueprintReadOnly, Category = "Animation|Movement")
	double Speed = 0.0;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "Animation|Movement")
	bool isFalling = false;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "Animation|Character")
	ESlashCharacterEquipState EquipState = ESlashCharacterEquipState::Unequiped;

	// Derived semantic outputs computed on the animation worker thread for Fast-Path transitions & IK.
	UPROPERTY(Transient, BlueprintReadOnly, Category = "Animation|Movement")
	bool bShouldMove = false;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "Animation|Movement")
	bool bIsIdle = true;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "Animation|Movement")
	bool bIsGrounded = true;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "Animation|Combat")
	bool bIsAttacking = false;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "Animation|IK")
	bool bEnableFootIK = true;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "Animation|IK")
	float FootIKAlpha = 1.0f;

	// Centralizes the idle/run threshold in C++ instead of hardcoding magic numbers in transition graphs.
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Animation|Tuning", meta = (ClampMin = "0.0"))
	double MoveSpeedThreshold = KINDA_SMALL_NUMBER;

private:
	// Intentionally private (not BlueprintReadOnly) so AnimBP cannot mutate Gameplay state.
	UPROPERTY(Transient)
	TObjectPtr<ASlashCharacter> CachedCharacter = nullptr;

	// Plain-data snapshot captured on the game thread and consumed on the animation worker thread.
	FVector SnapshotVelocity = FVector::ZeroVector;
	bool bSnapshotIsFalling = false;
	ESlashCharacterEquipState SnapshotEquipState = ESlashCharacterEquipState::Unequiped;
	ESlashCharacteAttackState SnapshotAttackState = ESlashCharacteAttackState::NoAttacking;

	void GatherCharacterSnapshot();
	void UpdateDerivedAnimationData();
	void ResetCharacterData();
};
