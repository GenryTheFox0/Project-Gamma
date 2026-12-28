@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "compiler=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
set "target=Gamma Studio Community.exe"
if exist "%target%" (
  echo Keep your existing copy. Move it out of this folder before building again.
  if "%~1"=="" pause
  exit /b 2
)
if not exist "%compiler%" (
  echo Install Microsoft .NET Framework 4.8 for Windows x64.
  if "%~1"=="" pause
  exit /b 3
)
"%compiler%" /nologo /optimize+ /target:winexe /platform:x64 /codepage:65001 /r:System.Drawing.dll /r:System.Windows.Forms.dll /r:System.Web.Extensions.dll /r:System.Core.dll "/resource:..\Assets\GS06Exo2BlackItalic.ttf,Display" "/out:%target%" Library.cs Studio.cs
if errorlevel 1 (
  echo Build failed. Extract the whole project ZIP, including Assets.
  if "%~1"=="" pause
  exit /b 4
)
echo Built "%target%". Copy it next to Project GAMMA.exe, then open it directly.
if "%~1"=="" pause
exit /b 0
