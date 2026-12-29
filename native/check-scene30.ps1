param(
    [Parameter(Mandatory=$true)][string]$SdkRoot,
    [Parameter(Mandatory=$true)][string]$OwnershipRoot,
    [Parameter(Mandatory=$true)][string]$LuaSource,
    [Parameter(Mandatory=$true)][string]$GameDirectory,
    [Parameter(Mandatory=$true)][string]$StagedData,
    [Parameter(Mandatory=$true)][string]$DependencyMods,
    [string]$Output,
    [switch]$Render,
    [switch]$Mutations
)
$ErrorActionPreference='Stop'
$native=$PSScriptRoot
$sdk=(Resolve-Path -LiteralPath $SdkRoot).Path
$owners=(Resolve-Path -LiteralPath $OwnershipRoot).Path
$lua=(Resolve-Path -LiteralPath $LuaSource).Path
$game=(Resolve-Path -LiteralPath $GameDirectory).Path
$data=(Resolve-Path -LiteralPath $StagedData).Path
$mods=(Resolve-Path -LiteralPath $DependencyMods).Path
foreach($file in @("$sdk/public/steam/steam_api.h","$owners/src/ownership.cpp","$lua/lua.h","$lua/lapi.c",
    "$game/DXP3/DXP3Data.sga","$data/scenarios/sp/kaurava.map","$mods/Tyranids_Art/Tyranids_Art.module")){
    if(!(Test-Path -LiteralPath $file -PathType Leaf)){throw "Missing dependency $file"}
}
. (Join-Path $PSScriptRoot 'lab19.ps1')
Invoke-K5Native19 -Name 'scene30' -Protected @($sdk,$owners,$lua,$game,$data,$mods,$native) -Output $Output -Run {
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
        & cl.exe @opt /WX /c "$native/scene30.cpp" "$owners/src/ownership.cpp"
        if($LASTEXITCODE){throw 'Observer compilation failed'}
        & lib.exe /nologo scene30.obj ownership.obj /OUT:K5Scene30.lib
        if($LASTEXITCODE){throw 'Observer archive failed'}
        Copy-Item -LiteralPath "$native/K5Control20.scar","$native/K5Points23.scar","$native/../src/K5Brood.scar","$native/test_world20.lua","$native/test_points23.lua" -Destination $lab
        & cl.exe @opt /WX /DK5_WITH_LUA "$native/test_scene30.cpp" scene30.obj ownership.obj lua51.lib ws2_32.lib /Fe:scene30.exe
        if($LASTEXITCODE){throw 'Diagnostic build failed'}
        $options=@()
        if($Mutations){$options+=@('--mutations',$owners)}
        if($Render){
            & cl.exe @opt /WX "$native/raster30.cpp" gdiplus.lib ole32.lib /Fe:raster30.exe
            if($LASTEXITCODE){throw 'Private rasterizer build failed'}
            $options+=@('--render',"$lab/raster30.exe")
        }
        & python -B "$native/test_scene30.py" "$lab/scene30.exe" "$game" "$data" "$mods" @options
        if($LASTEXITCODE){throw 'Observer validation failed'}
    } finally {
        Pop-Location
    }
}
