#define AppName "Worship Studio"
#define AppVersion "0.17.49"
; Keep AppId stable. Per-user preferences and libraries are outside {app},
; in the existing user home .worship-studio directory; never delete them.
[Setup]
AppId=WorshipStudio.Prototype
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Worship Studio
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\release
OutputBaseFilename=Worship-Studio-Setup-0.17.49-Windows-x64
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=..\assets\WorshipStudio.ico
WizardSmallImageFile=..\assets\wizard-small.bmp
WizardImageFile=..\assets\wizard-large.bmp
CloseApplications=yes
UninstallDisplayIcon={app}\Worship Studio.exe
[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"
[Tasks]
Name: "desktopicon"; Description: "Desktop-Verknüpfung erstellen"; Flags: unchecked
[Files]
Source: "..\dist\Worship Studio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{autoprograms}\Worship Studio"; Filename: "{app}\Worship Studio.exe"; IconFilename: "{app}\Worship Studio.exe"; AppUserModelID: "WorshipStudio.Prototype"
Name: "{autodesktop}\Worship Studio"; Filename: "{app}\Worship Studio.exe"; IconFilename: "{app}\Worship Studio.exe"; AppUserModelID: "WorshipStudio.Prototype"; Tasks: desktopicon
[Run]
Filename: "{app}\Worship Studio.exe"; Description: "Worship Studio starten"; Flags: nowait postinstall skipifsilent
