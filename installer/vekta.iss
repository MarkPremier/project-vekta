; Project Vekta: the Windows setup program (Inno Setup 6). After Project Pyrrhus's installer/kz2.iss and Project
; Helghast's installer/kz3.iss (undecuple, MIT): their pages for the player's own files (checked before the copy), the
; build inside the wizard with a progress bar, a Stop button and the reasons when it stops (tools/release/firstrun.py
; --status-file / --stop-file), and the silent-install switches. The checks here are written for Killzone HD's files.
;
;   iscc /DPayload=<payload folder> installer\vekta.iss     (output: installer\Output\project-vekta-<version>-setup.exe)
;
; The payload is tools/release/assemble_payload.py --launcher ...'s folder: the port's sources, the patched ps3recomp
; and the pinned Windows toolchain, nothing of the game. What setup does: a per-user install (no admin) into
; %LOCALAPPDATA%\Programs\ProjectVekta by default (a folder without spaces: the compiler and CMake take any, but a
; short plain path keeps the tools' command lines readable). It asks where your own files are (docs/GETTING-FILES.md):
; the installed game folder (NPUA80856), the decrypted EBOOT.elf and (optionally) data_ps3.psarc; it checks their kind and size before copying anything, keeps the answers in work\paths.env
; (firstrun.py --save-paths) and, with "Build now" (the default), builds the port in the wizard (5 to 30 minutes;
; the full SHA-256 check is the build's first step). Start-menu entries (the game, "Verify and rebuild", "Open saves
; folder", "Make a support package", the project page, the uninstaller) and an optional desktop shortcut, all on
; the launcher "Project Vekta.exe", which builds on its first start when the build did not run here. It downloads
; nothing, except the official RPCS3 when the player installs the game from the disc ("From my Killzone Trilogy disc":
; firstrun.py --disc, tools/release/rpcs3_disc.py) and NVIDIA DLSS when the player ticks its box (unticked by default): the box accepts NVIDIA's DLSS SDK
; licence, and the build then fetches the SDK's files from NVIDIA's repository on this machine (firstrun.py --dlss
; accept; nvngx_dlss.dll goes beside KZ1HD.exe). The answer is kept in work\dlss-choice and offered again on an
; upgrade; running setup again (or scripts\run.cmd --dlss accept|decline) changes it.
; Silent install: setup /VERYSILENT /SUPPRESSMSGBOXES [/DIR=<folder>] [/GAME=<dir> /EBOOT=<file> /PSARC=<file>]
; [/DISC=<the copied disc's folder>] [/DLSS=accept] [/MERGETASKS="!buildnow"] /LOG=<file>. The pages are skipped; with the game and
; its files given it saves them and builds (the log says how it went), without them it builds nothing and the first start
; asks. /RPCS3=<dir> (or the folder picked with "Find RPCS3..." last time) is where the "Your game" page looks for
; RPCS3 first. The saves and settings go to %APPDATA%\Project Vekta, or with the "portable" task (/MERGETASKS="portable")
; to the install folder's work\vfs; vekta-install.ini [install] portable tells launch.py which. The uninstaller removes
; what the build made (the lift, the build, the logs, the copies of your game files in the game folder) and keeps your
; saves and settings in both places.

#ifndef Payload
  #define Payload "..\work\release\payload"
#endif
#define VerH FileOpen(Payload + "\VERSION")
#if !VerH
  #error cannot read {#Payload}\VERSION (assemble the payload first: tools/release/assemble_payload.py)
#endif
#define PayloadVersion Trim(FileRead(VerH))
#expr FileClose(VerH)
#ifndef AppVersion
  #define AppVersion PayloadVersion
#endif
#if AppVersion != PayloadVersion
  #error AppVersion {#AppVersion} is not the payload's VERSION {#PayloadVersion}
#endif
#if VER < EncodeVer(6,6,0)
  #error Inno Setup 6.6 or later is needed (WizardStyle dark; tested with 6.7.3)
#endif
#define AppName "Project Vekta"
; The tested files' sizes, as tools/check-game-files.py has them (tools/tests/test_setup.py checks they agree)
#define EbootSize "19706080"
#define PsarcSize "3147174243"
#define TitleId "NPUA80856"
#define EuTitleId "NPEA00418"   ; the European edition (docs/GETTING-FILES.md)
#define FilesDoc "https://github.com/gustavomorinaga/project-vekta/blob/main/docs/GETTING-FILES.md"
#define InstallDoc "https://github.com/gustavomorinaga/project-vekta/blob/main/docs/INSTALL.md"
#define LauncherExe "Project Vekta.exe"
; The x86-64 level the build is made for: tools/kzbuild.py's default KZ_MARCH, x86-64-v3 (port/kz1hd/cpu_check.c;
; tools/tests/test_setup.py checks they agree)
#define CpuLevel "3"
#define SiteURL "https://gustavomorinaga.github.io/project-vekta/"
#define IssuesURL "https://github.com/gustavomorinaga/project-vekta/issues"
; firstrun.py's DLSS_LICENSE_URL (tools/tests/test_setup.py checks they agree)
#define DlssLicenseURL "https://github.com/NVIDIA/DLSS/blob/v310.9.16/LICENSE.txt"

[Setup]
AppId={{CB817149-6B3B-4EEA-88D9-BACB092686D5}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Project Vekta contributors
AppPublisherURL={#SiteURL}
AppSupportURL={#IssuesURL}
AppUpdatesURL=https://github.com/gustavomorinaga/project-vekta/releases
VersionInfoVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\ProjectVekta
; The folder page on an update too, so that ShouldSkipPage decides: hidden while the earlier install's folder is there,
; shown when it is gone (the player moved it to another folder or drive: issue #193, where the update could only go to
; the old folder)
DisableDirPage=no
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
; "Setup Log <date> #<n>.txt" in %TEMP%, every run (not only with /LOG): a tester can attach it to a report (#202)
SetupLogging=yes
LicenseFile={#Payload}\LICENSE
; The look: installer\art\ (tools/release/installer_art.py, from the project's own art in the site's palette).
SetupIconFile=art\vekta-setup.ico
UninstallDisplayIcon={app}\vekta-uninstall.ico
UninstallDisplayName={#AppName}
; Dark always, as the site and the game (Inno 6.7.3's help, WizardStyle: pages, message boxes and the title bar;
; a Windows high-contrast theme, or /NOSTYLE, still wins). After Project Pyrrhus's and Project Helghast's setups.
WizardStyle=modern dark
; Modern style draws the wizard at 120% of its base size by default; at 100% it still holds every page and fits a
; 1280x800 screen at 150% display scale, where 120% put Next and Cancel under the taskbar (#135)
WizardSizePercent=100
; the Welcome page carries the side image (Inno 6 hides it by default)
DisableWelcomePage=no
; Inno picks the closest size for the screen's DPI (100/125/150/200 %); paths relative to this script
WizardImageFile=art\wizard-100.bmp,art\wizard-125.bmp,art\wizard-150.bmp,art\wizard-200.bmp
WizardSmallImageFile=art\header-100.bmp,art\header-125.bmp,art\header-150.bmp,art\header-200.bmp
WizardImageStretch=yes
Compression=lzma2/max
SolidCompression=yes
OutputDir=Output
OutputBaseFilename=project-vekta-{#AppVersion}-setup
; the build adds about 1.6 GB (the lift, the libraries, the exe), and the game folder takes copies of the EBOOT and the
; archive where links cannot be made (about 4 GB)
ExtraDiskSpaceRequired=5800000000

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"
Name: "buildnow"; Description: "&Build now, in this wizard (5 to 30 minutes; else the first start builds)"
Name: "portable"; Description: "&Portable: saves and settings in the install folder (else in %APPDATA%)"; Flags: unchecked

[INI]
; launch.py reads it (install_settings): where the game runs from, so where its saves and settings go.
Filename: "{app}\vekta-install.ini"; Section: "install"; Key: "portable"; String: "1"; Tasks: portable
Filename: "{app}\vekta-install.ini"; Section: "install"; Key: "portable"; String: "0"; Tasks: not portable

[InstallDelete]
; Install over an earlier version: the payload's own folders are replaced whole, so a file a newer version dropped
; cannot linger and be compiled or run, and a toolchain entry of another version leaves nothing behind. Inno keeps
; each file's time stamp, so ninja recompiles only the sources that changed. Never listed here: work\lift, work\fw,
; work\build-win, work\win-deps (firstrun.py's markers decide what runs again), work\vfs (the game folder, and the
; saves of a portable install), work\logs, work\paths.env, vekta-install.ini. After Project Pyrrhus's (MIT).
Type: filesandordirs; Name: "{app}\port"
Type: filesandordirs; Name: "{app}\re"
Type: filesandordirs; Name: "{app}\tools"
Type: filesandordirs; Name: "{app}\licenses"
Type: filesandordirs; Name: "{app}\assets"
Type: filesandordirs; Name: "{app}\docs"
Type: filesandordirs; Name: "{app}\work\ps3recomp-patched"
Type: filesandordirs; Name: "{app}\work\toolchain-cache"
; up to 0.5.x run.cmd and play.cmd sat beside the launcher; from 0.6.0 they are in scripts\, so that the launcher is the
; one program at the top (a launcher such as Quiver starts the one it finds there)
Type: files; Name: "{app}\run.cmd"
Type: files; Name: "{app}\play.cmd"
; v0.2.0's Start menu entry, replaced by "Verify and rebuild"
Type: files; Name: "{group}\Build again (your files, the lift, the compile).lnk"

[Files]
; The launcher answers the CPU question before the first page (InitializeSetup: --cpu-check); first, so that unpacking
; it reads nothing before it.
Source: "{#Payload}\{#LauncherExe}"; DestDir: "{tmp}"; Flags: dontcopy
; The "Your game" page asks tools/release/rpcs3_import.py what the player's RPCS3 has, before anything is installed:
; the bundled Python and the two modules go to a temporary folder (after Project Pyrrhus's kz2.iss, MIT). They come
; first, and the payload starts a new solid block (solidbreak): with solid compression, unpacking a file means
; decompressing everything before it, and as the last entries they made the page freeze while ~750 MB was read.
Source: "{#Payload}\tools\release\rpcs3_import.py"; DestDir: "{tmp}\rp"; Flags: dontcopy
Source: "{#Payload}\tools\release\rpcs3_locate.py"; DestDir: "{tmp}\rp"; Flags: dontcopy
; rpcs3_import.py imports edition_map (which edition a PARAM.SFO is)
Source: "{#Payload}\tools\edition_map.py"; DestDir: "{tmp}\rp"; Flags: dontcopy
Source: "{#Payload}\work\toolchain-cache\python\*"; DestDir: "{tmp}\rp\python"; Flags: dontcopy recursesubdirs
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs solidbreak
; Named again: a wildcard skips hidden files, and Wine shows a name that starts with a dot as hidden (firstrun.py
; finds the shipped patched tree by this file). tools/release/build_setup.py also turns Wine's ShowDotFiles on.
Source: "{#Payload}\work\ps3recomp-patched\.patchset"; DestDir: "{app}\work\ps3recomp-patched"; Flags: ignoreversion
; Apps & features' icon (UninstallDisplayIcon) and the Start menu's Uninstall entry
Source: "art\vekta-uninstall.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#LauncherExe}"; WorkingDir: "{app}"
; launch.py --repair: the install against manifest.json, then the check of your files and a rebuild of what changed
Name: "{group}\Verify and rebuild"; Filename: "{app}\{#LauncherExe}"; Parameters: "--repair"; WorkingDir: "{app}"
; the saves and settings folder in Explorer (%APPDATA%\Project Vekta, or work\vfs when portable)
Name: "{group}\Open saves folder"; Filename: "{app}\{#LauncherExe}"; Parameters: "--open-data"; WorkingDir: "{app}"
; one zip of the logs and settings for a bug report, on the Desktop (tools/release/support.py)
Name: "{group}\Make a support package"; Filename: "{app}\{#LauncherExe}"; Parameters: "--support-package"; WorkingDir: "{app}"
Name: "{group}\Project page"; Filename: "{#SiteURL}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"; IconFilename: "{app}\vekta-uninstall.ico"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#LauncherExe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#LauncherExe}"; WorkingDir: "{app}"; Description: "&Play {#AppName} now"; Flags: postinstall nowait skipifsilent; Check: BuildSucceeded
Filename: "{app}\scripts\run.cmd"; WorkingDir: "{app}"; Description: "&Build now in a console (it asks again where your files are)"; Flags: postinstall shellexec skipifsilent unchecked; Check: BuildNotDone

[Messages]
; The licence page shows the port's own licence (LICENSE, MIT). Its label also says that the game's licence is the
; player's to weigh (docs/LEGAL.md, installed beside it).
LicenseLabel3=Project Vekta's own licence is below. Your game's licence may not allow building this port from it: use only a copy you own (docs\LEGAL.md in the install folder).

[UninstallDelete]
Type: files; Name: "{app}\vekta-install.ini"
; NVIDIA DLSS, when the player chose it: the SDK's files the build fetched, and the choice
Type: filesandordirs; Name: "{app}\work\toolchain-cache\dlss-sdk"
Type: files; Name: "{app}\work\dlss-choice"
; What the build made (tools/release/firstrun.py, tools/kzbuild.py); work\vfs keeps your saves and settings.
Type: filesandordirs; Name: "{app}\work\lift"
Type: filesandordirs; Name: "{app}\work\fw"
Type: filesandordirs; Name: "{app}\work\build-win"
Type: filesandordirs; Name: "{app}\work\win-deps"
Type: filesandordirs; Name: "{app}\work\win-deps-build"
Type: filesandordirs; Name: "{app}\work\logs"
Type: filesandordirs; Name: "{app}\work\.firstrun"
Type: files; Name: "{app}\work\win-deps.log"
; zlib's CMake renames its zconf.h in the source tree when build_win_deps.py builds it
Type: files; Name: "{app}\work\toolchain-cache\zlib\zconf.h.included"
Type: files; Name: "{app}\work\build-stamp.json"
Type: files; Name: "{app}\work\paths.env"
Type: files; Name: "{app}\work\play.log"
Type: files; Name: "{app}\launcher-dry-run.txt"
Type: files; Name: "{app}\work\vfs\PS3_GAME\USRDIR\EBOOT.elf"
Type: files; Name: "{app}\work\vfs\PS3_GAME\USRDIR\data_ps3.psarc"
Type: files; Name: "{app}\work\vfs\PS3_GAME\USRDIR\data_ps3.psarc.edat"
Type: filesandordirs; Name: "{app}\work\edat-cache"
Type: filesandordirs; Name: "{app}\work\vk-cache"
Type: files; Name: "{app}\work\prepare-data.log"
Type: files; Name: "{app}\work\vfs\PS3_GAME\PARAM.SFO"
Type: filesandordirs; Name: "{app}\work\vfs\PS3_GAME\TROPDIR"
Type: filesandordirs; Name: "{app}\work\vfs\PS3_GAME\USRDIR\Movies"
Type: filesandordirs; Name: "{app}\work\vfs\PS3_GAME\USRDIR\Menu"
; The firmware MP3 decoder's stand-in, which the game writes at start (port/kz1hd/stubs.cpp), then the folders
; the build made in work\vfs, deepest first, only when empty: with the "portable" task they hold the saves (#132)
Type: files; Name: "{app}\work\vfs\dev_flash\sys\external\flashMP3.pic"
Type: dirifempty; Name: "{app}\work\vfs\dev_flash\sys\external"
Type: dirifempty; Name: "{app}\work\vfs\dev_flash\sys"
Type: dirifempty; Name: "{app}\work\vfs\dev_flash"
Type: dirifempty; Name: "{app}\work\vfs\game\{#TitleId}\USRDIR"
Type: dirifempty; Name: "{app}\work\vfs\game\{#TitleId}"
Type: dirifempty; Name: "{app}\work\vfs\game"
Type: dirifempty; Name: "{app}\work\vfs\PS3_GAME\USRDIR"
Type: dirifempty; Name: "{app}\work\vfs\PS3_GAME"
Type: dirifempty; Name: "{app}\work\vfs"
Type: dirifempty; Name: "{app}\work"
Type: filesandordirs; Name: "{app}\tools\__pycache__"
Type: filesandordirs; Name: "{app}\tools\release\__pycache__"
Type: filesandordirs; Name: "{app}\work\ps3recomp-patched\tools\__pycache__"
Type: filesandordirs; Name: "{app}\work\toolchain-cache\python\__pycache__"

[Code]
var
  SourcePage: TInputOptionWizardPage;
  RpcsNote: TNewMemo;
  RpcsBrowse: TNewButton;
  DirNoteShown: Boolean;   { the update note is set once: ShowDirNote moves the controls under it each time }
  RpcsLooked, RpcsOK: Boolean;
  RpcsHint, RpcsRoot, RpcsGame, RpcsProblems: String;
  GamePage: TInputDirWizardPage;
  DiscPage: TInputDirWizardPage;
  FilesPage: TInputFileWizardPage;
  DlssPage: TWizardPage;
  DlssCheck: TNewCheckBox;
  StopBtn: TNewButton;
  StopFile: String;
  StopAsked: Boolean;
  BuildRan, BuildOK, BuildStopped: Boolean;
  BuildReason, BuildLog: String;

function BuildSucceeded: Boolean;
begin
  Result := BuildRan and BuildOK;
end;

function BuildNotDone: Boolean;
begin
  Result := not BuildSucceeded;
end;

function Quote(S: String): String;
begin
  Result := '"' + S + '"';
end;

{ The value of a whole "key=value" line of rpcs3_import.py's --out file (values may hold spaces); '' if none }
function ResultValue(Lines: TArrayOfString; Key: String): String;
var
  I: Integer;
begin
  Result := '';
  for I := 0 to GetArrayLength(Lines) - 1 do
    if Pos(Key + '=', Lines[I]) = 1 then begin
      Result := Copy(Lines[I], Length(Key) + 2, MaxInt);
      Exit;
    end;
end;

{ One "key=value" field of a firstrun.py PROGRESS / RESULT line }
function Field(Line, Key: String): String;
var
  P: Integer;
begin
  Result := '';
  P := Pos(' ' + Key + '=', ' ' + Line);
  if P = 0 then Exit;
  Result := Copy(Line, P + Length(Key) + 1, MaxInt);
  P := Pos(' ', Result);
  if P > 0 then Result := Copy(Result, 1, P - 1);
end;

{ PARAM.SFO: magic NUL P S F; key table at 8, data table at 12, entry count at 16, 16-byte entries from 20 (key
  offset u16, format u16, length u32, max length u32, data offset u32), little-endian. The layout as Project
  Helghast's installer reads it. '' when the file or the key is not there. }
function SfoInt(S: AnsiString; P, Bytes: Integer): Integer;
var
  B: Integer;
begin
  Result := 0;
  if (P < 0) or (P + Bytes > Length(S)) then Exit;
  for B := Bytes - 1 downto 0 do Result := Result * 256 + Ord(S[P + B + 1]);
end;

function SfoText(S: AnsiString; P, Max: Integer): String;
var
  I: Integer;
begin
  Result := '';
  I := P + 1;
  while (I <= Length(S)) and (I <= P + Max) and (Ord(S[I]) <> 0) do begin
    Result := Result + Chr(Ord(S[I]));
    I := I + 1;
  end;
end;

function SfoField(Path, Key: String): String;
var
  S: AnsiString;
  KT, DT, N, I, E: Integer;
begin
  Result := '';
  if not LoadStringFromFile(Path, S) then Exit;
  if (Length(S) < 20) or (Ord(S[1]) <> 0) or (Ord(S[2]) <> 80) or (Ord(S[3]) <> 83) or (Ord(S[4]) <> 70) then Exit;
  KT := SfoInt(S, 8, 4);
  DT := SfoInt(S, 12, 4);
  N := SfoInt(S, 16, 4);
  if N > 200 then N := 200;
  for I := 0 to N - 1 do begin
    E := 20 + 16 * I;
    if SfoText(S, KT + SfoInt(S, E, 2), 32) = Key then begin
      Result := SfoText(S, DT + SfoInt(S, E + 12, 4), SfoInt(S, E + 4, 4));
      Exit;
    end;
  end;
end;

{ The first four bytes of a file, '' when it cannot be read (a 3 GB archive is not read whole) }
function Magic(Path: String): AnsiString;
var
  F: TFileStream;
  Buf: AnsiString;
begin
  Result := '';
  try
    F := TFileStream.Create(Path, fmOpenRead or fmShareDenyNone);
    try
      { No F.Size test: Pascal Script gives a size over 2 GB as a negative number. A short file raises here. }
      SetLength(Buf, 4);
      F.ReadBuffer(Buf, 4);
      Result := Buf;
    finally
      F.Free;
    end;
  except
    Result := '';
  end;
end;

{ The folder that holds PARAM.SFO, whichever level was picked: NPUA80856 (or NPEA00418) itself, or the folder it is
  in }
function ResolveGame(Dir: String): String;
begin
  Result := RemoveBackslashUnlessRoot(Dir);
  if (not FileExists(AddBackslash(Result) + 'PARAM.SFO')) and
     FileExists(AddBackslash(Result) + '{#TitleId}\PARAM.SFO') then
    Result := AddBackslash(Result) + '{#TitleId}'
  else if (not FileExists(AddBackslash(Result) + 'PARAM.SFO')) and
     FileExists(AddBackslash(Result) + '{#EuTitleId}\PARAM.SFO') then
    Result := AddBackslash(Result) + '{#EuTitleId}';
end;

function HasIso(Dir: String): Boolean;
var
  F: TFindRec;
begin
  Result := FindFirst(AddBackslash(Dir) + '*.iso', F);
  if Result then FindClose(F);
end;

{ What to do with a disc image (.iso) found where a folder was expected (#202) }
function IsoAdvice: String;
begin
  Result := 'Right-click the .iso, Open with, Windows Explorer: it opens as a drive; pick that drive. Or extract ' +
    'it with 7-Zip and pick the folder with PS3_GAME in it.';
end;

function GameProblem(Dir: String): String;
var
  Id: String;
begin
  Result := '';
  if not FileExists(AddBackslash(Dir) + 'PARAM.SFO') and
     (FileExists(AddBackslash(Dir) + 'PS3_GAME\PARAM.SFO') or DirExists(AddBackslash(Dir) + 'PS3_EXTRA')) then begin
    Result := 'This is a copy of a game disc (it holds PS3_GAME), not an installed game folder. Go Back and choose ' +
      '"From my disc", then pick this folder.';
    Exit;
  end;
  if not FileExists(AddBackslash(Dir) + 'PARAM.SFO') and HasIso(Dir) then begin
    Result := 'This folder holds a disc image (.iso), not an installed game folder. Go Back, choose "From my disc" ' +
      'and give it the disc: ' + IsoAdvice;
    Exit;
  end;
  if not FileExists(AddBackslash(Dir) + 'PARAM.SFO') then begin
    Result := 'No PARAM.SFO in this folder. Pick the installed game folder: {#TitleId}, installed from the ' +
      'Killzone Trilogy disc''s Killzone HD package (it holds PARAM.SFO, TROPDIR and USRDIR; in RPCS3 it is ' +
      'dev_hdd0\game\{#TitleId}).';
    Exit;
  end;
  Id := SfoField(AddBackslash(Dir) + 'PARAM.SFO', 'TITLE_ID');
  if Id = 'BCES01743' then
    Result := 'This is the game of the European Killzone HD disc (BCES-01743): its PS3_GAME folder, or a copy of it ' +
      'kept as an installed folder. Go Back and choose "From my disc", then pick this folder (or the disc''s ' +
      'folder, the one this PS3_GAME is in).'
  else if (Id <> '{#TitleId}') and (Id <> '{#EuTitleId}') then
    Result := 'This is not Killzone HD: its PARAM.SFO says title ' + Id + ', the port needs {#TitleId} ' +
      '(the Killzone HD package of the Killzone Trilogy disc) or {#EuTitleId} (the European edition).';
end;

{ '' when Path looks like the tested file (its kind by the first bytes, its size), else what is wrong. The build's
  first step (tools/check-game-files.py) then checks the SHA-256. }
function FileProblem(Path, Name, Kind: String; Size: Int64): String;
var
  Got: Int64;
  M: AnsiString;
begin
  Result := '';
  if Path = '' then begin
    Result := Name + ': no file picked.';
    Exit;
  end;
  if not FileExists(Path) then begin
    Result := Name + ': there is no file at ' + Path + '.';
    Exit;
  end;
  M := Magic(Path);
  if not (((Kind = 'ELF') and (M = #127 + 'ELF')) or ((Kind = 'PSAR') and (M = 'PSAR'))) then begin
    if M = 'SCE' + #0 then
      Result := Name + ': this is the encrypted container (as EBOOT.BIN or a .sprx), not the decrypted file. ' +
        'With the game installed in RPCS3, go Back and choose "Use my RPCS3 install".'
    else if (Kind = 'PSAR') and (CompareText(ExtractFileExt(Path), '.edat') = 0) then
      Result := Name + ': this is the encrypted .edat the package installs, not the decrypted archive. ' +
        'With the game installed in RPCS3, go Back and choose "Use my RPCS3 install".'
    else
      Result := Name + ': this is not the right kind of file (it should start as ' + Kind + ').';
    Exit;
  end;
  if FileSize64(Path, Got) and (Got <> Size) then
    Result := Name + ': it is ' + IntToStr(Got) + ' bytes; the tested one is ' + IntToStr(Size) + ' bytes, so it is ' +
      'another version, which will not work.';
end;

function FilesProblem: String;
var
  P: String;
begin
  Result := '';
  P := FileProblem(FilesPage.Values[0], 'EBOOT.elf', 'ELF', StrToInt64('{#EbootSize}'));
  if P <> '' then Result := Result + P + #13#10;
  { The decrypted archive is required: the port opens no .edat itself (patch 4023, since 0.9.0) }
  P := FileProblem(FilesPage.Values[1], 'data_ps3.psarc', 'PSAR', StrToInt64('{#PsarcSize}'));
  if P <> '' then Result := Result + P + #13#10;
end;

{ An empty file field gets the file of that name next to one already picked, or in the game's USRDIR }
procedure FillFile(I: Integer; Name: String);
var
  J: Integer;
  D: String;
begin
  if FilesPage.Values[I] <> '' then Exit;
  for J := 0 to 1 do
    if (J <> I) and (FilesPage.Values[J] <> '') then begin
      D := AddBackslash(ExtractFileDir(FilesPage.Values[J])) + Name;
      if FileExists(D) then begin
        FilesPage.Values[I] := D;
        Exit;
      end;
    end;
  D := AddBackslash(GamePage.Values[0]) + 'USRDIR\' + Name;
  if FileExists(D) then FilesPage.Values[I] := D;
end;

{ A remembered path inside the earlier install folder, which is gone (moved, issue #193): the same place in the
  folder picked now, when it is there }
function MovedPath(P: String): String;
var
  Old, Tail: String;
begin
  Result := P;
  Old := AddBackslash(WizardForm.PrevAppDir);
  if (P = '') or (WizardForm.PrevAppDir = '') or DirExists(WizardForm.PrevAppDir) or
     (CompareText(Copy(P, 1, Length(Old)), Old) <> 0) then Exit;
  Tail := Copy(P, Length(Old) + 1, MaxInt);
  if FileExists(AddBackslash(WizardDirValue) + Tail) or DirExists(AddBackslash(WizardDirValue) + Tail) then
    Result := AddBackslash(WizardDirValue) + Tail;
end;

procedure FillFiles;
begin
  FilesPage.Values[0] := MovedPath(FilesPage.Values[0]);
  FilesPage.Values[1] := MovedPath(FilesPage.Values[1]);
  FillFile(0, 'EBOOT.elf');
  FillFile(1, 'data_ps3.psarc');
end;

{ A value from the command line (/GAME= and the others), else the last install's }
procedure DlssLinkClick(Sender: TObject);
var
  RC: Integer;
begin
  ShellExec('open', '{#DlssLicenseURL}', '', '', SW_SHOWNORMAL, ewNoWait, RC);
end;

{ The optional NVIDIA DLSS page: a box, unticked by default, that accepts NVIDIA's licence (with its link) }
procedure CreateDlssPage(After: Integer);
var
  Text, Link: TNewStaticText;
begin
  DlssPage := CreateCustomPage(After, 'NVIDIA DLSS (optional)',
    'An upscaler for NVIDIA RTX graphics cards, downloaded from NVIDIA if you want it.');
  Text := TNewStaticText.Create(DlssPage);
  Text.Parent := DlssPage.Surface;
  Text.AutoSize := False;
  Text.WordWrap := True;
  Text.Width := DlssPage.SurfaceWidth;
  Text.Caption := 'Project Vekta builds with AMD FSR 3.1 as its temporal upscaler. NVIDIA DLSS is NVIDIA''s ' +
    'software under NVIDIA''s licence, not this project''s, and this installer does not include it: with the box ' +
    'ticked, the build downloads the DLSS SDK''s files from NVIDIA''s own repository and builds DLSS in. Left ' +
    'unticked, nothing of NVIDIA''s is downloaded and DLSS shows as "(not built)" in the game''s PC menu. Run ' +
    'setup again to change this.';
  { As tall as its wrapped lines at the running scale: a fixed ScaleY(84) cut the last line at 125% }
  Text.AdjustHeight;
  DlssCheck := TNewCheckBox.Create(DlssPage);
  DlssCheck.Parent := DlssPage.Surface;
  DlssCheck.Top := Text.Top + Text.Height + ScaleY(8);
  DlssCheck.Width := DlssPage.SurfaceWidth;
  DlssCheck.Height := ScaleY(34);
  DlssCheck.Caption := '&Download NVIDIA DLSS. I accept the NVIDIA DLSS SDK license';
  Link := TNewStaticText.Create(DlssPage);
  Link.Parent := DlssPage.Surface;
  Link.Top := DlssCheck.Top + DlssCheck.Height + ScaleY(6);
  Link.Caption := '{#DlssLicenseURL}';
  Link.Font.Style := Link.Font.Style + [fsUnderline];
  Link.Font.Color := clHighlight;
  Link.Cursor := crHand;
  Link.OnClick := @DlssLinkClick;
end;

{ firstrun.py's --dlss answer: the box, or /DLSS=accept on a silent install }
function DlssChoice: String;
begin
  if DlssCheck.Checked then Result := 'accept' else Result := 'decline';
end;

function Pick(Param, Prev: String): String;
begin
  Result := ExpandConstant('{param:' + Param + '|}');
  if Result = '' then Result := GetPreviousData(Prev, '');
end;

procedure CheckRpcs3(Hint: String); forward;

{ "Find RPCS3...": the player picks RPCS3's folder (where rpcs3.exe is, its config folder, or the game folder RPCS3
  installed), and the page looks there instead of the usual places }
procedure RpcsBrowseClick(Sender: TObject);
var
  D: String;
begin
  D := RpcsHint;
  if BrowseForFolder('RPCS3''s folder (where rpcs3.exe is), or the game folder RPCS3 installed ' +
                     '(dev_hdd0\game\{#TitleId}):', D, False) then
    CheckRpcs3(D);
end;

{ Before the first page: a CPU below the level the build is made for (the launcher's --cpu-check, the test KZ1HD.exe
  makes when it starts, port/kz1hd/cpu_level.h) could install and build, but the game would never start. Say so, and
  install only when the player still wants to. A launcher that cannot be run says nothing. }
function InitializeSetup: Boolean;
var
  Level: Integer;
begin
  Result := True;
  try
    ExtractTemporaryFile('{#LauncherExe}');
    if Exec(ExpandConstant('{tmp}\{#LauncherExe}'), '--cpu-check', '', SW_HIDE, ewWaitUntilTerminated, Level) and
       (Level >= 1) and (Level < {#CpuLevel}) then
      Result := SuppressibleMsgBox('This PC''s CPU is too old for Project Vekta: the build is made for CPUs with ' +
        'x86-64-v{#CpuLevel} (AVX2, FMA, BMI2: Intel Haswell (2013) or AMD Excavator (2015) and later), and this ' +
        'one has x86-64-v' + IntToStr(Level) + '. The game cannot run on it.' + #13#10#13#10 +
        'Install anyway?', mbError, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES;
  except
    Log('CPU check skipped: ' + GetExceptionMessage);
  end;
end;

{ The height of an option page's list that shows all its items without a scroll bar: one line of the list's own
  font, measured at the running display scale, plus each item's padding (#135) }
function OptionListHeight(Page: TInputOptionWizardPage): Integer;
var
  Probe: TNewStaticText;
begin
  Probe := TNewStaticText.Create(Page);
  Probe.Parent := Page.Surface;
  Probe.Font.Assign(Page.CheckListBox.Font);
  Probe.AutoSize := True;
  Probe.Caption := 'Ag';
  Result := Page.CheckListBox.Items.Count * (Probe.Height + ScaleY(6)) + ScaleY(6);
  Probe.Free;
end;

procedure InitializeWizard;
begin
  { Modern style puts the header image flush with the window's right edge: move it 8 px in, and the page title and
    description, which end where the image starts, with it }
  WizardForm.WizardSmallBitmapImage.Left := WizardForm.WizardSmallBitmapImage.Left - ScaleX(8);
  WizardForm.PageNameLabel.Width := WizardForm.PageNameLabel.Width - ScaleX(8);
  WizardForm.PageDescriptionLabel.Width := WizardForm.PageDescriptionLabel.Width - ScaleX(8);
  SourcePage := CreateInputOptionPage(wpSelectTasks, 'Your game',
    'From your RPCS3, your game disc, or files you pick.',
    'Setup looks for RPCS3 with Killzone HD ({#TitleId}, or NPEA00418 in Europe) in dev_hdd0\game: your RPCS3 ' +
    'then decrypts a copy of the game''s EBOOT and data archive during the build. A disc copy or disc image (.iso), ' +
    'even one in RPCS3''s list, goes through "From my disc". Your folders are only read.', True, False);
  SourcePage.Add('Use my RPCS3 install');
  SourcePage.Add('I will pick the game folder and the decrypted files myself');
  { One line at 125% too: OptionListHeight counts one line per item (two lines put the list in a scroll box) }
  SourcePage.Add('From my disc (the setup gets the official RPCS3)');
  SourcePage.Add('Show me how');
  SourcePage.SelectedValueIndex := 1;
  if (Pick('DISC', 'Disc') <> '') and ((ExpandConstant('{param:DISC|}') <> '') or
     (GetPreviousData('Source', '') = 'disc')) then
    SourcePage.SelectedValueIndex := 2;
  { The automatic search runs when the page is first shown; "Find RPCS3..." looks in the folder the player picks }
  { All its items tall at any display scale: a fixed ScaleY height put the list in a scroll box at 125% (#135) }
  SourcePage.CheckListBox.Height := OptionListHeight(SourcePage);
  RpcsBrowse := TNewButton.Create(SourcePage);
  RpcsBrowse.Parent := SourcePage.Surface;
  RpcsBrowse.Left := 0;
  RpcsBrowse.Top := SourcePage.CheckListBox.Top + SourcePage.CheckListBox.Height + ScaleY(6);
  RpcsBrowse.Width := ScaleX(150);
  RpcsBrowse.Height := ScaleY(23);
  RpcsBrowse.Caption := '&Find RPCS3...';
  RpcsBrowse.OnClick := @RpcsBrowseClick;
  { What the RPCS3 check found, or why the RPCS3 option is greyed out, under the button: a read-only box that
    scrolls, as the reasons can be longer than the room left on the page (#202: they were cut off) }
  RpcsNote := TNewMemo.Create(SourcePage);
  RpcsNote.Parent := SourcePage.Surface;
  { beside the button, not under it: the box gets the button's row too, room for several lines at 1280x800 }
  RpcsNote.Left := RpcsBrowse.Left + RpcsBrowse.Width + ScaleX(8);
  RpcsNote.Top := RpcsBrowse.Top;
  RpcsNote.Width := SourcePage.SurfaceWidth - RpcsNote.Left;
  RpcsNote.Height := SourcePage.SurfaceHeight - RpcsNote.Top;
  RpcsNote.ReadOnly := True;
  RpcsNote.WordWrap := True;
  RpcsNote.ScrollBars := ssVertical;
  RpcsNote.TabStop := False;
  RpcsNote.Text := '';
  DiscPage := CreateInputDirPage(SourcePage.ID, 'Your game',
    'Your Killzone Trilogy disc, or European Killzone HD disc, copied to this PC.',
    'Pick the disc''s folder: it holds PS3_GAME (and PS3_EXTRA on Killzone Trilogy). A disc image (.iso): ' +
    'right-click it, Open with, Windows Explorer, and pick the drive it opens as; or extract it with 7-Zip and pick ' +
    'the folder with PS3_GAME. Setup only reads it. The build downloads the official RPCS3 (37 MB, from its GitHub ' +
    'releases), which installs or decrypts the game''s files into the install folder: about 7 GB more disk. Your ' +
    '7-Zip unpacks it on Windows 10, or 7-Zip''s own 7zr.exe (0.6 MB), downloaded too.', False, '');
  DiscPage.Add('Disc folder (with PS3_GAME in it):');
  GamePage := CreateInputDirPage(DiscPage.ID, 'Your game',
    'Killzone HD as RPCS3 installed it ({#TitleId}, or NPEA00418 in Europe), with the decrypted files you made.',
    'Pick the installed game folder: it holds PARAM.SFO, TROPDIR and USRDIR (in RPCS3: dev_hdd0\game\{#TitleId}; ' +
    'picking the folder it is in also works). Setup only reads it. A disc copy or a disc image (.iso) is not ' +
    'taken here: go Back and choose "From my disc".', False, '');
  GamePage.Add('Installed game folder ({#TitleId}):');
  FilesPage := CreateInputFilePage(GamePage.ID, 'Your decrypted files',
    'Files made from your own game.',
    'Decrypted, as docs/GETTING-FILES.md says: not EBOOT.BIN, not data_ps3.psarc.edat. The port opens no ' +
    'encrypted file: with the game installed in RPCS3, go Back and choose "Use my RPCS3 install", which makes ' +
    'both. Setup only reads these files.');
  FilesPage.Add('EBOOT.elf (the game''s executable, decrypted):', 'ELF files (*.elf)|*.elf|All files|*.*', '.elf');
  FilesPage.Add('data_ps3.psarc (the data archive, decrypted):', 'PSARC files (*.psarc)|*.psarc|All files|*.*', '.psarc');
  CreateDlssPage(FilesPage.ID);
  GamePage.Values[0] := Pick('GAME', 'Game');
  DiscPage.Values[0] := Pick('DISC', 'Disc');
  FilesPage.Values[0] := Pick('EBOOT', 'Eboot');
  FilesPage.Values[1] := Pick('PSARC', 'Psarc');
  { unticked unless the player accepted before (an upgrade) or passed /DLSS=accept }
  DlssCheck.Checked := CompareText(Pick('DLSS', 'Dlss'), 'accept') = 0;
end;

procedure RegisterPreviousData(PreviousDataKey: Integer);
begin
  if SourcePage.SelectedValueIndex = 0 then
    SetPreviousData(PreviousDataKey, 'Source', 'rpcs3')
  else if SourcePage.SelectedValueIndex = 2 then
    SetPreviousData(PreviousDataKey, 'Source', 'disc')
  else
    SetPreviousData(PreviousDataKey, 'Source', 'files');
  SetPreviousData(PreviousDataKey, 'Disc', DiscPage.Values[0]);
  SetPreviousData(PreviousDataKey, 'Game', GamePage.Values[0]);
  SetPreviousData(PreviousDataKey, 'Eboot', FilesPage.Values[0]);
  SetPreviousData(PreviousDataKey, 'Psarc', FilesPage.Values[1]);
  SetPreviousData(PreviousDataKey, 'Dlss', DlssChoice);
  SetPreviousData(PreviousDataKey, 'Rpcs3Dir', RpcsHint);   { the folder picked with Find RPCS3..., else '' }
end;

{ "Your game": what the player's RPCS3 has (tools/release/rpcs3_import.py --resolve: read-only, under a second; all
  the logic is there and host-tested). Run when the page is first shown (Hint: /RPCS3= or last time's pick, else
  the usual places), and again for the folder picked with "Find RPCS3...". }
procedure CheckRpcs3(Hint: String);
var
  Py, Res, Problem, Args: String;
  Lines: TArrayOfString;
  RC, I, Waited: Integer;
  Wait: TOutputProgressWizardPage;
begin
  RpcsLooked := True;
  RpcsOK := False;
  RpcsProblems := '';
  RpcsHint := Hint;
  Res := ExpandConstant('{tmp}\rp\resolve.txt');
  DeleteFile(Res);   { a second look (Find RPCS3...) must not read the first one's answer }
  Args := '';
  if Hint <> '' then Args := ' --rpcs3 ' + Quote(Hint);
  { A progress page while the helper is unpacked and runs (a second or two): the wizard keeps answering, and the
    player sees that something is happening }
  Wait := CreateOutputProgressPage('Your game', 'Looking for RPCS3 and Killzone HD...');
  Wait.ProgressBar.Style := npbstMarquee;
  Wait.Show;
  try
    try
      ExtractTemporaryFiles('{tmp}\rp\*');
    except
      Log('rpcs3: the helper could not be unpacked: ' + GetExceptionMessage);
    end;
    Py := ExpandConstant('{tmp}\rp\python\python.exe');
    if Exec(Py, Quote(ExpandConstant('{tmp}\rp\rpcs3_import.py')) + ' --resolve' + Args + ' --out ' + Quote(Res),
            ExpandConstant('{tmp}\rp'), SW_HIDE, ewNoWait, RC) then begin
      { rpcs3_import.py writes --out in one rename, so the file is whole once it is there }
      Waited := 0;
      while not FileExists(Res) and (Waited < 600) do begin
        Sleep(50);
        Wait.SetProgress(0, 0);   { lets the window repaint and answer }
        Waited := Waited + 1;
      end;
    end;
  finally
    Wait.Hide;
  end;
  if not LoadStringsFromFile(Res, Lines) then begin
    RpcsProblems := 'The RPCS3 check could not run (see the setup log).';
    Log('rpcs3: --resolve did not run or did not answer in 30 s');
  end else begin
    { the BOM of the first line is not part of its key }
    if (GetArrayLength(Lines) > 0) and (Pos('status=', Lines[0]) > 1) then
      Lines[0] := Copy(Lines[0], Pos('status=', Lines[0]), MaxInt);
    RpcsOK := ResultValue(Lines, 'status') = 'ok';
    RpcsRoot := ResultValue(Lines, 'root');
    RpcsGame := ResultValue(Lines, 'game');
    for I := 0 to GetArrayLength(Lines) - 1 do
      if Pos('problem=', Lines[I]) = 1 then begin
        Problem := Copy(Lines[I], 9, MaxInt);
        if Pos('|', Problem) > 0 then Problem := Copy(Problem, Pos('|', Problem) + 1, MaxInt);
        RpcsProblems := RpcsProblems + '- ' + Problem + #13#10;
      end;
    Log('rpcs3: status ' + ResultValue(Lines, 'status') + ', root ' + RpcsRoot);
  end;
  if RpcsOK then begin
    SourcePage.CheckListBox.ItemCaption[0] := 'Use my RPCS3 install (' + RpcsRoot + ')';
    SourcePage.CheckListBox.ItemEnabled[0] := True;
    if SourcePage.SelectedValueIndex <> 2 then begin   { the disc, when chosen, stays chosen }
      SourcePage.SelectedValueIndex := 0;
      if (Hint = GetPreviousData('Rpcs3Dir', '')) and (GetPreviousData('Source', '') = 'files') then
        SourcePage.SelectedValueIndex := 1;
    end;
    RpcsNote.Font.Color := clWindowText;
    RpcsNote.Text := 'Found: Killzone HD in ' + RpcsGame + '.';
  end else begin
    SourcePage.CheckListBox.ItemCaption[0] := 'Use my RPCS3 install (not available: the reason is below)';
    SourcePage.CheckListBox.ItemEnabled[0] := False;
    if SourcePage.SelectedValueIndex <> 2 then SourcePage.SelectedValueIndex := 1;
    RpcsNote.Font.Color := clRed;
    RpcsNote.Text := 'Your RPCS3 cannot be used:' + #13#10 + RpcsProblems + #13#10 +
      'Press "Find RPCS3..." for another folder, or choose another way above.';   { one line: room for the reason at 125% }
  end;
end;

{ The RPCS3 route: the game folder and the files come from RPCS3, so their pages are skipped }
function UseRpcs3: Boolean;
begin
  Result := RpcsOK and (SourcePage.SelectedValueIndex = 0);
end;

{ The disc route (tools/release/rpcs3_disc.py, firstrun.py --disc): the disc folder instead of the file pages }
function UseDisc: Boolean;
begin
  Result := SourcePage.SelectedValueIndex = 2;
end;

{ '' when Dir can be the disc's folder, else why not; firstrun.py --disc then finds and checks the package (or the
  European disc's PS3_GAME files) itself }
function DiscProblem(Dir: String): String;
begin
  Result := '';
  if Dir = '' then
    Result := 'Pick the folder of your copied Killzone Trilogy disc (it holds PS3_GAME and PS3_EXTRA) or European ' +
      'Killzone disc (it holds PS3_GAME).'
  else if not DirExists(Dir) then
    Result := 'There is no folder ' + Dir + '. Pick the folder of your copied Killzone Trilogy disc (it holds ' +
      'PS3_GAME and PS3_EXTRA) or European Killzone disc (it holds PS3_GAME); a disc image (.iso) must be opened first.'
  else if not DirExists(AddBackslash(Dir) + 'PS3_EXTRA') and
          (CompareText(ExtractFileName(RemoveBackslashUnlessRoot(Dir)), 'PS3_EXTRA') <> 0) and
          not FileExists(AddBackslash(Dir) + 'PS3_GAME\PARAM.SFO') and
          not FileExists(AddBackslash(Dir) + 'PARAM.SFO') and HasIso(Dir) then
    Result := 'This folder holds a disc image (.iso), which setup cannot read as it is. ' + IsoAdvice
  else if not DirExists(AddBackslash(Dir) + 'PS3_EXTRA') and
          (CompareText(ExtractFileName(RemoveBackslashUnlessRoot(Dir)), 'PS3_EXTRA') <> 0) and
          not FileExists(AddBackslash(Dir) + 'PS3_GAME\PARAM.SFO') and
          not FileExists(AddBackslash(Dir) + 'PARAM.SFO') then
    Result := 'No PS3_EXTRA or PS3_GAME folder in ' + Dir + '. Pick the folder of your copied Killzone Trilogy ' +
      'disc (it holds PS3_GAME and PS3_EXTRA, where the Killzone HD package is) or European Killzone disc (it ' +
      'holds PS3_GAME).';
end;

{ An update whose earlier install folder is gone: the player moved or renamed it (issue #193) }
function PrevDirGone: Boolean;
begin
  Result := (WizardForm.PrevAppDir <> '') and not DirExists(WizardForm.PrevAppDir);
end;

{ The folder page's label is one line high: the moved-folder note wraps, and what is under it moves down }
procedure ShowDirNote;
var
  H: Integer;
begin
  H := WizardForm.SelectDirLabel.Height;
  WizardForm.SelectDirLabel.WordWrap := True;
  WizardForm.SelectDirLabel.AdjustHeight;
  H := WizardForm.SelectDirLabel.Height - H;
  WizardForm.SelectDirBrowseLabel.Top := WizardForm.SelectDirBrowseLabel.Top + H;
  WizardForm.DirEdit.Top := WizardForm.DirEdit.Top + H;
  WizardForm.DirBrowseButton.Top := WizardForm.DirBrowseButton.Top + H;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpSelectDir) and PrevDirGone then begin
    WizardForm.SelectDirLabel.Caption := '{#AppName} was installed in ' + WizardForm.PrevAppDir + ', which is not ' +
      'there any more. If you moved it, pick the folder it is in now: the update goes there, and the build finds ' +
      'your game files at their new place.';
    ShowDirNote;
  end else if (CurPageID = wpSelectDir) and (WizardForm.PrevAppDir <> '') and not DirNoteShown then begin
    { An update shows its folder too, filled in, so the player sees where it goes (#202) }
    WizardForm.SelectDirLabel.Caption := '{#AppName} is already installed in the folder below: Next updates it ' +
      'there, keeping your saves, settings and build. To move it, close this setup, move the folder, then run ' +
      'the setup again.';
    ShowDirNote;
    DirNoteShown := True;
  end;
  if CurPageID = GamePage.ID then GamePage.Values[0] := MovedPath(GamePage.Values[0]);
  if (CurPageID = SourcePage.ID) and not RpcsLooked then CheckRpcs3(Pick('RPCS3', 'Rpcs3Dir'));
  if CurPageID = FilesPage.ID then FillFiles;
end;

{ The install folder (after Project Helghast's and Project Pyrrhus's checks, MIT): a character CMake cannot take in
  a path ('[' and ']' its list brackets, ';' its list separator: the build would stop while configuring), OneDrive
  (it syncs and locks the build's thousands of files while they are written), or a folder of the system or the
  user's own (a drive's root, Windows, Program Files, Documents, the Desktop, the profile, Downloads). }
function CMakeBadChar(Dir: String): String;
begin
  Result := '';
  if Pos('[', Dir) > 0 then Result := '['
  else if Pos(']', Dir) > 0 then Result := ']'
  else if Pos(';', Dir) > 0 then Result := ';';
end;

function InOneDrive(Dir: String): Boolean;
var
  D, B: String;
  I: Integer;
  Vars: array of String;
begin
  Result := False;
  D := Lowercase(RemoveBackslashUnlessRoot(Dir));
  SetArrayLength(Vars, 3);
  Vars[0] := 'OneDrive';
  Vars[1] := 'OneDriveConsumer';
  Vars[2] := 'OneDriveCommercial';
  for I := 0 to 2 do begin
    B := Lowercase(RemoveBackslashUnlessRoot(GetEnv(Vars[I])));
    if (B <> '') and ((D = B) or (Pos(B + '\', D) = 1)) then Result := True;
  end;
end;

function SameDir(D, Other: String): Boolean;
begin
  Other := RemoveBackslashUnlessRoot(Other);
  Result := (Other <> '') and (D = Lowercase(Other));
end;

function IsProtectedFolder(Dir: String): Boolean;
var
  D, Prof: String;
begin
  D := Lowercase(RemoveBackslashUnlessRoot(Dir));
  Prof := GetEnv('USERPROFILE');
  Result := SameDir(D, ExtractFileDrive(Dir)) or SameDir(D, ExpandConstant('{win}')) or
    SameDir(D, ExpandConstant('{commonpf}')) or SameDir(D, ExpandConstant('{commonpf32}')) or
    SameDir(D, ExpandConstant('{userdocs}')) or SameDir(D, ExpandConstant('{userdesktop}')) or
    SameDir(D, Prof) or ((Prof <> '') and SameDir(D, AddBackslash(Prof) + 'Downloads'));
end;

{ '' when Dir is a good install folder, else why not }
function InstallDirProblem(Dir: String): String;
var
  D, Fine: String;
begin
  Result := '';
  D := RemoveBackslashUnlessRoot(Dir);
  Fine := ' (the default, ' + ExpandConstant('{localappdata}') + '\Programs\ProjectVekta, is fine).';
  if CMakeBadChar(D) <> '' then
    Result := 'The folder ' + D + ' has the character "' + CMakeBadChar(D) + '" in its path. The build tools ' +
      '(CMake) cannot use a folder with [ ] or ; and would stop. Choose a folder without them' + Fine
  else if InOneDrive(D) then
    Result := 'The folder ' + D + ' is inside OneDrive, which syncs the build''s thousands of files while they are ' +
      'written and locks them. Choose a folder outside OneDrive' + Fine
  else if IsProtectedFolder(D) then
    Result := 'This folder cannot be the install folder: ' + D + '. Choose a folder of its own' + Fine;
end;

{ A silent install never presses Next on the folder page: a bad /DIR= stops here (exit code 7), before any file }
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := InstallDirProblem(ExpandConstant('{app}'));
  if Result <> '' then Log('install folder refused: ' + Result);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Problem: String;
begin
  Result := True;
  if (CurPageID = wpSelectDir) and not WizardSilent then begin
    Problem := InstallDirProblem(WizardDirValue);
    if Problem <> '' then begin
      MsgBox(Problem, mbError, MB_OK);
      Result := False;
    end;
  end else if (CurPageID = SourcePage.ID) and (SourcePage.SelectedValueIndex = 3) then begin
    { "Show me how": the steps (the same as firstrun.py's SHOW_ME_HOW), then the page again }
    MsgBox('The easy way, through RPCS3:' + #13#10 +
      '1. In RPCS3, install Killzone HD ({#TitleId}, or NPEA00418 in Europe) from your own Killzone Trilogy disc, or your PlayStation Store ' +
      'copy with its licence.' + #13#10 +
      '2. Run this setup again and choose "Use my RPCS3 install": your RPCS3 makes the copies the port needs, in ' +
      'the install folder. Nothing is written into the game''s or RPCS3''s folders.' + #13#10#13#10 +
      'Or, with a disc (no RPCS3 of yours needed): copy your Killzone Trilogy disc (or European Killzone HD disc) to ' +
      'this PC, or open its .iso as a drive (right-click, Open with, Windows Explorer) or extract it with 7-Zip, and ' +
      'choose "From my disc": the official RPCS3 is downloaded and makes the copies in the install folder.' + #13#10#13#10 +
      'Or, with the decrypted files you already have: choose "I will pick the game folder and the decrypted files ' +
      'myself" and give the installed game folder and EBOOT.elf.' + #13#10#13#10 +
      'Every step: {#InstallDoc}' + #13#10 + 'What each file must be: {#FilesDoc}', mbInformation, MB_OK);
    Result := False;
  end else if CurPageID = DiscPage.ID then begin
    Problem := DiscProblem(DiscPage.Values[0]);
    if Problem <> '' then begin
      MsgBox(Problem, mbError, MB_OK);
      Result := False;
    end;
  end else if CurPageID = GamePage.ID then begin
    GamePage.Values[0] := ResolveGame(GamePage.Values[0]);
    Problem := GameProblem(GamePage.Values[0]);
    if Problem <> '' then begin
      MsgBox(Problem, mbError, MB_OK);
      Result := False;
    end;
  end else if CurPageID = FilesPage.ID then begin
    Problem := FilesProblem;
    if Problem <> '' then begin
      MsgBox(Problem + #13#10 + 'What each file must be: {#FilesDoc}', mbError, MB_OK);
      Result := False;
    end;
  end;
end;

{ Silent installs never press Next: the pages are skipped, and the values are checked here instead }
function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := WizardSilent and ((PageID = SourcePage.ID) or (PageID = DiscPage.ID) or (PageID = GamePage.ID) or
    (PageID = FilesPage.ID) or (PageID = DlssPage.ID));
  if (UseRpcs3 or UseDisc) and ((PageID = GamePage.ID) or (PageID = FilesPage.ID)) then Result := True;
  if (PageID = DiscPage.ID) and not UseDisc then Result := True;
end;

{ The required files, checked; silent installs with any of them missing build nothing }
function FilesReady: Boolean;
var
  P: String;
begin
  if UseRpcs3 then begin
    Result := True;   { firstrun.py --rpcs3 checks them, after the decrypted copies are made }
    Exit;
  end;
  if UseDisc then begin
    P := DiscProblem(DiscPage.Values[0]);   { firstrun.py --disc checks the package itself }
    Result := P = '';
    if not Result then Log('disc: ' + P);
    Exit;
  end;
  P := '';
  if GamePage.Values[0] = '' then P := 'no game folder. '
  else P := GameProblem(ResolveGame(GamePage.Values[0]));
  P := P + FilesProblem;
  Result := P = '';
  if not Result then Log('game files: ' + P);
end;

function PathArgs: String;
begin
  Result := '';
  if UseRpcs3 then begin
    Result := ' --rpcs3 ' + Quote(RpcsRoot);
    Exit;
  end;
  if UseDisc then begin
    Result := ' --disc ' + Quote(RemoveBackslashUnlessRoot(DiscPage.Values[0]));
    Exit;
  end;
  if GamePage.Values[0] <> '' then Result := Result + ' --game ' + Quote(ResolveGame(GamePage.Values[0]));
  if FilesPage.Values[0] <> '' then Result := Result + ' --eboot ' + Quote(FilesPage.Values[0]);
  if FilesPage.Values[1] <> '' then Result := Result + ' --psarc ' + Quote(FilesPage.Values[1]);
end;

{ The file firstrun.py's rpcs3 step is decrypting (its PROGRESS line's file=, rpcs3_import.py's output names) }
function RpcsFile(Name: String): String;
begin
  if Name = 'EBOOT.elf' then Result := 'the game''s EBOOT'
  else if Name = 'data_ps3.psarc.edat.unedat' then
    Result := 'the game''s data archive (3 GB: a minute or more)'
  else Result := Name;
end;

function StepLabel(Name: String): String;
begin
  { The steps of tools/release/firstrun.py (tools/tests/test_setup.py checks the names) }
  if Name = 'rpcs3' then Result := 'Decrypting copies with your RPCS3'
  else if Name = 'disc' then Result := 'Installing the game from your disc with the official RPCS3'
  else if Name = 'check' then Result := 'Checking your game files'
  else if Name = 'venv' then Result := 'Installing the build tools'
  else if Name = 'patch' then Result := 'Patching ps3recomp'
  else if Name = 'lift' then Result := 'Translating the game''s code'
  else if Name = 'vfs' then Result := 'Preparing the game folder'
  else if Name = 'dlss' then Result := 'Downloading NVIDIA DLSS'
  else if Name = 'compile' then Result := 'Compiling'
  else if Name = 'data' then Result := 'Preparing the game''s data'
  else Result := 'Finishing';
end;

function Clock(Secs: Integer): String;
begin
  Result := Format('%d:%.2d', [Secs div 60, Secs mod 60]);
end;

procedure StopClick(Sender: TObject);
begin
  { firstrun.py --stop-file: it ends the running tool, keeps the steps already done and writes RESULT
    step=cancelled; the next start resumes there. }
  if MsgBox('Stop the build now?' + #13#10 + #13#10 + 'The steps already done are kept: the next start of ' +
            '{#AppName} resumes where it stopped.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) <> IDYES then Exit;
  SaveStringToFile(StopFile, 'stop', False);
  StopAsked := True;
  Log('build: stop requested');
  StopBtn.Enabled := False;
  StopBtn.Caption := 'Stopping...';
end;

procedure ShowBuildError;
var
  RC: Integer;
  Where: String;
begin
  { No LOG line came (firstrun.py never got going): the logs folder, not an empty path, which opened the setup's own
    folder (C:\Windows\System32, issue #193) }
  Where := BuildLog;
  if Where = '' then Where := ExpandConstant('{app}\work\logs');
  if MsgBox('The build did not finish:' + #13#10 + #13#10 + BuildReason + #13#10 + #13#10 +
            'Its log: ' + Where + #13#10 + #13#10 + 'Open the log now? (Start {#AppName} after a fix: the build ' +
            'resumes where it stopped.)', mbError, MB_YESNO) = IDYES then
    if (BuildLog <> '') or DirExists(Where) then
      ShellExec('open', Where, '', '', SW_SHOW, ewNoWait, RC);
end;

{ The RESULT line of firstrun.py's log (Log, '' when it has none yet) }
function LogResult(Path: String; var Line: String): Boolean;
var
  Lines: TArrayOfString;
  I: Integer;
begin
  Result := False;
  if not LoadStringsFromFile(Path, Lines) then Exit;
  for I := GetArrayLength(Lines) - 1 downto 0 do
    if Pos('RESULT ', Lines[I]) = 1 then begin
      Line := Lines[I];
      Result := True;
      Exit;
    end;
end;

procedure RunBuild;
var
  Page: TOutputProgressWizardPage;
  Py, Status, Params, L, Name, Pct: String;
  Lines: TArrayOfString;
  RC, P, I, Silent, Polls, StopPolls: Integer;
  Finished: Boolean;
begin
  Py := ExpandConstant('{app}\work\toolchain-cache\python\python.exe');
  Status := ExpandConstant('{tmp}\firstrun.status');
  StopFile := ExpandConstant('{tmp}\firstrun.stop');
  Params := Quote(ExpandConstant('{app}\tools\release\firstrun.py')) + ' --root ' + Quote(ExpandConstant('{app}')) +
    PathArgs + ' --dlss ' + DlssChoice + ' --status-file ' + Quote(Status) + ' --stop-file ' + Quote(StopFile);
  Log('firstrun: ' + Py + ' ' + Params);
  BuildRan := True;
  Page := CreateOutputProgressPage('Building {#AppName}', 'From your own game files: 5 to 30 minutes, longer on a hard disk.');
  StopBtn := TNewButton.Create(Page);
  StopBtn.Parent := Page.Surface;
  StopBtn.Left := Page.ProgressBar.Left;
  StopBtn.Top := Page.ProgressBar.Top + Page.ProgressBar.Height + ScaleY(16);
  StopBtn.Width := ScaleX(110);
  StopBtn.Height := ScaleY(24);
  StopBtn.Caption := 'Stop the build';
  StopBtn.OnClick := @StopClick;
  Page.SetProgress(0, 1000);
  Page.Show;
  try
    if not Exec(Py, Params, ExpandConstant('{app}'), SW_HIDE, ewNoWait, RC) then begin
      BuildReason := 'Could not start the bundled Python (' + SysErrorMessage(RC) + ').';
      Log('build: ' + BuildReason);
      if not WizardSilent then MsgBox(BuildReason, mbError, MB_OK);
      Exit;
    end;
    Finished := False;
    Silent := 0;
    Polls := 0;
    StopPolls := 0;
    StopAsked := False;
    { SetProgress lets the window answer clicks (the Stop button) and repaint; Sleep alone would not }
    while not Finished do begin
      Sleep(250);
      Page.SetProgress(Page.ProgressBar.Position, 1000);
      { firstrun.py writes its status file at once and ends with a RESULT line. No file after two minutes means it
        never got going (or died first): stop waiting instead of hanging the wizard. }
      if not FileExists(Status) then begin
        Silent := Silent + 1;
        if Silent >= 480 then begin
          Finished := True;
          BuildOK := False;
          BuildReason := 'The build did not start (no word from it in two minutes). Start Project Vekta from the ' +
            'Start menu to build on the first start; its console says what is wrong. The build''s logs are in ' +
            ExpandConstant('{app}\work\logs') + '.';
          Log('build: ' + BuildReason);
        end;
      end;
      if LoadStringsFromFile(Status, Lines) and (GetArrayLength(Lines) >= 2) then begin
        if Pos('LOG ', Lines[0]) = 1 then BuildLog := Copy(Lines[0], 5, MaxInt);
        L := Lines[1];
        if Pos('RESULT ', L) = 1 then begin
          Finished := True;
          BuildOK := Field(L, 'ok') = '1';
          BuildStopped := Field(L, 'step') = 'cancelled';
          BuildReason := '';
          for I := 2 to GetArrayLength(Lines) - 1 do
            if Pos('REASON ', Lines[I]) = 1 then BuildReason := BuildReason + Copy(Lines[I], 8, MaxInt) + #13#10;
        end else if Pos('PROGRESS ', L) = 1 then begin
          Name := Field(L, 'name');
          Pct := Field(L, 'pct');
          P := Pos('.', Pct);
          if P > 0 then Pct := Copy(Pct, 1, P - 1);
          if (Name = 'rpcs3') and (Field(L, 'file') <> '') then
            Page.SetText(StepLabel(Name) + ': ' + RpcsFile(Field(L, 'file')) + ' (' +
              IntToStr(StrToIntDef(Field(L, 'done'), 0) + 1) + ' / ' + Field(L, 'total') + ')',
              'Step ' + Field(L, 'step') + ', ' + Clock(StrToIntDef(Field(L, 'elapsed'), 0)))
          else if Name = 'compile' then
            Page.SetText(StepLabel(Name) + ' ' + Field(L, 'done') + ' / ' + Field(L, 'total'),
              'Step ' + Field(L, 'step') + ', ' + Clock(StrToIntDef(Field(L, 'elapsed'), 0)))
          else
            Page.SetText(StepLabel(Name), 'Step ' + Field(L, 'step') + ', ' + Clock(StrToIntDef(Field(L, 'elapsed'), 0)));
          Page.SetProgress(StrToIntDef(Pct, 0) * 10, 1000);
        end;
      end;
      { The status file can miss its last lines (issue #193: the page stayed on step 8/9 after RESULT ok=1, and Stop
        did nothing, firstrun.py had ended). Every 4 s the log, which firstrun.py only appends to, is read too: its
        RESULT line ends the wait. }
      Polls := Polls + 1;
      if not Finished and (BuildLog <> '') and (Polls mod 16 = 0) and LogResult(BuildLog, L) then begin
        Finished := True;
        BuildOK := Field(L, 'ok') = '1';
        BuildStopped := Field(L, 'step') = 'cancelled';
        if not BuildOK and (BuildReason = '') then
          BuildReason := 'The build stopped at the step "' + Field(L, 'step') + '"; its log says why.';
        Log('build: the result came from the log: ' + L);
      end;
      { Stop pressed and no result 30 s later: firstrun.py is gone; stop waiting (the first start resumes) }
      if not Finished and StopAsked then begin
        StopPolls := StopPolls + 1;
        if StopPolls >= 120 then begin
          Finished := True;
          BuildStopped := True;
          Log('build: no answer to the stop in 30 s; stopped waiting');
        end;
      end;
    end;
    StopBtn.Visible := False;
    if BuildStopped then
      Log('build: stopped by the player; the first start resumes it')
    else if not BuildOK then begin
      Log('build: did not finish: ' + BuildReason + ' (log ' + BuildLog + ')');
      if not WizardSilent then ShowBuildError;
    end else
      Log('build: finished (log ' + BuildLog + ')');
  finally
    Page.Hide;
  end;
end;

procedure SavePaths;
var
  RC: Integer;
begin
  { the RPCS3 and disc routes save their paths when they have made the copies }
  if (PathArgs = '') or UseRpcs3 or UseDisc then Exit;
  if Exec(ExpandConstant('{app}\work\toolchain-cache\python\python.exe'),
          Quote(ExpandConstant('{app}\tools\release\firstrun.py')) + ' --root ' + Quote(ExpandConstant('{app}')) +
          ' --save-paths' + PathArgs, ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, RC) and (RC = 0) then
    Log('paths: saved in work\paths.env')
  else
    Log('paths: not saved (' + IntToStr(RC) + ')');
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep <> ssPostInstall then Exit;
  { The DLSS answer, for the build here or the launcher's first start (firstrun.py reads work\dlss-choice) }
  if SaveStringToFile(ExpandConstant('{app}\work\dlss-choice'), DlssChoice + #10, False) then
    Log('dlss: ' + DlssChoice)
  else
    Log('dlss: the choice could not be saved');
  SavePaths;
  if not WizardIsTaskSelected('buildnow') then Exit;
  if FilesReady then
    RunBuild
  else
    Log('build: not run, the game files are not all given or not right (silent install); the first start asks');
end;

{ Uninstall: the saves and settings stay unless the player says otherwise (default No; a silent uninstall keeps
  them). They are in %APPDATA%\Project Vekta (launch.py SAVE_FOLDER), or in work\vfs in a portable install, where
  only what the game wrote goes: [UninstallDelete] has already taken the copies and links of the game files. }
function AskDelete(Where: String): Boolean;
begin
  Result := MsgBox('Delete your Project Vekta saves and settings too?' + #13#10 + Where + #13#10 + #13#10 +
    'No keeps them for a later install.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Data, Vfs: String;
begin
  if (CurUninstallStep <> usPostUninstall) or UninstallSilent then Exit;
  Data := ExpandConstant('{userappdata}\Project Vekta');
  if DirExists(Data) and AskDelete(Data) then DelTree(Data, True, True, True);
  Vfs := ExpandConstant('{app}\work\vfs');
  if (DirExists(Vfs + '\gamedata') or FileExists(Vfs + '\kz1hd_pc.ini') or FileExists(Vfs + '\kz1hd_keys.ini')) and
     AskDelete(Vfs) then begin
    DelTree(Vfs + '\gamedata', True, True, True);
    DeleteFile(Vfs + '\kz1hd_pc.ini');
    DeleteFile(Vfs + '\kz1hd_keys.ini');
    RemoveDir(Vfs + '\PS3_GAME\USRDIR');
    RemoveDir(Vfs + '\PS3_GAME');
    RemoveDir(Vfs);
    RemoveDir(ExpandConstant('{app}\work'));
    RemoveDir(ExpandConstant('{app}'));
  end;
end;
