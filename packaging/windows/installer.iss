; 帧记 Windows 安装包（Inno Setup 6，工单 #9）。
; 只装 build/dist/帧记 里那份 onedir 产物；数据目录、媒体和密钥都不在打包路径里。
; 构建命令见同目录 README.md。

#define AppName "帧记"
#define AppExe "帧记.exe"
#define Here AddBackslash(SourcePath)

; 版本号跟 note_transcription/__init__.py 走，build.ps1 会 /DMyAppVersion=... 传进来。
#ifndef MyAppVersion
  #error 请用 packaging\windows\build.ps1 构建，或手动传 /DMyAppVersion=<版本>
#endif

#ifndef DistDir
  #define DistDir "..\..\build\dist\帧记"
#endif

; 许可和图标是可选材料：仓库里有 LICENSE；图标由 packaging/windows/帧记.ico 提供。
#define LicenseFile Here + "..\..\LICENSE"
#define IconFile Here + "帧记.ico"

[Setup]
; 这个 GUID 发出去就不能改，改了卸载程序认不出旧版本。
AppId={{6EB9A419-B08C-4647-8EEE-87BA48D38B5B}
AppName={#AppName}
AppVersion={#MyAppVersion}
AppPublisherURL=https://github.com/AxionMark/Note-Transcription
AppSupportURL=https://github.com/AxionMark/Note-Transcription/issues
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableWelcomePage=no
OutputDir=..\..\build\installer
OutputBaseFilename={#AppName}-{#MyAppVersion}-win64
UninstallDisplayIcon={app}\{#AppExe}
; 普通用户没有管理员权限也能装：默认装进自己的 Programs 目录。
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
#if FileExists(LicenseFile)
LicenseFile={#LicenseFile}
#endif
#if FileExists(IconFile)
SetupIconFile={#IconFile}
#endif

[Languages]
; 想要中文向导，把 Inno Setup Translations 的 ChineseSimplified.isl 放进本目录再编译；
; 不放就是英文向导，装完的界面仍听帧记自己的语言设置。
#if FileExists(Here + "ChineseSimplified.isl")
Name: "chinese"; MessagesFile: "ChineseSimplified.isl"
#endif
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "在桌面创建{#AppName}快捷方式"; GroupDescription: "附加任务："

[Files]
Source: "{#DistDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\卸载 {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "启动 {#AppName}"; Flags: postinstall nowait skipifsilent
