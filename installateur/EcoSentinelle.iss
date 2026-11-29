; =============================================================================
; Eco-Sentinelle 1.0 - installateur Windows (Inno Setup 6)
; ENSI - laboratoire RIADI, equipe MeRSI - projet Blue-Reset
;
; Source : ..\dist_pro\EcoSentinelle\ (sortie PyInstaller, mode dossier)
; Compilation : ISCC.exe installateur\EcoSentinelle.iss
;               -> installateur\sortie\EcoSentinelle_Setup_1.0.exe
;
; Contenu des campagnes de demonstration (copie embarquee, utilisee seulement
; quand aucun dossier de projet n'est choisi dans l'application) :
;   - campagnes\<code>\logs\log.txt        journal CupCarbon lu par l'analyse
;   - scenarios\<code>\verite_terrain.json verite terrain lue par l'analyse
;   installes en lecture seule ; rien d'autre de campagnes\ ni de scenarios\.
;
; JAMAIS inclus : .env, supervision_grafana\, donnees_reelles\, sauvegardes.
; La desinstallation ne touche qu'au dossier d'installation {app} : ni au
; dossier du projet, ni a %LOCALAPPDATA%\EcoSentinelle (reglages utilisateur).
; =============================================================================

#define NomApp      "Éco-Sentinelle"
#define VersionApp  "1.0"
#define Editeur     "ENSI · laboratoire RIADI, équipe MeRSI · projet Blue-Reset"
#define ExeApp      "EcoSentinelle.exe"
#define Source      "..\dist_pro\EcoSentinelle"
#define Icone       "{app}\_internal\projet\logo_ecosentinelle.ico"
; Ce qui ne doit jamais entrer dans le setup, ou qu'il soit dans l'arborescence
#define Interdits   ".env,*.env,supervision_grafana,donnees_reelles,sauvegarde*,sauvegardes,backup*,*.bak,*.old"

[Setup]
AppId={{6B1E5C3A-8F2D-4E7B-9A41-EC05E2A1B0C7}
AppName={#NomApp}
AppVersion={#VersionApp}
AppVerName={#NomApp} {#VersionApp}
AppPublisher={#Editeur}
AppCopyright={#Editeur}
VersionInfoVersion=1.0.0.0
VersionInfoCompany={#Editeur}
VersionInfoDescription={#NomApp} - installateur
VersionInfoProductName={#NomApp}
VersionInfoProductVersion=1.0
; Installation par utilisateur, sans droits administrateur :
; {autopf} = %LOCALAPPDATA%\Programs dans ce mode.
PrivilegesRequired=lowest
DefaultDirName={autopf}\EcoSentinelle
DefaultGroupName={#NomApp}
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
ShowLanguageDialog=yes
WizardStyle=modern
SetupIconFile=..\logo_ecosentinelle.ico
UninstallDisplayIcon={app}\{#ExeApp}
UninstallDisplayName={#NomApp}
OutputDir=sortie
OutputBaseFilename=EcoSentinelle_Setup_{#VersionApp}
Compression=lzma2/max
SolidCompression=yes
LZMANumBlockThreads=4
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
fr.DossierProjet=Ce dossier (ou un dossier parent) contient le projet Éco-Sentinelle (fichiers sources).%n%nChoisissez un autre dossier : l'application doit être installée à part, pour que sa désinstallation ne touche jamais au projet.
en.DossierProjet=This folder (or a parent folder) contains the Éco-Sentinelle project (source files).%n%nPlease choose another folder: the application must be installed separately so that uninstalling it never touches the project.
fr.DossierOccupe=Ce dossier n'est pas vide et ne contient pas une installation d'Éco-Sentinelle.%n%nChoisissez un dossier vide ou nouveau.
en.DossierOccupe=This folder is not empty and does not contain an Éco-Sentinelle installation.%n%nPlease choose an empty or new folder.

fr.Lancer=Lancer Éco-Sentinelle
en.Lancer=Launch Éco-Sentinelle

[Tasks]
Name: "bureau"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
; 1) Application complete, sans campagnes\ ni scenarios\ (traites a part), ni elements interdits
Source: "{#Source}\*"; DestDir: "{app}"; \
  Excludes: "\_internal\projet\campagnes,\_internal\projet\scenarios,\_internal\projet\supervision_ml,{#Interdits}"; \
  Flags: ignoreversion recursesubdirs createallsubdirs
; 2) Campagnes de demonstration : uniquement les journaux lus par l'analyse (lecture seule)
Source: "{#Source}\_internal\projet\campagnes\log.txt"; DestDir: "{app}\_internal\projet\campagnes"; \
  Excludes: "{#Interdits}"; Attribs: readonly; \
  Flags: ignoreversion recursesubdirs overwritereadonly uninsremovereadonly
; 3) Verite terrain lue par l'analyse (lecture seule)
Source: "{#Source}\_internal\projet\scenarios\verite_terrain.json"; DestDir: "{app}\_internal\projet\scenarios"; \
  Excludes: "{#Interdits}"; Attribs: readonly; \
  Flags: ignoreversion recursesubdirs overwritereadonly uninsremovereadonly

[Icons]
Name: "{autoprograms}\{#NomApp}"; Filename: "{app}\{#ExeApp}"; WorkingDir: "{app}"; IconFilename: "{#Icone}"
Name: "{autodesktop}\{#NomApp}"; Filename: "{app}\{#ExeApp}"; WorkingDir: "{app}"; IconFilename: "{#Icone}"; Tasks: bureau

[Run]
Filename: "{app}\{#ExeApp}"; Description: "{cm:Lancer}"; WorkingDir: "{app}"; \
  Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Sorties d'analyse ecrites par l'application dans sa copie embarquee, puis le dossier
; d'installation s'il est vide. Uniquement sous {app} (protege par le controle ci-dessous).
Type: filesandordirs; Name: "{app}\_internal\projet\supervision_ml"
Type: filesandordirs; Name: "{app}\_internal"
Type: dirifempty;     Name: "{app}"

[Code]
function DossierVide(const D: String): Boolean;
var
  R: TFindRec;
begin
  Result := True;
  if FindFirst(AddBackslash(D) + '*', R) then
  try
    repeat
      if (R.Name <> '.') and (R.Name <> '..') then
      begin
        Result := False;
        Exit;
      end;
    until not FindNext(R);
  finally
    FindClose(R);
  end;
end;

{ Vrai si D ou l'un de ses 4 parents contient le projet : l'application cherche
  le projet dans le dossier du .exe puis dans 4 parents (EcoSentinelle.py,
  trouver_projet). Installer la-dessous lui ferait utiliser ce projet au lieu
  des campagnes de demonstration, et y ecrire ses resultats d'analyse. }
function DansUnProjet(D: String): Boolean;
var
  i: Integer;
  P: String;
begin
  Result := False;
  D := RemoveBackslashUnlessRoot(D);
  for i := 0 to 4 do
  begin
    if FileExists(AddBackslash(D) + 'detecteur_ml_cupcarbon.py') or
       FileExists(AddBackslash(D) + 'EcoSentinelle.py') then
    begin
      Result := True;
      Exit;
    end;
    P := ExtractFileDir(D);
    if (P = '') or (P = D) then
      Exit;
    D := P;
  end;
end;

// Desinstallation : fermer d'abord les processus Eco-Sentinelle lances depuis le
// dossier d'installation (application, tableau de bord --dashboard, analyses --run),
// sinon leurs DLL verrouillees resteraient sur le disque. Seuls les .exe situes
// sous le dossier d'installation sont vises.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  App: String;
  Code: Integer;
begin
  if CurUninstallStep = usUninstall then
  begin
    App := ExpandConstant('{app}');
    StringChangeEx(App, '''', '''''', True);
    Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
      '-NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "Get-Process EcoSentinelle -ErrorAction SilentlyContinue | ' +
      'Where-Object { $_.Path -like ''' + App + '\*'' } | Stop-Process -Force; Start-Sleep -Seconds 2"',
      '', SW_HIDE, ewWaitUntilTerminated, Code);
  end;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  D: String;
begin
  Result := True;
  if CurPageID = wpSelectDir then
  begin
    D := AddBackslash(WizardDirValue);
    { Jamais dans le dossier du projet ni en dessous (marqueur utilise par l'application) }
    if DansUnProjet(WizardDirValue) then
    begin
      MsgBox(CustomMessage('DossierProjet'), mbError, MB_OK);
      Result := False;
    end
    { Dossier existant non vide : seulement s'il contient deja Eco-Sentinelle }
    else if DirExists(D) and not DossierVide(D) and not FileExists(D + '{#ExeApp}') then
    begin
      MsgBox(CustomMessage('DossierOccupe'), mbError, MB_OK);
      Result := False;
    end;
  end;
end;
