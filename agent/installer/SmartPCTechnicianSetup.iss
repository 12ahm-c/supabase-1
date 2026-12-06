#ifndef AppVersion
#define AppVersion "1.0.15"
#endif

#define PayloadDir SourcePath + "\..\build\SmartPCTechnicianSetup-" + AppVersion

[Setup]
AppId={{4DA8F917-40C3-4BD9-8A0D-3E58CC440B31}
AppName=Smart PC Technician Agent
AppVersion={#AppVersion}
AppPublisher=Smart PC Technician
DefaultDirName={tmp}\SmartPCTechnicianSetup
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyMemo=yes
CreateAppDir=no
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
Source: "{#PayloadDir}\*"; DestDir: "{tmp}\SmartPCTechnicianPayload"; Flags: ignoreversion recursesubdirs createallsubdirs deleteafterinstall

[Run]
Filename: "{tmp}\SmartPCTechnicianPayload\SmartPCTechnicianSetup.exe"; Parameters: "--install"; StatusMsg: "Installing Smart PC Technician Agent..."; Flags: waituntilterminated
