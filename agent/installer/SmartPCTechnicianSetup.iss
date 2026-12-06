#ifndef AppVersion
#define AppVersion "1.0.18"
#endif

#ifndef AppBuildId
#define AppBuildId "dev"
#endif

#define PayloadDir SourcePath + "\..\build\SmartPCTechnicianSetup-" + AppVersion
#define InstallDir "{localappdata}\Programs\SmartPCTechnician\releases\" + AppBuildId

[Setup]
AppId={{4DA8F917-40C3-4BD9-8A0D-3E58CC440B31}
AppName=Smart PC Technician Agent
AppVersion={#AppVersion}
AppPublisher=Smart PC Technician
DefaultDirName={#InstallDir}
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyMemo=yes
CreateAppDir=yes
Uninstallable=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#SourcePath}\..\..\frontend\public\downloads
OutputBaseFilename=SmartPCTechnicianSetup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupLogging=yes
CloseApplications=no

[Languages]
Name: "arabic"; MessagesFile: "compiler:Languages\Arabic.isl"

[Files]
Source: "{#PayloadDir}\SmartPCTechnicianSetup.exe"; DestDir: "{app}"; DestName: "SmartPCTechnicianAgent.exe"; Flags: ignoreversion
Source: "{#PayloadDir}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#PayloadDir}\agent-config.json"; DestDir: "{app}"; Flags: ignoreversion

[Run]
Filename: "{app}\SmartPCTechnicianAgent.exe"; Parameters: "--install"; StatusMsg: "Finishing Smart PC Technician Agent setup..."; Flags: waituntilterminated
