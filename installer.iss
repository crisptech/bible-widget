; Bible Widget's installer, built by build.py with Inno Setup (6 and 7 both work). For one user, without admin rights:
; the program goes in %LOCALAPPDATA%\Programs\Bible Widget and your settings, favorites and history in
; %LOCALAPPDATA%\Bible Widget, which uninstalling keeps unless you say otherwise.
; Silent install: BibleWidget-<version>-setup.exe /VERYSILENT

#ifndef AppName
  #define AppName "Bible Widget"
#endif
#ifndef Output
  #define Output "BibleWidget-" + Version + "-setup"
#endif
#define Repo "https://github.com/crisptech/bible-widget"

[Setup]
AppId={{{#AppGuid}}
AppName={#AppName}
AppVersion={#Version}
AppVerName={#AppName}
AppPublisher=Crisp Tech
AppPublisherURL={#Repo}
AppSupportURL={#Repo}/issues
AppUpdatesURL={#Repo}/releases
VersionInfoVersion={#Version}
DefaultDirName={localappdata}\Programs\{#AppName}
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
; The app itself closes the running widget (see StepOfApp below)
CloseApplications=no
OutputDir=dist
OutputBaseFilename={#Output}
SetupIconFile=build\assets\BibleWidget.ico
UninstallDisplayIcon={app}\BibleWidget.exe
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes

[Files]
Source: "dist\BibleWidget\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "build\assets\installed.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\BibleWidget.exe"; WorkingDir: "{app}"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[UninstallDelete]
; Files that updates from inside the app added. Never the whole folder: it may hold files of yours.
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\update.log"
; Recordings downloaded for Listen can take gigabytes and can be had again: they go also when your settings stay
Type: filesandordirs; Name: "{localappdata}\{#AppName}\recordings"
Type: dirifempty; Name: "{app}"

[Run]
Filename: "{app}\BibleWidget.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\BibleWidget.exe"; Flags: nowait; Check: RestartAfterSilentUpdate

[Code]
var
  WasRunning: Boolean;

{ Asks the installed app to close its running widget and take out the files it shipped }
function StepOfApp(const Step: String): Integer;
begin
  Result := 0;
  if FileExists(ExpandConstant('{app}\BibleWidget.exe')) then
    if not Exec(ExpandConstant('{app}\BibleWidget.exe'), '--installer ' + Step, '', SW_HIDE,
                ewWaitUntilTerminated, Result) then
      Result := 0;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Code := StepOfApp('update');
  WasRunning := Code = 10;
  if Code = 11 then
    Result := 'Bible Widget is still running. Exit it from its tray icon, then try again.'
  else
    Result := '';
end;

function RestartAfterSilentUpdate: Boolean;
begin
  Result := WizardSilent and WasRunning;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Data: String;
begin
  if CurUninstallStep = usUninstall then
    StepOfApp('uninstall');
  Data := ExpandConstant('{localappdata}\Bible Widget');
  { A silent uninstall answers No: your files stay }
  if (CurUninstallStep = usPostUninstall) and DirExists(Data) then
    if SuppressibleMsgBox('Also delete your settings, favorites, notes, reading plans, verses to learn and history?' + #13#10#13#10 + Data,
                          mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
    begin
      DelTree(Data, True, True, True);
      { The second copy of these favorites, notes, plans and verses (paths.py), not those of an unzipped copy of the app }
      DelTree(ExpandConstant('{userappdata}\Bible Widget\Favorites\installed.json*'), False, True, False);
      DelTree(ExpandConstant('{userappdata}\Bible Widget\Notes\installed.json*'), False, True, False);
      DelTree(ExpandConstant('{userappdata}\Bible Widget\Plans\installed.json*'), False, True, False);
      DelTree(ExpandConstant('{userappdata}\Bible Widget\Learn\installed.json*'), False, True, False);
      RemoveDir(ExpandConstant('{userappdata}\Bible Widget\Favorites'));
      RemoveDir(ExpandConstant('{userappdata}\Bible Widget\Notes'));
      RemoveDir(ExpandConstant('{userappdata}\Bible Widget\Plans'));
      RemoveDir(ExpandConstant('{userappdata}\Bible Widget\Learn'));
      RemoveDir(ExpandConstant('{userappdata}\Bible Widget'));
    end;
end;
