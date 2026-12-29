[CmdletBinding()]
param([ValidateRange(1,8)][int]$Jobs=4,[string]$Game)
$ErrorActionPreference='Stop'
. "$PSScriptRoot/tools/DevEnv.ps1"
$root=& $gammaPython -B "$PSScriptRoot/native/gamma_workspace.py"
if($LASTEXITCODE -or !$root){throw 'Unable to select build workspace.'}
$missing=!(Test-Path -LiteralPath "$root/build/build.ninja") -or !(Test-Path -LiteralPath "$root/source/xexrecomp_port/generated/game/ppc_recomp.127.cpp") -or !(Test-Path -LiteralPath "$root/build/HulkXexNative.exe")
if($Game -or $missing){
    if(!$Game -and !(Test-Path -LiteralPath "$root/source/xexrecomp_port/assets/default.xex")){
        throw 'Missing build base. Run .\BuildPlayer.ps1 -Game X:\YourGame\default.xex first. See README.md.'
    }
    & "$PSScriptRoot/PrepareBuild.ps1" -Game $Game -Jobs $Jobs
}
Push-Location -LiteralPath $PSScriptRoot
$oldMap=$env:GAMMA_SDK_MAP
try {
    & $gammaPython -B tools/check_sources.py --workspace $root --build-inputs
    if($LASTEXITCODE){throw 'Missing build inputs. Run PrepareBuild.ps1 again to resume the base build.'}
    $env:GAMMA_SDK_MAP='1'
    & $gammaPython -B -u .\native\next\build_pc.py --dest .\Candidate --workers $Jobs --graphics --audio --memory --pointers --pool --formats --audio-formats --system --video --game-data --services --city --doors --chime --skyline --residency --fly --last --streets --city-cache --dx11 --vkpc --photo-backends --page-access --smooth --materials --frame-rate
    if($LASTEXITCODE){throw "Player failed ($LASTEXITCODE). Read the first error above."}
    & $gammaPython -B tools/build_addresses.py Candidate/Beta5.map --output Candidate/addresses.bin --replace
    if($LASTEXITCODE){throw 'Could not produce SDK address table.'}
    Get-FileHash -LiteralPath 'Candidate/GammaBeta4.exe','Candidate/addresses.bin' -Algorithm SHA256
} finally {
    $env:GAMMA_SDK_MAP=$oldMap
    Pop-Location
}
