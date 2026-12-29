# Windows x64 only. Dot-source from PrepareBuild.ps1 or BuildPlayer.ps1.
$ErrorActionPreference='Stop'
if([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT){throw 'Use Windows x64.'}
$vswhere=Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Microsoft Visual Studio\Installer\vswhere.exe'
if(-not $env:VCToolsInstallDir -or $env:VSCMD_ARG_TGT_ARCH -ne 'x64'){
    if(!(Test-Path -LiteralPath $vswhere)){throw 'Install Visual Studio Build Tools with Desktop development with C++ and Windows SDK.'}
    $vs=& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if(!$vs){throw 'No Visual C++ x64 toolchain found.'}
    $shell=Join-Path $vs 'Common7\Tools\Launch-VsDevShell.ps1'
    & $shell -Arch amd64 -HostArch amd64 -SkipAutomaticLocation
}
$llvm=Join-Path $env:ProgramFiles 'LLVM\bin'
if($env:GAMMA_LLVM_BIN){$llvm=$env:GAMMA_LLVM_BIN}
if(Test-Path -LiteralPath (Join-Path $llvm 'clang++.exe')){$env:PATH=$llvm+';'+$env:PATH}
$gammaPython=$null
foreach($cmd in @('py.exe','python.exe','python3.exe')){
    $found=Get-Command $cmd -CommandType Application -ErrorAction SilentlyContinue|Select-Object -First 1
    if(!$found -or $found.Source -match '\\Microsoft\\WindowsApps\\'){continue}
    $flags=@()
    if($cmd -eq 'py.exe'){$flags=@('-3')}
    $path=& $found.Source @flags -c "import sys; print(sys.executable if sys.version_info >= (3,11) else '')"
    if($LASTEXITCODE -eq 0 -and $path -and (Test-Path -LiteralPath $path)){$gammaPython=$path;break}
}
if(!$gammaPython){throw 'Python 3.11 or newer is required for tomllib and hashlib.file_digest.'}
foreach($tool in 'git.exe','cmake.exe','ninja.exe','clang.exe','clang++.exe','lld-link.exe','rc.exe'){
    $found=Get-Command $tool -CommandType Application -ErrorAction SilentlyContinue|Select-Object -First 1
    if(!$found){throw "Missing $tool on PATH. See the Windows build guide."}
    Write-Host "$tool  $($found.Source)"
}
Write-Host "Python  $gammaPython"
