; Instalador de yt-descargas (Inno Setup 6). Lo arma empaquetar\construir.ps1.
; Instala para el usuario actual (no pide permisos de administrador).

#ifndef Version
  #define Version "0.0.0"
#endif

[Setup]
AppId={{6B0E3F7A-5C1D-4E8B-9A2F-7D3C1B9E4A60}
AppName=yt-descargas
AppVersion={#Version}
AppVerName=yt-descargas {#Version}
AppPublisher=Nahuel Corsi
DefaultDirName={localappdata}\Programs\yt-descargas
DefaultGroupName=yt-descargas
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=yt-descargas-instalador-{#Version}
SetupIconFile=..\assets\icono.ico
UninstallDisplayIcon={app}\yt-descargas.exe
UninstallDisplayName=yt-descargas
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

[Files]
Source: "..\dist\yt-descargas\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Al actualizar, borrar la versión anterior para no dejar archivos viejos mezclados.
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{group}\yt-descargas"; Filename: "{app}\yt-descargas.exe"; IconFilename: "{app}\yt-descargas.exe"
Name: "{group}\Desinstalar yt-descargas"; Filename: "{uninstallexe}"
Name: "{userdesktop}\yt-descargas"; Filename: "{app}\yt-descargas.exe"; IconFilename: "{app}\yt-descargas.exe"; Tasks: escritorio

[Run]
Filename: "{app}\yt-descargas.exe"; Description: "Abrir yt-descargas"; Flags: nowait postinstall skipifsilent
