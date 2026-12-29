# Use the Visual Studio environment in this process only. No game or Steam.
param(
    [Parameter(Mandatory=$true)][string]$SdkRoot,
    [Parameter(Mandatory=$true)][string]$OwnershipRoot,
    [Parameter(Mandatory=$true)][string]$LuaArchive,
    [Parameter(Mandatory=$true)][string]$GameDirectory,
    [Parameter(Mandatory=$true)][string]$StagedData,
    [string]$Corpus,
    [string]$Recorded,
    [string]$DependencyMods,
    [string]$Build,
    [switch]$SourceOnly
)
$ErrorActionPreference='Stop'
$vswhere=Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs=& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if(!$vs){throw 'MSVC x64 required'}
Import-Module (Join-Path $vs 'Common7\Tools\Microsoft.VisualStudio.DevShell.dll')
Enter-VsDevShell -VsInstallPath $vs -SkipAutomaticLocation -DevCmdArguments '-arch=x64 -host_arch=x64' | Out-Null
$options=@('--sdk',$SdkRoot,'--owners',$OwnershipRoot,'--lua',$LuaArchive,'--game',$GameDirectory,'--data',$StagedData)
if($Build){$options+=@('--build',$Build)}
if($Corpus){$options+=@('--corpus',$Corpus)}
if($Recorded){$options+=@('--recorded',$Recorded)}
if($DependencyMods){$options+=@('--mods',$DependencyMods)}
if($SourceOnly){$options+='--source-only'}
& python -B -u (Join-Path $PSScriptRoot 'test_bridge34.py') @options
if($LASTEXITCODE){throw 'Game API and Lua tests failed'}
