param(
    [Parameter(Mandatory=$true)][string]$SdkRoot,
    [Parameter(Mandatory=$true)][string]$OwnershipRoot,
    [Parameter(Mandatory=$true)][string]$Output,
    [ValidateRange(1,1000)][int]$Rounds=50,
    [string]$Corpus,
    [ValidatePattern('^[0-9a-f]{64}$')][string]$Build
)
$ErrorActionPreference='Stop'
$sdk=(Resolve-Path -LiteralPath $SdkRoot).Path
$owners=(Resolve-Path -LiteralPath $OwnershipRoot).Path
$native=$PSScriptRoot
$extra=@()
if($Corpus){$extra+=@('--corpus',(Resolve-Path -LiteralPath $Corpus).Path)}
if($Build){$extra+=@('--build',$Build)}
if(!(Test-Path -LiteralPath "$sdk/public/steam/steam_api.h")){throw 'Missing SDK headers'}
if(!(Test-Path -LiteralPath "$owners/src/ownership.cpp")){throw 'Missing ownership library'}
if(Test-Path -LiteralPath $Output){throw 'Use a new output directory'}
$lab=[System.IO.Directory]::CreateDirectory($Output).FullName
$vswhere=Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs=& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if(!$vs){throw 'MSVC x64 required'}
Import-Module (Join-Path $vs 'Common7\Tools\Microsoft.VisualStudio.DevShell.dll')
Enter-VsDevShell -VsInstallPath $vs -SkipAutomaticLocation -DevCmdArguments '-arch=x64 -host_arch=x64' | Out-Null
Push-Location -LiteralPath $lab
$opt=@('/nologo','/std:c++17','/W4','/utf-8','/EHsc','/permissive-','/O2',"/I$owners/include","/external:I$sdk/public",'/external:W0',"/I$native")
try {
    & cl.exe @opt /c "$native/steam19.cpp" "$owners/src/ownership.cpp"
    if($LASTEXITCODE){throw 'Steam adapter build failed'}
    & lib.exe /nologo steam19.obj ownership.obj /OUT:K5Session.lib
    if($LASTEXITCODE){throw 'Static library creation failed'}
    & cl.exe @opt "$native/loop19.cpp" ownership.obj ws2_32.lib /Fe:loop19.exe
    if($LASTEXITCODE){throw 'Diagnostic build failed'}
    & python -B "$native/test-network19.py" "$lab/loop19.exe" --rounds $Rounds @extra
    if($LASTEXITCODE){throw 'Diagnostic failure'}
} finally {
    Pop-Location
}
