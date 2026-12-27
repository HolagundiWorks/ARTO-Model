# Makes the ARTO Model app from a build: everything a building modeller needs, and nothing for
# sculpting, animation or rendering.
#   .\Package-ArtoModel.ps1                      from the default build folder into .\..\ARTO-Model-App
param(
    [string]$Build = (Join-Path $PSScriptRoot '..\build_windows_OForm_x64_vc17_Release\bin\Release'),
    [string]$Out = (Join-Path $PSScriptRoot '..\ARTO-Model-App')
)
$ErrorActionPreference = 'Stop'
$Build = (Resolve-Path $Build).Path
if (-not (Test-Path (Join-Path $Build 'oform.exe'))) { throw "No oform.exe in $Build. Build first: make oform 2022b" }
if (Test-Path $Out) {
    # Only ever replace a folder this script made.
    if (-not (Test-Path (Join-Path $Out 'oform.exe'))) { throw "$Out exists and is not an ARTO Model app folder." }
    Remove-Item $Out -Recurse -Force
}
Copy-Item $Build $Out -Recurse

$unwanted = @(
    # Build leftovers, and a second copy of the program.
    '*.pdb', '*.lib', '*.exp', 'datatoc.exe', 'makesdna.exe', 'makesrna.exe', 'shader_tool.exe', 'blender.exe', 'blender-launcher.exe',
    # Rendering: shader language, denoising, film scene files and volumes.
    'blender.shared\usd_ms.dll', 'blender.shared\osl*.dll', 'blender.shared\OpenImageDenoise*.dll', 'blender.shared\openvdb.dll',
    # Animation: video and sound.
    'blender.shared\av*.dll', 'blender.shared\sw*.dll', 'blender.shared\postproc*.dll', 'blender.shared\sndfile.dll', 'blender.shared\OpenAL32.dll',
    'blender.shared\SDL3.dll',
    # Python packages for those, and for developing Blender.
    '*\python\lib\site-packages\Cython*', '*\python\lib\site-packages\pip*', '*\python\lib\site-packages\setuptools*',
    '*\python\lib\site-packages\mesonbuild*', '*\python\lib\site-packages\meson*', '*\python\lib\site-packages\docutils*',
    '*\python\lib\site-packages\MaterialX', '*\python\lib\site-packages\openvdb*', '*\python\lib\site-packages\pxr',
    '*\python\lib\site-packages\OpenImageIO', '*\python\lib\site-packages\oslquery*',
    # Python's tools for installing packages and reading its own manual.
    '*\python\lib\venv', '*\python\lib\ensurepip', '*\python\lib\pydoc_data',
    # Sculpt and paint brushes, hair and effect node groups, render look-alikes.
    '*\datafiles\assets\brushes', '*\datafiles\assets\nodes', '*\datafiles\studiolights\matcap', '*\datafiles\studiolights\world',
    # Translating Blender.
    '*\scripts\addons_core\ui_translate'
)
foreach ($pattern in $unwanted) {
    Get-ChildItem (Join-Path $Out $pattern) -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force
}
# The DWG reader, a small program of its own beside the app. It needs the .NET 10 SDK to build.
# $env:ACadSharpDir names a folder that already holds ACadSharp.dll, to build without NuGet.
$reader = @((Join-Path $PSScriptRoot 'tools\arto-dwg\arto-dwg.csproj'), '-c', 'Release', '-o', (Join-Path $Out 'dwg'), '--nologo', '-v', 'quiet')
if ($env:ACadSharpDir) { $reader += "-p:ACadSharpDir=$env:ACadSharpDir" }
dotnet publish @reader
if ($LASTEXITCODE) { throw 'The DWG reader did not build.' }
$size = (Get-ChildItem $Out -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
"ARTO Model app: {0:N0} MB in {1}" -f $size, (Resolve-Path $Out).Path
