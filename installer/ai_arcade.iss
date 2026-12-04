; AI Arcade for players: the Windows installer (Inno Setup 6).
; Built by scripts/build_player.py (or: python scripts/build_player.py --installer-only), which passes:
;   /DSourceDir=<the finished bundle folder>  /DOutputDir=<where Setup.exe goes>  /DAppVersion=<x.y.z>
; The bundle has already passed build_player.audit(): no .env, databases, keys or player settings.
;
; Per-user install (no administrator prompt) into %LOCALAPPDATA%\Programs\AI Arcade, a Start-menu entry, an
; optional desktop shortcut, and an uninstaller in Settings > Apps. The player's accounts, scores and settings
; live in %LOCALAPPDATA%\AIArcade, outside the install folder, so updating or uninstalling keeps them.

#ifndef SourceDir
  #error Pass /DSourceDir=<bundle folder> (build_player.py does this)
#endif
#ifndef OutputDir
  #define OutputDir "."
#endif
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

#define AppName "AI Arcade"
#define Launcher "app\launcher\player_launcher.py"
#define WindowPython "runtime\python\pythonw.exe"
#define AppIcon "app\launcher\arcade.ico"

[Setup]
AppId={{6F1B7C2E-4A9D-4E3B-9C51-AC7DE0A1F3B2}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppName}
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=AI-Arcade-Setup-{#AppVersion}
SetupIconFile={#SourceDir}\{#AppIcon}
UninstallDisplayIcon={app}\{#AppIcon}
UninstallDisplayName={#AppName}
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Put an AI Arcade shortcut on the desktop"; GroupDescription: "Shortcuts:"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#WindowPython}"; Parameters: """{app}\{#Launcher}"""; WorkingDir: "{app}"; IconFilename: "{app}\{#AppIcon}"; Comment: "Three AI games"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#WindowPython}"; Parameters: """{app}\{#Launcher}"""; WorkingDir: "{app}"; IconFilename: "{app}\{#AppIcon}"; Comment: "Three AI games"; Tasks: desktopicon

[Run]
Filename: "{app}\{#WindowPython}"; Parameters: """{app}\{#Launcher}"""; WorkingDir: "{app}"; Description: "Start AI Arcade now"; Flags: postinstall nowait skipifsilent

[UninstallRun]
; Stop the arcade if it is still running, but only processes started from this install folder.
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -NonInteractive -Command ""Get-Process | Where-Object {{ $_.Path -like '{app}\*' } | Stop-Process -Force"""; Flags: runhidden waituntilterminated; RunOnceId: "StopArcade"

[UninstallDelete]
; Python writes __pycache__ folders inside the install folder at run time.
Type: filesandordirs; Name: "{app}"
