param(
    [string]$OwnershipRoot,
    [string]$GameRoot,
    [string]$ModRoot,
    [string]$Stage,
    [string]$Previous,
    [ValidateRange(1,1000)][int]$Rounds=12
)
$ErrorActionPreference='Stop'
$inputsForLab=@(@($GameRoot,$ModRoot,$Stage,$Previous) | Where-Object {$_})
if($inputsForLab.Count -notin 0,4){throw 'Use all of GameRoot, ModRoot, Stage and Previous together.'}
$inputsForLab=@($inputsForLab | ForEach-Object {(Resolve-Path -LiteralPath $_).Path})
if(!$OwnershipRoot) {
    $base = Get-Item -LiteralPath $PSScriptRoot
    while($base -and !(Test-Path -LiteralPath (Join-Path $base.FullName 'coop-anything\tools\ownership\src\ownership.cpp'))) {
        $base=$base.Parent
    }
    if(!$base) { throw 'Set -OwnershipRoot to coop-anything/tools/ownership.' }
    $OwnershipRoot=Join-Path $base.FullName 'coop-anything\tools\ownership'
}
$OwnershipRoot=(Resolve-Path -LiteralPath $OwnershipRoot).Path
$vswhere=Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs=& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if(!$vs){throw 'MSVC x64 required'}
Import-Module (Join-Path $vs 'Common7\Tools\Microsoft.VisualStudio.DevShell.dll')
Enter-VsDevShell -VsInstallPath $vs -SkipAutomaticLocation -DevCmdArguments '-arch=x64 -host_arch=x64' | Out-Null
$out=Join-Path $PSScriptRoot ('.host17-'+[Guid]::NewGuid().ToString('N'))
[void][System.IO.Directory]::CreateDirectory($out)
Push-Location -LiteralPath $out
try {
    $options=@('/nologo','/std:c++17','/EHsc','/W4','/utf-8',"/I$OwnershipRoot\include")
    & cl.exe @options /c "$OwnershipRoot\src\ownership.cpp"
    if($LASTEXITCODE){throw 'Ownership build failed'}
    & cl.exe @options "$PSScriptRoot\checks.cpp" ownership.obj /Fe:checks.exe
    if($LASTEXITCODE){throw 'Regression build failed'}
    & .\checks.exe
    if($LASTEXITCODE){throw 'Original checks failed'}
    & cl.exe @options "$PSScriptRoot\peer17.cpp" ownership.obj /Fe:peer17.exe
    if($LASTEXITCODE){throw 'Peer build failed'}
    & python -B "$PSScriptRoot\test-host17.py" "$out\peer17.exe" $Rounds @inputsForLab
    if($LASTEXITCODE){throw 'Peer checks failed'}
} finally {
    Pop-Location
    foreach($part in 'checks.exe','checks.obj','ownership.obj','peer17.exe','peer17.obj') {
        $artifact=Join-Path $out $part
        if(Test-Path -LiteralPath $artifact -PathType Leaf){Remove-Item -LiteralPath $artifact -Force}
    }
    if(!(Get-ChildItem -LiteralPath $out -Force)){Remove-Item -LiteralPath $out}
}
