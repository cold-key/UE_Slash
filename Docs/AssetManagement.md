# Unreal 资源目录管理

外部资源包统一放在 `Content/Assets/<资源包名>/`，保留资源包内部的目录结构。项目自己的地图、蓝图和效果继续放在对应的项目目录中。

## 课程练习资源

下表路径相对于内容浏览器的 `Content/Assets`。三组资源均采用 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)，源文件保留在 `SourceArt` 的同名子目录。

| 用途 | 目录与资源 | 来源 |
| --- | --- | --- |
| 敌人 | `KayKitSkeletons/SK_SkeletonWarrior/SkeletalMeshes` 中的 `SK_SkeletonWarrior`、骨架、物理资产和 21 段动画 | Kay Lousberg 的 [Skeletons 1.0](https://github.com/KayKit-Game-Assets/KayKit-Character-Pack-Skeletons-1.0/tree/15b62b9bad122f72926c10fb14d622c73819fa54) |
| 陶罐 | `PolyHaven/CeramicPot` 下的 `GC_CeramicPot` 和 `SM_CeramicPot`，配有 1K 贴图 | Aron Łyczek 的 [Ceramic Pot](https://polyhaven.com/a/ceramic_pot) 和 [Poly Haven 许可](https://polyhaven.com/license) |
| 木桶和木箱 | `KayKitDungeon/Breakables` 下的 `GC_Barrel`、`GC_Crate` 及对应的完整网格 | Kay Lousberg 的 [Dungeon Remastered 1.0](https://github.com/KayKit-Game-Assets/KayKit-Dungeon-Remastered-1.0/tree/b0ca9bd96a8072ab36a3a5464f00ed1e06a16d07) |
| 物品 | `KayKitDungeon/Pickups` 有金币、金币堆、钥匙和两款瓶子。`KayKitDungeon/Props` 有对应静态网格和宝箱 | 同上 |

给**敌人角色**的 Mesh 指定 `SK_SkeletonWarrior`，可先用 `SK_SkeletonWarrior_Idle` 预览。含头盔高约 259 厘米，若目标身高为 180 厘米，可从 0.70 倍缩放开始。重导入请用合并身体并将头盔绑定到头骨的 `SK_SkeletonWarrior.glb`。原版 `Skeleton_Warrior.glb` 保留全部 95 段动画，直接导入会拆分部件。

练习**破碎**时，给 Geometry Collection 组件的 `Rest Collection` 指定 `GC_*`。陶罐、木桶和木箱分别有 12、11 和 19 个碎块，初始伤害阈值均为 5000。若跟课练习手动切割，从完整的 `SM_*` 开始。破碎由 Chaos 模拟和应变触发，掉落物由玩法逻辑生成。

设置**拾取物**时，现有 `AItem` 的 `skCom` 是骨骼网格组件，可直接指定 `Pickups` 下的单骨骼模型，例如 `SK_Coin`。静态网格组件使用 `Props` 下的 `SM_Coin` 等模型。Dungeon 的 FBX 导入缩放为 50，陶罐使用原始比例。

## 战斗特效与动作

这组资源可以直接在内容浏览器中预览。武器挂点、动画通知、蒙太奇、角色蓝图和特效触发时机留在跟课时设置。项目中的名字用于查找练习素材，和课程视频里的资源名可能不同。

### Niagara 特效

在 `Content/Effects/Combat` 中按下表查找。5 个系统使用引擎自带的 Niagara 模块和项目内的发光材质，材质位于同目录的 `Materials` 文件夹。

| 系统 | 用法 |
| --- | --- |
| `NS_WeaponTrail` | 金色 Ribbon 拖尾，宽约 31 厘米，每段保留约 0.16 秒。预览时移动系统才能看到轨迹。跟课时让发射点随剑刃中前段移动，在挥击窗口开启，结束时停发。 |
| `NS_WeaponEmbers` | 随武器移动的橙色余烬，适合持续播放。 |
| `NS_HitSpark` | 瞬发的金属火花和闪光，适合在命中点播放。 |
| `NS_Soul` | 蓝色光核和上浮微粒，适合跟随灵魂拾取物。 |
| `NS_Pickup` | 瞬发的金色拾取光点，适合拾取瞬间播放。 |

拖尾采用单个移动发射点。先把特效组件沿剑身偏移到合适位置，或者自己添加剑刃插槽。它不读取剑根和剑尖两个点。课程中使用 `UParticleSystem` 的字段可继续选用原有的血液粒子，使用 `UNiagaraSystem` 的字段才可选择这组新特效。

### 战斗动画

`Content/Animations/Combat` 下都是独立的 Animation Sequence。先按骨架选目录，Echo 和骷髅的动画不能直接互换。表中省略了 `A_Echo_` 和 `A_Skeleton_` 前缀。

| 目录 | 动画 | 跟课提示 |
| --- | --- | --- |
| `Echo` 和 `Skeleton` | `Hit_FromFront`、`Hit_FromBack`、`Hit_FromLeft`、`Hit_FromRight` | 名称表示攻击从哪侧来。做区段时可依次用 `FromFront`、`FromBack`、`FromLeft`、`FromRight`。 |
| `Echo` | `DrawSword`、`SheatheSword`、`SwordIdle`、`Block` | 拔剑和收剑各 1.3 秒。可从第 19～20 帧（约 0.65 秒）附近检查右手和背部的交接位置。 |
| `Echo` | `RollForward_RM`、`RollForward_InPlace`、`Death_Back` | 前滚有约 2 米根位移和原地两版。已由代码控制移动时可用原地版，避免重复位移。 |
| `Echo` | `2H_Idle`、`2H_Chop`、`2H_Diagonal`、`2H_Thrust` | 双手武器待机、下劈、斜劈和突刺。握距按长柄武器设计，需根据武器调整挂点。 |
| `Skeleton` | `Dodge_Forward_RM`、`Dodge_Left_RM`、`Dodge_Right_RM`、`Death_B` | 补充原有的后闪和死亡动作。`_RM` 表示动画资产已启用根运动。 |
| `Skeleton` | `2H_Idle`、`2H_Chop`、`2H_Slice`、`2H_Spin`、`2H_Stab` | 骷髅战士的双手武器待机和四种攻击。 |

Echo 的拔剑和收剑取自 KinemIQ 的 [Sword Enter](https://kinemiq.app/animations/sword-enter/) 与 [Sword Exit](https://kinemiq.app/animations/sword-exit/)。持剑待机、格挡、前滚和死亡取自 [KinemIQ 免费动作包](https://huggingface.co/datasets/Kinemiq/free-game-animations/tree/6a6edb571a1be3441d777298aa0e6eb078228d94)。这些动作源自 Quaternius 的 [Universal Animation Library](https://quaternius.com/packs/universalanimationlibrary.html)，以 CC0 1.0 发布。6 个 GLB 原件保存在 `SourceArt/KinemIQ`，使用时直接选已适配 Echo 的动画序列。

骷髅的闪避、死亡和双手武器动作来自本项目已保存的 KayKit 原件 `SourceArt/KayKitSkeletons/Skeleton_Warrior.glb`。两套四向受击和 Echo 双手动作以项目中各自的待机姿势为基础制作。

## 下次移动资源

1. 保存全部资源，并提交 Git 或备份 `Content`、`Config` 和 `.uproject`。先确认资源包需要的插件可用，资源能够正常打开。
2. 在 Unreal Editor 的 Content Browser 中，将一个资源包拖到 `Content/Assets`，选择 **Move Here**。每次处理一个资源包；地图也在编辑器中移动。
3. 保存全部。检查 Output Log 和保存结果，确认没有 `Failed to save`、`Illegal reference`、缺少类或插件等错误，再继续移动下一包。
4. 右键 Content 根目录，执行 **Update Redirector References** 或 **Fix Up Redirectors in Folder**（菜单名称随引擎版本变化），然后再次保存。
5. 重启编辑器，打开相关地图和蓝图，运行 PIE，检查角色、动画、材质和日志。World Partition 地图保存时，连同相关外部 Actor/Object 文件一起检查。
6. 检查 Git 差异：新路径应新增，旧路径应删除，引用这些资源的蓝图和地图可能更新。确认代码和配置中的硬编码路径也已更新，然后提交。

日常移动在编辑器内完成。需要通过后台 Unreal 进程批量修复时，先关闭交互式编辑器，避免两边同时保存资源。

## 旧目录还在时

- 在 Content Browser 的筛选器中显示 Redirectors。重定向器负责将旧路径转到新路径，可通过上面的引用更新操作清理。
- 如果里面仍有真实网格、材质或贴图，检查保存错误和 Reference Viewer。真实重复资源需要核对版本、替换引用后再合并；只清理重定向器无法解决。
- 不要在资源管理器中直接移动或删除 `.uasset`、`.umap`，也不要对保存失败的资源反复强制重试。
- 如果提示 `Illegal reference to private object`，记录报错中的资源、对象路径和属性。比如 `ThumbnailInfo` 指向另一个包的私有缩略图对象，需要修复该引用后保存。
- 插件模块与源码引擎版本不匹配时，通过正常构建解决，不要手工修改二进制的 BuildId 来跳过检查。

本次修复前的备份和诊断记录放在 `Saved/AssetReorganization/`，该目录不纳入 Git。
