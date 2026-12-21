; Inno Setup script for Anonimizator-Setup-<version>.exe. Run from the project folder:
;   iscc /DAppVersion=1.2.3 packaging\installer.iss
; Installs for the current user only: no administrator rights, so updates install
; silently. The app's data (model, window profile) is removed on uninstall.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{46F497E4-C554-42A2-B97F-42B10D264F56}
AppName=Anonimizator
AppVersion={#AppVersion}
AppVerName=Anonimizator {#AppVersion}
AppPublisher=Anonimizator
DefaultDirName={localappdata}\Programs\Anonimizator
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Anonimizator-Setup-{#AppVersion}
SetupIconFile=..\build\icon.ico
UninstallDisplayIcon={app}\Anonimizator.exe
UninstallDisplayName=Anonimizator
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "ro"; MessagesFile: "Romanian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Files of the previous version that the new one may no longer have.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\llama"
Type: filesandordirs; Name: "{app}\tesseract"

[Files]
Source: "..\dist\Anonimizator\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\build\llama\*"; DestDir: "{app}\llama"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\build\tesseract\*"; DestDir: "{app}\tesseract"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Anonimizator"; Filename: "{app}\Anonimizator.exe"
Name: "{autodesktop}\Anonimizator"; Filename: "{app}\Anonimizator.exe"; Tasks: desktopicon

[Run]
; Also after a silent update, so the app comes back by itself.
Filename: "{app}\Anonimizator.exe"; Description: "{cm:LaunchProgram,Anonimizator}"; Flags: nowait postinstall; Check: ShouldLaunch

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\Anonimizator"
Type: filesandordirs; Name: "{%USERPROFILE}\.anonimizator"

[Code]
// The build's own test installs with /NOLAUNCH=1, then starts the app itself.
function ShouldLaunch: Boolean;
begin
  Result := ExpandConstant('{param:NOLAUNCH|0}') <> '1';
end;
