[CmdletBinding()]
param(
	[string]$Target = 'SlashEditor',
	[string]$Platform = 'Win64',
	[string]$Configuration = 'Development',
	[string]$ProjectPath,
	[string]$EngineDir = $(if ($env:UE_ROOT) { $env:UE_ROOT } else { '<SET_UE_ROOT_OR_ENGINE_DIR>' }),
	[switch]$GenerateClangDatabase,
	[switch]$SkipClangCodeGen
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if ([string]::IsNullOrWhiteSpace($ProjectPath)) {
	$ProjectPath = Join-Path (Split-Path -Parent $PSScriptRoot) 'Slash.uproject'
}
$ProjectPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ProjectPath)
if (-not (Test-Path -LiteralPath $ProjectPath)) {
	Write-Error "Project file not found: $ProjectPath"
	exit 1
}

$ProjectRoot = Split-Path -Parent $ProjectPath

# If EngineDir was not supplied via parameter or $env:UE_ROOT, try resolving EngineAssociation at runtime.
if ([string]::IsNullOrWhiteSpace($EngineDir) -or $EngineDir -eq '<SET_UE_ROOT_OR_ENGINE_DIR>') {
	try {
		$uprojectJson = Get-Content -LiteralPath $ProjectPath -Raw | ConvertFrom-Json
		$assoc = $uprojectJson.EngineAssociation
		if ($assoc) {
			$regPath = 'HKCU:\Software\Epic Games\Unreal Engine\Builds'
			if (Test-Path -LiteralPath $regPath) {
				$regProps = Get-ItemProperty -LiteralPath $regPath
				if ($regProps.PSObject.Properties.Name -contains $assoc) {
					$EngineDir = $regProps.$assoc
				}
			}
			if (($EngineDir -eq '<SET_UE_ROOT_OR_ENGINE_DIR>' -or [string]::IsNullOrWhiteSpace($EngineDir)) -and (Test-Path -LiteralPath "C:\Program Files\Epic Games\UE_$assoc")) {
				$EngineDir = "C:\Program Files\Epic Games\UE_$assoc"
			}
		}
	}
	catch {
		# Fall through to validation message below.
	}
}

$BuildBat = Join-Path $EngineDir 'Engine\Build\BatchFiles\Build.bat'
if ([string]::IsNullOrWhiteSpace($EngineDir) -or $EngineDir -eq '<SET_UE_ROOT_OR_ENGINE_DIR>' -or -not (Test-Path -LiteralPath $BuildBat)) {
	Write-Output "ERROR: Unreal Engine directory not configured or invalid: $EngineDir"
	Write-Output 'Please set $env:UE_ROOT or pass -EngineDir "<path-to-ue-root>" (must contain Engine\Build\BatchFiles\Build.bat).'
	exit 1
}

$LogDir = Join-Path $ProjectRoot 'Saved\Logs'
if (-not (Test-Path -LiteralPath $LogDir)) {
	New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
}
$LogPath = Join-Path $LogDir 'ai_build_full.log'

# Disable MSBuild node reuse so restricted build workers do not affect subsequent builds.
$env:MSBUILDDISABLENODEREUSE = '1'
$env:DOTNET_CLI_USE_MSBUILD_SERVER = '0'

$BuildArgs = @(
	$Target,
	$Platform,
	$Configuration,
	"-Project=$ProjectPath",
	'-WaitMutex',
	'-Quiet'
)

if ($GenerateClangDatabase) {
	# Use the editor's Windows toolchain even when standalone LLVM is not installed.
	$DatabaseDir = Join-Path $ProjectRoot 'Saved\Clangd'
	New-Item -ItemType Directory -Path $DatabaseDir -Force | Out-Null
	$LogPath = Join-Path $LogDir 'ai_clang_database.log'
	$BuildArgs += @(
		'-Mode=GenerateClangDatabase',
		'-Compiler=Default',
		"-OutputDir=$DatabaseDir",
		'-OutputFilename=ubt.json'
	)
	if ($SkipClangCodeGen) { $BuildArgs += '-NoExecCodeGenActions' }
}

$PrevEap = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
	& $BuildBat @BuildArgs 2>&1 |
		ForEach-Object {
			if ($_ -is [System.Management.Automation.ErrorRecord]) {
				$_.Exception.Message
			}
			else {
				"$_"
			}
		} |
		Set-Content -LiteralPath $LogPath -Encoding UTF8
	$ExitCode = $LASTEXITCODE
}
finally {
	$ErrorActionPreference = $PrevEap
}

if ($ExitCode -eq 0) {
	if ($GenerateClangDatabase) { Write-Output 'CLANG_DATABASE_SUCCESS' }
	else { Write-Output 'BUILD_SUCCESS' }
	exit 0
}

if ($null -eq $ExitCode) {
	$ExitCode = 1
}

$AnsiRegex = '\x1B\[[0-?]*[ -/]*[@-~]'
$RootBackslashRegex = '(?i)' + [regex]::Escape(($ProjectRoot.TrimEnd('\', '/') + '\'))
$RootSlashRegex = '(?i)' + [regex]::Escape(($ProjectRoot.TrimEnd('\', '/').Replace('\', '/') + '/'))
# Match localized compiler diagnostics by code. Exclude warnings and notes in both locales.
$DiagnosticCode = '\b(?:C|LNK|MSB|CS|UHT|D|RC|MIDL)\d+\b'
$ErrorRegex = "(?i)($DiagnosticCode\s*[:\uFF1A]|\berror\s+$DiagnosticCode|\bfatal\s+error\b|(?:^|[\s):\uFF1A])(?:error|\u9519\u8BEF)\s*[:\uFF1A]|\bunresolved\s+external\s+symbol\b)"
$ExcludeRegex = '(?i)(\b0\s+Error(?:\(s\)|s)?\b|(?:\bwarning|\bnote|\u8B66\u544A|\u6CE8\u610F)\s+[a-z]+\d+\b)'

$CleanedLines = @(
	Get-Content -LiteralPath $LogPath -Encoding UTF8 |
		ForEach-Object {
			$line = [regex]::Replace($_, $AnsiRegex, '')
			$line = [regex]::Replace($line, $RootBackslashRegex, '')
			$line = [regex]::Replace($line, $RootSlashRegex, '')
			$line
		}
)

$FilteredLines = @(
	$CleanedLines |
		Where-Object { $_ -match $ErrorRegex -and $_ -notmatch $ExcludeRegex } |
		Select-Object -First 30
)

if ($FilteredLines.Count -eq 0) {
	$FilteredLines = @(
		$CleanedLines |
			Where-Object { -not [string]::IsNullOrWhiteSpace($_) } |
			Select-Object -Last 20
	)
}

$FilteredLines | ForEach-Object { Write-Output $_ }
Write-Output "Full build log: Saved\Logs\$(Split-Path -Leaf $LogPath)"
exit $ExitCode
