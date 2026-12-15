# 角色动画架构：C++ 单向数据流与 AnimGraph 分层

`ABP_SlashCharacter` 继承自 `USlashAnimInstance`，遵循商业 UE5 项目的单向分层边界：Gameplay 管状态闭环，AnimInstance C++ 管快照与语义推导，`ABP_SlashCharacter` 只保留声明式 AnimGraph（`EventGraph` 保持完全为空）。

## 1. 分层与职责边界

```text
Gameplay 层：ASlashCharacter (C++)
    │  持有移动、装备、攻击蒙太奇全生命周期（播发 + BlendingOut/Ended 复位）
    ▼  单向只读（严禁 AnimBP 反向修改角色状态）
AnimInstance 层：USlashAnimInstance (C++)
    │  Game Thread 采快照 → Worker Thread 推导 Fast-Path 语义布尔与 IK 参数
    ▼  BlueprintReadOnly + Transient
AnimBlueprint 层：ABP_SlashCharacter (蓝图)
    ├─ EventGraph：空（0 节点，无 Tick、无 AnimNotify 反向回写）
    └─ AnimGraph：状态机拓扑 + LinkedAnimGraph (ABP_Echo_Foot_Trace) + DefaultSlot
```

- `Source/Slash/Public/Characters/SlashCharacter.h` / `Private/Characters/SlashCharacter.cpp`：`TryStartAttack()` 统一负责播放 `attackMontage`、随机跳转 `Attack1`～`Attack3` Section，并绑定 `OnAttackMontageBlendingOut` 与 `OnAttackMontageEnded` 委托，无论正常播完还是被中途打断都会可靠复位 `attackState = NoAttacking`。
- `Source/Slash/Public/Characters/SlashAnimInstance.h` / `Private/Characters/SlashAnimInstance.cpp`：私有缓存 `CachedCharacter`（不暴露给蓝图），分两阶段更新动画参数。
- 角色 Mesh 的 Anim Class 仍是 `ABP_SlashCharacter`，不要改成裸的 `USlashAnimInstance`。

## 2. 属性分类（原始字段 + 语义派生）

| 属性 | C++ 类型 | 阶段与用途 |
| --- | --- | --- |
| `Speed` | `double` | 水平速度 `SnapshotVelocity.Size2D()`，保留供 `ABP_Echo_Foot_Trace` 等绑定 |
| `isFalling` | `bool` | 空中状态，保留供 `MainMachine (InGround -> InSky)` 与 `ABP_Echo_Foot_Trace` |
| `EquipState` | `ESlashCharacterEquipState` | 装备姿态，供 `SportMachine -> Idle` 的 `BlendListByEnum` 切换动作 |
| `bShouldMove` | `bool` | `Speed > MoveSpeedThreshold`，Fast-Path 驱动 `Idle -> Run` 及落地早断 |
| `bIsIdle` | `bool` | `!bShouldMove`，Fast-Path 驱动 `Run -> Idle` |
| `bIsGrounded` | `bool` | `!isFalling`，Fast-Path 驱动 `InSky -> InFalling`（消除蓝图 `NOT` 节点） |
| `bIsAttacking` | `bool` | 只读攻击语义标记，供未来动画图按需读取 |
| `bEnableFootIK` | `bool` | `bIsGrounded && bIsIdle`，集中收敛站立脚部 IK 启用条件 |
| `FootIKAlpha` | `float` | `bEnableFootIK ? 1.0f : 0.0f`，可直接对接 Control Rig Alpha |
| `MoveSpeedThreshold` | `double` | `EditDefaultsOnly` 可调阈值（默认 `KINDA_SMALL_NUMBER`），集中在 C++ 维护 |

`CachedCharacter` 保持 `private`（不加 `BlueprintReadOnly`），从类型层面阻断蓝图反向调用 `ASlashCharacter` 的状态修改接口。

## 3. 两阶段更新生命周期

1. `NativeInitializeAnimation()`：在游戏线程采集初始快照并立即计算一次派生状态，确保首帧一致。
2. `NativeUpdateAnimation()`（Game Thread）：仅执行 `GatherCharacterSnapshot()`，从 `ASlashCharacter` 和 `UCharacterMovementComponent` 读取纯数据快照（`SnapshotVelocity`、`bSnapshotIsFalling`、`SnapshotEquipState`、`SnapshotAttackState`）。
3. `NativeThreadSafeUpdateAnimation()`（Animation Worker Thread）：仅执行 `UpdateDerivedAnimationData()`，在不接触任何 `UObject` 的前提下计算 `Speed`、`bShouldMove`、`bIsIdle`、`bIsGrounded`、`bIsAttacking`、`bEnableFootIK`、`FootIKAlpha`。
4. `NativeUninitializeAnimation()`：清空 `CachedCharacter` 并重置快照与派生数据。

没有角色拥有者的编辑器预览会安全回退为零速度、站立、未装备、未攻击的默认状态。注意 `FAnimInstanceProxy` 会按 `GFrameCounter` 对 `NativeThreadSafeUpdateAnimation()` 去重，离线单帧自动化测试如需多次推进动画，应每步递增 `GFrameCounter`。

## 4. `ABP_SlashCharacter` 蓝图结构对照

相关蓝图重构由 `Scripts/Editor/refactor_anim_blueprint.py` 幂等完成，可在编辑器中逐项核对：

1. 打开 `Content/Blueprints/Characters/ABP_SlashCharacter`，确认 Parent Class 为 `SlashAnimInstance`，`EventGraph` 为空（0 节点，`AnimNotify_AttackEnd` 回写链已移除）。
2. `AnimGraph` 顶层仅保留有效管线（`SportMachine` → `MainMachine` → `ABP_Echo_Foot_Trace` → `DefaultSlot` → `Output Pose`），原未连线的 `LayeredBoneBlend` 与冗余 `UseCachedPose` 已清理。
3. 状态机过渡全部收敛为 C++ 语义布尔（命中 Anim Fast Path）：
   - `SportMachine`：`Idle -> Run` 读取 `bShouldMove`；`Run -> Idle` 读取 `bIsIdle`。
   - `MainMachine`：`InGround -> InSky` 读取 `isFalling`；`InSky -> InFalling` 读取 `bIsGrounded`；`InFalling -> InGround` 保留自动结束过渡，早断过渡改为 `(GetRelevantAnimTime > 0.2) && bShouldMove`（修复了原 `Speed >= 0` 恒真导致静止落地也被截断的问题）。
4. `AM_Echo_Attack` 中保留的命名 Notify `AttackEnd` 在无蓝图事件接收时为安全空操作，攻击结束由 C++ 蒙太奇淡出委托统一接管。
5. （后续可选）打开 `ABP_Echo_Foot_Trace`，如需进一步精简脚部子图，可将 LinkedAnimGraph 的输入由 `Speed` / `isFalling` 改为直接绑定父类的 `bEnableFootIK` / `FootIKAlpha`。

## 5. 验证

已完成 `SlashEditor Win64 Development` 构建（`.\Scripts\ai-build.ps1`）、`ABP_SlashCharacter` / `ABP_Echo_Foot_Trace` / `BP_SlashCharacter` 零错零警告编译，以及以下自动化测试（2 成功，0 警告，0 失败，报告位于 `Saved/Logs/AnimRefactorTests/index.json`）：

- `Slash.Animation.CharacterData`：验证两阶段更新（`NativeUpdateAnimation` + `NativeThreadSafeUpdateAnimation`）、所有语义派生字段、`CachedCharacter` 对蓝图不可见、解除初始化和无拥有者预览。
- `Slash.Animation.BlueprintIntegration`：加载 `BP_SlashCharacter` 与 `ABP_SlashCharacter`，验证 `AnimNotify_AttackEnd` 已移除、未装备禁止攻击、C++ 蒙太奇中途打断复位、C++ 蒙太奇自然淡出复位，以及移动/下落/停止下的动画图求值。

实机 PIE 建议在 `SlashOpenWorld` 目视确认：装备武器后攻击挥砍与收招恢复移动的手感、静止落地完整播放 vs 移动中落地早断的手感，以及斜坡站立脚部 IK。

## 6. 左脚斜坡 IK 示例

脚部调用链为 `ABP_SlashCharacter → ABP_Echo_Foot_Trace → /Game/Blueprints/Characters/Rig/CR_SlashCharacters`。`USlashAnimInstance::UpdateCharacterData()` 提供的 `Speed` 和 `isFalling` 通过 Linked Anim Graph 传入脚部动画蓝图；现有启用条件为 `!isFalling && Speed <= 0`，同时控制 Rig Alpha 和 `isDoIKTrace`，因此该示例用于站立贴坡。

`CR_SlashCharacters` 的 `FootTrace` 返回命中位置、法线和 `bHit`，均在 Rig Global Space。新增 `LeftFootSlopeTarget` 函数读取原动画脚踝姿势，以水平参考姿势标定脚底方向及脚踝高度；分别平滑法线分量，计算贴坡旋转和位置，未命中或禁用时返回原动画。位置 Z 继续使用原有 `L_Z` 平滑结果，右脚与骨盆保持原有处理链。高度标定假定参考姿势的脚底平面位于 `root.Z`。

执行顺序为复制动画脚姿势到 IK 骨骼、检测地面、平滑高度、右脚及骨盆偏移、设置左脚完整目标、FBIK。`ReadFinalLeftTarget` 专用于在设置目标后读取 `ik_foot_l`，避免与原动画输入复用读取节点。函数内部有按 1～5 步组织的中文注释。修改前资产备份及检查日志位于不纳入版本控制的 `Saved/Diagnostics/SlashIK/Edit/`。
