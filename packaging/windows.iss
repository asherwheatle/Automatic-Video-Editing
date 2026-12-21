; Windows installer. Build the program folder first (see packaging/README.md), then:
;   iscc /DVersion=0.4.0 packaging\windows.iss
; The result is dist\SermonEditor-Setup-<version>.exe.

#ifndef Version
  #define Version "0.0.0"
#endif

[Setup]
AppId={{C261BE30-AD34-4AF2-AFC9-F8E2AEA560A3}
AppName=Sermon Editor
AppVersion={#Version}
AppPublisher=Sermon Editor
DefaultDirName={localappdata}\Programs\Sermon Editor
DefaultGroupName=Sermon Editor
DisableProgramGroupPage=yes
; Install for this user only. Administrator permission is not necessary.
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=SermonEditor-Setup-{#Version}
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\Sermon Editor.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=force

[Tasks]
Name: "desktopicon"; Description: "Make a shortcut on the desktop"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\Sermon Editor\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Sermon Editor"; Filename: "{app}\Sermon Editor.exe"
Name: "{autodesktop}\Sermon Editor"; Filename: "{app}\Sermon Editor.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Sermon Editor.exe"; Description: "Start Sermon Editor"; Flags: nowait postinstall skipifsilent

[Code]
// The data folder has the downloaded speech model, the projects and the settings.
// The recordings and the exported videos are in other folders. The uninstaller never deletes them.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Data: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    Data := ExpandConstant('{localappdata}\Sermon Editor');
    if DirExists(Data) and not UninstallSilent then
      if MsgBox('Also delete the downloaded speech model, your projects and your settings?' + #13#10 + #13#10 +
                'Your recordings and exported videos are not deleted.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(Data, True, True, True);
  end;
end;
