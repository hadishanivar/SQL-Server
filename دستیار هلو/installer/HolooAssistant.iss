; ============================================================
;  Holoo Assistant (دستیار هلو) — Inno Setup script
;  Build:  packaging\build_exe.bat  (auto-detects ISCC)
;          or  ISCC installer\HolooAssistant.iss
;  Per-user install (no admin/UAC required).
; ============================================================
#define MyAppName "Holoo Assistant"
#define MyAppNameFa "دستیار هلو"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Holoo SQL Toolkit"
#define MyAppExeName "HolooAssistant.exe"
#define MyBuildDir "..\dist\HolooAssistant"

[Setup]
AppId={{8F3C2A19-5B7E-4D6A-9C11-3E7A91D4C2B1}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\HolooAssistant
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=HolooAssistant-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; x64os = 64-bit Windows only (matches the amd64 build; Inno 7 deprecates plain "x64")
ArchitecturesInstallIn64BitMode=x64os
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} ({#MyAppNameFa})
SetupIconFile=app_icon.ico

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#MyBuildDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "ODBC-prerequisites.txt"; DestDir: "{app}"; Flags: ignoreversion isreadme

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
