# Windows: PowerShell — полный практический справочник

Категория: ОС · Windows, PowerShell, автоматизация, администрирование

## Основы синтаксиса

```powershell
# Переменные (без $
$name = "Aura"
$count = 42
$items = @(1, 2, 3)              # массив
$map = @{ key = "value" }        # hashtable
$null -eq $name                  # сравнение с null — всегда слева

# Строки
"Привет, $name"                  # интерполяция
'Без $интерполяции'
@"
Многострочная $name
"@

# Операторы (не C-подобные!)
-eq -ne -gt -lt -ge -le          # сравнение
-and -or -not                    # логика
-like "*pattern*"                # wildcard
-match "regex"                   # регулярка
-contains / -in                  # массив содержит
-replace "old", "new"
```

Важно: `-eq` работает с массивами (возвращает совпавшие элементы),
путь на Windows — `\`, а не `/`.

## Трубы и объекты

```powershell
Get-Process | Where-Object CPU -gt 100 | Sort-Object CPU -Descending |
    Select-Object -First 5 Name, CPU, WorkingSet64 |
    Format-Table -AutoSize
```

- В PowerShell в трубе **объекты**, а не текст (как в bash).
- `$_` — текущий объект в `Where-Object`/`ForEach-Object`.
- `Select-Object` — поля; `Format-*` — только для отображения (не для данных).

```powershell
Get-ChildItem -Recurse -Filter *.log |
    Where-Object LastWriteTime -lt (Get-Date).AddDays(-7) |
    Remove-Item -WhatIf          # сначала проверь, потом без -WhatIf
```

## Часто нужные командлеты

| Задача | Командлет |
|---|---|
| Процессы | `Get-Process`, `Stop-Process` |
| Службы | `Get-Service`, `Start-Service`, `Restart-Service` |
| Файлы | `Get-ChildItem`, `Copy-Item`, `Move-Item`, `Remove-Item` |
| Текст | `Select-String` (grep), `Get-Content -Tail` |
| Сеть | `Test-NetConnection`, `Get-NetTCPConnection` |
| Реестр | `Get-ItemProperty`, `New-ItemProperty` |
| События | `Get-WinEvent` |
| Установка | `Get-Package`, `winget` |
| JSON | `ConvertFrom-Json`, `ConvertTo-Json` |
| CSV | `Import-Csv`, `Export-Csv` |

```powershell
# Поиск в файлах (аналог grep -rn)
Select-String -Path "src\**\*.py" -Pattern "TODO|FIXME" -CaseSensitive

# Последние ошибки в логах
Get-WinEvent -FilterHashtable @{LogName='Application'; Level=2} -MaxEvents 20

# Открытые порты
Get-NetTCPConnection -State Listen | Select-Object LocalPort, OwningProcess
```

## Реестр

```powershell
# Чтение
Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion" |
    Select-Object ProductName, CurrentBuild, UBR

# Запись
New-ItemProperty -Path "HKCU:\Software\MyApp" -Name "Installed" -Value 1 `
    -PropertyType DWord -Force

# Удаление
Remove-ItemProperty -Path "HKCU:\Software\MyApp" -Name "Installed"

# Все автозапуски
Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Run"
Get-ItemProperty "HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Run"
```

Файлы кустов: `SYSTEM`, `SOFTWARE` в `C:\Windows\System32\config\`;
`NTUSER.DAT` в профиле пользователя.

## Функции и скрипты

```powershell
function Get-DiskUsage {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)][string]$Path,
        [int]$Top = 10
    )
    Get-ChildItem $Path -Directory | ForEach-Object {
        [PSCustomObject]@{
            Name  = $_.Name
            SizeMB = [math]::Round(
                (Get-ChildItem $_.FullName -Recurse -File -ErrorAction SilentlyContinue |
                 Measure-Object Length -Sum).Sum / 1MB, 1)
        }
    } | Sort-Object SizeMB -Descending | Select-Object -First $Top
}

Get-DiskUsage -Path C:\Users -Top 5
```

- `[CmdletBinding()]` даёт `-Verbose`, `-ErrorAction`, `-WhatIf`;
- `[PSCustomObject]@{}` — быстрый объект для вывода;
- `-ErrorAction SilentlyContinue` — игнорировать ошибку;
- `$ErrorActionPreference = "Stop"` — превратить ошибки в исключения.

## Обработка ошибок

```powershell
try {
    Get-Content "C:\missing.txt" -ErrorAction Stop
} catch [System.IO.FileNotFoundException] {
    Write-Warning "файл не найден: $($_.Exception.Message)"
} finally {
    Write-Verbose "готово"
}

# Для native-команд проверяй $LASTEXITCODE
git status
if ($LASTEXITCODE -ne 0) { throw "git упал" }
```

## Работа с процессами и службами

```powershell
# Найти и убить по имени
Get-Process chrome -ErrorAction SilentlyContinue | Stop-Process -Force

# Запустить и дождаться
$p = Start-Process python -ArgumentList "-m", "http.server" -PassThru -NoNewWindow
Start-Sleep -Seconds 2
$p.Id

# Перезапустить службу
Restart-Service -Name "wuauserv" -Force

# Установить службу (встроенный sc)
New-Service -Name "MyApp" -BinaryPathName "C:\app\svc.exe" -StartupType Automatic
```

## Сеть

```powershell
Test-NetConnection example.com -Port 443
Invoke-WebRequest https://api.github.com/repos/psf/requests -UseBasicParsing |
    Select-Object -ExpandProperty Content |
    ConvertFrom-Json | Select-Object full_name, stargazers_count

# скачать файл
Invoke-WebRequest -Uri "https://example.com/file.zip" -OutFile "file.zip"
```

`Invoke-RestMethod` сразу парсит JSON в объект:

```powershell
$repo = Invoke-RestMethod "https://api.github.com/repos/psf/requests"
$repo.stargazers_count
```

## Профиль и настройка

```powershell
# Путь к профилю
$PROFILE
# Создать при необходимости
if (!(Test-Path $PROFILE)) { New-Item -ItemType File -Path $PROFILE -Force }

# В профиль полезно:
Set-PSReadLineOption -PredictionSource History
Set-Alias ll Get-ChildItem
function which($cmd) { (Get-Command $cmd).Source }
```

## Полезные однострочники

```powershell
# размер папки
"{0:N1} GB" -f ((Get-ChildItem C:\Windows -Recurse -File |
    Measure-Object Length -Sum).Sum / 1GB)

# топ-10 самых больших файлов
Get-ChildItem C:\ -Recurse -File -ErrorAction SilentlyContinue |
    Sort-Object Length -Descending | Select-Object -First 10 FullName, Length

# все установленные программы (реестр)
Get-ItemProperty "HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*",
                 "HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*" |
    Where-Object DisplayName |
    Sort-Object DisplayName |
    Select-Object DisplayName, DisplayVersion, Publisher

# список задач планировщика
Get-ScheduledTask | Where-Object State -eq Ready |
    Select-Object TaskName, TaskPath
```

## PowerShell 5.1 vs 7 (pwsh)

| | 5.1 (Windows PowerShell) | 7.x (PowerShell Core) |
|---|---|---|
| Платформа | только Windows | Windows, Linux, macOS |
| Рантайм | .NET Framework | .NET 8+ |
| Параллельность | нет | `ForEach-Object -Parallel` |
| Тернарный оператор | нет | `$a ? $b : $c` |
| `??` / `??=` | нет | есть |
| Команда | `powershell.exe` | `pwsh.exe` |

Ставь PowerShell 7 (`winget install Microsoft.PowerShell`) — быстрее и кроссплатформенно.
