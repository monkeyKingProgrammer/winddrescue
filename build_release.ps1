$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

if (Test-Path .\.vendor) { Remove-Item .\.vendor -Recurse -Force }
New-Item -ItemType Directory -Force .\.vendor | Out-Null

python -m pip install --target .\.vendor -r .\requirements.txt
python -m pip install pyinstaller

if (Test-Path .\build) { Remove-Item .\build -Recurse -Force }
if (Test-Path .\dist) { Remove-Item .\dist -Recurse -Force }

python -m PyInstaller --noconfirm --clean --onefile --windowed --name winddrescue-ui --paths .\.vendor --collect-all tkinterdnd2 .\winddrescue_ui.py
python -m PyInstaller --noconfirm --clean --onefile --name winddrescue .\winddrescue.py

New-Item -ItemType Directory -Force .\release\portable | Out-Null
New-Item -ItemType Directory -Force .\release\installer_payload | Out-Null

Copy-Item .\dist\winddrescue-ui.exe .\release\portable\winddrescue-ui.exe -Force
Copy-Item .\dist\winddrescue.exe .\release\portable\winddrescue.exe -Force
Copy-Item .\README.md .\release\portable\README.md -Force

Copy-Item .\dist\winddrescue-ui.exe .\release\installer_payload\winddrescue-ui.exe -Force
Copy-Item .\dist\winddrescue.exe .\release\installer_payload\winddrescue.exe -Force
Copy-Item .\README.md .\release\installer_payload\README.md -Force

$sedPath = Join-Path $root "release\winddrescue-installer.sed"
@"
[Version]
Class=IEXPRESS
SEDVersion=3

[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=1
HideExtractAnimation=0
UseLongFileName=1
InsideCompressed=0
CAB_FixedSize=0
CAB_ResvCodeSigning=0
RebootMode=N
InstallPrompt=
DisplayLicense=
FinishMessage=winddrescue has been installed.
TargetName=$root\release\winddrescue-installer.exe
FriendlyName=winddrescue Installer
AppLaunched=install.bat
PostInstallCmd=<None>
AdminQuietInstCmd=
UserQuietInstCmd=
SourceFiles=SourceFiles

[Strings]
FILE0="winddrescue-ui.exe"
FILE1="winddrescue.exe"
FILE2="README.md"
FILE3="install.bat"

[SourceFiles]
SourceFiles0=$root\release\installer_payload\

[SourceFiles0]
%FILE0%=
%FILE1%=
%FILE2%=
%FILE3%=
"@ | Set-Content -LiteralPath $sedPath -Encoding ASCII

if (Test-Path .\release\winddrescue-portable.zip) {
    Remove-Item .\release\winddrescue-portable.zip -Force
}
Compress-Archive -Path .\release\portable\* -DestinationPath .\release\winddrescue-portable.zip -Force

iexpress /N $sedPath

Write-Host "Portable ZIP: .\release\winddrescue-portable.zip"
Write-Host "Installer EXE: .\release\winddrescue-installer.exe"
