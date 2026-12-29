param(
    [Parameter(Mandatory=$true)][string]$SdkRoot,
    [Parameter(Mandatory=$true)][string]$OwnershipRoot,
    [Parameter(Mandatory=$true)][string]$LuaSource,
    [string]$Output,
    [string]$GameDirectory,
    [string]$StagedData,
    [string]$Corpus,
    [string]$Ruffle,
    [switch]$Faults
)
$ErrorActionPreference='Stop'
$sdk=(Resolve-Path -LiteralPath $SdkRoot).Path
$owners=(Resolve-Path -LiteralPath $OwnershipRoot).Path
$lua=(Resolve-Path -LiteralPath $LuaSource).Path
$native=$PSScriptRoot
$required=@("$sdk/public/steam/steam_api.h","$owners/src/ownership.cpp","$lua/lua.h","$lua/lapi.c")
foreach($file in $required){
    if(!(Test-Path -LiteralPath $file -PathType Leaf)){throw "Missing dependency $file"}
}
if([bool]$GameDirectory -ne [bool]$StagedData){throw 'Use both GameDirectory and StagedData, or neither'}
$options=@()
$protected=@($sdk,$owners,$lua,$native)
if($GameDirectory){
    $game=(Resolve-Path -LiteralPath $GameDirectory).Path
    $data=(Resolve-Path -LiteralPath $StagedData).Path
    $protected+=@($game,$data)
    $options+=@('--game',$game,'--data',$data)
}
if($Corpus){
    $recordings=(Resolve-Path -LiteralPath $Corpus).Path
    $protected+=$recordings
    $options+=@('--corpus',$recordings)
}
if($Ruffle){
    $player=(Resolve-Path -LiteralPath $Ruffle).Path
    $protected+=$player
}
. (Join-Path $PSScriptRoot 'lab19.ps1')
Invoke-K5Native19 -Name 'menu28' -Protected $protected -Output $Output -Run {
    param([string]$lab)
    $vswhere=Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Microsoft Visual Studio\Installer\vswhere.exe'
    $vs=& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if(!$vs){throw 'MSVC x64 required'}
    Import-Module (Join-Path $vs 'Common7\Tools\Microsoft.VisualStudio.DevShell.dll')
    Enter-VsDevShell -VsInstallPath $vs -SkipAutomaticLocation -DevCmdArguments '-arch=x64 -host_arch=x64' | Out-Null
    Push-Location -LiteralPath $lab
    try {
        $cs=Get-ChildItem -LiteralPath $lua -Filter '*.c' -File | Where-Object {
            $_.Name -notin @('lua.c','luac.c','print.c')
        }
        $sources=$cs.FullName
        & cl.exe /nologo /c /TC /O2 /MP2 /D_CRT_SECURE_NO_WARNINGS @sources
        if($LASTEXITCODE){throw 'Lua compilation failed'}
        $objects=$cs | ForEach-Object { $_.BaseName+'.obj' }
        & lib.exe /nologo @objects /OUT:lua51.lib
        if($LASTEXITCODE){throw 'Lua library failed'}
        $opt=@('/nologo','/std:c++17','/W4','/utf-8','/EHsc','/permissive-','/O2',"/I$owners/include",
               "/external:I$sdk/public","/external:I$lua",'/external:W0',"/I$native")
        & cl.exe @opt /c /MP2 "$native/menu28.cpp" "$owners/src/ownership.cpp"
        if($LASTEXITCODE){throw 'Menu28 compilation failed'}
        & lib.exe /nologo menu28.obj ownership.obj /OUT:K5Menu28.lib
        if($LASTEXITCODE){throw 'Menu28 library failed'}
        & cl.exe @opt /WX "$native/test_menu28.cpp" ownership.obj lua51.lib /Fe:menu28check.exe
        if($LASTEXITCODE){throw 'Diagnostic build failed'}
        & python -B "$native/test_menu28.py" "$lab/menu28check.exe" @options
        if($LASTEXITCODE){throw 'Movie and session checks failed'}
        if($Ruffle){
            & python -B "$native/test_movie28.py" $player --output "$lab/previews"
            if($LASTEXITCODE){throw 'AVM1 input verification failed'}
        }
        if($Faults){
            & python -B "$native/test_faults28.py" $sdk $owners $lua $lab
            if($LASTEXITCODE){throw 'Menu28 fault checks failed'}
        }
    } finally {
        Pop-Location
    }
}
