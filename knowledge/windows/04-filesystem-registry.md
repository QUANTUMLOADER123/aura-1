# Windows: файловая система, реестр и системные каталоги

Категория: ОС · Windows, NTFS, реестр, пути

## NTFS: возможности и ограничения

| | FAT32 | exFAT | NTFS | ReFS |
|---|---|---|---|---|
| Макс. файл | 4 ГБ | 16 ЭБ | 16 ЭБ | 16 ЭБ |
| Журнал | нет | нет | **$LogFile** | да |
| Права (ACL) | нет | нет | **да** | да |
| Сжатие | нет | нет | да | нет |
| Шифрование | нет | нет | **EFS** | нет |
| Снапшоты | нет | нет | **VSS** | да |
| Симлинки | нет | нет | да | да |
| Дедупликация | нет | нет | **да** (Server) | да |

**Права NTFS** (`icacls`) — ACL из ACE (Allow/Deny + SID):

```cmd
icacls "C:\data"                       :: показать
icacls "C:\data" /grant "User:(OI)(CI)M"   :: Modify, наследование
icacls "C:\data" /deny "Guest:(OI)(CI)R"   :: Deny
icacls "C:\data" /remove "Guest"
icacls "C:\data" /reset /T             :: сбросить рекурсивно
```

Разрешения: `F` (Full), `M` (Modify), `RX` (Read+Execute), `R`, `W`, `D` (Delete).
`(OI)` — Object Inherit (файлы), `(CI)` — Container Inherit (папки), `(IO)` — Inherit only.

**Атрибуты:** ReadOnly, Hidden, System, Archive, Compressed, Encrypted,
Sparse, Reparse Point (симлинки/junctions), Offline.

```cmd
attrib +h +s "C:\secret.txt"     :: скрытый + системный
attrib -r "C:\readonly.txt"
compact /c /s:"C:\docs"          :: сжатие
cipher /e /s:"C:\private"        :: шифрование EFS
```

**Жёсткие ссылки и junction:**

```cmd
mklink /D C:\link C:\target           :: симлинк на каталог (нужны права)
mklink /J C:\junction C:\target       :: junction (без прав администратора)
mklink /H C:\hard.txt C:\orig.txt     :: hard link (один файл, два имени)
fsutil hardlink list C:\orig.txt
```

**Альтернативные потоки данных (ADS)** — скрытые данные в файле:

```cmd
echo secret > file.txt:hidden.txt
more < file.txt:hidden.txt
dir /r file.txt                       :: показать потоки
```

Часто используется malware — при аудите проверяй `Get-Item -Stream *`.

**Снапшоты (VSS):**

```cmd
vssadmin list shadows
vssadmin create shadow /for=C:
wmic shadowcopy call create Volume='C:\'
```

## Системные каталоги

| Путь | Что там |
|---|---|
| `C:\Windows\System32` | 64-битные системные файлы и exe |
| `C:\Windows\SysWOW64` | 32-битные версии для WOW64 |
| `C:\Windows\WinSxS` | **хранилище компонентов** (не трогай, не удаляй!) |
| `C:\Windows\Temp` | временные файлы системы |
| `C:\Windows\Logs` | логи CBS, DISM, WindowsUpdate |
| `C:\Windows\Minidump` | дампы BSOD |
| `C:\Windows\Prefetch` | данные предзагрузки (для форензики) |
| `C:\ProgramData` | общие данные приложений (скрытая) |
| `C:\Program Files` | 64-битные программы |
| `C:\Program Files (x86)` | 32-битные программы |
| `C:\Users\<user>\AppData\Local` | локальные данные (кэш, БД) |
| `C:\Users\<user>\AppData\Roaming` | переносимые настройки |
| `C:\Users\<user>\AppData\LocalLow` | с пониженными правами (IE, UWP) |

**Переменные окружения:**

```cmd
echo %APPDATA%      :: C:\Users\me\AppData\Roaming
echo %LOCALAPPDATA% :: C:\Users\me\AppData\Local
echo %TEMP%         :: C:\Users\me\AppData\Local\Temp
echo %PROGRAMDATA%  :: C:\ProgramData
echo %USERPROFILE%  :: C:\Users\me
echo %SYSTEMROOT%   :: C:\Windows
echo %PROCESSOR_ARCHITECTURE% :: AMD64
```

В коде — `SHGetKnownFolderPath(FOLDERID_RoamingAppData, ...)` или
`Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData)`.

## Реестр: структура

```
HKEY_LOCAL_MACHINE (HKLM)
├── SAM              — пользователи и хэши паролей (защищён)
├── SECURITY         — политики безопасности
├── SYSTEM
│   ├── CurrentControlSet\Control\Session Manager\Environment
│   ├── CurrentControlSet\Services\<имя>   — службы и драйверы
│   └── CurrentControlSet\Enum             — устройства PnP
├── SOFTWARE
│   ├── Microsoft\Windows\CurrentVersion\Run        — автозапуск
│   ├── Microsoft\Windows\CurrentVersion\Uninstall  — установленные программы
│   ├── Microsoft\Windows NT\CurrentVersion         — версия Windows
│   └── Classes\CLSID                               — COM-регистрация
└── HARDWARE         — volatile, железо

HKEY_CURRENT_USER (HKCU) → профиль текущего пользователя
├── Software\Microsoft\Windows\CurrentVersion\Run
├── Environment                     — переменные пользователя
└── Software\Classes                — ассоциации файлов
```

`HKCR` = слитые HKLM\Software\Classes + HKCU\Software\Classes.

```cmd
reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" /v ProductName
reg add "HKCU\Software\MyApp" /v Version /t REG_SZ /d "1.0" /f
reg delete "HKCU\Software\MyApp" /v Version /f
reg export "HKLM\SOFTWARE\MyApp" backup.reg
reg import backup.reg
```

В PowerShell — `HKLM:` / `HKCU:` как диски:

```powershell
Get-ChildItem "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall" |
    Get-ItemProperty | Where-Object DisplayName | Select DisplayName, DisplayVersion
```

## Монтирование и диски

```cmd
diskpart
  list disk
  select disk 1
  list partition
  select partition 2
  assign letter=D
exit

mountvol X: \\?\Volume{guid}\    :: смонтировать том в папку
```

- `C:\` — системный том (загрузчик), `%SystemRoot%` может быть на другом;
- GPT предпочтительнее MBR (>2 ТБ, больше разделов);
- UEFI загрузчик: `EFI\Microsoft\Boot\bootmgfw.efi` на ESP-разделе;
- **BitLocker** — шифрование тома, ключ в TPM;
- **Storage Spaces** — программный RAID;
- **ReFS** — для больших данных и Hyper-V.

## Долгие пути и спецсимволы

- MAX_PATH = 260 символов; обход: `\\?\` префикс или манифест `longPathAware`;
- Зарезервированные имена: `CON`, `PRN`, `AUX`, `NUL`, `COM1..9`, `LPT1..9`;
- Запрещённые символы: `<>:"/\|?*`;
- Юникод в именах разрешён, но нормализация — только NFC не гарантируется;
- `\\server\share\path` — UNC; `\\.\C:` — доступ к диску напрямую.

## Форензика (что где искать)

| Артефакт | Путь |
|---|---|
| Запущенные программы | `Prefetch\*.pf` |
| Недавние файлы | `AppData\Roaming\Microsoft\Windows\Recent\` |
| История USB | `SYSTEM\CurrentControlSet\Enum\USBSTOR` |
| Автозапуск | `Run`, `RunOnce`, Task Scheduler, службы |
| Журналы событий | `C:\Windows\System32\winevt\Logs\*.evtx` |
| PowerShell история | `AppData\Roaming\Microsoft\Windows\PowerShell\PSReadLine\ConsoleHost_history.txt` |
| Корзина | `$Recycle.Bin\<SID>\` |
| Выполненные команды | `UserAssist` в реестре |

## Служебные точки восстановления

```cmd
vssadmin list shadows
rstrui.exe                     :: восстановление системы (GUI)
wbadmin start backup -allCritical -backupTarget:E:
sfc /scannow                   :: проверка системных файлов
DISM /Online /Cleanup-Image /RestoreHealth   :: восстановление образа
chkdsk C: /f /r                 :: проверка диска
```
