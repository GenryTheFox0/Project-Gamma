[CmdletBinding()]
param([string]$Game,[ValidateRange(1,64)][int]$Jobs=4,[switch]$ConfigureOnly,[ValidateSet('USA','Europe')][string]$Edition)
$ErrorActionPreference='Stop'
. "$PSScriptRoot\tools\DevEnv.ps1"
. "$PSScriptRoot\tools\Edition.ps1"
$previousEdition=$env:GAMMA_EDITION
try {
Select-GammaEdition $Edition $Game
$extra=@()
if($Game){$extra+=@('--game',(Resolve-Path -LiteralPath $Game).Path)}
if($ConfigureOnly){$extra+='--configure-only'}
& $gammaPython -B "$PSScriptRoot\tools\prepare_build.py" --jobs $Jobs @extra
if($LASTEXITCODE){throw "GAMMA preparation failed ($LASTEXITCODE). Read the first error above."}
} finally {$env:GAMMA_EDITION=$previousEdition}
