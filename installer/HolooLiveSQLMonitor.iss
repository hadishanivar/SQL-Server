; ============================================================
;  Holoo Live SQL Monitor — Inno Setup script
;  Build:  build_exe.bat  (auto-detects ISCC)  or  ISCC installer\HolooLiveSQLMonitor.iss
;  Per-user install (no admin/UAC required), shortcuts on
;  Start Menu + Desktop, optional launch after install.
; ============================================================
#define MyAppName "Holoo Live SQL Monitor"
#define MyAppNameFa "دیتابیس‌نگار هلو"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Holoo SQL Toolkit"
#define MyAppExeName "HolooLiveSQLMonitor.exe"
#define MyBuildDir "..\dist\HolooLiveSQLMonitor"

[Setup]
AppId={{8F3C2A19-5B7E-4D6A-9C11-3E7A91D4C2B0}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\HolooLiveSQLMonitor
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=HolooLiveSQLMonitor-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64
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
