$ErrorActionPreference='Stop'
$loc=$PSScriptRoot
& "C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\Common7\Tools\Launch-VsDevShell.ps1" -Arch amd64 -HostArch amd64 -SkipAutomaticLocation
Set-Location -LiteralPath $loc
$env:PATH="C:\Program Files\LLVM\bin;C:\Program Files (x86)\Windows Kits\10\bin\10.0.22621.0\x64;"+$env:PATH
python -B -u .\native\next\build_pc.py --dest .\Candidate --workers 4 --graphics --audio --memory --pointers --pool --formats --audio-formats --system --video --game-data --services --city --doors --chime --skyline --residency --fly --last --streets --city-cache --dx11 --vkpc --photo-backends --page-access --smooth --materials --frame-rate
exit $LASTEXITCODE

