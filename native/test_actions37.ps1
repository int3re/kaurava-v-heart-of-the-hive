# Rehearse staged movies against the Win64 bridge. Offline only.
param(
    [Parameter(Mandatory=$true)][string]$SdkRoot,
    [Parameter(Mandatory=$true)][string]$OwnershipRoot,
    [Parameter(Mandatory=$true)][string]$Ruffle,
    [string]$LuaArchive,
    [string]$StagedData
)
$ErrorActionPreference='Stop'
if (!$env:K5_WORK_ROOT) { throw 'Set K5_WORK_ROOT first' }
$vswhere=Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs=& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (!$vs) { throw 'MSVC x64 required' }
Import-Module (Join-Path $vs 'Common7\Tools\Microsoft.VisualStudio.DevShell.dll')
Enter-VsDevShell -VsInstallPath $vs -SkipAutomaticLocation -DevCmdArguments '-arch=x64 -host_arch=x64' | Out-Null
$options=@('--sdk',$SdkRoot,'--owners',$OwnershipRoot,'--ruffle',$Ruffle)
if ($LuaArchive) { $options+=@('--lua',$LuaArchive) }
if ($StagedData) { $options+=@('--data',$StagedData) }
& python -B -u (Join-Path $PSScriptRoot 'test_actions37.py') @options
if ($LASTEXITCODE) { throw 'Movie actions 37 failed' }
