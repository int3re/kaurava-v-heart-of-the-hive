# Run the four offline native suites under one workspace19 lock.
param(
    [Parameter(Mandatory=$true)][string]$SdkRoot,
    [Parameter(Mandatory=$true)][string]$OwnershipRoot,
    [Parameter(Mandatory=$true)][string]$LuaSource,
    [Parameter(Mandatory=$true)][string]$GameDirectory,
    [Parameter(Mandatory=$true)][string]$StagedData,
    [Parameter(Mandatory=$true)][string]$DependencyMods,
    [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-f]{64}$')][string]$Build,
    [ValidateRange(1,1000)][int]$Rounds=50,
    [string]$Output,
    [string]$Corpus,
    [string]$Recorded,
    [string]$MapDirectory,
    [string]$Ruffle,
    [string]$Checkpoint,
    [string]$Army,
    [string]$Battle,
    [string]$Province,
    [ValidateSet('Attacking','AttackingConquered','Defending')][string]$Role,
    [switch]$Render,
    [switch]$Mutations
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'lab19.ps1')
if (!$MapDirectory) { $MapDirectory = Join-Path $StagedData 'scenarios/sp' }
if ($Render -and !(Test-Path -LiteralPath (Join-Path $PSScriptRoot 'raster30.cpp') -PathType Leaf)) {
    throw 'Optional scene rendering needs raster30.cpp'
}
$protected=@()
foreach ($src in @($SdkRoot,$OwnershipRoot,$LuaSource,$GameDirectory,$StagedData,$DependencyMods,
                    $Corpus,$Recorded,$MapDirectory,$Ruffle,$Checkpoint,$Battle)) {
    if ($src) { $protected+=(Resolve-Path -LiteralPath $src).Path }
}
$common=@{
    SdkRoot=$SdkRoot; OwnershipRoot=$OwnershipRoot; LuaSource=$LuaSource
    GameDirectory=$GameDirectory; StagedData=$StagedData
}
$kronus=@{OwnershipRoot=$OwnershipRoot; GameDirectory=$GameDirectory; Faults=$Mutations}
foreach ($key in 'Checkpoint','Army','Battle','Province','Role') {
    if ($PSBoundParameters.ContainsKey($key)) { $kronus[$key]=$PSBoundParameters[$key] }
}
$K5NativeGroup19 = Open-K5Native19 -Name 'all' -Output $Output -Protected $protected
$passed = $false
try {
    & "$PSScriptRoot/check-network19.ps1" @common -Rounds $Rounds -Build $Build -Corpus $Corpus -Recorded $Recorded -MapDirectory $MapDirectory -Mutations:$Mutations
    & "$PSScriptRoot/check-menu28.ps1" @common -Corpus $Corpus -Ruffle $Ruffle -Faults:$Mutations
    & "$PSScriptRoot/check-kronus29.ps1" @kronus
    & "$PSScriptRoot/check-scene30.ps1" @common -DependencyMods $DependencyMods -Render:$Render -Mutations:$Mutations
    $passed=$true
} finally {
    Close-K5Native19 $K5NativeGroup19 -Publish:$passed
}
