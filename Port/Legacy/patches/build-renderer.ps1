# Project Gamma. Build local modules with the existing Windows toolchain.
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Resolve-Path "$PSScriptRoot\..\..")
if(!(Get-Command fxc.exe -ErrorAction SilentlyContinue)){
    $fxc=Get-ChildItem 'C:\Program Files (x86)\Windows Kits\10\bin\*\x64\fxc.exe' | Sort-Object FullName -Descending | Select-Object -First 1
    if(!$fxc){throw 'Windows SDK fxc.exe required'}
    $env:PATH="$($fxc.DirectoryName);$env:PATH"
}
$s='TRG/Dev/sdk-src/src/ui/d3d12'
fxc.exe /nologo /T ps_5_1 /E main /O3 /Vn genry_hulk_1080_ps /Fh "$s/genry_hulk_1080_ps.h" "$s/genry_hulk_1080.hlsl"
if($LASTEXITCODE){exit $LASTEXITCODE}
fxc.exe /nologo /T ps_5_1 /E main /O3 /DGENRY_DITHER=1 /Vn genry_hulk_1080_dither_ps /Fh "$s/genry_hulk_1080_dither_ps.h" "$s/genry_hulk_1080.hlsl"
if($LASTEXITCODE){exit $LASTEXITCODE}
$s='TRG/Dev/sdk-src/src/graphics/d3d12'
fxc.exe /nologo /T cs_5_1 /E main /O3 /Vn gamma_upscale_effects_cs /Fh "$s/gamma_upscale_effects_cs.h" "$s/gamma_upscale_effects.hlsl"
if($LASTEXITCODE){exit $LASTEXITCODE}
cmake --build TRG/Dev/sdk-src/out/build/win-amd64 --config Release --target rexgpu-xenos --parallel 5
if($LASTEXITCODE){exit $LASTEXITCODE}
Get-FileHash 'TRG/Dev/sdk-src/out/win-amd64/Release/rexruntime.dll','TRG/Dev/sdk-src/out/win-amd64/Release/rexgpu-xenos.dll' |Format-List
