# Slash 仓库 AI 协作规范

## 1. 项目基础信息

- **项目名称**：`Slash`（工程文件：`Slash.uproject`，默认启动地图：`Content/Maps/SlashOpenWorld.umap`）
- **Unreal Engine 版本**：本机源码引擎（`EngineAssociation: {629A7EB7-4FFD-2FD4-D287-7E9B30C69566}`），通过 `$env:UE_ROOT` 指定引擎根目录，不将本机绝对路径写入共享配置。
- **构建目标**：编辑器目标 `SlashEditor`（`Source/SlashEditor.Target.cs`）、游戏目标 `Slash`（`Source/Slash.Target.cs`）。
- **主模块路径**：`Source/Slash/`（`Public/` 头文件、`Private/` 实现，按 `Characters`、`Pawns`、`Items` 等组织；自动化测试位于 `Source/Slash/Private/Tests/`，命名 `Slash.<Feature>.<Behavior>`）。
- **插件路径**：`Plugins/VisualStudioTools/` 为第三方 VS 集成插件；当前无自研业务插件（启用插件：`LiveLink`、`ModelingToolsEditorMode`、`VisualStudioTools`、`ModelContextProtocol`）。
- **C++ 命名与风格**：遵守 Epic C++ 前缀规范（`A` Actor、`U` UObject、`F` Struct/Value、`E` Enum、`I` Interface、`T` Template、`b` Bool），制表符缩进，头文件与源文件同名对应，保留已有反射属性名。

## 2. 目录访问与搜索约束

- **默认搜索范围**：在 `Source/`、`Config/`、`Scripts/`、`Docs/` 和根目录工程文件中按符号、错误信息或已知路径定位。递归搜索时跳过 `.ignore` 列出的资产、第三方、构建与 IDE 目录。
- **定点取证**：当前报错、工具输出或项目文档指向具体文本文件时，可在已有权限内直接读取，包括构建日志、自动化测试报告、资产诊断 JSON、生成代码和插件实现。首次提取相关字段或至多 50 行上下文；证据不足时沿调用关系或错误路径逐步扩展。
- **资产核查**：AI 优先用只读 MCP 或编辑器内的 `Scripts/Editor/inspect_asset.py` 检查指定资产、控件或属性。工具不可用且确需人工操作时，再请用户协助。不递归枚举资产，不把二进制资产当文本读取。

## 3. 编译规范

- **唯一编译入口**：禁止直接运行 `Build.bat` 或 UnrealBuildTool，所有编译必须调用 `.\Scripts\ai-build.ps1`（内部已设置 `MSBUILDDISABLENODEREUSE=1`、`DOTNET_CLI_USE_MSBUILD_SERVER=0` 并过滤日志）。
- **报错处理**：编译失败时优先修复前 **3~5 个根因错误**，禁止在回复中粘贴整段日志；同一错误不原样反复重试，先取新证据再调整。
- **进程与缓存安全**：源码引擎构建需写引擎目录时使用合适权限；仅清理可确认属于本任务且父进程已退出的空闲子进程，禁止批量终止 `dotnet`/`MSBuild`/`VS`/`UE`；不默认清空 `Intermediate/` 或引擎缓存。
- **VS 项目同步**：新增、删除或移动 C++ 文件后，在设置上述两个 MSBuild 环境变量的前提下调用关联引擎的 `GenerateProjectFiles.bat`，核对 `.vcxproj`/`.vcxproj.filters` 后提醒用户重载；不手工编辑自动生成的项目文件。

## 4. 修改边界与护栏

- **C++ 与蓝图边界**：核心逻辑用 C++ 实现并暴露给蓝图；严禁直接编辑 `.uasset`/`.umap` 二进制文件，严禁使用编辑器工具多轮连线复杂蓝图节点。
- **MCP 与批量资产操作**：Unreal MCP（`ModelContextProtocol`）**仅作只读探针**，仅查与当前任务直接相关的资产执行链、分支、调用与关键变量（不枚举全部 `Content/`）；批量资产或关卡操作一律在 `Scripts/Editor/` 下编写 Unreal Editor Python 脚本；保存 World Partition 地图时一并检查外部 Actor/Object 变更。
- **变更确认**：已明确授权且影响清楚的配置、依赖和配套源码改动可直接执行。涉及已序列化字段或结构的迁移、超出需求的模块依赖、跨 3 个及以上模块的重构，或影响范围不清的工程配置时，先说明影响和方案，取得确认后实施。
- **代码护栏**：头文件优先使用前置声明，`*.generated.h` 必须是最后一个 `#include`，保持最小 Diff；禁止将 `Content/` 写入 `.gitignore`。

## 5. 执行与省流原则

- **改前简报**：常规头文件与实现配套修改可直接进行；涉及多步迁移或显著改变行为时，先简述改动范围和验证方式。
- **拒绝盲猜**：不凭空臆测引擎 API 或蓝图结构，优先通过 `Source/` 局部搜索与 `Docs/` 既有结论核实；新增可复用架构结论时更新 `Docs/` 现有文档，不为简单查询建新文档。
- **完成条件**：完成与故障对应的最小验证后止步。编译问题重建原失败目标；C++ 玩法改动构建 `SlashEditor` 并用相关已有测试或复现步骤验证行为。涉及动作观感或场景交互时，在 `SlashOpenWorld` 做针对性 PIE。脚本改动验证受影响的入口，纯文档改动检查差异即可。
- **交付**：说明已执行的验证和仍需实机或目视确认的项目。提交标题使用简洁祈使句，保持改动聚焦。
