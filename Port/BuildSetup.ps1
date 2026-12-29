<#
Add the Europe player to a released Full Setup. The result installs from a USA GameStop or a Europe disc.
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
$player=Join-Path $candidate 'GammaBeta4.exe'
$table=Join-Path $candidate 'addresses.bin'
foreach($file in $player,$table){if(!(Test-Path -LiteralPath $file)){throw "Missing $file. Build the Europe player first."}}
New-Item -ItemType Directory -Force $work|Out-Null

# The released setup is a .NET assembly. Read its resources without loading it for execution.
$assembly=[Reflection.Assembly]::ReflectionOnlyLoad([IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $Release).Path))
$resources='Disc.manifest','Mark','Black','SemiBold','Package.zip','PrepareAssets.exe'
foreach($name in $resources){
    $stream=$assembly.GetManifestResourceStream($name)
    if(!$stream){throw "$Release is not a Project GAMMA V1 Full Setup. It has no $name."}
    $file=[IO.File]::Create((Join-Path $work $name))
    try{$stream.CopyTo($file)}finally{$file.Dispose();$stream.Dispose()}
}

function Read-Entry($Zip,[string]$Name){
    $entry=$Zip.GetEntry($Name)
    if(!$entry){throw "Missing $Name in the package."}
    $memory=New-Object IO.MemoryStream
    $stream=$entry.Open()
    try{$stream.CopyTo($memory)}finally{$stream.Dispose()}
    ,$memory.ToArray()
}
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

$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$arguments=@('/nologo','/target:winexe','/codepage:65001','/platform:x64','/optimize+',"/win32icon:$icon","/out:$Output")
foreach($name in 'System.Drawing','System.Windows.Forms','Microsoft.CSharp','System.IO.Compression','System.IO.Compression.FileSystem','System.Core','System.Web.Extensions'){
    $arguments+="/r:$name.dll"
}
foreach($name in $resources){$arguments+="/resource:$(Join-Path $work $name),$name"}
$arguments+="/resource:$europe,Player-Europe.zip"
$arguments+="/resource:$PSScriptRoot\native\out\PrepareAssets-Europe.exe,PrepareAssets-Europe.exe"
$arguments+="/resource:$PSScriptRoot\Setup\Disc-Europe.manifest,Disc-Europe.manifest"
foreach($name in 'Art','Setup','Disc','Options','PatchRU'){$arguments+=Join-Path $sources "$name.cs"}
& $compiler @arguments
if($LASTEXITCODE){throw 'The setup did not compile.'}
Get-FileHash -LiteralPath $Output -Algorithm SHA256
