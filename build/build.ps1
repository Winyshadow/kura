# Makes KURASetup.exe, here and on GitHub (.github/workflows/release.yml). Grown out of Loot Radar's.
#   1. PyInstaller packs K.U.R.A. and Python into <out>\dist\KURA (KURA.exe and _internal)
#   2. KURA.exe --check says if all parts are in there
#   3. Inno Setup makes one setup file of that folder: <out>\dist\KURASetup.exe
#
#   powershell -ExecutionPolicy Bypass -File build\build.ps1 -Python <python with the packages> -Out <folder>
#
# -Test makes KURASetup-test.exe: another name, another place and its own entry in Windows' list of
# programs, so trying it never touches the K.U.R.A. you use. -Version pretends to be another version.
param(
  [string]$Python = "$PSScriptRoot\.venv\Scripts\python.exe",
  [string]$Out = "$(Split-Path (Split-Path $PSScriptRoot -Parent) -Parent)\kura-build",
  [string]$Version = "",
  [switch]$Test
)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
if (-not $Version) { $Version = (Get-Content "$root\VERSION" -Raw).Trim() }
$work = "$Out\work"; $dist = "$Out\dist"
if (-not (Get-Command $Python -ErrorAction SilentlyContinue)) {
  throw "No Python to build with. Make it:  py -3.12 -m venv build\.venv   then  build\.venv\Scripts\python -m pip install -r app\requirements.txt -r build\requirements-build.txt"
}
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") |
  Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 isn't on this PC. Install it: winget install JRSoftware.InnoSetup" }
Write-Host "Building K.U.R.A. $Version in $Out"
New-Item -ItemType Directory -Force $work, $dist | Out-Null
$utf8 = New-Object Text.UTF8Encoding $false
[IO.File]::WriteAllText("$work\VERSION", $Version, $utf8)

# What Windows shows under Properties, Details. Only numbers count there: 0.9.0-part4.1 is 0.9.0.0
$numbers = (($Version -split "-")[0] -split "\.") + @("0", "0", "0", "0") | Select-Object -First 4
$tuple = $numbers -join ", "
[IO.File]::WriteAllText("$work\version_info.txt", @"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($tuple), prodvers=($tuple), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'solitary_samurai'),
      StringStruct('FileDescription', 'K.U.R.A.'),
      StringStruct('FileVersion', '$Version'),
      StringStruct('InternalName', 'KURA'),
      StringStruct('LegalCopyright', '(c) 2026 solitary_samurai. All rights reserved.'),
      StringStruct('OriginalFilename', 'KURA.exe'),
      StringStruct('ProductName', 'K.U.R.A.'),
      StringStruct('ProductVersion', '$Version')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"@, $utf8)

# The setup's pictures: the finished icon on K.U.R.A.'s black
[IO.File]::WriteAllText("$work\pictures.py", @"
import sys
from PIL import Image
icon = Image.open(sys.argv[1]).convert('RGBA')
def make(w, h, size, top, back, name):
    img = Image.new('RGB', (w, h), back)
    small = icon.resize((size, size), Image.LANCZOS)
    img.paste(small, ((w - size) // 2, top), small)
    img.save(sys.argv[2] + '/' + name)
for s in (1, 2):
    make(164 * s, 314 * s, 124 * s, 60 * s, (7, 7, 8), f'large-{s}.bmp')
    make(55 * s, 55 * s, 49 * s, 3 * s, (255, 255, 255), f'small-{s}.bmp')
"@, $utf8)
& $Python "$work\pictures.py" "$root\brand\icons\master\icon-1024-rounded.png" $work
if ($LASTEXITCODE) { throw "Making the setup's pictures failed" }

$env:KURA_WORK = $work
& $Python -m PyInstaller --noconfirm --clean --log-level WARN --distpath $dist --workpath "$work\pyinstaller" "$PSScriptRoot\kura.spec"
if ($LASTEXITCODE) { throw "PyInstaller failed ($LASTEXITCODE)" }

# What others made, with their licences, next to KURA.exe
& $Python "$PSScriptRoot\licences.py" "$dist\KURA\Open source licences.txt"
if ($LASTEXITCODE) { throw "The list of licences isn't complete, see above" }

$before = $env:KURA_HOME
$env:KURA_HOME = "$work\check"
Remove-Item "$work\check" -Recurse -Force -ErrorAction SilentlyContinue
$check = Start-Process "$dist\KURA\KURA.exe" "--check" -Wait -PassThru
$env:KURA_HOME = $before
Get-Content "$work\check\kura.log" -ErrorAction SilentlyContinue | Write-Host
if ($check.ExitCode) { throw "KURA.exe misses something, see above" }

$name = if ($Test) { "KURASetup-test" } else { "KURASetup" }
[string[]]$more = if ($Test) { "/DTest" } else { }
& $iscc "/Q" "/DAppVersion=$Version" "/DFileVersion=$($numbers -join '.')" "/DDistDir=$dist" "/DWorkDir=$work" "/O$dist" "/F$name" @more "$PSScriptRoot\installer.iss"
if ($LASTEXITCODE) { throw "Inno Setup failed ($LASTEXITCODE)" }
$setup = Get-Item "$dist\$name.exe"
Write-Host ("Done: {0} ({1:N1} MB)" -f $setup.FullName, ($setup.Length / 1MB))
