; Instalador para Windows (Inno Setup 6). Rode antes scripts\build_windows.bat.
[Setup]
AppName={{NOME}}
AppVersion=1.0.0
AppPublisher={{EMPRESA}}
DefaultDirName={autopf}\{{NOME}}
DefaultGroupName={{NOME}}
OutputDir=..\dist
OutputBaseFilename={{PACOTE}}-instalador
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
[Files]
Source: "..\dist\{{PACOTE}}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{group}\{{NOME}}"; Filename: "{app}\{{PACOTE}}.exe"
Name: "{autodesktop}\{{NOME}}"; Filename: "{app}\{{PACOTE}}.exe"; Tasks: icone
[Tasks]
Name: "icone"; Description: "Criar atalho na área de trabalho"
[Run]
Filename: "{app}\{{PACOTE}}.exe"; Description: "Abrir {{NOME}}"; Flags: nowait postinstall skipifsilent
