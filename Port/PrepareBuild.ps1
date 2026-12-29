[CmdletBinding()]
param([string]$Game,[ValidateRange(1,64)][int]$Jobs=4,[switch]$ConfigureOnly)
$ErrorActionPreference='Stop'
. "$PSScriptRoot\tools\DevEnv.ps1"
$extra=@()
if($Game){$extra+=@('--game',(Resolve-Path -LiteralPath $Game).Path)}
if($ConfigureOnly){$extra+='--configure-only'}
& $gammaPython -B "$PSScriptRoot\tools\prepare_build.py" --jobs $Jobs @extra
if($LASTEXITCODE){throw "GAMMA preparation failed ($LASTEXITCODE). Read the first error above."}
