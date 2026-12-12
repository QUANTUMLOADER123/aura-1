# Windows: сборка, установка и распространение приложений

Категория: разработка · Windows, MSI, MSIX, Inno Setup, CI

## Чем собирать

| Стек | Инструмент сборки | Артефакт |
|---|---|---|
| C/C++ | MSVC (cl.exe), CMake, Ninja | `.exe`, `.dll` |
| C#/.NET | `dotnet publish` | `.exe`, single-file |
| Rust | `cargo build --release` | `.exe` |
| Go | `go build` | `.exe` |
| Python | PyInstaller / Nuitka | `.exe` |
| Electron | electron-builder | NSIS / MSIX |

Кросс-компиляция на Linux для Windows: `x86_64-w64-mingw32-gcc` (MinGW),
`cargo build --target x86_64-pc-windows-gnu`.

## CMake + MSVC

```cmake
cmake_minimum_required(VERSION 3.20)
project(AuraApp CXX)
set(CMAKE_CXX_STANDARD 20)

add_executable(app WIN32 src/main.cpp)      # WIN32 = без консоли
target_link_libraries(app PRIVATE user32 gdi32)
```

```cmd
cmake -B build -G "Visual Studio 17 2022" -A x64
cmake --build build --config Release
```

## .NET: публикация

```bash
# framework-dependent (нужен .NET Runtime)
dotnet publish -c Release -o out

# self-contained, один файл (без установленного .NET)
dotnet publish -c Release -r win-x64 --self-contained true `
    -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true

# AOT (быстрый старт, маленький размер, без JIT)
dotnet publish -c Release -r win-x64 -p:PublishAot=true
```

Свойства в `.csproj`:

```xml
<PropertyGroup>
  <OutputType>WinExe</OutputType>
  <TargetFramework>net8.0-windows</TargetFramework>
  <UseWPF>true</UseWPF>
  <Nullable>enable</Nullable>
  <ApplicationIcon>app.ico</ApplicationIcon>
  <Version>1.0.0</Version>
  <Company>Aura</Company>
  <AssemblyTitle>Aura App</AssemblyTitle>
</PropertyGroup>
```

## Inno Setup (рекомендую для exe)

```iss
[Setup]
AppName=Aura
AppVersion=1.0.0
DefaultDirName={autopf}\Aura
DefaultGroupName=Aura
OutputBaseFilename=AuraSetup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=app.ico
UninstallDisplayIcon={app}\app.exe

[Files]
Source: "out\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\Aura"; Filename: "{app}\app.exe"
Name: "{autodesktop}\Aura"; Filename: "{app}\app.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Ярлык на рабочем столе"

[Run]
Filename: "{app}\app.exe"; Description: "Запустить Aura"; Flags: nowait postinstall skipifsilent

[Registry]
Root: HKCU; Subkey: "Software\Aura"; ValueType: string; ValueName: "InstallPath"; \
    ValueData: "{app}"; Flags: uninsdeletekey
```

Сборка: `iscc setup.iss` (бесплатно, один exe-инсталлятор).

## WiX Toolset (MSI)

Для корпоративного развёртывания (group policy, msiexec):

```xml
<Wix xmlns="http://wixtoolset.org/schemas/v4/wxs">
  <Package Name="Aura" Manufacturer="Aura" Version="1.0.0" UpgradeCode="GUID">
    <MajorUpgrade DowngradeErrorMessage="Новее уже установлена." />
    <StandardDirectory Id="ProgramFiles64Folder">
      <Directory Id="INSTALLFOLDER" Name="Aura" />
    </StandardDirectory>
    <ComponentGroup Id="Files" Directory="INSTALLFOLDER">
      <Files Include="out\**" />
    </ComponentGroup>
  </Package>
</Wix>
```

```cmd
msiexec /i Aura.msi /qn           :: тихая установка
msiexec /x Aura.msi /qn           :: удаление
msiexec /i Aura.msi /l*v log.txt  :: лог
```

## MSIX

- современная упаковка, sandbox, автообновление;
- требует подписи; в Store — автоматически;
- создание: `makeappx pack /d folder /p app.msix`;
- подпись: `signtool sign /fd SHA256 /a app.msix` (сертификат в хранилище);
- установка самоподписанного — только с сертификатом в `Trusted Root`.

## Подпись кода

```cmd
signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 ^
    /sha1 <thumbprint> app.exe
```

- **OV-сертификат** — SmartScreen предупреждает до набора репутации;
- **EV-сертификат** — репутация сразу, но дороже (токен/HSM);
- **timestamp** обязателен — иначе подпись «истечёт» вместе с сертификатом.

## Автозапуск и фоновый режим

| Способ | Ключ реестра / механизм | Комментарий |
|---|---|---|
| Run (пользователь) | `HKCU\...\Run` | простой, без прав |
| Run (машина) | `HKLM\...\Run` | для всех, нужен админ |
| Планировщик | `schtasks` | гибкие условия |
| Служба | SCM | без входа пользователя |
| Task на вход | Task Scheduler | UI-приложение при логине |

```powershell
# добавление в Run
Set-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" `
    -Name "Aura" -Value '"C:\app\app.exe" --tray'

# задача планировщика
schtasks /create /tn "AuraStart" /tr "C:\app\app.exe" /sc onlogon /rl highest /f
```

Не ставь автозапуск без согласия пользователя и **не прячь** его.

## CI для Windows

```yaml
jobs:
  build:
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-dotnet@v4
        with: { dotnet-version: "8.0.x" }
      - run: dotnet publish -c Release -o out
      - uses: actions/upload-artifact@v4
        with: { name: app, path: out }
```

Для подписи в CI — секрет с PFX и паролем (`/f` в signtool),
либо Azure Key Vault + `AzureSignTool`.

## Совместимость

- **WOW64** — 32-битные приложения на 64-битной Windows;
- `Program Files` для 64-бит, `Program Files (x86)` для 32-бит;
- в реестре 32-битные приложения под `WOW6432Node`;
- проверяй архитектуру: `Environment.Is64BitProcess`, `PROCESSOR_ARCHITECTURE`;
- минимальная версия Windows: `_WIN32_WINNT` (0x0A00 = Win10), манифест `dpiAware`;
- **DPI** — включи `PerMonitorV2` в манифесте, иначе размытый текст на HiDPI.

## Распространение

| Канал | Плюсы | Минусы |
|---|---|---|
| Свой сайт | полный контроль | нужна подпись, обновления вручную |
| Microsoft Store | доверие, MSIX | комиссия, ревью |
| winget | `winget install Aura` | нужен манифест + репозиторий |
| Chocolatey | популярен в DevOps | комиссия, сертификат |
| GitHub Releases | бесплатно | SmartScreen при отсутствии подписи |

**winget-манифест:**

```yaml
PackageIdentifier: Aura.App
PackageVersion: 1.0.0
InstallerType: inno
Installers:
  - Architecture: x64
    InstallerUrl: https://example.com/AuraSetup.exe
    InstallerSha256: <sha256>
```

Отправка: `wingetcreate submit` или PR в `microsoft/winget-pkgs`.
