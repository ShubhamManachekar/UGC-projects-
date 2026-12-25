; The installer for UGC studio, built by build.py with Inno Setup 6. It installs for one person,
; so it never asks for an administrator. Videos and keys live in a folder of their own, which
; neither an update nor an uninstall touches.
#ifndef Version
  #error Build this with build.py
#endif

[Setup]
AppId={{6F0B4B0E-7C55-4B0C-9D0B-2E8A6C1D7F43}
AppName=UGC studio
AppVersion={#Version}
AppVerName=UGC studio {#Version}
AppSupportURL=https://github.com/ShubhamManachekar/UGC-projects-
VersionInfoVersion={#Version}.0
DefaultDirName={autopf}\UGC studio
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
DisableProgramGroupPage=yes
DisableDirPage=no
DirExistsWarning=no
AppMutex=UGCStudioApp
SetupIconFile=ugc-studio.ico
UninstallDisplayIcon={app}\UGC studio.exe
UninstallDisplayName=UGC studio
OutputDir={#Out}
OutputBaseFilename=UGC-studio-{#Version}-setup
Compression=lzma2/max
LZMAUseSeparateProcess=yes
LZMANumBlockThreads=4
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: desktop; Description: "Put an icon on the desktop"

[InstallDelete]
; An update replaces these whole, so nothing from an older version stays behind.
Type: filesandordirs; Name: "{app}\app"; Check: IsUpdate
Type: filesandordirs; Name: "{app}\packages"; Check: IsUpdate
Type: filesandordirs; Name: "{app}\python"; Check: IsUpdate
Type: filesandordirs; Name: "{app}\tools"; Check: IsUpdate
Type: filesandordirs; Name: "{app}\licenses"; Check: IsUpdate

[Files]
Source: "{#Stage}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\UGC studio"; Filename: "{app}\UGC studio.exe"
Name: "{autodesktop}\UGC studio"; Filename: "{app}\UGC studio.exe"; Tasks: desktop

[Registry]
Root: HKCU; Subkey: "Software\UGC studio"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\UGC studio"; ValueType: string; ValueName: "Home"; ValueData: "{code:Home}"

[Run]
Filename: "{app}\UGC studio.exe"; Description: "Open UGC studio"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\packages"
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\tools"
Type: files; Name: "{localappdata}\UGC studio\log.txt"
Type: dirifempty; Name: "{localappdata}\UGC studio"

[Code]
const DRIVE_FIXED = 3;
var
  HomePage: TInputDirWizardPage;
  Found: String;
  Update: Boolean;

function GetDriveType(Root: String): Integer;
external 'GetDriveTypeW@kernel32.dll stdcall';

{ A copy of the project that already has videos, such as E:\ugc. }
function IsSetup(Dir: String): Boolean;
begin
  Result := FileExists(AddBackslash(Dir) + 'src\ugc\app\server.py') and DirExists(AddBackslash(Dir) + 'content');
end;

function FindSetup: String;
var
  Letter: Integer;
  Root: String;
begin
  Result := '';
  for Letter := Ord('C') to Ord('Z') do begin
    Root := Chr(Letter) + ':\';
    if (GetDriveType(Root) = DRIVE_FIXED) and IsSetup(Root + 'ugc') then begin
      Result := Root + 'ugc';
      Exit;
    end;
  end;
  if IsSetup(ExpandConstant('{%USERPROFILE}\ugc')) then
    Result := ExpandConstant('{%USERPROFILE}\ugc');
end;

function NewHome: String;
begin
  if not RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders', 'My Video', Result) or (Result = '') then
    Result := ExpandConstant('{%USERPROFILE}\Videos');
  Result := AddBackslash(Result) + 'UGC studio';
end;

procedure InitializeWizard;
var
  Before, Start, About: String;
begin
  Found := FindSetup;
  About := 'This folder keeps your videos and your keys. Updating or removing UGC studio never touches it.';
  if RegQueryStringValue(HKCU, 'Software\UGC studio', 'Home', Before) and (Before <> '') then
    Start := Before
  else if Found <> '' then begin
    Start := Found;
    About := 'UGC studio is already set up in ' + Found + '. Keep this folder to see the videos and use the keys you have there. '
      + 'Nothing in it is moved or removed, and that copy still works. To start with an empty list instead, pick another folder.';
  end else
    Start := NewHome;
  if ExpandConstant('{param:HOME|}') <> '' then
    Start := ExpandConstant('{param:HOME|}');
  HomePage := CreateInputDirPage(wpSelectDir, 'Your videos', 'Where should your videos be kept?', About, False, '');
  HomePage.Add('');
  HomePage.Values[0] := Start;
end;

function Home(Param: String): String;
begin
  Result := RemoveBackslashUnlessRoot(HomePage.Values[0]);
end;

{ The folder to install in is new, empty or holds an earlier version of this app. }
function IsOurs: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\UGC studio.exe')) and FileExists(ExpandConstant('{app}\app\packaged.json'));
end;

{ Asked once per old folder, after the first ones are gone, so it was noted before. }
function IsUpdate: Boolean;
begin
  Result := Update;
end;

function IsEmpty(Dir: String): Boolean;
var
  Rec: TFindRec;
begin
  Result := True;
  if FindFirst(AddBackslash(Dir) + '*', Rec) then
  try
    repeat
      if (Rec.Name <> '.') and (Rec.Name <> '..') then Result := False;
    until not Result or not FindNext(Rec);
  finally
    FindClose(Rec);
  end;
end;

function Within(Child, Parent: String): Boolean;
begin
  Result := Pos(Lowercase(AddBackslash(Parent)), Lowercase(AddBackslash(Child))) = 1;
end;

function AppFolderProblem: String;
begin
  Result := '';
  if not IsEmpty(ExpandConstant('{app}')) and not IsOurs then
    Result := 'There are other files in ' + ExpandConstant('{app}') + '. Pick an empty or new folder for the app itself. '
      + 'The folder for your videos comes next.';
end;

function HomeProblem: String;
begin
  Result := '';
  if Within(Home(''), ExpandConstant('{app}')) or Within(ExpandConstant('{app}'), Home('')) then
    Result := 'Keep your videos in a folder apart from the app, so that an update can never touch them.'
  else if not ForceDirectories(Home('')) then
    Result := 'That folder can''t be made: ' + Home('') + '. Pick another one.';
end;

function NextButtonClick(Page: Integer): Boolean;
var
  Problem: String;
begin
  Problem := '';
  if Page = wpSelectDir then
    Problem := AppFolderProblem
  else if Page = HomePage.ID then
    Problem := HomeProblem;
  if Problem <> '' then
    SuppressibleMsgBox(Problem, mbError, MB_OK, IDOK);
  Result := Problem = '';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := AppFolderProblem;
  if Result = '' then
    Result := HomeProblem;
  Update := IsOurs;
end;
