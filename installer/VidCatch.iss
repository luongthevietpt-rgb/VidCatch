; VidCatch installer (Inno Setup 6+). Duoc goi tu make-setup.bat.
#define AppName "VidCatch"
#ifndef AppVersion
  #define AppVersion "1.2.0"
#endif
#ifndef Root
  #define Root ".."
#endif
#ifndef SrcExe
  #define SrcExe Root + "\dist\VidCatch.exe"
#endif
#ifndef ToolsDir
  #define ToolsDir Root + "\tools"
#endif
#ifndef OutDir
  #define OutDir Root + "\dist"
#endif

[Setup]
AppId={{8F3A2C1E-5B7D-4E9A-9C2F-1A2B3C4D5E6F}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=VidCatch
DefaultDirName={localappdata}\Programs\VidCatch
DefaultGroupName=VidCatch
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
OutputDir={#OutDir}
OutputBaseFilename=VidCatch-Setup-{#AppVersion}
SetupIconFile={#Root}\app\assets\icon.ico
UninstallDisplayIcon={app}\VidCatch.exe
UninstallDisplayName=VidCatch - Tải video
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Tạo biểu tượng VidCatch trên Desktop"
Name: "autostart"; Description: "Khởi động cùng Windows (để nút tải trên trình duyệt luôn hoạt động)"

[Files]
Source: "{#SrcExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#ToolsDir}\yt-dlp.exe"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#ToolsDir}\ffmpeg.exe"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#ToolsDir}\ffprobe.exe"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#Root}\extension\*"; DestDir: "{app}\extension"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Root}\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\VidCatch"; Filename: "{app}\VidCatch.exe"
Name: "{autoprograms}\VidCatch - Tiện ích trình duyệt"; Filename: "{app}\extension"
Name: "{autodesktop}\VidCatch"; Filename: "{app}\VidCatch.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "VidCatch"; ValueData: """{app}\VidCatch.exe"" --minimized"; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\VidCatch.exe"; Description: "Mở VidCatch ngay"; Flags: nowait postinstall skipifsilent
Filename: "{app}\extension"; Description: "Mở thư mục tiện ích (để cài nút tải vào Chrome / Cốc Cốc)"; Flags: shellexec nowait postinstall skipifsilent
; Khi cập nhật tự động (chạy im lặng) -> mở lại VidCatch sau khi cài xong
Filename: "{app}\VidCatch.exe"; Flags: nowait runasoriginaluser; Check: WizardSilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM VidCatch.exe"; Flags: runhidden; RunOnceId: "KillVidCatch"
