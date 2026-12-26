param(
    [switch]$KauravaSamples,
    [string]$OwnershipRoot,
    [ValidateSet('available','tau16','tauold16','necron16','eldar16','dark16','chaos16','marines16','ork16')]
    [string[]]$ExtraRuns=@()
)
if($ExtraRuns.Count -and !$KauravaSamples){throw '-ExtraRuns requires -KauravaSamples'}
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
if(!$OwnershipRoot){$OwnershipRoot=Join-Path (Split-Path -Parent $root) 'coop-anything\tools\ownership'}
if(!(Test-Path -LiteralPath (Join-Path $OwnershipRoot 'src\ownership.cpp'))){throw 'Supply -OwnershipRoot for coop-anything/tools/ownership'}
$OwnershipRoot=(Resolve-Path -LiteralPath $OwnershipRoot).Path
$vswhere=Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs=& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if(!$vs){ throw 'No MSVC x64 found' }
Import-Module (Join-Path $vs 'Common7\Tools\Microsoft.VisualStudio.DevShell.dll')
Enter-VsDevShell -VsInstallPath $vs -SkipAutomaticLocation -DevCmdArguments '-arch=x64 -host_arch=x64' | Out-Null
$out=Join-Path $PSScriptRoot ('.native-check-'+[Guid]::NewGuid().ToString('N'))
[void][System.IO.Directory]::CreateDirectory($out)
Push-Location -LiteralPath $out
try {
    & cl.exe /nologo /std:c++17 /EHsc /W4 /utf-8 "/I$OwnershipRoot\include" "$PSScriptRoot\checks.cpp" "$OwnershipRoot\src\ownership.cpp" /Fe:checks.exe
    if($LASTEXITCODE){throw 'Compile failed'}
    $pairs=@()
    $saved=@{}
    if($KauravaSamples) {
        $pairs+='--samples'
        # Only controlled, offline runs. No user directories or profile lookup.
        $runs=Join-Path $root 'local\kaurava\film-engine\v15'
        $keys=@('clear','garrison152','spores152','captions','city152','hive152','morholt153','limits153','jala153','lowlands16','guard16','sisters16')
        $optional=@('tau16','necron16','eldar16','dark16','chaos16','marines16','ork16')
        foreach($key in $optional){
            $ready=($ExtraRuns -contains 'available') -and (Test-Path -LiteralPath (Join-Path $runs ($key+'-run.txt')) -PathType Leaf)
            if($ready -or ($ExtraRuns -contains $key)){ $keys+=$key }
        }
        # The older actor layout is a migration sample, not a second map.
        if($ExtraRuns -contains 'tauold16'){ $keys+='tauold16' }
        foreach($key in $keys){
            $pointer=Get-Item -LiteralPath (Join-Path $runs ($key+'-run.txt'))
            if($pointer.Attributes -band [System.IO.FileAttributes]::ReparsePoint){throw 'Redirected run marker'}
            $name=(Get-Content -LiteralPath $pointer.FullName -Raw -Encoding utf8).Trim()
            if($name -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]*$'){throw 'Invalid run name'}
            $run=Join-Path $runs $name
            $dir=Join-Path $run 'inspect'
            foreach($folder in $runs,$run,$dir){
                if((Get-Item -LiteralPath $folder).Attributes -band [System.IO.FileAttributes]::ReparsePoint){throw 'Redirected sample directory'}
            }
            $files=@(Get-ChildItem -LiteralPath $dir -File | Where-Object { $_.Name -match '^savegame\d+\.(cmp|sav)$' } | Sort-Object Name)
            if(!$files.Count){throw 'Missing run samples'}
            if($key -in 'guard16','sisters16','tauold16' -or $optional -contains $key){
                if(!($files.Extension -contains '.sav')){throw "Missing stronghold battle in $key"}
                Write-Output "Including stronghold run $key"
            }
            foreach($file in $files){
                if($file.Attributes -band [System.IO.FileAttributes]::ReparsePoint){throw 'Redirected sample'}
                $pairs+=@('KauravaNative',$file.FullName)
                $saved[$file.FullName]=(Get-FileHash -LiteralPath $file.FullName).Hash
            }
        }
    }
    try {
        & .\checks.exe @pairs
        if($LASTEXITCODE){throw 'Checks failed'}
    } finally {
        foreach($p in $saved.Keys){
            if($saved[$p] -ne (Get-FileHash -LiteralPath $p).Hash){throw 'Changed sample'}
        }
        if($KauravaSamples){Write-Output "Unchanged local samples verified: $($saved.Count)"}
    }
} finally {
    Pop-Location
    foreach($part in 'checks.exe','checks.obj','ownership.obj'){
        $artifact=Join-Path $out $part
        if(Test-Path -LiteralPath $artifact -PathType Leaf){ Remove-Item -LiteralPath $artifact -Force }
    }
    if(!(Get-ChildItem -LiteralPath $out -Force)){ Remove-Item -LiteralPath $out }
}
