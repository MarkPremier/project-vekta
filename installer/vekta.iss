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
; short plain path keeps the tools' command lines readable). One page asks the one question, "Where is your game?",
; answered with a folder, a .pkg or an .iso (tools/release/oneq.py with the bundled Python from a temporary folder,
; before anything is installed: tools/release/intake.py looks for a copy where the port already looks and says what the
; answer is; tools/release/precheck.py checks the PC). The same page shows what was found, what is downloaded, the
; space and the time, and has Install; "I don't know what to pick" and "Advanced..." (an RPCS3 in another place, or
; decrypted files) are links on it. With "Build now" (the default) the port is built in the wizard (firstrun.py --copy,
; 5 to 30 minutes), with one bar. Start-menu entries (the game, "Verify and rebuild", "Open saves
; folder", "Make a support package", the project page, the uninstaller) and an optional desktop shortcut, all on
; the launcher "Project Vekta.exe", which builds on its first start when the build did not run here. It downloads
; nothing, except the official RPCS3 when the copy needs it (the page says so before Install; tools/release/
; rpcs3_disc.py's pinned build) and NVIDIA DLSS when the player ticks its box (unticked by default): the box accepts NVIDIA's DLSS SDK
; licence, and the build then fetches the SDK's files from NVIDIA's repository on this machine (firstrun.py --dlss
; accept; nvngx_dlss.dll goes beside KZ1HD.exe). The answer is kept in work\dlss-choice and offered again on an
; upgrade; running setup again (or scripts\run.cmd --dlss accept|decline) changes it.
; Silent install: setup /VERYSILENT /SUPPRESSMSGBOXES [/DIR=<folder>] [/COPY=<your game: folder, .pkg or .iso>
; [/RAP=<file>]] [/GAME=<dir> /EBOOT=<file> /PSARC=<file>] [/DLSS=accept] [/MERGETASKS="!buildnow"] /LOG=<file>
; (0.8.x's /DISC= and /RPCS3=<RPCS3 folder> are taken as /COPY=). The pages are skipped; with a game given it builds (the log says how it went),
; without one it builds nothing and the first start asks. The saves and settings go to %APPDATA%\Project Vekta, or with the "portable" task (/MERGETASKS="portable")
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
; The "Your game" page is the last one, with Install on it: what was found is shown there, so no Ready page after it
; (without "Build now" that page is skipped, and Inno names the button of the page before it Install)
DisableReadyPage=yes
PrivilegesRequired=lowest
; Inno Setup 6.7 turns on Windows' RedirectionGuard for its own process, and with PrivilegesRequired=lowest the programs
; it starts inherit it (Inno Setup's revision history, corrected only in a later version). The build runs from here:
; under the guard it cannot open the game folder's links (work\vfs), nor a game folder the player moved with a junction.
; The guard protects an installer with administrator rights from links made by other users; this one asks for none.
RedirectionGuard=no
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
Name: "portable"; Description: "&Portable: this install keeps its own saves and settings (else every install on this PC shares them)"; Flags: unchecked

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
; The "Your game" page runs tools/release/oneq.py (the one question's helper: intake.py says what the copy is,
; precheck.py checks the PC) before anything is installed: the bundled Python and the modules they import go to a
; temporary folder (after Project Pyrrhus's kz2.iss, MIT), in the payload's own layout (tools\, tools\release\,
; port\kz1hd\kz_exit.h, which launch.py reads), so that precheck.py finds launch.py, kzbuild.py and
; check-game-files.py for its path, CPU and Vulkan items (tools/tests/test_setup.py checks that every module they
; reach is here). They come first, and the payload starts a new solid block (solidbreak): with solid compression,
; unpacking a file means decompressing everything before it, and as the last entries they made the page freeze
; while ~750 MB was read.
Source: "{#Payload}\tools\release\oneq.py"; DestDir: "{tmp}\rp\tools\release"; Flags: dontcopy
Source: "{#Payload}\tools\release\intake.py"; DestDir: "{tmp}\rp\tools\release"; Flags: dontcopy
Source: "{#Payload}\tools\release\precheck.py"; DestDir: "{tmp}\rp\tools\release"; Flags: dontcopy
Source: "{#Payload}\tools\release\firstrun.py"; DestDir: "{tmp}\rp\tools\release"; Flags: dontcopy
Source: "{#Payload}\tools\release\launch.py"; DestDir: "{tmp}\rp\tools\release"; Flags: dontcopy
Source: "{#Payload}\tools\release\rpcs3_disc.py"; DestDir: "{tmp}\rp\tools\release"; Flags: dontcopy
Source: "{#Payload}\tools\release\rpcs3_import.py"; DestDir: "{tmp}\rp\tools\release"; Flags: dontcopy
Source: "{#Payload}\tools\release\rpcs3_locate.py"; DestDir: "{tmp}\rp\tools\release"; Flags: dontcopy
Source: "{#Payload}\tools\release\install_record.py"; DestDir: "{tmp}\rp\tools\release"; Flags: dontcopy
Source: "{#Payload}\tools\release\console_feed.py"; DestDir: "{tmp}\rp\tools\release"; Flags: dontcopy
Source: "{#Payload}\tools\release\fetch_toolchain.py"; DestDir: "{tmp}\rp\tools\release"; Flags: dontcopy
Source: "{#Payload}\tools\release\sessions.py"; DestDir: "{tmp}\rp\tools\release"; Flags: dontcopy
Source: "{#Payload}\tools\release\support.py"; DestDir: "{tmp}\rp\tools\release"; Flags: dontcopy
Source: "{#Payload}\tools\release\symbols.py"; DestDir: "{tmp}\rp\tools\release"; Flags: dontcopy
Source: "{#Payload}\tools\release\version_check.py"; DestDir: "{tmp}\rp\tools\release"; Flags: dontcopy
Source: "{#Payload}\tools\kzbuild.py"; DestDir: "{tmp}\rp\tools"; Flags: dontcopy
Source: "{#Payload}\tools\check-game-files.py"; DestDir: "{tmp}\rp\tools"; Flags: dontcopy
Source: "{#Payload}\tools\edition_map.py"; DestDir: "{tmp}\rp\tools"; Flags: dontcopy
Source: "{#Payload}\port\kz1hd\kz_exit.h"; DestDir: "{tmp}\rp\port\kz1hd"; Flags: dontcopy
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
Filename: "{app}\scripts\run.cmd"; WorkingDir: "{app}"; Description: "&Build now in a console (it asks where your game is)"; Flags: postinstall shellexec skipifsilent unchecked; Check: BuildNotDone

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
  CopyPage: TWizardPage;
  CopyBox: TNewComboBox;
  CopyNote: TNewMemo;
  FolderBtn, FileBtn: TNewButton;
  HelpLink, AdvLink: TNewStaticText;
  DirNoteShown: Boolean;   { the update note is set once: ShowDirNote moves the controls under it each time }
  FoundLooked: Boolean;    { the search for a copy ran once, when the page was first shown }
  Updating: Boolean;       { the box is filled by the code, not typed in: OnChange keeps the check }
  CopyChecked, CheckedDir: String;   { the answer (and install folder) the note was made for }
  FoundFill: String;       { the answer the search filled in: shown as found, looked at when the player presses Next }
  CopyOK, CopyBlock: Boolean;
  CopyProblem, RapPath: String;
  FilesMode: Boolean;      { Advanced: the decrypted files (FGame, FEboot, FPsarc) instead of a copy }
  FGame, FEboot, FPsarc: String;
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

{ One command-line argument in double quotes, read back whole by the Microsoft C runtime (Python's argv): a
  backslash right before the closing quote would escape it (E:\ gave E:" and the rest of the line), so the trailing
  backslashes are doubled. Paths hold no double quote (Windows refuses it in a name). }
function Quote(S: String): String;
var
  I: Integer;
begin
  I := Length(S);
  while (I > 0) and (S[I] = '\') do begin
    S := S + '\';
    I := I - 1;
  end;
  Result := '"' + S + '"';
end;

{ The value of a whole "key=value" line of oneq.py's --out file (values may hold spaces); '' if none }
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
  if Key = 'file' then Exit;   { always the last field: the rest of the line, as names have spaces }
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

{ Advanced, decrypted files: the folder that holds PARAM.SFO, whichever level was picked: NPUA80856 (or NPEA00418)
  itself, or the folder it is in }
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

function GameProblem(Dir: String): String;
var
  Id: String;
begin
  Result := '';
  if not FileExists(AddBackslash(Dir) + 'PARAM.SFO') then begin
    Result := 'No PARAM.SFO in this folder. Pick the installed game folder: it has PARAM.SFO and USRDIR in it. ' +
      'Or close this and answer "Where is your game?" with your copy: the port makes the decrypted files itself.';
    Exit;
  end;
  Id := SfoField(AddBackslash(Dir) + 'PARAM.SFO', 'TITLE_ID');
  if (Id <> '{#TitleId}') and (Id <> '{#EuTitleId}') and (Id <> 'BCES01743') then
    Result := 'This is not Killzone HD: its PARAM.SFO says title ' + Id + '. The port needs {#TitleId} (USA) or ' +
      '{#EuTitleId} or BCES01743 (Europe).';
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
    if (M = 'SCE' + #0) or ((Kind = 'PSAR') and (CompareText(ExtractFileExt(Path), '.edat') = 0)) then
      Result := Name + ': this file is still encrypted. Answer "Where is your game?" with your copy instead: the ' +
        'port makes the decrypted files itself.'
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
  Result := GameProblem(FGame);
  if Result <> '' then Result := Result + #13#10;
  P := FileProblem(FEboot, 'EBOOT.elf', 'ELF', StrToInt64('{#EbootSize}'));
  if P <> '' then Result := Result + P + #13#10;
  { The decrypted archive is required: the port opens no .edat itself (patch 4023, since 0.9.0) }
  P := FileProblem(FPsarc, 'data_ps3.psarc', 'PSAR', StrToInt64('{#PsarcSize}'));
  if P <> '' then Result := Result + P + #13#10;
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

{ An NVIDIA graphics driver is installed (its API library, which every NVIDIA driver puts in System32): only then is
  the DLSS question asked (an RTX card needs one) }
function NvidiaPresent: Boolean;
begin
  Result := FileExists(ExpandConstant('{sys}\nvapi64.dll'));
end;

{ firstrun.py's --dlss answer: the box, or /DLSS=accept on a silent install }
function DlssChoice: String;
begin
  if DlssCheck.Checked then Result := 'accept' else Result := 'decline';
end;

{ A value from the command line (/COPY= and the others), else the last install's }
function Pick(Param, Prev: String): String;
begin
  Result := ExpandConstant('{param:' + Param + '|}');
  if Result = '' then Result := GetPreviousData(Prev, '');
end;

{ The answer in the box, without the spaces and quotes a pasted path may bring }
function Answer: String;
begin
  Result := RemoveQuotes(Trim(CopyBox.Text));
end;

procedure SetBox(Text: String);
begin
  Updating := True;
  CopyBox.Text := Text;
  Updating := False;
end;

{ tools/release/oneq.py (the one question's helper) with the bundled Python, from the tmp folder (rp), before anything is
  installed: its key=value lines (oneq.py writes --out in one rename, UTF-8 with a BOM, first line oneq=1). A
  progress page while it is unpacked and runs (a second or two; a disc image or a package is read a little): the
  wizard keeps answering. False when it did not answer in 60 s. }
function RunHelper(Params, Title: String; var Lines: TArrayOfString): Boolean;
var
  Py, Res: String;
  RC, Waited: Integer;
  Wait: TOutputProgressWizardPage;
begin
  Res := ExpandConstant('{tmp}\rp\oneq-answer.txt');
  DeleteFile(Res);   { a second answer must not read the first one's }
  Wait := CreateOutputProgressPage('Your game', Title);
  Wait.ProgressBar.Style := npbstMarquee;
  Wait.Show;
  try
    try
      ExtractTemporaryFiles('{tmp}\rp\*');
    except
      Log('oneq: the helper could not be unpacked: ' + GetExceptionMessage);
    end;
    Py := ExpandConstant('{tmp}\rp\python\python.exe');
    if Exec(Py, Quote(ExpandConstant('{tmp}\rp\tools\release\oneq.py')) + ' ' + Params + ' --out ' + Quote(Res),
            ExpandConstant('{tmp}\rp'), SW_HIDE, ewNoWait, RC) then begin
      Waited := 0;
      while not FileExists(Res) and (Waited < 1200) do begin
        Sleep(50);
        Wait.SetProgress(0, 0);   { lets the window repaint and answer }
        Waited := Waited + 1;
      end;
    end;
  finally
    Wait.Hide;
  end;
  Result := LoadStringsFromFile(Res, Lines);
  if not Result then Log('oneq: ' + Params + ': no answer in 60 s');
end;

{ What the note on the page was made for: the answer, its .rap and the DLSS box (its download line) }
function CheckKey: String;
begin
  Result := Answer + '|' + RapPath + '|' + DlssChoice;
end;

{ The page's button: Next until the answer has been looked at and can be used (what was found and the confirmation
  are on the page), then Install }
procedure SetCopyButton;
begin
  if WizardForm.CurPageID <> CopyPage.ID then Exit;
  if CopyOK and (CopyChecked = CheckKey) and (CheckedDir = WizardDirValue) then
    WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall)
  else
    WizardForm.NextButton.Caption := SetupMessage(msgButtonNext);
end;

{ The search before the question (intake.py find: RPCS3's usual places and its game list, the root of each drive; no
  wide search): the box's list. Exactly one copy found, and nothing answered yet: it is the answer. Hint: an RPCS3
  folder the player picked (Advanced). }
procedure FindCopies(Hint: String);
var
  Lines: TArrayOfString;
  I, N: Integer;
  P, First, Ed: String;
begin
  FoundLooked := True;
  P := 'find';
  if Hint <> '' then P := P + ' --hint ' + Quote(Hint);
  if not RunHelper(P, 'Looking for your game...', Lines) then Exit;
  CopyBox.Items.Clear;
  N := 0;
  First := '';
  for I := 0 to GetArrayLength(Lines) - 1 do
    if Pos('copy=', Lines[I]) = 1 then begin
      P := Copy(Lines[I], 6, MaxInt);
      if (N = 0) and (Pos('|', P) > 0) then Ed := Copy(P, Pos('|', P) + 1, MaxInt);
      if Pos('|', P) > 0 then P := Copy(P, 1, Pos('|', P) - 1);
      CopyBox.Items.Add(P);
      if N = 0 then First := P;
      N := N + 1;
    end;
  Log('oneq: ' + IntToStr(N) + ' copies found');
  if (N = 1) and ((Answer = '') or (Hint <> '')) then SetBox(First);
  if (N = 1) and (Answer = First) then begin
    FoundFill := First;
    if Ed = '' then Ed := 'Killzone HD';
    CopyNote.Text := 'Found on this PC: ' + Ed + '. Press Next to use it, or pick another copy.';
  end else if N > 1 then
    CopyNote.Text := 'Found ' + IntToStr(N) + ' copies on this PC: open the list to choose one.';
  if (N = 0) and (Hint <> '') then
    MsgBox('No Killzone HD was found in that RPCS3. Install the game in that RPCS3 first, or answer the question ' +
      'with your copy.', mbError, MB_OK);
end;

procedure CheckCopy; forward;

{ The confirmation's line for NVIDIA DLSS, when its box is ticked }
function DlssLine: String;
begin
  Result := 'Download: NVIDIA DLSS, from NVIDIA''s own repository, during the build (you accepted its licence).';
end;

{ What was found, and the confirmation: the edition, what is downloaded, the space, the time and the PC check's
  warnings (oneq.py check: intake.py and precheck.py), on the page }
procedure LookAtCopy;
var
  Lines: TArrayOfString;
  I: Integer;
  P, Note, L: String;
  Dlss: Boolean;
begin
  CopyOK := False;
  CopyBlock := False;
  CopyProblem := '';
  if FilesMode then
    P := 'check ' + Quote(FGame) + ' --decrypted'
  else begin
    P := 'check ' + Quote(Answer);
    if RapPath <> '' then P := P + ' --rap ' + Quote(RapPath);
  end;
  P := P + ' --root ' + Quote(WizardDirValue);
  CopyChecked := CheckKey;
  CheckedDir := WizardDirValue;
  if not RunHelper(P, 'Looking at your game...', Lines) then begin
    CopyProblem := 'Your game could not be looked at (the setup log says more). Try again, or pick it again.';
    CopyNote.Text := CopyProblem;
    CopyChecked := '';
    Exit;
  end;
  { A PlayStation Store package without its licence: intake.py says need_rap=1 with code=no_rap (as a problem), so
    the .rap is asked for whatever the result }
  if (ResultValue(Lines, 'need_rap') = '1') and
     ((ResultValue(Lines, 'code') = 'no_rap') or (ResultValue(Lines, 'result') = 'ok')) and (RapPath = '') then begin
    MsgBox('This is a PlayStation Store package. Pick its licence file (.rap) next.', mbInformation, MB_OK);
    if GetOpenFileName('The licence file (.rap) of your package', RapPath, ExtractFileDir(Answer),
                       'Licence files (*.rap)|*.rap|All files|*.*', 'rap') then
      CheckCopy
    else begin
      CopyProblem := 'This PlayStation Store package needs its licence file (.rap). Keep it in the same folder as ' +
        'the .pkg, or pick it when asked.';
      CopyNote.Text := CopyProblem;
    end;
    Exit;
  end;
  if ResultValue(Lines, 'result') <> 'ok' then begin
    CopyProblem := ResultValue(Lines, 'message');
    if CopyProblem = '' then CopyProblem := 'That is not a copy of Killzone HD the port can use.';
    CopyNote.Text := CopyProblem + #13#10#13#10 + 'Not sure what to pick? Press "I don''t know what to pick".';
    Log('oneq: ' + ResultValue(Lines, 'kind') + ' ' + ResultValue(Lines, 'code'));
    Exit;
  end;
  { oneq.py's lines (what was found, what is downloaded, the space, the time, the warnings), with NVIDIA DLSS's
    download after the other downloads when its box is ticked }
  Note := '';
  Dlss := DlssCheck.Checked;
  for I := 0 to GetArrayLength(Lines) - 1 do
    if Pos('line=', Lines[I]) = 1 then begin
      L := Copy(Lines[I], 6, MaxInt);
      if Dlss and (Pos('Found:', L) <> 1) and (Pos('Download:', L) <> 1) then begin
        Note := Note + DlssLine + #13#10;
        Dlss := False;
      end;
      Note := Note + L + #13#10;
    end;
  if Dlss then Note := Note + DlssLine + #13#10;
  CopyBlock := ResultValue(Lines, 'block') = '1';
  if CopyBlock then begin
    CopyProblem := Note + #13#10 + 'Fix the problem above, then press Next again.';
    Note := Note + #13#10 + 'Fix the problem above, then press Next again.';
  end else
    Note := Note + #13#10 + 'Press Install to start.';
  CopyOK := not CopyBlock;
  CopyNote.Text := Note;
  Log('oneq: ' + ResultValue(Lines, 'kind') + ', edition ' + ResultValue(Lines, 'edition') + ', block ' +
    ResultValue(Lines, 'block'));
end;

procedure CheckCopy;
begin
  LookAtCopy;
  SetCopyButton;
end;

procedure CopyChange(Sender: TObject);
begin
  if Updating then Exit;
  FilesMode := False;
  RapPath := '';
  CopyOK := False;
  CopyNote.Text := 'Press Next: setup first shows what it found.';
  SetCopyButton;
end;

procedure FolderClick(Sender: TObject);
var
  D: String;
begin
  D := Answer;
  if BrowseForFolder('Where is your game? Pick its folder.', D, False) then begin
    FilesMode := False;
    RapPath := '';
    SetBox(D);
    CheckCopy;
  end;
end;

procedure FileClick(Sender: TObject);
var
  F: String;
begin
  F := '';
  if GetOpenFileName('Where is your game? Pick its .pkg or .iso file.', F, '',
                     'Game files (*.pkg, *.iso)|*.pkg;*.iso|All files|*.*', 'pkg') then begin
    FilesMode := False;
    RapPath := '';
    SetBox(F);
    CheckCopy;
  end;
end;

{ "I don't know what to pick": what to pick for each kind of copy (oneq.py HELP_ROWS; tools/tests/test_setup.py checks
  they agree). The guide is a button: a message box cuts a long address off and it cannot be clicked there. }
procedure HelpClick(Sender: TObject);
var
  T: String;
  RC: Integer;
begin
  T :=
    '- Killzone HD installed in RPCS3: It is found by itself. If it was not, pick your RPCS3 folder (where ' +
    'rpcs3.exe is).' + #13#10 +
    '- The Killzone Trilogy disc, copied to this PC: The disc''s folder (it has PS3_EXTRA in it), or the file ' +
    'DATA000.PKG.' + #13#10 +
    '- The European Killzone HD disc (BCES-01743): The disc''s folder (it has PS3_GAME in it).' + #13#10 +
    '- A disc image: The .iso file.' + #13#10 +
    '- A PlayStation Store download: The .pkg file. If its .rap licence file is not in the same folder, you are ' +
    'asked for it.' + #13#10 +
    '- A game folder copied from a PS3: That folder (it has PARAM.SFO and USRDIR in it).' + #13#10#13#10 +
    'Not sure? Pick the top folder of your copy. You see what was found before anything happens.';
  if TaskDialogMsgBox('What to pick, for each kind of copy', T, mbInformation, MB_OKCANCEL, ['Open the full guide in your browser', 'Close'], 0) = IDOK then
    ShellExec('open', '{#InstallDoc}', '', '', SW_SHOWNORMAL, ewNoWait, RC);
end;

{ "Advanced": an RPCS3 in another place (the search runs there), or the decrypted files (three picks) }
procedure AdvClick(Sender: TObject);
var
  R: Integer;
  D, G, E, A, P: String;
begin
  R := TaskDialogMsgBox('Advanced', 'Most players never need this.', mbConfirmation, MB_YESNOCANCEL, ['My RPCS3 is in another place', 'I have decrypted files (EBOOT.elf and data_ps3.psarc)'], 0);
  if R = IDYES then begin
    D := '';
    if BrowseForFolder('Your RPCS3 folder (where rpcs3.exe is):', D, False) then begin
      FindCopies(D);
      if CopyBox.Items.Count = 1 then CheckCopy;
    end;
  end else if R = IDNO then begin
    G := FGame;
    if not BrowseForFolder('Your installed game folder (it has PARAM.SFO and USRDIR in it):', G, False) then Exit;
    E := FEboot;
    if not GetOpenFileName('Your decrypted EBOOT.elf', E, G, 'ELF files (*.elf)|*.elf|All files|*.*', 'elf') then Exit;
    A := FPsarc;
    if not GetOpenFileName('Your decrypted data_ps3.psarc', A, ExtractFileDir(E),
                           'PSARC files (*.psarc)|*.psarc|All files|*.*', 'psarc') then Exit;
    FGame := ResolveGame(G);
    FEboot := E;
    FPsarc := A;
    P := FilesProblem;
    if P <> '' then begin
      MsgBox(P + #13#10 + 'What each file must be: {#FilesDoc}', mbError, MB_OK);
      Exit;
    end;
    FilesMode := True;
    SetBox(FGame);
    CheckCopy;
  end;
end;

function LinkLabel(Page: TWizardPage; Caption: String; Left, Top: Integer; Click: TNotifyEvent): TNewStaticText;
begin
  Result := TNewStaticText.Create(Page);
  Result.Parent := Page.Surface;
  Result.Left := Left;
  Result.Top := Top;
  Result.Caption := Caption;
  Result.Font.Style := Result.Font.Style + [fsUnderline];
  Result.Font.Color := clHighlight;
  Result.Cursor := crHand;
  Result.OnClick := Click;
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

procedure InitializeWizard;
var
  Hint: TNewStaticText;
  W: Integer;
begin
  { Modern style puts the header image flush with the window's right edge: move it 8 px in, and the page title and
    description, which end where the image starts, with it }
  WizardForm.WizardSmallBitmapImage.Left := WizardForm.WizardSmallBitmapImage.Left - ScaleX(8);
  WizardForm.PageNameLabel.Width := WizardForm.PageNameLabel.Width - ScaleX(8);
  WizardForm.PageDescriptionLabel.Width := WizardForm.PageDescriptionLabel.Width - ScaleX(8);
  CreateDlssPage(wpSelectTasks);
  { The one question, what was found and Install, on one page (the last before the install: DisableReadyPage) }
  CopyPage := CreateCustomPage(DlssPage.ID, 'Your game', 'Where is your game?');
  Hint := TNewStaticText.Create(CopyPage);
  Hint.Parent := CopyPage.Surface;
  Hint.AutoSize := False;
  Hint.WordWrap := True;
  Hint.Width := CopyPage.SurfaceWidth;
  Hint.Caption := 'Pick a folder, a .pkg file or an .iso file. A copy found on this PC is filled in. Your files are ' +
    'only read.';
  Hint.AdjustHeight;
  W := ScaleX(72);
  CopyBox := TNewComboBox.Create(CopyPage);
  CopyBox.Parent := CopyPage.Surface;
  CopyBox.Top := Hint.Top + Hint.Height + ScaleY(8);
  CopyBox.Width := CopyPage.SurfaceWidth - 2 * (W + ScaleX(6));
  CopyBox.OnChange := @CopyChange;
  FolderBtn := TNewButton.Create(CopyPage);
  FolderBtn.Parent := CopyPage.Surface;
  FolderBtn.Left := CopyBox.Left + CopyBox.Width + ScaleX(6);
  FolderBtn.Top := CopyBox.Top - ScaleY(1);
  FolderBtn.Width := W;
  FolderBtn.Height := ScaleY(23);
  FolderBtn.Caption := '&Folder...';
  FolderBtn.OnClick := @FolderClick;
  FileBtn := TNewButton.Create(CopyPage);
  FileBtn.Parent := CopyPage.Surface;
  FileBtn.Left := FolderBtn.Left + W + ScaleX(6);
  FileBtn.Top := FolderBtn.Top;
  FileBtn.Width := W;
  FileBtn.Height := ScaleY(23);
  FileBtn.Caption := 'F&ile...';
  FileBtn.OnClick := @FileClick;
  HelpLink := LinkLabel(CopyPage, 'I don''t know what to pick', 0, CopyBox.Top + CopyBox.Height + ScaleY(8),
                        @HelpClick);
  AdvLink := LinkLabel(CopyPage, 'Advanced...', HelpLink.Left + HelpLink.Width + ScaleX(24), HelpLink.Top,
                       @AdvClick);
  { What was found, and the confirmation: a read-only box that scrolls, as warnings can be longer than the room left
    on the page (#202: the reasons were cut off) }
  CopyNote := TNewMemo.Create(CopyPage);
  CopyNote.Parent := CopyPage.Surface;
  CopyNote.Top := HelpLink.Top + HelpLink.Height + ScaleY(8);
  CopyNote.Width := CopyPage.SurfaceWidth;
  CopyNote.Height := CopyPage.SurfaceHeight - CopyNote.Top;
  CopyNote.ReadOnly := True;
  CopyNote.WordWrap := True;
  CopyNote.ScrollBars := ssVertical;
  CopyNote.TabStop := False;
  CopyNote.Text := '';
  { The answer: /COPY= (or 0.8.x's /DISC=) or the last install's; /GAME= with /EBOOT= and /PSARC= are the decrypted
    files (Advanced) }
  FGame := Pick('GAME', 'Game');
  FEboot := Pick('EBOOT', 'Eboot');
  FPsarc := Pick('PSARC', 'Psarc');
  RapPath := Pick('RAP', 'Rap');
  FilesMode := (FGame <> '') and (FEboot <> '') and (ExpandConstant('{param:COPY|}') = '') and
    (ExpandConstant('{param:DISC|}') = '') and (ExpandConstant('{param:RPCS3|}') = '') and
    ((ExpandConstant('{param:GAME|}') <> '') or (GetPreviousData('Source', '') = 'files'));
  { The command line first, then the last install's answer. 0.8.x's /DISC= and /RPCS3= (an RPCS3 folder: intake.py
    takes the game installed in it) are answers too; an upgrade from 0.8.x keeps what its source was: the disc it
    built from (Source=disc), or the RPCS3 folder picked then (Source=rpcs3; none picked: the search finds it). The
    disc field of an RPCS3 install is not filled in, as it would hide the copy found. }
  if FilesMode then
    SetBox(FGame)
  else if ExpandConstant('{param:COPY|}') <> '' then
    SetBox(ExpandConstant('{param:COPY|}'))
  else if ExpandConstant('{param:DISC|}') <> '' then
    SetBox(ExpandConstant('{param:DISC|}'))
  else if ExpandConstant('{param:RPCS3|}') <> '' then
    SetBox(ExpandConstant('{param:RPCS3|}'))
  else if GetPreviousData('Copy', '') <> '' then
    SetBox(GetPreviousData('Copy', ''))
  else if GetPreviousData('Source', '') = 'disc' then
    SetBox(GetPreviousData('Disc', ''))
  else if GetPreviousData('Source', '') = 'rpcs3' then
    SetBox(GetPreviousData('Rpcs3Dir', ''));
  { unticked unless the player accepted before (an upgrade) or passed /DLSS=accept }
  DlssCheck.Checked := CompareText(Pick('DLSS', 'Dlss'), 'accept') = 0;
  { no NVIDIA driver, no question: an earlier yes is not used unseen (/DLSS=accept still is) }
  if not NvidiaPresent and (ExpandConstant('{param:DLSS|}') = '') then DlssCheck.Checked := False;
end;

procedure RegisterPreviousData(PreviousDataKey: Integer);
begin
  if FilesMode then
    SetPreviousData(PreviousDataKey, 'Source', 'files')
  else
    SetPreviousData(PreviousDataKey, 'Source', 'copy');
  if FilesMode then SetPreviousData(PreviousDataKey, 'Copy', '') else SetPreviousData(PreviousDataKey, 'Copy', Answer);
  SetPreviousData(PreviousDataKey, 'Rap', RapPath);
  SetPreviousData(PreviousDataKey, 'Game', FGame);
  SetPreviousData(PreviousDataKey, 'Eboot', FEboot);
  SetPreviousData(PreviousDataKey, 'Psarc', FPsarc);
  SetPreviousData(PreviousDataKey, 'Dlss', DlssChoice);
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
  if CurPageID = CopyPage.ID then begin
    if FilesMode then begin
      FGame := MovedPath(FGame);
      FEboot := MovedPath(FEboot);
      FPsarc := MovedPath(FPsarc);
    end;
    if not FoundLooked then FindCopies('');
    { an answer given before (the last install's, /COPY=) is looked at now; the one the search filled in waits for
      Next, with its "Found on this PC" note }
    if (Answer <> '') and (Answer <> FoundFill) and ((CopyChecked <> CheckKey) or (CheckedDir <> WizardDirValue)) then
      CheckCopy;
    SetCopyButton;
  end;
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
  end else if CurPageID = CopyPage.ID then begin
    if Answer = '' then begin
      MsgBox('Where is your game? Pick its folder, its .pkg or its .iso first (Folder... or File...). Not sure? ' +
        'Press "I don''t know what to pick".', mbInformation, MB_OK);
      Result := False;
    end else if (CopyChecked <> CheckKey) or (CheckedDir <> WizardDirValue) then begin
      { a new answer: what was found comes first (the button then reads Install), and Install starts on the next
        press }
      CheckCopy;
      Result := False;
    end else if not CopyOK then begin
      { the player fixed the problem (freed space, closed programs) and presses again: look again first }
      CheckCopy;
      if not CopyOK and (CopyProblem <> '') then MsgBox(CopyProblem, mbError, MB_OK);
      Result := False;
    end;
  end;
end;

{ Silent installs never press Next: the page is skipped, and the answer is checked by the build itself. The DLSS
  page only with an NVIDIA driver (NvidiaPresent). "Your game" only with "Build now": without it the launcher's first
  start asks the question (once: setup keeps only decrypted files, firstrun.py --save-paths), so it is not asked here
  too. }
function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (WizardSilent and ((PageID = CopyPage.ID) or (PageID = DlssPage.ID))) or
    ((PageID = DlssPage.ID) and not NvidiaPresent) or
    ((PageID = CopyPage.ID) and not WizardIsTaskSelected('buildnow'));
end;

{ Something to build from; silent installs with nothing given (or decrypted files that are not right) build nothing }
function FilesReady: Boolean;
var
  P: String;
begin
  if not FilesMode then begin
    Result := Answer <> '';   { firstrun.py --copy checks the copy itself }
    if not Result then Log('build: no game given');
    Exit;
  end;
  P := FilesProblem;
  Result := P = '';
  if not Result then Log('game files: ' + P);
end;

{ firstrun.py's options for the answer: --copy PATH [--rap FILE] (intake.py makes the copy ready), or the decrypted
  files }
function PathArgs: String;
begin
  Result := '';
  if FilesMode then begin
    if FGame <> '' then Result := Result + ' --game ' + Quote(FGame);
    if FEboot <> '' then Result := Result + ' --eboot ' + Quote(FEboot);
    if FPsarc <> '' then Result := Result + ' --psarc ' + Quote(FPsarc);
    Exit;
  end;
  if Answer = '' then Exit;
  Result := ' --copy ' + Quote(RemoveBackslashUnlessRoot(Answer));
  if RapPath <> '' then Result := Result + ' --rap ' + Quote(RapPath);
end;

{ The file firstrun.py's first step (making the copy ready) is on (its PROGRESS line's file=) }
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
  if Name = 'copy' then Result := 'Getting your game ready'
  else if Name = 'rpcs3' then Result := 'Decrypting copies with your RPCS3'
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
          if ((Name = 'copy') or (Name = 'rpcs3') or (Name = 'disc')) and (Field(L, 'file') <> '') then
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
  { a copy's paths are saved when it has been made ready (firstrun.py --copy); the decrypted files now }
  if not FilesMode or (PathArgs = '') then Exit;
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
  if DirExists(Data) and AskDelete(Data + #13#10 +
    'Every Project Vekta install on this PC that is not portable uses them.') then DelTree(Data, True, True, True);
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
