<#
Add the Europe player and this tree's launcher and SDK to a released Full Setup. The result installs from a USA GameStop or a Europe disc.
Needs the Europe player from .\BuildPlayer.ps1 -Game <Europe default.xex>. The release is read as data and never started.

  .\BuildSetup.ps1 -Release .\Project-GAMMA-V1-Full-Setup-1.0.1.exe -Update .\Project-GAMMA-V1-Particles-1.0.2.zip
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Release,
    [string]$Update,
    [string]$Output
)
$ErrorActionPreference='Stop'
. "$PSScriptRoot\tools\DevEnv.ps1"
Add-Type -AssemblyName System.IO.Compression,System.IO.Compression.FileSystem
if(!$Output){$Output=Join-Path $PSScriptRoot 'Candidate-Europe\Project-GAMMA-Setup.exe'}
$candidate=Join-Path $PSScriptRoot 'Candidate-Europe'
$work=Join-Path $candidate 'setup'
$sources=Join-Path $PSScriptRoot 'Release-V1\Setup\Full'
$canvas=Join-Path $PSScriptRoot 'Studio\Canvas.cs'
$player=Join-Path $candidate 'GammaBeta4.exe'
$table=Join-Path $candidate 'addresses.bin'
foreach($file in $player,$table){if(!(Test-Path -LiteralPath $file)){throw "Missing $file. Build the Europe player first."}}
New-Item -ItemType Directory -Force $work|Out-Null

# The released setup is a .NET assembly. Read its resources without loading it for execution.
$assembly=[Reflection.Assembly]::ReflectionOnlyLoad([IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $Release).Path))
$resources='Mark','Black','SemiBold','Package.zip','PrepareAssets.exe'
function Export-Resource($Assembly,[string]$Name,[string]$From){
    $stream=$Assembly.GetManifestResourceStream($Name)
    if(!$stream){throw "$From has no $Name resource."}
    $file=[IO.File]::Create((Join-Path $work $Name))
    try{$stream.CopyTo($file)}finally{$file.Dispose();$stream.Dispose()}
}
foreach($name in $resources){Export-Resource $assembly $name $Release}

function Read-Entry($Zip,[string]$Name){
    $entry=$Zip.GetEntry($Name)
    if(!$entry){throw "Missing $Name in the package."}
    $memory=New-Object IO.MemoryStream
    $stream=$entry.Open()
    try{$stream.CopyTo($memory)}finally{$stream.Dispose()}
    ,$memory.ToArray()
}
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$package=[IO.Compression.ZipFile]::Open((Join-Path $work 'Package.zip'),'Update')
try{
    if($Update){
        $patch=[IO.Compression.ZipFile]::OpenRead((Resolve-Path -LiteralPath $Update).Path)
        try{
            foreach($entry in $patch.Entries){
                if(!$entry.Name){continue}
                $old=$package.GetEntry($entry.FullName)
                if($old){$old.Delete()}
                $target=$package.CreateEntry($entry.FullName,'Optimal').Open()
                $source=$entry.Open()
                try{$source.CopyTo($target)}finally{$source.Dispose();$target.Dispose()}
            }
        }finally{$patch.Dispose()}
    }
    $icon=Join-Path $work 'Gamma.ico'
    [IO.File]::WriteAllBytes($icon,(Read-Entry $package 'Gamma/Assets/Gamma.ico'))

    # The launcher art and fonts come from the released launcher. The code comes from this tree.
    $name='Project GAMMA.exe'
    $released=[Reflection.Assembly]::ReflectionOnlyLoad((Read-Entry $package $name))
    $launcher=Join-Path $work $name
    $wpf=Join-Path (Split-Path $compiler) 'WPF'
    $arguments=@('/nologo','/target:winexe','/codepage:65001','/platform:x64','/optimize+',"/win32icon:$icon","/out:$launcher")
    foreach($reference in 'System.IO.Compression.dll','System.Drawing.dll','System.Windows.Forms.dll','System.dll','System.Core.dll',"$wpf\PresentationCore.dll","$wpf\WindowsBase.dll"){
        $arguments+="/r:$reference"
    }
    foreach($resource in 'Hero','Fist','Sky','Brazil','Captions','GammaMark','Title','Body'){
        Export-Resource $released $resource $name
        $arguments+="/resource:$(Join-Path $work $resource),$resource"
    }
    foreach($source in 'Settings','Launcher','Window','Verify','Pages','Library','Soundtrack','HD','Layout'){
        $arguments+=Join-Path $PSScriptRoot "Release-V1\Setup\Launcher\$source.cs"
    }
    $arguments+=$canvas
    & $compiler @arguments
    if($LASTEXITCODE){throw 'The launcher did not compile.'}
    $files=@{$name=$launcher}
    foreach($file in Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'SDK') -File){$files["SDK/$($file.Name)"]=$file.FullName}
    foreach($path in $files.Keys){
        $old=$package.GetEntry($path)
        if($old){$old.Delete()}
        [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($package,$files[$path],$path)|Out-Null
    }
}finally{$package.Dispose()}

$europe=Join-Path $work 'Player-Europe.zip'
if(Test-Path -LiteralPath $europe){Remove-Item -LiteralPath $europe}
$zip=[IO.Compression.ZipFile]::Open($europe,'Create')
try{
    [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip,$player,'Gamma/Direct/GAMMA.exe')|Out-Null
    [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip,$table,'SDK/addresses.bin')|Out-Null
}finally{$zip.Dispose()}

$previousEdition=$env:GAMMA_EDITION
$env:GAMMA_EDITION='europe'
try{
    & $gammaPython -B "$PSScriptRoot\native\asset_tool.py"
    if($LASTEXITCODE){throw 'Could not build the Europe data importer.'}
}finally{$env:GAMMA_EDITION=$previousEdition}

$arguments=@('/nologo','/target:winexe','/codepage:65001','/platform:x64','/optimize+',"/win32icon:$icon","/out:$Output")
foreach($name in 'System.Drawing','System.Windows.Forms','Microsoft.CSharp','System.IO.Compression','System.IO.Compression.FileSystem','System.Core','System.Web.Extensions'){
    $arguments+="/r:$name.dll"
}
foreach($name in $resources){$arguments+="/resource:$(Join-Path $work $name),$name"}
$arguments+="/resource:$europe,Player-Europe.zip"
$arguments+="/resource:$PSScriptRoot\native\out\PrepareAssets-Europe.exe,PrepareAssets-Europe.exe"
foreach($name in 'Disc.manifest','Disc-Europe.manifest'){$arguments+="/resource:$(Join-Path $sources $name),$name"}
foreach($name in 'Art','Setup','Disc','Options','PatchRU'){$arguments+=Join-Path $sources "$name.cs"}
$arguments+=$canvas
& $compiler @arguments
if($LASTEXITCODE){throw 'The setup did not compile.'}
Get-FileHash -LiteralPath $Output -Algorithm SHA256
