#ifndef ProductId
  #define ProductId "CherryQStudio.QonicPlayer.Desktop"
#endif
#define AppKey "Software\Microsoft\Windows\CurrentVersion\Uninstall\" + ProductId + "_is1"
#define Label "Qonic Player"
#define ReleaseName Label + " " + Version
#define Player "{app}\Player\QonicPlayer.exe"
#define Home "{app}\Player"
#define OwnerDir "{app}\Maintenance"

[Setup]
AppId={#ProductId}
AppName={#Label}
AppVersion={#Version}
AppVerName={#ReleaseName}
AppPublisher=Cherry Q
VersionInfoCompany=Cherry Q
VersionInfoDescription={#ReleaseName} 安装程序
VersionInfoProductName={#Label}
VersionInfoProductVersion={#WinVer}
VersionInfoProductTextVersion={#Version}
VersionInfoVersion={#WinVer}
VersionInfoTextVersion={#Version}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
UseSetupLdr=x64
MinVersion=10.0
DefaultDirName={localappdata}\Programs\Qonic Player
DisableWelcomePage=yes
DisableProgramGroupPage=yes
DisableDirPage=no
DisableReadyPage=yes
UsePreviousAppDir=yes
UsePreviousTasks=yes
AllowNetworkDrive=no
AllowUNCPath=no
DirExistsWarning=no
AllowCancelDuringInstall=yes
UninstallFilesDir={#OwnerDir}
UninstallDisplayName={#Label}
UninstallDisplayIcon={#Player}
CloseApplications=no
RestartApplications=no
SetupMutex=Local\{#ProductId}.Setup
ChangesAssociations=yes
SetupIconFile={#Assets}\Qonic.ico
WizardSmallImageFile={#Assets}\glyph.png
WizardImageFile={#Assets}\cover.png
WizardStyle=modern dark polar includetitlebar
WizardSizePercent=110,110
OutputBaseFilename={#SetupName}
Compression=lzma2/fast
SolidCompression=yes
DiskSpanning=no
SetupLogging=no
ShowLanguageDialog=no

[Languages]
Name: "zhcn"; MessagesFile: "{#Assets}\zhcn.isl"

[Messages]
ButtonInstall=立即安装(&I)
ButtonNext=安装选项(&N)
WizardSelectDir=安装 Qonic Player  {#Version}
SelectDirDesc=选择一个本机可写目录。只为当前 Windows 用户安装。
SelectDirLabel3=播放器与音乐库、个人设置和扩展存档分开保存。
SelectDirBrowseLabel=安装位置
WizardSelectTasks=自定义安装
SelectTasksDesc=选择快捷方式和文件关联。可在以后的安装中更改。
SelectTasksLabel2=不会更改你的默认音乐播放器。
FinishedHeadingLabel=准备好听音乐了
FinishedLabel=Qonic Player {#Version} 已安装完成。可以添加本地音乐文件夹，或直接打开一首歌。
ConfirmUninstall=要卸载 %1 吗？%n%n将保留音乐库、歌单、设置、历史和扩展档案。若要清除登录凭据，请先在相应扩展中退出账号。

[Tasks]
Name: "startmenu"; Description: "创建开始菜单入口"; GroupDescription: "快捷方式"
Name: "desktop"; Description: "创建桌面快捷方式"; GroupDescription: "快捷方式"
Name: "extensions"; Description: "用 Qonic Player 预览 .qonicext 扩展包"; GroupDescription: "文件关联"
Name: "audio"; Description: "注册为可选音频播放器（打开方式）"; GroupDescription: "文件关联"; Flags: unchecked

[Files]
; Never let Inno's historical file log delete a newer ZIP payload or a user's files.
Source: "{#Payload}\*"; DestDir: "{app}\Incoming"; Flags: recursesubdirs ignoreversion uninsneveruninstall
Source: "{#Assets}\files.lst"; DestDir: "{#OwnerDir}"; DestName: "{#Index}.lst"; Flags: ignoreversion uninsneveruninstall; AfterInstall: ActivatePayload

[Run]
Filename: "{#Player}"; WorkingDir: "{#Home}"; Description: "启动 Qonic Player"; Flags: nowait postinstall skipifsilent

[Code]
#include "ownership.iss"
#include "shell.iss"

procedure InitializeWizard;
begin
  WizardForm.PageNameLabel.Font.Color := $B3DB62;
  WizardForm.PageNameLabel.Font.Style := [fsBold];
  WizardForm.DirEdit.Font.Size := 10;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpSelectTasks then WizardForm.NextButton.Caption := '立即安装(&I)'
  else if CurPageID = wpSelectDir then WizardForm.NextButton.Caption := '安装选项(&N)';
end;

procedure CurStepChanged(Step: TSetupStep);
begin
  if Step = ssPostInstall then begin
    Completed := True;
    RegWriteStringValue(HKCU64, '{#AppKey}', 'QonicIndex', '{#Index}');
    ApplyShell;
    RetirePayload;
  end;
end;

procedure DeinitializeSetup;
begin
  if not Completed then UndoActivation;
end;

function InitializeUninstall: Boolean;
begin
  Result := CanRemove;
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
begin
  if Step = usUninstall then begin
    ReleaseShell;
    RemoveOwned;
  end;
end;
