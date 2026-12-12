# Windows: отладка, трассировка и диагностика

Категория: ОС · Windows, отладка, ETW, BSOD

## Инструменты

| Инструмент | Пакет | Для чего |
|---|---|---|
| **WinDbg** / Preview | winget | ядро, дампы, нативные |
| **x64dbg** | x64dbg.com | дизассемблирование, реверс |
| **Process Explorer** | Sysinternals | процессы, handle, DLL |
| **Process Monitor** | Sysinternals | file/registry/network events |
| **Autoruns** | Sysinternals | автозапуск |
| **TCPView** | Sysinternals | сетевые соединения |
| **WPR / WPA** | Windows SDK | трассировка ETW, производительность |
| **PerfMon** | встроено | счётчики, графики |
| **Resource Monitor** | `resmon` | быстрый обзор |
| **dotnet-dump/trace** | .NET SDK | .NET-диагностика |
| **Application Verifier** | SDK | поиск ошибок памяти |

Sysinternals: `winget install Microsoft.Sysinternals.ProcessMonitor` или
скачать с live.sysinternals.com (можно запускать прямо оттуда: `\\live.sysinternals.com\tools\procmon.exe`).

## BSOD: разбор

Синий экран = `BugCheck` с кодом. Смотри `C:\Windows\Minidump\*.dmp`.

```
CRITICAL_PROCESS_DIED        — завершился системный процесс
IRQL_NOT_LESS_OR_EQUAL      — драйвер обратился к памяти на высоком IRQL
PAGE_FAULT_IN_NONPAGED_AREA — обращение к невалидной памяти в ядре
SYSTEM_SERVICE_EXCEPTION    — исключение в службе (часто драйвер)
DRIVER_IRQL_NOT_LESS_OR_EQUAL — драйвер на неверном IRQL
MEMORY_MANAGEMENT           — проблема RAM / драйвер
WHEA_UNCORRECTABLE_ERROR    — аппаратная ошибка (железо/перегрев)
```

Разбор в WinDbg:

```
windbg -z C:\Windows\Minidump\010126-1234-01.dmp
!analyze -v
lm            ; список модулей — ищи сторонние драйверы
!drvobj \Driver\xxx 2
kb            ; стек вызовов
```

Hang (зависание) без BSOD: `!analyze -hang`, проверь WPR-трассу.

## Process Monitor: как найти «что трогает файл»

1. Запусти `procmon.exe` (нужны админ-права).
2. `Filter → Filter…`:
   - `Process Name is myapp.exe`
   - `Path contains .config`
   - `Result is ACCESS DENIED`
3. Воспроизведи проблему → `Ctrl+E` остановить → смотри события.

Двойной клик → вкладка **Stack** покажет, какой модуль вызвал доступ.

Если файл «занят» — Process Explorer → `Find → Find Handle or DLL`
(Ctrl+F), вводишь имя файла, получаешь процесс и handle.

## ETW: трассировка без вреда

```cmd
:: старт
wpr -start GeneralProfile -filemode
:: воспроизведи проблему
wpr -stop trace.etl
:: анализ
wpa trace.etl
```

Полезные профили: `CPU`, `GeneralProfile`, `DiskIO`, `Network`, `GPU`.

В коде — ETW-провайдер (`EventSource` в .NET):

```csharp
[EventSource(Name = "Aura-App")]
public sealed class AppEvents : EventSource
{
    public static readonly AppEvents Log = new();
    [Event(1, Level = EventLevel.Informational)]
    public void OrderCreated(int orderId, decimal amount) =>
        WriteEvent(1, orderId, amount.ToString());
}
```

Смотреть: `logman`, `tracelog`, PerfView, WPA.

## Отладка native-кода

```c
__debugbreak();                    // программная точка останова
DebugBreak();                      // через Win32
```

WinDbg команды:

```
g            ; продолжить
bp kernel32!CreateFileW   ; брейкпоинт на API
bl / bd / be ; list, disable, enable breakpoints
k            ; стек
dt _PEB   @$peb            ; структуры
!heap -s     ; состояние кучи
!address @rcx
x kernel32!*File*   ; искать символы
```

Символы: `.symfix; .reload` — подключить Microsoft Symbol Server.

## Отладка .NET

```bash
dotnet tool install -g dotnet-dump dotnet-counters dotnet-trace dotnet-gcdump

dotnet-counters monitor -p 1234 System.Runtime
dotnet-dump collect -p 1234
dotnet-dump analyze core_dump
  > clrstack
  > dumpheap -stat
  > gcroot 0x0000...

dotnet-trace collect -p 1234 --providers Microsoft-Windows-DotNETRuntime
```

`dotnet-trace` → Speedscope в браузере (<https://speedscope.app>).

## Отладка зависаний и утечек

1. **Зависание** — `Process Explorer` → `Properties → Threads`: ищи поток
   с высоким CPU или в состоянии `Wait:UserRequest`.
2. **Дамп вручную** — `procdump -ma <pid> dump.dmp` (Sysinternals),
   затем `windbg -z dump.dmp; !analyze -v; ~*k`.
3. **Утечка памяти** — `VMMap` (Sysinternals): compare snapshots, смотри
   committed по типам.
4. **Утечка handle** — Process Explorer → `View → Lower Pane → Handles`,
   сортировка по типу; ищи постоянный рост.

## Логирование в приложении

```csharp
using Microsoft.Extensions.Logging;
var factory = LoggerFactory.Create(b => b
    .AddConsole()
    .AddFile("logs/app-.log", rollingInterval: RollingInterval.Day));
var log = factory.CreateLogger("Aura");
log.LogInformation("Order {Id} created", orderId);
```

Уровни: `Trace < Debug < Information < Warning < Error < Critical`.
В проде — Information и выше, структурные логи (Serilog → JSON).

## Регистрация событий Windows (Event Log)

```powershell
New-EventLog -LogName Application -Source "Aura"
Write-EventLog -LogName Application -Source "Aura" `
    -EntryType Information -EventId 1000 -Message "Старт"
```

```csharp
using System.Diagnostics;
EventLog.WriteEntry("Application", "Старт", EventLogEntryType.Information, 1000);
```

## Быстрые проверки при проблемах

```cmd
:: целостность системы
sfc /scannow
DISM /Online /Cleanup-Image /RestoreHealth

:: сеть
ipconfig /all
nslookup example.com
tracert example.com
netstat -ano | findstr :8000
netsh winsock reset

:: загрузка
bcdedit /enum
msconfig

:: драйверы
driverquery /v
pnputil /enum-drivers

:: производительность
typeperf "\Processor(_Total)\% Processor Time" -sc 10
```
