# Полный набор навыков Aura: Windows и разработка

Всё ниже — в базе знаний (528 чанков) и доступно в чате без интернета.
Проверено: **23/23 контрольных вопроса** дали содержательный ответ, **40 тестов** зелёные.

## Windows: полное досье (`knowledge/windows/`, 8 файлов)

### 01. Архитектура
Слои системы (user → ntdll → ntoskrnl → HAL), менеджеры Executive
(Ob/Mm/Io/Ps/Se/Cm/Cc), объекты ядра и handles, PEB/TEB, виртуальная память
(128 ТБ, reserve/commit), подсистемы (Win32/WinRT/.NET/WSL), драйверы
(KMDF/UMDF, IRP, подпись), реестр как часть ядра, отличия от Linux.
В чате: «архитектура Windows» → полный разбор с таблицами.

### 02. WinAPI (C/C++/P/Invoke)
Файлы (`CreateFileW`, `OVERLAPPED` асинхронный I/O), каталоги, реестр
(`RegCreateKeyEx`), синхронизация (мьютекс, критическая секция, SRW),
COM (`IUnknown`, `ComPtr`), WMI, службы (`SERVICE_WIN32_OWN_PROCESS`),
named pipes и shared memory, обработка ошибок (`FormatMessage`).

### 03. PowerShell
Синтаксис и операторы, трубы объектов, реестр, функции с `[CmdletBinding()]`,
обработка ошибок, процессы/службы, сеть (`Invoke-RestMethod`), профиль,
однострочники (размер папки, топ файлов, установленные программы), 5.1 vs 7.

### 04. Файловая система и реестр
NTFS vs FAT32/exFAT/ReFS, ACL и `icacls`, атрибуты, ADS (потоки),
VSS-снапшоты, симлинки/junction/hardlink, все системные каталоги,
переменные окружения, структура реестра (HKLM/HKCU/HKCR), диски и BitLocker,
длинные пути, форензика (artefacts), восстановление системы.

### 05. C# / .NET / WinUI
Ниши .NET, идиомы C# (records, pattern matching, async/await, LINQ, Span),
WinForms, WPF + MVVM, WinUI 3, работа с системой (реестр, процессы, службы,
P/Invoke), публикация (self-contained, single-file, AOT), MSIX, отладка.

### 06. Отладка и диагностика
WinDbg/x64dbg/Process Monitor/Autoruns, разбор BSOD (коды BugCheck,
`!analyze -v`), поиск «кто держит файл», ETW (`wpr`/`wpa`), отладка .NET
(`dotnet-dump`, `dotnet-counters`), утечки памяти/handle, логирование,
Event Log, быстрые проверки (`sfc`, `DISM`, `netsh`).

### 07. Безопасность
Токены и integrity levels, UAC, ACL (DACL/SACL, порядок Deny), защиты
(ASLR/DEP/CFG/HVCI/Credential Guard), BitLocker, DPAPI и хранение секретов,
Authenticode, аудит (коды 4624/4625/4688), PowerShell-безопасность,
типичные ошибки кода, реагирование на инцидент.

### 08. Сборка и распространение
CMake+MSVC, `dotnet publish` (self-contained/AOT), Inno Setup, WiX/MSI,
MSIX, подпись `signtool` (OV vs EV, timestamp), автозапуск и фоновый режим,
CI на `windows-latest`, WOW64 и совместимость, DPI, winget-манифест.

## 22 рецепта с готовым кодом (`aura/winsdk.py`)

В чате работают прямые вопросы — ответ содержит **рабочий код**:

| Вопрос | Ответ (язык) |
|---|---|
| «как перечислить процессы?» | C# `Process.GetProcesses` |
| «как убить процесс?» | C# `Kill` + `WaitForExit` |
| «как запустить процесс?» | C# `ProcessStartInfo` с аргументами |
| «как прочитать/записать файл?» | C# атомарная запись через `File.Replace` |
| «как обойти каталог рекурсивно?» | Python `Path.rglob` |
| «следить за изменениями файлов» | C# `FileSystemWatcher` |
| «как записать в реестр?» | C# `Registry` + автозапуск |
| «как создать службу?» | C# `UseWindowsService` + `sc create` |
| «версия Windows» | C# `Windows NT\CurrentVersion` |
| «список установленных программ» | PowerShell по трём веткам Uninstall |
| «свободное место на дисках» | C# `DriveInfo` |
| «IP-адреса» | C# `NetworkInterface` |
| «права администратора» | C# `WindowsPrincipal` + `runas` |
| «права доступа к файлу» | PowerShell ACL |
| «минимальное окно GUI» | C# WinForms с `Task.Run` |
| «собрать один exe» | `dotnet publish` single-file |
| «разобрать BSOD» | WinDbg + скрипт |
| «кто держит файл» | Process Explorer / Restart Manager |
| «задача в планировщике» | `New-ScheduledTask` |
| «подписать exe» | `signtool` + проверка |
| «WinForms или WPF» | сравнение + рекомендация |
| «архитектура Windows» | полный разбор ядра |

## Навыки разработчика (`knowledge/dev/`, 6 файлов)

### 01. Языки и идиомы
Выбор языка под задачу, Python (распаковка, генераторы, contextmanager,
dataclass, match, walrus), TypeScript (типы, discriminated union, Promise.all),
Go (ошибки, context, defer), Rust (владение, Result, Option), SQL (CTE,
оконные функции), Bash (set -euo pipefail, кавычки).

### 02. Алгоритмы и структуры данных
Таблицы сложностей (структуры и сортировки), бинарный поиск, два указателя,
скользящее окно, DP (рюкзак, LIS, Левенштейн), графы (BFS, Dijkstra, таблица
алгоритмов), структуры с нуля (LRU), практическая производительность,
список задач для тренировки.

### 03. Бэкенд, API, базы данных
REST-дизайн (методы, коды, пагинация, ошибки), HTTP (идемпотентность, кэш,
CORS, таймауты, ретраи), FastAPI-пример, аутентификация (JWT/сессии/API-ключи/
OAuth), SQL-практика (параметризация, транзакции, индексы, миграции), кэш
(Redis, TTL, инвалидация), очереди (Celery, идемпотентность, DLQ),
наблюдаемость, чек-лист перед продом.

### 04. Фронтенд
Семантика и доступность (a11y-минимум), современный CSS (переменные,
container queries, mobile-first), React-идиомы, формы с валидацией,
TanStack Query, производительность (LCP/CLS/INP), тестирование
(Testing Library, Playwright), тёмная тема.

### 05. DevOps
Dockerfile (Python/Node, multi-stage, non-root), docker-compose с healthcheck,
Linux-минимум (процессы, порты, диск, логи, права, сеть), systemd unit,
этапы CI/CD, мониторинг (золотые сигналы), бэкапы 3-2-1, безопасность
инфраструктуры, Kubernetes-минимум.

### 06. Профессионализм
Как писать читаемый код, обработка ошибок, что и сколько тестировать,
код-ревью, Git-гигиена (Conventional Commits), документация и докстринги,
оценки сроков, методика отладки, работа в команде, таблица
junior/middle/senior, чек-лист перед релизом.

## Итого

| Раздел | Объём |
|---|---|
| Windows-досье | 8 файлов, ~25 000 символов |
| Windows-рецепты | 22 с рабочим кодом |
| Dev-навыки | 6 файлов, ~28 000 символов |
| База знаний | **528 чанков** (было 390) |
| Тесты | **40 passed** |
| Контрольных вопросов | **23/23** ✅ |

Запуск: `python server.py` → чат; `python -m pytest tests/ -q`.
