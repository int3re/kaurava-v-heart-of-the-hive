param(
    [Parameter(Mandatory=$true)][string]$GameDirectory,
    [Parameter(Mandatory=$true)][string]$OwnershipRoot,
    [Parameter(Mandatory=$true)][string]$SdkRoot,
    [Parameter(Mandatory=$true)][string]$LuaSource,
    [string]$Corpus
)
$ErrorActionPreference='Stop'
if(!$env:K5_WORK_ROOT){throw 'Set K5_WORK_ROOT to the prepared development workspace'}
$vswhere=Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs=& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if(!$vs){throw 'MSVC x64 required'}
Import-Module (Join-Path $vs 'Common7\Tools\Microsoft.VisualStudio.DevShell.dll')
Enter-VsDevShell -VsInstallPath $vs -SkipAutomaticLocation -DevCmdArguments '-arch=x64 -host_arch=x64' | Out-Null
$options=@('--game',$GameDirectory,'--owners',$OwnershipRoot,'--sdk',$SdkRoot,'--lua',$LuaSource)
if($Corpus){$options+=@('--corpus',$Corpus)}
& python -B (Join-Path $PSScriptRoot 'test_steam33.py') @options
if($LASTEXITCODE){throw 'Steam bridge check failed'}
