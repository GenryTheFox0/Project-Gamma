[CmdletBinding()]
param([ValidateRange(1,8)][int]$Jobs=4,[string]$Game,[ValidateSet('USA','Europe')][string]$Edition)
$ErrorActionPreference='Stop'
. "$PSScriptRoot/tools/DevEnv.ps1"
. "$PSScriptRoot/tools/Edition.ps1"
$previousEdition=$env:GAMMA_EDITION
$oldMap=$env:GAMMA_SDK_MAP
Push-Location -LiteralPath $PSScriptRoot
try {
Select-GammaEdition $Edition $Game
$out=if($env:GAMMA_EDITION -eq 'europe'){'Candidate-Europe'}else{'Candidate'}
$root=& $gammaPython -B "$PSScriptRoot/native/gamma_workspace.py"
if($LASTEXITCODE -or !$root){throw 'Unable to select build workspace.'}
$missing=!(Test-Path -LiteralPath "$root/build/build.ninja") -or !(Test-Path -LiteralPath "$root/source/xexrecomp_port/generated/game/ppc_recomp.127.cpp") -or !(Test-Path -LiteralPath "$root/build/HulkXexNative.exe")
$code=if($env:GAMMA_EDITION -eq 'europe'){'disc'}else{'source'}
if($Game -or $missing){
    if(!$Game -and !(Test-Path -LiteralPath "$root/$code/xexrecomp_port/assets/default.xex")){
        throw 'Missing build base. Run .\BuildPlayer.ps1 -Game X:\YourGame\default.xex first. See README.md.'
    }
    & "$PSScriptRoot/PrepareBuild.ps1" -Game $Game -Jobs $Jobs
}
    & $gammaPython -B tools/check_sources.py --workspace $root --build-inputs
    if($LASTEXITCODE){throw 'Missing build inputs. Run PrepareBuild.ps1 again to resume the base build.'}
    $env:GAMMA_SDK_MAP='1'
    & $gammaPython -B -u .\native\next\build_pc.py --dest ".\$out" --workers $Jobs --graphics --audio --memory --pointers --pool --formats --audio-formats --system --video --game-data --services --city --doors --chime --skyline --residency --fly --last --streets --city-cache --dx11 --vkpc --photo-backends --page-access --smooth --materials --frame-rate
    if($LASTEXITCODE){throw "Player failed ($LASTEXITCODE). Read the first error above."}
    & $gammaPython -B tools/build_addresses.py "$out/Beta5.map" --output "$out/addresses.bin" --replace
    if($LASTEXITCODE){throw 'Could not produce SDK address table.'}
    Get-FileHash -LiteralPath "$out/GammaBeta4.exe","$out/addresses.bin" -Algorithm SHA256
} finally {
    $env:GAMMA_SDK_MAP=$oldMap
    $env:GAMMA_EDITION=$previousEdition
    Pop-Location
}
