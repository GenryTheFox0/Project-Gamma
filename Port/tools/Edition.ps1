# Choose the disc edition for this build. Dot-source, then call Select-GammaEdition.
$gammaDiscs=@{
    '346A73690303F6633BFDAF9850E78793FE07CDBFB8F849B89FBEE320630B11F0'='usa'
    'EDE8B62B5D4D0357ACE2E08CAF06A6BD702783D1A9B036BBF405124BD84F3351'='europe'
}
function Select-GammaEdition([string]$Edition,[string]$Game){
    $found=$null
    if($Game){
        $xex=(Resolve-Path -LiteralPath $Game).Path
        if(Test-Path -LiteralPath $xex -PathType Container){$xex=Join-Path $xex 'default.xex'}
        if(!(Test-Path -LiteralPath $xex -PathType Leaf)){throw "No default.xex at $xex"}
        $found=$gammaDiscs[(Get-FileHash -LiteralPath $xex -Algorithm SHA256).Hash]
        if(!$found){throw 'This default.xex is not from a supported disc. Use the original file of the USA GameStop or the Europe release.'}
        if($Edition -and $Edition -ne $found){throw "This default.xex is from the $found disc, not $Edition."}
    }
    if($found){$Edition=$found}
    if(!$Edition){$Edition=$env:GAMMA_EDITION}
    if(!$Edition){
        # Without a disc, continue the only prepared build.
        $port=Split-Path $PSScriptRoot
        $Edition=if((Test-Path -LiteralPath "$port\out-eu\build") -and !(Test-Path -LiteralPath "$port\out\build")){'europe'}else{'usa'}
    }
    $env:GAMMA_EDITION=$Edition.ToLowerInvariant()
    Write-Host "Edition  $env:GAMMA_EDITION"
}
