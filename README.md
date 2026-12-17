# Slash

An Unreal Engine C++ project with character movement, items and weapons, and Control Rig foot IK.

## Requirements

- A compatible Unreal Engine installation. This project currently uses a source build reporting version 5.8.1.
- Visual Studio with the C++ game development tools; see `.vsconfig`.
- Git and Git LFS.

## Clone and open

```powershell
git lfs install
git clone https://github.com/cold-key/UE_Slash.git
cd UE_Slash
git lfs pull
```

Associate `Slash.uproject` with your local engine installation using **Switch Unreal Engine version**, then generate Visual Studio project files. Build `SlashEditor` using **Development Editor / Win64** and open the project. The startup map is `Content/Maps/SlashOpenWorld.umap`.

## VS Code and clangd on Windows

Install the LLVM clangd extension and clangd (tested with 23.1.0). Keep the Microsoft C/C++ extension for debugging. Open or create a local `Slash.code-workspace` with Slash as the first folder and the matching source engine as the second. Set `UE_ROOT` if the engine association is unavailable.

Run `.\Scripts\update-clangd.ps1` from the project root on first setup and after adding, moving or removing source files, or changing module dependencies or plugins. Ordinary edits need no refresh. The first run generates headers. Later runs reuse generated engine headers. Use `.\Scripts\update-clangd.ps1 -Full` after switching engine versions or cleaning build outputs.

The script uses `ai-build.ps1` to generate `Saved/Clangd/compile_commands.json` for SlashEditor. Keep the referenced UBT response files under `Intermediate/`. Git ignores local VS Code settings. Set `clangd.path` to your executable and add these entries to the workspace's `settings` object.

```json
{
    "C_Cpp.intelliSenseEngine": "disabled",
    "clangd.arguments": [
        "--compile-commands-dir=${workspaceFolder}/Saved/Clangd",
        "--background-index", "--background-index-priority=low", "-j=3",
        "--pch-storage=disk", "--header-insertion=never"
    ]
}
```

Run **clangd: Restart language server** if the editor still uses old flags. A useful navigation check is **F12** on `this->IsBound()` in `TDynamicDelegate::ExecuteIfBound`. It should open `TScriptDelegate::IsBound` in `UObject/ScriptDelegates.h`.

To hide all clangd diagnostics, including errors and warnings, for files under a specific UE installation's `Engine/` directory, add the optional rule below to `%LOCALAPPDATA%\clangd\config.yaml`. Code navigation stays available. The rule leaves Slash diagnostics and Unreal build output unchanged.

Replace `<engine-root>` with the absolute path to the directory containing `Engine/`. Use forward slashes and escape any special regex characters in the path. If the file already contains other rules, separate this rule with `---`.

```yaml
If:
  PathMatch: '<engine-root>/Engine/.*'
CompileFlags:
  Add: [-w]
Diagnostics:
  Suppress: ['*']
  UnusedIncludes: None
  MissingIncludes: None
  ClangTidy:
    Remove: ['*']
```

## Version control

Commit `Source/`, `Config/`, `Content/`, `SourceArt/`, plugin sources, and the project descriptor. Commit World Partition external actor and object files together with map edits. Unreal assets and source art use Git LFS.

Build output, editor caches, local IDE state, and `Saved/` are ignored. Keep machine-specific credentials out of tracked configuration. If Android File Server authentication is needed locally, configure its token in `Saved/Config/WindowsEditor/Engine.ini`; that file is not versioned.

See [AGENTS.md](AGENTS.md) for build commands and contributor guidelines.
