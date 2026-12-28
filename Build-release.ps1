param([Parameter(Mandatory=$true)][string]$Dev, [Parameter(Mandatory=$true)][string]$Runtime, [ValidateSet('USA','Europe')][string]$Edition='USA', [switch]$Sign)
$ErrorActionPreference='Stop'
$Dev=(Resolve-Path -LiteralPath $Dev).Path
$Runtime=(Resolve-Path -LiteralPath $Runtime).Path
Set-Location -LiteralPath $PSScriptRoot
if($Edition -eq 'Europe'){$manifest='Source\Disc-Europe.manifest';$setup='Project-Gamma-Europe-Setup.exe'}
else{$manifest='Source\Disc.manifest';$setup='Project-Gamma-Setup.exe'}
$define='/define:'+$Edition.ToUpperInvariant()
$pack=Join-Path $PSScriptRoot 'Work\Package'
$csc='C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe'
foreach($dir in @('Work','Work\Package\Gamma\Assets','Release')){New-Item -ItemType Directory -Force -Path $dir|Out-Null}
Get-ChildItem 'Assets' -File|Copy-Item -Destination "$pack\Gamma\Assets"
Copy-Item -LiteralPath 'Assets/GS06Exo2BlackItalic.ttf','Assets/GS06Exo2SemiBold.ttf' -Destination 'Work'
& $csc /nologo /target:exe /optimize+ /r:System.Drawing.dll /define:ART_BUILD /out:Work\MakeArt.exe '/resource:media\gamma.png,Mark' '/resource:Work\GS06Exo2BlackItalic.ttf,Black' '/resource:Work\GS06Exo2SemiBold.ttf,SemiBold' Source\Art.cs
if($LASTEXITCODE){exit $LASTEXITCODE}
& .\Work\MakeArt.exe media/cover.png "$pack\Gamma\Assets\Gamma.ico"
if($LASTEXITCODE){exit $LASTEXITCODE}
Copy-Item -LiteralPath 'media/gamma.png','media/factory.png','media/alley.png','media/emergence.png' -Destination "$pack\Gamma\Assets"
python Source/ReleaseHost.py $Dev $Edition
if($LASTEXITCODE){exit $LASTEXITCODE}
$fx=Split-Path -Parent $csc
& $csc /nologo /target:winexe /platform:x64 /codepage:65001 /optimize+ $define /r:System.Drawing.dll /r:System.Windows.Forms.dll /r:System.Web.Extensions.dll "/r:$fx\WPF\PresentationCore.dll" "/r:$fx\WPF\WindowsBase.dll" /r:System.Core.dll '/win32icon:Work\Package\Gamma\Assets\Gamma.ico' '/out:Work\Package\Project GAMMA.exe' '/resource:Source\PublicKey.xml,PublicKey.xml' Source\Gamma.cs Source\DrawDistance.cs Source\Console.cs Source\GammaMixer.cs Source\Updates.cs Source\Version.cs
if($LASTEXITCODE){exit $LASTEXITCODE}
Copy-Item -LiteralPath 'Source/Player.txt' -Destination "$pack\README.txt"
[IO.File]::WriteAllText("$pack\Gamma.version","0.1.2",[Text.Encoding]::ASCII)
python Source/Pack.py $Runtime
if($LASTEXITCODE){exit $LASTEXITCODE}
& $csc /nologo /target:winexe /codepage:65001 /platform:x64 /optimize+ $define /r:System.Drawing.dll /r:System.Windows.Forms.dll /r:Microsoft.CSharp.dll /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll /r:System.Core.dll "/resource:$manifest,Disc.manifest" '/resource:media\gamma.png,Mark' '/resource:Work\GS06Exo2BlackItalic.ttf,Black' '/resource:Work\GS06Exo2SemiBold.ttf,SemiBold' /resource:Work\Package.zip,Package.zip '/win32icon:Work\Package\Gamma\Assets\Gamma.ico' "/out:Release\$setup" Source\Art.cs Source\Setup.cs Source\Disc.cs Source\Music.cs Source\Version.cs
if($LASTEXITCODE){exit $LASTEXITCODE}
if($Sign){
    & $csc /nologo /target:exe /optimize+ $define /out:Work\Sign.exe Source\SignRelease.cs Source\Version.cs
    if($LASTEXITCODE){exit $LASTEXITCODE}
    & .\Work\Sign.exe "Release\$setup"
    if($LASTEXITCODE){exit $LASTEXITCODE}
}
Copy-Item -LiteralPath 'Source/Player.txt' -Destination 'Release/README.txt'
Get-FileHash "Release/$setup"|Format-List
