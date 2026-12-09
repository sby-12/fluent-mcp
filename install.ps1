# requires -Version 5
<#
.SYNOPSIS
    Install fluent-mcp and its skill into the current DSH Desktop profile.

.DESCRIPTION
    Idempotent. Installs:

      1. the skill directory  <harness>\skills\fluent-cfd
      2. an MCP client entry for this repo's server, tools named mcp__fluent__*
      3. with -WithOfficial, a second entry for Ansys' PyFluent-MCP
         (pip install "ansys-fluent-mcp[pyfluent]", Python 3.12+),
         tools named mcp__fluent-official__*

    A backup of cordis.patch.yml is written before any change.

.PARAMETER ProjectDir
    fluent-mcp checkout to install. Defaults to this script's directory.

.PARAMETER WithOfficial
    Also register Ansys' official PyFluent-MCP server. Skipped with instructions
    when no interpreter can import `ansys.fluent.mcp`.

.PARAMETER OfficialPython
    Interpreter that already has ansys-fluent-mcp installed (Python 3.12+).

.PARAMETER Uninstall
    Remove both MCP entries and the installed skill copy.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File install.ps1
    powershell -ExecutionPolicy Bypass -File install.ps1 -WithOfficial
    powershell -ExecutionPolicy Bypass -File install.ps1 -Uninstall
#>
[CmdletBinding()]
param(
    [string]$ProjectDir = '',
    [string]$HarnessHome = '',
    [string]$ProfileDir = '',
    [switch]$WithOfficial,
    [string]$OfficialPython = '',
    [switch]$Uninstall
)

$ErrorActionPreference = 'Stop'

# $PSScriptRoot is empty under some `powershell -File` invocations; derive it.
if (-not $ProjectDir) {
    $ProjectDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
}
if (-not $ProjectDir -or -not (Test-Path $ProjectDir)) {
    throw "Cannot locate the fluent-mcp project. Pass -ProjectDir explicitly."
}

function Get-HarnessHome {
    if ($HarnessHome) { return $HarnessHome }
    if ($env:DSH_HOME) { return $env:DSH_HOME }
    $appData = $env:APPDATA
    if (-not $appData) { $appData = [Environment]::GetFolderPath('ApplicationData') }
    if (-not $appData) { throw "Cannot locate APPDATA. Pass -HarnessHome explicitly." }
    $candidate = Join-Path $appData 'dsh-desktop\harness'
    if (Test-Path $candidate) { return $candidate }
    throw "Cannot find the DSH harness directory. Pass -HarnessHome explicitly."
}

function Get-ProfileDir {
    if ($ProfileDir) { return $ProfileDir }
    if ($env:DSH_PROFILE_DIR) { return $env:DSH_PROFILE_DIR }
    $home_ = Get-HarnessHome
    $profile = if ($env:DSH_PROFILE) { $env:DSH_PROFILE } else { 'desktop' }
    return (Join-Path $home_ "profiles\$profile")
}

function Write-TextFile {
    param([string]$Path, [string]$Text)
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($Path, $Text, $utf8)
}

$harness = Get-HarnessHome
$profileDir = Get-ProfileDir
$patchFile = Join-Path $profileDir 'cordis.patch.yml'
$skillSrc = Join-Path $ProjectDir 'skill\fluent-cfd'
$skillDst = Join-Path $harness 'skills\fluent-cfd'

$fluentMarkers = @('# >>> fluent-mcp (managed by install.ps1) >>>',
                   '# <<< fluent-mcp (managed by install.ps1) <<<')
$officialMarkers = @('# >>> fluent-official-mcp (managed by install.ps1) >>>',
                     '# <<< fluent-official-mcp (managed by install.ps1) <<<')

function Remove-ManagedBlock {
    param([string]$Text, [string]$Id)
    # Match any managed block regardless of how its markers were spelled by an
    # older installer, and drop only the one that declares this id.
    $pattern = "(?s)\r?\n?# >>>[^\r\n]*>>>\r?\n.*?# <<<[^\r\n]*<<<\r?\n?"
    $result = $Text
    foreach ($match in [regex]::Matches($Text, $pattern)) {
        if ($match.Value -match ("id:\s*" + [regex]::Escape($Id) + "\b")) {
            $result = $result.Replace($match.Value, "`n")
        }
    }
    return $result
}

function Add-ManagedBlock {
    param([string]$Text, [string]$Block, [string]$Id)
    $text = Remove-ManagedBlock -Text $Text -Id $Id
    if ($text -match ("id:\s*" + [regex]::Escape($Id) + "\b")) {
        throw "cordis.patch.yml already has an entry 'id: $Id' outside the managed block; a duplicate serverName breaks MCP loading. Delete that entry, then rerun."
    }
    $replaced = $false
    $kept = New-Object System.Collections.Generic.List[string]
    foreach ($line in ($text -split "`r?`n")) {
        if (-not $replaced -and $line.Trim() -eq '[]') {
            $kept.Add($Block)
            $replaced = $true
            continue
        }
        $kept.Add($line)
    }
    if ($replaced) { return (($kept -join "`n").TrimEnd() + "`n") }
    $meaningful = @($kept | Where-Object { $_.Trim() -and -not $_.Trim().StartsWith('#') })
    if ($meaningful.Count -eq 0) { return (($kept -join "`n").TrimEnd() + "`n" + $Block) }
    if ($meaningful[0].TrimStart().StartsWith('-')) { return (($kept -join "`n").TrimEnd() + "`n`n" + $Block) }
    throw "cordis.patch.yml is not a bare list. Merge this block manually:`n$Block"
}

if ($Uninstall) {
    if (Test-Path $skillDst) {
        Remove-Item $skillDst -Recurse -Force
        Write-Host "removed skill: $skillDst"
    }
    if (Test-Path $patchFile) {
        $text = Get-Content $patchFile -Raw -Encoding UTF8
        $new = Remove-ManagedBlock -Text $text -Id 'fluent-mcp'
        $new = Remove-ManagedBlock -Text $new -Id 'fluent-official-mcp'
        if ($new -ne $text) {
            Copy-Item $patchFile "$patchFile.bak" -Force
            Write-TextFile $patchFile $new
            Write-Host "removed MCP entries from $patchFile"
        }
    }
    Write-Host 'Uninstalled. Restart DSH Desktop to drop the tools.'
    return
}

if (-not (Test-Path $skillSrc)) { throw "skill source not found: $skillSrc" }

# Prefer a project venv: its path has no spaces, and some stdio MCP clients fail
# to spawn a `command` whose path contains a space.
function Resolve-Python {
    param([string]$Root)
    foreach ($candidate in @("$Root\.venv39\Scripts\python.exe", "$Root\.venv\Scripts\python.exe")) {
        if (Test-Path $candidate) { return $candidate }
    }
    $found = Get-Command python -ErrorAction SilentlyContinue
    if (-not $found) { throw "No Python found. Install Python 3.9+ and retry." }
    if ($found.Source -match '\s') {
        $venv = Join-Path $Root '.venv39'
        Write-Host "python path contains a space; creating $venv from $($found.Source)"
        & $found.Source -m venv $venv --without-pip
        if ($LASTEXITCODE -ne 0) { throw "failed to create $venv" }
        return (Join-Path $venv 'Scripts\python.exe')
    }
    return $found.Source
}

$python = Resolve-Python $ProjectDir
& $python -c "import sys" 2>$null
if ($LASTEXITCODE -ne 0) { throw "python did not run: $python" }

# --- 1. skill ---------------------------------------------------------------
New-Item -ItemType Directory -Force -Path (Split-Path $skillDst) | Out-Null
if (Test-Path $skillDst) { Remove-Item $skillDst -Recurse -Force }
Copy-Item $skillSrc $skillDst -Recurse -Force
Write-Host "skill installed: $skillDst"

# --- 2. this repo's MCP server ---------------------------------------------
$block = @"
$($fluentMarkers[0])
- insert:
    - id: fluent-mcp
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: fluent
        transport: stdio
        command: '$python'
        args: ['-m', 'fluent_mcp']
        cwd: '$ProjectDir'
        toolCallTimeoutMs: 900000
        startupTimeoutMs: 60000
        failOnStartupError: true
$($fluentMarkers[1])
"@

if (-not (Test-Path $patchFile)) {
    New-Item -ItemType Directory -Force -Path $profileDir | Out-Null
    Write-TextFile $patchFile $block
    Write-Host "created $patchFile"
}
else {
    Copy-Item $patchFile "$patchFile.bak" -Force
    $text = Get-Content $patchFile -Raw -Encoding UTF8
    Write-TextFile $patchFile (Add-ManagedBlock -Text $text -Block $block -Id 'fluent-mcp')
    Write-Host "updated $patchFile (backup: $patchFile.bak)"
}

# --- 3. Ansys PyFluent-MCP (optional) --------------------------------------
$officialProbe = @'
import importlib.util as u
import sys
try:
    ok = u.find_spec('ansys.fluent.mcp') is not None
except Exception:
    ok = False
sys.exit(0 if ok else 1)
'@

if ($WithOfficial) {
    $official = $null
    if ($OfficialPython -and (Test-Path $OfficialPython)) {
        $official = $OfficialPython
    }
    else {
        foreach ($candidate in @("$ProjectDir\.venv312\Scripts\python.exe", (Get-Command python -ErrorAction SilentlyContinue).Source)) {
            if (-not $candidate -or -not (Test-Path $candidate)) { continue }
            $null = & $candidate -c $officialProbe 2>&1
            if ($LASTEXITCODE -eq 0) { $official = $candidate; break }
        }
    }
    if (-not $official) {
        Write-Warning @'
ansys-fluent-mcp is not importable from any candidate interpreter, so it was NOT registered.
Install it into a Python 3.12+ environment first:
    uv pip install --python E:\deepseek工作区\fluent-mcp\.venv312\Scripts\python.exe ansys-fluent-mcp
    # live-session tools also need the client library (requires a licensed Fluent):
    uv pip install --python E:\deepseek工作区\fluent-mcp\.venv312\Scripts\python.exe ansys-fluent-core

then rerun:  install.ps1 -WithOfficial
'@
        return
    }
    $officialBlock = @"
$($officialMarkers[0])
- insert:
    - id: fluent-official-mcp
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: fluent-official
        transport: stdio
        command: '$official'
        args: ['-m', 'ansys.fluent.mcp']
        cwd: '$ProjectDir'
        toolCallTimeoutMs: 900000
        startupTimeoutMs: 120000
        failOnStartupError: false
$($officialMarkers[1])
"@
    Copy-Item $patchFile "$patchFile.bak" -Force
    $text = Get-Content $patchFile -Raw -Encoding UTF8
    Write-TextFile $patchFile (Add-ManagedBlock -Text $text -Block $officialBlock -Id 'fluent-official-mcp')
    Write-Host "registered Ansys PyFluent-MCP as 'fluent-official' using $official"
}

Write-Host ''
Write-Host 'Installed. Restart DSH Desktop, then verify with:'
Write-Host '    mcp__fluent__status'
if ($WithOfficial) { Write-Host '    mcp__fluent-official__session_status' }
Write-Host "Skill: $skillDst\SKILL.md"
