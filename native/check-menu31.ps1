param(
    [Parameter(Mandatory=$true)][string]$GameDirectory,
    [Parameter(Mandatory=$true)][string]$OwnershipRoot,
    [Parameter(Mandatory=$true)][string]$SteamSdk,
    [Parameter(Mandatory=$true)][string]$LuaSource,
    [string]$Ruffle,
    [switch]$Regression28
)
$ErrorActionPreference='Stop'
if(!$env:K5_WORK_ROOT){throw 'Set K5_WORK_ROOT to the prepared development workspace'}
$vswhere=Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs=& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if(!$vs){throw 'MSVC x64 required'}
Import-Module (Join-Path $vs 'Common7\Tools\Microsoft.VisualStudio.DevShell.dll')
Enter-VsDevShell -VsInstallPath $vs -SkipAutomaticLocation -DevCmdArguments '-arch=x64 -host_arch=x64' | Out-Null
$options=@('--game',$GameDirectory,'--owners',$OwnershipRoot,'--sdk',$SteamSdk,'--lua',$LuaSource)
if($Ruffle){$options+=@('--ruffle',$Ruffle)}
if($Regression28){$options+='--regression28'}
& python -B (Join-Path $PSScriptRoot 'test_menu31.py') @options
if($LASTEXITCODE){throw 'Kronus menu check failed'}
