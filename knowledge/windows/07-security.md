# Windows: безопасность, права и защита

Категория: ОС · Windows, безопасность, UAC, ACL, токены

## Учётные записи и токены

Каждый процесс работает в контексте **токена доступа**: SID пользователя,
группы, привилегии, уровень целостности (integrity level).

| Уровень целостности | Значение | Процессы |
|---|---|---|
| Untrusted | 0 | AppContainer, sandbox |
| Low | 0x1000 | IE в защищённом режиме |
| Medium | 0x2000 | обычные приложения |
| High | 0x3000 | запущенные «от админа» |
| System | 0x4000 | службы LocalSystem |

**UAC** — по умолчанию admin работает с Medium-токеном; для повышения
нужен `msconfig` → «Запуск от имени администратора» или манифест:

```xml
<requestedExecutionLevel level="requireAdministrator" uiAccess="false"/>
```

`asInvoker` — без повышения, `highestAvailable` — максимально доступный.

**Привилегии** (не путать с правами): `SeDebugPrivilege` (отладка чужих процессов),
`SeBackupPrivilege`, `SeShutdownPrivilege`, `SeLoadDriverPrivilege`.

```cmd
whoami /user /groups /priv
whoami /all
```

## ACL: как устроены права

**DACL** — кто что может; **SACL** — что аудируется. Каждый ACE:
`Allow` или `Deny`, SID, маска доступа.

Порядок важен: **Deny проверяется первым**. Поэтому «Deny for Everyone»
сломает всё, включая администраторов.

```powershell
# Показать эффективные права
Get-Acl C:\data | Format-List

# Дать пользователю Modify
$acl = Get-Acl C:\data
$rule = New-Object System.Security.AccessControl.FileSystemAccessRule(
    "DOMAIN\User", "Modify", "ContainerInherit,ObjectInherit", "None", "Allow")
$acl.SetAccessRule($rule)
Set-Acl C:\data $acl
```

Для проверки «а есть ли у меня доступ» — `AccessChk.exe`:

```cmd
accesschk -s "C:\Program Files"            :: рекурсивно
accesschk -w -s "C:\Program Files"         :: что можно писать (частая эскалация)
```

Служба с `SERVICE_CHANGE_CONFIG` + путь в записываемой папке = эскалация до SYSTEM.

## Защиты Windows

| Механизм | Что делает |
|---|---|
| **ASLR** | рандомизация адресов библиотек |
| **DEP** | запрет исполнения на стеке/куче |
| **CFG** | проверка переходов (Control Flow Guard) |
| **SEHOP** | защита цепочки исключений |
| **Credential Guard** | изоляция LSA в VBS |
| **HVCI** | проверка целостности кода в hypervisor |
| **SmartScreen** | блокировка неизвестных загрузок |
| **AMSI** | сканирование скриптов (PowerShell, JS) |
| **Defender Application Guard** | изолированный браузер |

Проверить: `Get-ProcessMitigation -System`, `Get-MpComputerStatus`.

**AMSI обходится** малварей — поэтому не запускай непроверенные скрипты.

## BitLocker

```powershell
Get-BitLockerVolume
Enable-BitLocker -MountPoint "C:" -EncryptionMethod XtsAes256 -TpmAndPinProtector `
    -Pin (Read-Host -AsSecureString)
Suspend-BitLocker -MountPoint "C:" -RebootCount 2
```

- ключ в **TPM 2.0** (без PIN) или TPM+PIN / USB;
- `manage-bde -status`;
- восстанови ключ сохрани в Azure AD/AD или распечатай — **обязательно**;
- шифрует только системный том по умолчанию; данные — `-UsedSpaceOnly`.

## Защита секретов в коде

- **никогда** не храни пароли/ключи в коде и репозитории;
- используй переменные окружения + **Secret Manager**:

```powershell
dotnet user-secrets init
dotnet user-secrets set "ApiKey" "***"
```

- в Windows есть **Credential Manager** (`cmdkey`, `CredRead` API);
- **DPAPI** — шифрование под пользователя/машину:

```csharp
using System.Security.Cryptography;
byte[] encrypted = ProtectedData.Protect(data, null, DataProtectionScope.CurrentUser);
byte[] plain = ProtectedData.Unprotect(encrypted, null, DataProtectionScope.CurrentUser);
```

- **Certificate Store** для сертификатов (`certlm.msc`, `certmgr.msc`);
- PowerShell: `Get-Credential`, `PSCredential`, но не сохраняй в файл в открытом виде.

## Целостность и подписи

```powershell
Get-AuthenticodeSignature .\app.exe
Verify-ADAuthenticodeSignature  # проверка доверия
```

- **Authenticode** — подпись PE-файлов; без неё SmartScreen ругается;
- **каталоги (catalog)** — подпись набора файлов;
- **WinVerifyTrust** — API проверки;
- для драйверов — EV-сертификат + attestation-подпись Microsoft.

## Логирование и аудит

```powershell
# Включить аудит входа
auditpol /set /subcategory:"Logon" /success:enable /failure:enable

# Читать журнал безопасности
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4624} -MaxEvents 10 |
    Select-Object TimeCreated, Id, Message
```

Коды: **4624** вход, **4625** неудачный вход, **4688** создание процесса,
**4672** специальные привилегии, **4698** создана задача планировщика.

## PowerShell-безопасность

```powershell
Get-ExecutionPolicy -List
Set-ExecutionPolicy RemoteSigned -Scope CurrentUser
# AllSigned — только подписанные, RemoteSigned — локальные любые, скачанные — подписаны
```

- `-ExecutionPolicy Bypass` в командной строке — обходит политику (часто у малвари);
- **Constrained Language Mode** ограничивает API для недоверенных скриптов;
- **AppLocker / WDAC** — белый список приложений;
- **Device Guard** — блокировка неразрешённого кода.

## Типичные ошибки безопасности в Windows-коде

1. Хранить пароль в реестре без шифрования.
2. Использовать `CreateProcess` с неэкранированными аргументами (injection).
3. Запускать службу от LocalSystem, когда хватает отдельного пользователя.
4. Писать в `C:\Program Files` и `C:\Windows` (нужны админ-права).
5. Отключать UAC «чтобы работало».
6. Использовать `rundll32`/`regsvr32` для запуска кода.
7. Доверять пути из переменных окружения (PATH hijacking).
8. Не проверять подпись обновлений.

## Реагирование на инцидент

```powershell
# подозрительные автозапуски
Get-CimInstance Win32_StartupCommand | Select Name, Command, Location

# недавно созданные службы
Get-CimInstance Win32_Service | Where-Object PathName -like "*AppData*"

# подозрительные задачи
Get-ScheduledTask | Where-Object { $_.Actions.Execute -like "*Temp*" }

# соединения
Get-NetTCPConnection -State Established | Select LocalPort, RemoteAddress, OwningProcess
```

Изолировать: отключить сеть, сохранить дампы и логи, не выключать (теряется RAM),
затем анализ через WinDbg/Volatility.
