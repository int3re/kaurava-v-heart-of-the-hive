# Local CPU-only checkpoint rehearsal. No game, installer, profile lookup or Steam.
param(
    [Parameter(Mandatory=$true)][string]$Save,
    [Parameter(Mandatory=$true)][string]$OwnershipRoot,
    [string]$LuaArchive,
    [string]$StagedData,
    [string]$Sha256
)
$ErrorActionPreference='Stop'
if (!$env:K5_WORK_ROOT) { throw 'Set K5_WORK_ROOT first' }
$vswhere=Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs=& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (!$vs) { throw 'MSVC x64 required' }
Import-Module (Join-Path $vs 'Common7\Tools\Microsoft.VisualStudio.DevShell.dll')
Enter-VsDevShell -VsInstallPath $vs -SkipAutomaticLocation -DevCmdArguments '-arch=x64 -host_arch=x64' | Out-Null
$options=@('--save',$Save,'--owners',$OwnershipRoot)
if ($LuaArchive) { $options+=@('--lua',$LuaArchive) }
if ($StagedData) { $options+=@('--data',$StagedData) }
if ($Sha256) { $options+=@('--sha256',$Sha256) }
& python -B -u (Join-Path $PSScriptRoot 'test_checkpoint36.py') @options
if ($LASTEXITCODE) { throw 'Checkpoint 36 failed' }
