; ============================================================
;  值日安排 · Inno Setup 安装脚本
;  编译：ISCC.exe installer\setup.iss
;  产物：dist\值日安排_安装包_v1.4.1.exe
; ============================================================

#define AppName "值日安排"
#define AppVersion "1.4.1"
#define AppExeName "值日安排.exe"
#define AppPublisher "值日安排"
#define DataDirName "ClassDuty"

[Setup]
AppId={{7C3A1E90-5D24-4F6B-9A18-2E6B0F5C7D31}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppCopyright=Copyright (C) 2026 {#AppPublisher}
VersionInfoVersion=1.4.1.0
VersionInfoDescription={#AppName} 安装程序
DefaultDirName={autopf}\{#DataDirName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
AllowNoIcons=yes
OutputDir=..\dist
OutputBaseFilename=值日安排_安装包_v{#AppVersion}
SetupIconFile=..\app\assets\app.ico
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; 免管理员权限安装（装到当前用户的程序目录），教室电脑双击即可完成
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; 程序运行时会锁定 exe，安装前需要先退出
AppMutex=ClassDuty_Mutex
CloseApplications=yes
RestartApplications=no
LanguageDetectionMethod=uilanguage
ShowLanguageDialog=no

[Languages]
Name: "zh"; MessagesFile: "ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务："; Flags: checkedonce
Name: "autostart"; Description: "开机自动启动（推荐，开机后自动显示今日值日）"; GroupDescription: "附加任务："; Flags: checkedonce

[Files]
Source: "..\dist\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Comment: "查看今日值日安排"
Name: "{group}\卸载 {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Registry]
; 开机自启：写当前用户启动项，程序设置页里也能开关同一项
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; \
    ValueName: "ClassDuty"; ValueData: """{app}\{#AppExeName}"""; \
    Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#AppExeName}"; Description: "立即运行 {#AppName}"; \
    Flags: nowait postinstall skipifsilent

[Code]
function IsAppRunning(): Boolean;
var
  Locator, Wmi, List: Variant;
begin
  Result := False;
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Wmi := Locator.ConnectServer('.', 'root\cimv2');
    List := Wmi.ExecQuery('SELECT ProcessId FROM Win32_Process WHERE Name="' +
                          '{#AppExeName}' + '"');
    Result := List.Count > 0;
  except
    Result := CheckForMutexes('ClassDuty_Mutex');
  end;
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  if IsAppRunning() then
  begin
    if MsgBox('检测到「{#AppName}」正在运行。' + #13#10 + #13#10 +
              '请先在托盘图标上右键退出程序，再点「确定」继续安装。',
              mbError, MB_OKCANCEL) = IDCANCEL then
      Result := False;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{userappdata}\{#DataDirName}');
    if DirExists(DataDir) then
    begin
      if MsgBox('是否同时删除班级值日数据？' + #13#10 + #13#10 +
                '包含小组名单、清洁区设置和轮换记录，位置：' + #13#10 + DataDir + #13#10 + #13#10 +
                '选择「否」将保留数据，以后重新安装可继续使用。',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(DataDir, True, True, True);
    end;
  end;
end;
