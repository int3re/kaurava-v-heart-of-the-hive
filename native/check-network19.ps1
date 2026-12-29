param(
    [Parameter(Mandatory=$true)][string]$SdkRoot,
    [Parameter(Mandatory=$true)][string]$OwnershipRoot,
    [string]$Output,
    [ValidateRange(1,1000)][int]$Rounds=50,
    [string]$Corpus,
    [string]$LuaSource,
    [string]$MapDirectory,
    [string]$StagedData,
    [string]$Recorded,
    [string]$GameDirectory,
    [ValidatePattern('^[0-9a-f]{64}$')][string]$Build,
    [switch]$Mutations
)
$ErrorActionPreference='Stop'
$sdk=(Resolve-Path -LiteralPath $SdkRoot).Path
$owners=(Resolve-Path -LiteralPath $OwnershipRoot).Path
$native=$PSScriptRoot
$extra=@()
if($LuaSource){
    $lua=(Resolve-Path -LiteralPath $LuaSource).Path
    if(!(Test-Path -LiteralPath "$lua/lua.h")){throw 'Specify the Lua 5.1.5 src folder'}
}
if($MapDirectory){
    if(!$LuaSource){throw 'Map checks need the Lua adapter'}
    $extra+=@('--maps',(Resolve-Path -LiteralPath $MapDirectory).Path,'--diagrams')
}
if($StagedData){
    if(!$LuaSource){throw 'Health checks need the Lua adapter'}
    $extra+=@('--data',(Resolve-Path -LiteralPath $StagedData).Path)
}
if($GameDirectory){
    if(!$StagedData -or !$Build){throw 'Campaign fields need staged data, Lua and the matching build marker'}
    $game=(Resolve-Path -LiteralPath $GameDirectory).Path
    $data=(Resolve-Path -LiteralPath $StagedData).Path
    if(!(Test-Path -LiteralPath "$game/DXP3/DXP3Data.sga" -PathType Leaf)){throw 'Missing local DE campaign'}
    $duetOptions=@()
    if($Corpus){$duetOptions+=@('--corpus',(Resolve-Path -LiteralPath $Corpus).Path)}
    $fieldOptions=$duetOptions
    if($MapDirectory){$fieldOptions+='--diagrams'}
}
if($Recorded){$extra+=@('--recorded',(Resolve-Path -LiteralPath $Recorded).Path)}
if($Corpus){$extra+=@('--corpus',(Resolve-Path -LiteralPath $Corpus).Path)}
if($Build){$extra+=@('--build',$Build)}
if(!(Test-Path -LiteralPath "$sdk/public/steam/steam_api.h")){throw 'Missing SDK headers'}
if(!(Test-Path -LiteralPath "$owners/src/ownership.cpp")){throw 'Missing ownership library'}
$protected=@($sdk,$owners)
foreach($inputPath in @($LuaSource,$GameDirectory,$StagedData,$MapDirectory,$Corpus,$Recorded)){
    if($inputPath){$protected+=(Resolve-Path -LiteralPath $inputPath).Path}
}
. (Join-Path $PSScriptRoot 'lab19.ps1')
Invoke-K5Native19 -Name 'network19' -Protected $protected -Output $Output -Run {
    param([string]$lab)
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
        $libs=@()
        if($LuaSource){
            $sources=Get-ChildItem -LiteralPath $lua -Filter '*.c' -File | Where-Object {
                $_.Name -notin @('lua.c','luac.c','print.c')
            }
            $paths=$sources.FullName
            & cl.exe /nologo /c /TC /O2 /D_CRT_SECURE_NO_WARNINGS @paths
            if($LASTEXITCODE){throw 'Lua compilation failed'}
            $obj=$sources | ForEach-Object { $_.BaseName+'.obj' }
            & lib.exe /nologo @obj /OUT:lua51.lib
            if($LASTEXITCODE){throw 'Lua archive failed'}
            $libs+=@('lua51.lib','/DK5_WITH_LUA',"/external:I$lua")
            & cl.exe @opt "/external:I$lua" /c "$native/campaign27.cpp"
            if($LASTEXITCODE){throw 'Campaign client build failed'}
            & lib.exe /nologo steam19.obj ownership.obj campaign27.obj /OUT:K5Campaign.lib
            if($LASTEXITCODE){throw 'Static campaign library creation failed'}
            $scripts="$native/../src"
            if(!(Test-Path -LiteralPath "$scripts/K5Brood.scar")){$scripts="$native/../kaurava-native"}
            Copy-Item -LiteralPath "$scripts/K5Brood.scar","$native/K5Control20.scar","$native/K5Points23.scar","$native/test_world20.lua","$native/test_points23.lua" -Destination $lab
        }
        & cl.exe @opt "$native/loop19.cpp" ownership.obj ws2_32.lib @libs /Fe:loop19.exe
        if($LASTEXITCODE){throw 'Diagnostic build failed'}
        & python -B "$native/test-network19.py" "$lab/loop19.exe" --rounds $Rounds @extra
        if($LASTEXITCODE){throw 'Diagnostic failure'}
        if($LuaSource){Write-Output 'SCAR OK actions=move,attack-move,stop,capture,neutralize empty-start=1 denial=1 duplicate=1'}
        if($GameDirectory){
            & python -B "$native/test_fields26.py" "$lab/loop19.exe" "$game" "$data" $Build @fieldOptions
            if($LASTEXITCODE){throw 'Campaign field checks failed'}
            & python -B "$native/test_campaign27.py" "$lab/loop19.exe" "$game" "$data" $Build
            if($LASTEXITCODE){throw 'Campaign lifecycle failed'}
            & python -B "$native/test_duet27.py" "$lab/loop19.exe" "$data" $Build @duetOptions
            if($LASTEXITCODE){throw 'Two-process campaign checks failed'}
        }
        if($Mutations){
            & python -B "$native/test_mutants25.py" "$owners" "$lab/ownership.obj"
            if($LASTEXITCODE){throw 'Controls fault checks failed'}
            if($GameDirectory){
                & python -B "$native/test_faults26.py" "$sdk" "$owners" "$lua" "$lab/loop19.exe" "$game" "$data" $Build
                if($LASTEXITCODE){throw 'Campaign field fault checks failed'}
                & python -B "$native/test_faults27.py" "$sdk" "$owners" "$lua" "$lab/loop19.exe" "$game" "$data" $Build
                if($LASTEXITCODE){throw 'Campaign lifecycle fault checks failed'}
            }
        }
    } finally {
        Pop-Location
    }
}
