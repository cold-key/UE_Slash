[CmdletBinding()]
param(
	[string]$EngineDir = $env:UE_ROOT,
	[switch]$Full
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$DatabaseDir = Join-Path $Root 'Saved\Clangd'
$Database = Join-Path $DatabaseDir 'compile_commands.json'

# Keep the current database available to the editor until the new one is ready.
# Subsequent project refreshes can reuse the engine's generated ISPC headers.
$ReuseHeaders = !$Full -and (Test-Path -LiteralPath $Database)
& "$PSScriptRoot\ai-build.ps1" -GenerateClangDatabase -EngineDir $EngineDir -SkipClangCodeGen:$ReuseHeaders
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$Raw = Get-Content -LiteralPath (Join-Path $DatabaseDir 'ubt.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$Seen = [System.Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
$ProjectSource = $Root.Replace('\', '/') + '/Source/'
$ProjectCount = 0
$Core = $null

# Clang's MSVC mode may report the traditional preprocessor despite UE's /Zc:preprocessor.
# clangd also parses MSVC's deprecated <experimental/filesystem> during stdlib indexing.
# Give that synthetic translation unit the same working directory as UE's response files.
$ClangFlags = '/U_MSVC_TRADITIONAL /D_MSVC_TRADITIONAL=0 /D_SILENCE_EXPERIMENTAL_FILESYSTEM_DEPRECATION_WARNING'
$ClangFlags += ' "/clang:-working-directory=' + $Raw[0].directory + '"'
$Entries = foreach ($Entry in $Raw) {
	if ($Entry.file -match '/(Intermediate|ThirdParty)/' -or $Entry.command -notmatch '/cl\.exe"?\s+@') { continue }
	if (-not $Seen.Add($Entry.file)) { continue }
	if ($Entry.file.StartsWith($ProjectSource, [StringComparison]::OrdinalIgnoreCase)) { $ProjectCount++ }
	if ($Entry.file.EndsWith('/Runtime/Core/Private/Delegates/DelegateBase.cpp')) { $Core = $Entry }
	$Entry.command = $Entry.command.TrimEnd() + ' ' + $ClangFlags
	$Entry
}
if (!$ProjectCount -or !$Core) {
	throw 'Missing Slash or Core commands. Check the SlashEditor toolchain and Saved\Logs\ai_clang_database.log.'
}

# This inline file requires the inclusion context established by Delegates/Delegate.h.
# Reuse Core's flags without its .cpp input, object output or dependency tracking.
$Inline = $Core.directory + '/Runtime/Core/Public/Delegates/DelegateSignatureImpl.inl'
if (Test-Path -LiteralPath $Inline) {
	if ($Core.command -notmatch '^(.+?)\s+@"([^"]+)"') { throw 'Unexpected Core compiler command.' }
	$Compiler = $Matches[1]
	$Response = [IO.Path]::Combine($Core.directory, $Matches[2])
	$Flags = Get-Content -LiteralPath $Response -Encoding UTF8 | Where-Object { $_ -match '^(@|/FI|/std:|/GR-)' }
	if (-not ($Flags -match '^@') -or -not ($Flags -match '^/FI')) { throw 'Missing Core module flags.' }
	$Entries += [ordered]@{
		file = $Inline
		directory = $Core.directory
		command = @(
			$Compiler
			$Flags
			$ClangFlags
			'/TP /D__Delegate_h__ /DFUNC_INCLUDING_INLINE_IMPL'
			'/FIDelegates/DelegateInstanceInterface.h /FIDelegates/DelegateInstancesImpl.h'
			'"' + $Inline + '"'
		) -join ' '
	}
}

$TempFile = "$Database.$PID.tmp"
$Json = ConvertTo-Json -InputObject $Entries -Depth 5 -Compress
[IO.File]::WriteAllText($TempFile, $Json, [Text.UTF8Encoding]::new($false))
if (Test-Path -LiteralPath $Database) {
	# Windows PowerShell 5.1 converts plain $null to an empty (invalid) backup path.
	[IO.File]::Replace($TempFile, $Database, [System.Management.Automation.Language.NullString]::Value)
} else {
	[IO.File]::Move($TempFile, $Database)
}
Write-Output "Updated $Database ($($Entries.Count) entries, $ProjectCount project source files)."
