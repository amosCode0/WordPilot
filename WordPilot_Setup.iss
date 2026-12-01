#define MyAppName "WordPilot"
#define MyAppVersion "3.0.0"
#define MyAppPublisher "WordPilot"
#define MyAppExeName "WordPilot.exe"

[Setup]
AppId={{B1E4D9A2-51C7-4F91-9A2B-7C8D4F1A2E90}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\WordPilot
DefaultGroupName=WordPilot
OutputDir=installer_output
OutputBaseFilename=WordPilot_Setup_3.0.0
SetupIconFile=assets\wordpilot.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: checked

[Files]
Source: "dist\WordPilot.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\WordPilot"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\WordPilot"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch WordPilot"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "{sys}\reg.exe"; Parameters: "delete HKCU\Software\Microsoft\Windows\CurrentVersion\Run /v WordPilot /f"; Flags: runhidden
