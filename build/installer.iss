; Inno Setup's recipe for KURASetup.exe. Not by hand: build.ps1 runs it. Grown out of Loot Radar's.
;
; For the current Windows user only, without the administrator question. The program goes to
; %LOCALAPPDATA%\Programs\KURA; everything personal is in %LOCALAPPDATA%\KURA, which an update never
; touches. Uninstalling asks before it deletes that. The folders are called KURA because Windows
; drops a dot at the end of a folder's name.
;
; What K.U.R.A. itself runs for an update:  KURASetup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LAUNCH=1

#ifdef Test
  #define Name "K.U.R.A. test"
  #define Folder "KURA test"
  #define RegKey "Software\solitary_samurai\KURA test"
  #define Id "{{6B0E6D0C-52C1-4B0B-9C57-0F3F5C1B7A11}"
#else
  #define Name "K.U.R.A."
  #define Folder "KURA"
  #define RegKey "Software\solitary_samurai\KURA"
  #define Id "{{C3D0A9F4-7E52-4F18-8E0B-2A6B94D15E7C}"
#endif

[Setup]
AppId={#Id}
AppName={#Name}
AppVersion={#AppVersion}
AppVerName={#Name} {#AppVersion}
AppPublisher=solitary_samurai
AppPublisherURL=https://github.com/Winyshadow/kura
AppCopyright=(c) 2026 solitary_samurai. All rights reserved.
VersionInfoVersion={#FileVersion}
VersionInfoDescription=K.U.R.A. setup
PrivilegesRequired=lowest
DefaultDirName={autopf}\{#Folder}
DisableProgramGroupPage=yes
DisableWelcomePage=no
DisableDirPage=auto
LicenseFile=..\LICENSE
SetupIconFile=..\brand\icons\windows\kura.ico
UninstallDisplayIcon={app}\KURA.exe
UninstallDisplayName={#Name}
WizardStyle=modern
WizardImageFile={#WorkDir}\large-1.bmp,{#WorkDir}\large-2.bmp
WizardSmallImageFile={#WorkDir}\small-1.bmp,{#WorkDir}\small-2.bmp
Compression=lzma2/max
SolidCompression=yes
CloseApplications=no
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Put a K.U.R.A. shortcut on the desktop"; Check: not WizardSilent

[InstallDelete]
; an update replaces the whole program: nothing of the old version stays behind
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#DistDir}\KURA\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\{#Folder}"; Filename: "{app}\KURA.exe"; Comment: "Keeper of Untold Realms & Adventures"
Name: "{autodesktop}\{#Folder}"; Filename: "{app}\KURA.exe"; Comment: "Keeper of Untold Realms & Adventures"; Tasks: desktopicon

[Registry]
; Where Loot Radar finds K.U.R.A. (app/sister.py). Not when a copy with START.bat is noted there: the
; first start needs that to bring its data over, and then writes this itself.
Root: HKCU; Subkey: "{#RegKey}"; ValueType: string; ValueName: "Open"; ValueData: "{app}\KURA.exe"; Check: MaySayWhere

[Run]
Filename: "{app}\KURA.exe"; Description: "Open K.U.R.A. now"; Flags: nowait postinstall skipifsilent
Filename: "{app}\KURA.exe"; Flags: nowait; Check: OpenAfterUpdate

[Code]
const
  Key = '{#RegKey}';

function MaySayWhere: Boolean;
var
  Now: String;
begin
  Result := GetEnv('KURA_HOME') = '';
  if Result and RegQueryStringValue(HKCU, Key, 'Open', Now) then
    Result := CompareText(ExtractFileName(Now), 'START.bat') <> 0;
end;

function OpenAfterUpdate: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:LAUNCH|0}') = '1');
end;

{ It saves and quits by itself; only this very program, never a K.U.R.A. in another folder }
procedure QuitKura;
var
  Code: Integer;
begin
  if FileExists(ExpandConstant('{app}\KURA.exe')) then
    Exec(ExpandConstant('{app}\KURA.exe'), '--quit', '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  QuitKura;
  Result := '';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Data, Now: String;
begin
  if CurUninstallStep = usUninstall then
    QuitKura;
  if CurUninstallStep = usPostUninstall then
  begin
    if RegQueryStringValue(HKCU, Key, 'Open', Now) and (CompareText(Now, ExpandConstant('{app}\KURA.exe')) = 0) then
    begin
      RegDeleteValue(HKCU, Key, 'Open');
      RegDeleteKeyIfEmpty(HKCU, Key);
      RegDeleteKeyIfEmpty(HKCU, 'Software\solitary_samurai');
    end;
    Data := GetEnv('KURA_HOME');
    if Data = '' then
      Data := ExpandConstant('{localappdata}\{#Folder}');
    if DirExists(Data) and not UninstallSilent then
      if MsgBox('Also delete what K.U.R.A. saved: your favourites, collections, playtime, settings and sign-ins?' + #13#10#13#10 +
                'It is in ' + Data + #13#10#13#10 +
                'Choose No to keep it. If you install K.U.R.A. again, everything is still there. Your games are not touched either way.',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      begin
        Sleep(1500);
        DelTree(Data, True, True, True);
      end;
  end;
end;
