#if WITH_DEV_AUTOMATION_TESTS

#include "Characters/SlashAnimInstance.h"
#include "Characters/SlashCharacter.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/World.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Misc/AutomationTest.h"
#include "Misc/ScopeExit.h"
#include "UObject/UnrealType.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSlashAnimationCharacterDataTest,
	"Slash.Animation.CharacterData",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSlashAnimationCharacterDataTest::RunTest(const FString& Parameters)
{
	UWorld* World = UWorld::CreateWorld(EWorldType::Game, false);
	if (!TestNotNull(TEXT("Test world"), World))
	{
		return false;
	}
	ON_SCOPE_EXIT
	{
		World->DestroyWorld(false);
	};

	ASlashCharacter* Character = World->SpawnActor<ASlashCharacter>();
	if (!TestNotNull(TEXT("Native character without a character Blueprint"), Character))
	{
		return false;
	}

	USlashAnimInstance* Instance = NewObject<USlashAnimInstance>(Character->GetMesh());
	const UClass* Class = USlashAnimInstance::StaticClass();
	const FDoubleProperty* SpeedProperty = FindFProperty<FDoubleProperty>(Class, TEXT("Speed"));
	const FBoolProperty* FallingProperty = FindFProperty<FBoolProperty>(Class, TEXT("isFalling"));
	const FEnumProperty* EquipProperty = FindFProperty<FEnumProperty>(Class, TEXT("EquipState"));
	const FBoolProperty* ShouldMoveProperty = FindFProperty<FBoolProperty>(Class, TEXT("bShouldMove"));
	const FBoolProperty* IdleProperty = FindFProperty<FBoolProperty>(Class, TEXT("bIsIdle"));
	const FBoolProperty* GroundedProperty = FindFProperty<FBoolProperty>(Class, TEXT("bIsGrounded"));
	const FBoolProperty* AttackingProperty = FindFProperty<FBoolProperty>(Class, TEXT("bIsAttacking"));
	const FBoolProperty* EnableFootIKProperty = FindFProperty<FBoolProperty>(Class, TEXT("bEnableFootIK"));
	const FFloatProperty* FootIKAlphaProperty = FindFProperty<FFloatProperty>(Class, TEXT("FootIKAlpha"));
	const FObjectPropertyBase* CachedCharacterProperty = FindFProperty<FObjectPropertyBase>(Class, TEXT("CachedCharacter"));
	if (!TestNotNull(TEXT("Speed remains a Blueprint double"), SpeedProperty)
		|| !TestNotNull(TEXT("Falling property"), FallingProperty)
		|| !TestNotNull(TEXT("Equip property"), EquipProperty)
		|| !TestNotNull(TEXT("Derived movement flag"), ShouldMoveProperty)
		|| !TestNotNull(TEXT("Derived idle flag"), IdleProperty)
		|| !TestNotNull(TEXT("Derived grounded flag"), GroundedProperty)
		|| !TestNotNull(TEXT("Derived attacking flag"), AttackingProperty)
		|| !TestNotNull(TEXT("Derived Foot IK enable flag"), EnableFootIKProperty)
		|| !TestNotNull(TEXT("Derived Foot IK alpha"), FootIKAlphaProperty)
		|| !TestNotNull(TEXT("Private cached character pointer"), CachedCharacterProperty))
	{
		return false;
	}

	TestNull(TEXT("Gameplay owner pointer is no longer exposed as SlashCharacter"),
		FindFProperty<FProperty>(Class, TEXT("SlashCharacter")));
	TestFalse(TEXT("Cached character pointer is hidden from Blueprint"),
		CachedCharacterProperty->HasAnyPropertyFlags(CPF_BlueprintVisible));

	auto ReadEnum = [Instance](const FEnumProperty* Property)
	{
		return Property->GetUnderlyingProperty()->GetUnsignedIntPropertyValue(
			Property->ContainerPtrToValuePtr<void>(Instance));
	};

	Instance->NativeInitializeAnimation();
	TestEqual(TEXT("Caches the native owner internally"),
		CachedCharacterProperty->GetObjectPropertyValue_InContainer(Instance), static_cast<UObject*>(Character));
	TestEqual(TEXT("Starts unequipped"), ReadEnum(EquipProperty), uint64(ESlashCharacterEquipState::Unequiped));
	TestTrue(TEXT("Starts idle"), IdleProperty->GetPropertyValue_InContainer(Instance));
	TestTrue(TEXT("Starts grounded"), GroundedProperty->GetPropertyValue_InContainer(Instance));
	TestTrue(TEXT("Starts with Foot IK enabled"), EnableFootIKProperty->GetPropertyValue_InContainer(Instance));
	TestEqual(TEXT("Starts with Foot IK alpha 1"), FootIKAlphaProperty->GetPropertyValue_InContainer(Instance), 1.0f);

	UCharacterMovementComponent* Movement = Character->GetCharacterMovement();
	Movement->Velocity = FVector(300.f, 400.f, 900.f);
	Movement->SetMovementMode(MOVE_Falling);
	Character->SetEquipState(ESlashCharacterEquipState::Equiped);
	Character->SetAttackState(ESlashCharacteAttackState::Attacking);
	Instance->NativeUpdateAnimation(1.f / 60.f);
	Instance->NativeThreadSafeUpdateAnimation(1.f / 60.f);
	TestEqual(TEXT("Locomotion speed excludes vertical velocity"), SpeedProperty->GetPropertyValue_InContainer(Instance), 500.0);
	TestTrue(TEXT("Reads falling movement mode"), FallingProperty->GetPropertyValue_InContainer(Instance));
	TestEqual(TEXT("Reads equipped state"), ReadEnum(EquipProperty), uint64(ESlashCharacterEquipState::Equiped));
	TestTrue(TEXT("Derives moving state on worker thread"), ShouldMoveProperty->GetPropertyValue_InContainer(Instance));
	TestFalse(TEXT("Moving clears idle flag"), IdleProperty->GetPropertyValue_InContainer(Instance));
	TestFalse(TEXT("Falling clears grounded flag"), GroundedProperty->GetPropertyValue_InContainer(Instance));
	TestTrue(TEXT("Derives attacking state"), AttackingProperty->GetPropertyValue_InContainer(Instance));
	TestFalse(TEXT("Airborne movement disables Foot IK"), EnableFootIKProperty->GetPropertyValue_InContainer(Instance));
	TestEqual(TEXT("Airborne movement zeroes Foot IK alpha"), FootIKAlphaProperty->GetPropertyValue_InContainer(Instance), 0.0f);

	Movement->Velocity = FVector(200.f, 0.f, 0.f);
	Movement->SetMovementMode(MOVE_Walking);
	Instance->NativeUpdateAnimation(1.f / 60.f);
	Instance->NativeThreadSafeUpdateAnimation(1.f / 60.f);
	TestTrue(TEXT("Grounded running sets grounded flag"), GroundedProperty->GetPropertyValue_InContainer(Instance));
	TestTrue(TEXT("Grounded running sets moving flag"), ShouldMoveProperty->GetPropertyValue_InContainer(Instance));
	TestFalse(TEXT("Grounded running keeps Foot IK disabled"), EnableFootIKProperty->GetPropertyValue_InContainer(Instance));

	Movement->Velocity = FVector::ZeroVector;
	Movement->SetMovementMode(MOVE_Walking);
	Character->SetAttackState(ESlashCharacteAttackState::NoAttacking);
	Instance->NativeUpdateAnimation(1.f / 30.f);
	Instance->NativeThreadSafeUpdateAnimation(1.f / 30.f);
	TestEqual(TEXT("Stopping clears speed"), SpeedProperty->GetPropertyValue_InContainer(Instance), 0.0);
	TestFalse(TEXT("Landing clears falling"), FallingProperty->GetPropertyValue_InContainer(Instance));
	TestFalse(TEXT("Stopping clears moving flag"), ShouldMoveProperty->GetPropertyValue_InContainer(Instance));
	TestTrue(TEXT("Stopping restores idle flag"), IdleProperty->GetPropertyValue_InContainer(Instance));
	TestTrue(TEXT("Landing restores grounded flag"), GroundedProperty->GetPropertyValue_InContainer(Instance));
	TestFalse(TEXT("Attack end clears attacking flag"), AttackingProperty->GetPropertyValue_InContainer(Instance));
	TestTrue(TEXT("Standing still re-enables Foot IK"), EnableFootIKProperty->GetPropertyValue_InContainer(Instance));
	TestEqual(TEXT("Standing still restores Foot IK alpha"), FootIKAlphaProperty->GetPropertyValue_InContainer(Instance), 1.0f);

	Instance->NativeUninitializeAnimation();
	TestNull(TEXT("Uninitialization clears owner"), CachedCharacterProperty->GetObjectPropertyValue_InContainer(Instance));
	TestEqual(TEXT("Uninitialization resets equipment"), ReadEnum(EquipProperty), uint64(ESlashCharacterEquipState::Unequiped));
	TestTrue(TEXT("Uninitialization resets idle state"), IdleProperty->GetPropertyValue_InContainer(Instance));

	USkeletalMeshComponent* PreviewMesh = NewObject<USkeletalMeshComponent>();
	USlashAnimInstance* Preview = NewObject<USlashAnimInstance>(PreviewMesh);
	Preview->NativeInitializeAnimation();
	Preview->NativeUpdateAnimation(1.f / 60.f);
	Preview->NativeThreadSafeUpdateAnimation(1.f / 60.f);
	TestEqual(TEXT("Ownerless preview has zero speed"), SpeedProperty->GetPropertyValue_InContainer(Preview), 0.0);
	TestFalse(TEXT("Ownerless preview is not falling"), FallingProperty->GetPropertyValue_InContainer(Preview));
	TestTrue(TEXT("Ownerless preview is idle"), IdleProperty->GetPropertyValue_InContainer(Preview));
	TestNull(TEXT("Ownerless preview has no character"), CachedCharacterProperty->GetObjectPropertyValue_InContainer(Preview));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FSlashAnimationBlueprintIntegrationTest,
	"Slash.Animation.BlueprintIntegration",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FSlashAnimationBlueprintIntegrationTest::RunTest(const FString& Parameters)
{
	UClass* CharacterClass = LoadClass<ASlashCharacter>(nullptr,
		TEXT("/Game/Blueprints/Characters/BP_SlashCharacter.BP_SlashCharacter_C"));
	if (!TestNotNull(TEXT("Existing character Blueprint loads"), CharacterClass))
	{
		return false;
	}

	UWorld* World = UWorld::CreateWorld(EWorldType::Game, false);
	ON_SCOPE_EXIT
	{
		World->DestroyWorld(false);
	};
	ASlashCharacter* Character = World->SpawnActor<ASlashCharacter>(CharacterClass);
	if (!TestNotNull(TEXT("Existing character Blueprint spawns"), Character))
	{
		return false;
	}

	USkeletalMeshComponent* Mesh = Character->GetMesh();
	USlashAnimInstance* Instance = Cast<USlashAnimInstance>(Mesh->GetAnimInstance());
	if (!TestNotNull(TEXT("Existing animation Blueprint uses the native parent"), Instance))
	{
		return false;
	}

	TestNull(TEXT("AnimNotify_AttackEnd was removed from ABP_SlashCharacter EventGraph"),
		Instance->FindFunction(TEXT("AnimNotify_AttackEnd")));

	const FDoubleProperty* SpeedProperty = FindFProperty<FDoubleProperty>(Instance->GetClass(), TEXT("Speed"));
	const FBoolProperty* ShouldMoveProperty = FindFProperty<FBoolProperty>(Instance->GetClass(), TEXT("bShouldMove"));
	const FBoolProperty* AttackingProperty = FindFProperty<FBoolProperty>(Instance->GetClass(), TEXT("bIsAttacking"));
	if (!TestNotNull(TEXT("Speed property found on Blueprint class"), SpeedProperty)
		|| !TestNotNull(TEXT("bShouldMove property found on Blueprint class"), ShouldMoveProperty)
		|| !TestNotNull(TEXT("bIsAttacking property found on Blueprint class"), AttackingProperty))
	{
		return false;
	}

	auto StepAnimationFrame = [Mesh](float DeltaSeconds)
	{
		// FAnimInstanceProxy invokes NativeThreadSafeUpdateAnimation once per GFrameCounter.
		++GFrameCounter;
		Mesh->TickAnimation(DeltaSeconds, false);
		Mesh->RefreshBoneTransforms();
	};

	// Unequipped character cannot start an attack.
	TestFalse(TEXT("Cannot attack while unequipped"), Character->TryStartAttack());
	TestEqual(TEXT("Attack state stays NoAttacking when unequipped"),
		Character->GetAttackState(), ESlashCharacteAttackState::NoAttacking);

	// Equip and verify C++ attack lifecycle handles mid-attack interruption cleanly.
	Character->SetEquipState(ESlashCharacterEquipState::Equiped);
	TestTrue(TEXT("Equipped character starts attack"), Character->TryStartAttack());
	TestEqual(TEXT("Attack state becomes Attacking"),
		Character->GetAttackState(), ESlashCharacteAttackState::Attacking);
	StepAnimationFrame(1.f / 60.f);
	TestTrue(TEXT("AnimInstance reflects attacking state"), AttackingProperty->GetPropertyValue_InContainer(Instance));

	Instance->Montage_Stop(0.1f);
	StepAnimationFrame(1.f / 60.f);
	TestEqual(TEXT("Interrupted attack montage resets AttackState in C++"),
		Character->GetAttackState(), ESlashCharacteAttackState::NoAttacking);

	// Verify natural montage completion resets AttackState via C++ BlendingOut delegate without EventGraph.
	TestTrue(TEXT("Can start a second attack after interruption"), Character->TryStartAttack());
	TestEqual(TEXT("Second attack enters Attacking"),
		Character->GetAttackState(), ESlashCharacteAttackState::Attacking);
	for (int32 Step = 0; Step < 80 && Character->GetAttackState() == ESlashCharacteAttackState::Attacking; ++Step)
	{
		StepAnimationFrame(0.05f);
	}
	TestEqual(TEXT("Natural attack montage blend-out resets AttackState in C++"),
		Character->GetAttackState(), ESlashCharacteAttackState::NoAttacking);

	// Verify locomotion & airborne AnimGraph evaluation.
	Character->GetCharacterMovement()->Velocity = FVector(300.f, 400.f, 900.f);
	Character->GetCharacterMovement()->SetMovementMode(MOVE_Falling);
	StepAnimationFrame(1.f / 60.f);
	TestEqual(TEXT("Animation graph receives native movement data"), SpeedProperty->GetPropertyValue_InContainer(Instance), 500.0);
	TestTrue(TEXT("Animation graph receives derived movement flag"), ShouldMoveProperty->GetPropertyValue_InContainer(Instance));

	Character->GetCharacterMovement()->Velocity = FVector::ZeroVector;
	Character->GetCharacterMovement()->SetMovementMode(MOVE_Walking);
	StepAnimationFrame(1.f / 60.f);
	TestFalse(TEXT("Stopping clears derived movement flag"), ShouldMoveProperty->GetPropertyValue_InContainer(Instance));
	return true;
}

#endif
