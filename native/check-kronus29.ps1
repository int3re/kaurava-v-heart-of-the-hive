param(
    [Parameter(Mandatory=$true)][string]$GameDirectory,
    [Parameter(Mandatory=$true)][string]$OwnershipRoot,
    [string]$Output,
    [string]$Checkpoint,
    [string]$Army,
    [string]$Battle,
    [string]$Province,
    [ValidateSet('Attacking','AttackingConquered','Defending')][string]$Role,
    [switch]$Faults
)
$ErrorActionPreference='Stop'
$game=(Resolve-Path -LiteralPath $GameDirectory).Path
$owners=(Resolve-Path -LiteralPath $OwnershipRoot).Path
$native=$PSScriptRoot
$required=@("$game\DXP2\DXP2Data.sga","$owners\include\coop\types.h","$owners\src\ownership.cpp")
foreach($file in $required){
    if(!(Test-Path -LiteralPath $file -PathType Leaf)){throw 'Missing DXP2 archive or ownership sources'}
}
if([bool]$Checkpoint -ne [bool]$Army){throw 'Use Checkpoint and Army together'}
if(([bool]$Battle -ne [bool]$Province) -or ([bool]$Battle -ne [bool]$Role) -or ($Battle -and !$Checkpoint)){
    throw 'Battle needs Checkpoint, Army, Province and Role'
}
$options=@()
if($Faults){$options+='--faults'}
$protected=@($game,$owners,(Split-Path -Parent $native))
if($Checkpoint){
    $cmp=(Resolve-Path -LiteralPath $Checkpoint).Path
    $protected+=Split-Path -Parent $cmp
    $options+=@('--checkpoint',$cmp,'--army',$Army)
}
if($Battle){
    $sav=(Resolve-Path -LiteralPath $Battle).Path
    $protected+=Split-Path -Parent $sav
    $options+=@('--battle',$sav,'--province',$Province,'--role',$Role)
}
. (Join-Path $PSScriptRoot 'lab19.ps1')
Invoke-K5Native19 -Name 'kronus29' -Protected $protected -Output $Output -Run {
    param([string]$lab)
    $vswhere=Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Microsoft Visual Studio\Installer\vswhere.exe'
    $vs=& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if(!$vs){throw 'MSVC x64 required'}
    Import-Module (Join-Path $vs 'Common7\Tools\Microsoft.VisualStudio.DevShell.dll')
    Enter-VsDevShell -VsInstallPath $vs -SkipAutomaticLocation -DevCmdArguments '-arch=x64 -host_arch=x64' | Out-Null
    Push-Location -LiteralPath $lab
    try {
        $opt=@('/nologo','/std:c++17','/W4','/WX','/utf-8','/EHsc','/permissive-','/O2',"/I$owners/include","/I$native")
        & cl.exe @opt "$native/test_kronus29.cpp" "$owners/src/ownership.cpp" '/Fe:kronus29.exe'
        if($LASTEXITCODE){throw 'Kronus test compilation failed'}
        & python -B "$native/test_kronus29.py" "$lab/kronus29.exe" $game @options
        if($LASTEXITCODE){throw 'Kronus validation failed'}
    } finally {
        Pop-Location
    }
}
