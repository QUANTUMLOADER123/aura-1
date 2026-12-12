# Windows: архитектура и внутреннее устройство

Категория: ОС · Windows, ядро, драйверы, объекты

## Слои системы

```
┌──────────────────────────────────────────┐
│ Приложения (Win32, .NET, UWP, WinUI)     │
├──────────────────────────────────────────┤
│ Подсистемы окружения: Win32, POSIX, WSL  │
├──────────────────────────────────────────┤
│ ntdll.dll — граница user/kernel           │
│        (syscall stubs, NT API)           │
├──────────────────────────────────────────┤
│ Ядро: ntoskrnl.exe (Executive + Kernel)  │
│  ├─ Executive: Ob, Mm, Io, Ps, Se, Cm    │
│  ├─ Микроядро: планировщик, синхронизация│
│  └─ HAL: hal.dll (аппаратная абстракция) │
├──────────────────────────────────────────┤
│ Драйверы: файловая система, сеть, GPU    │
└──────────────────────────────────────────┘
```

**Ключевые компоненты ядра (Executive):**

| Менеджер | Префикс | Отвечает за |
|---|---|---|
| Object Manager | `Ob` | ядровые объекты, handle-таблицы, безопасность |
| Memory Manager | `Mm` | виртуальная память, страницы, paging |
| I/O Manager | `Io` | драйверы, IRP, устройства |
| Process Manager | `Ps` | процессы и потоки, токены |
| Security Reference Monitor | `Se` | ACL, привилегии, аудит |
| Configuration Manager | `Cm` | реестр |
| Cache Manager | `Cc` | кэш файлов |
| Power Manager | `Po` | сон, гибернация, ACPI |
| Plug and Play | `PnP` | обнаружение устройств |

## Объекты ядра и handles

Всё в Windows — объект: файлы, события, мьютексы, процессы, ключи реестра.
Приложение получает **handle** (число, индекс в таблице процесса), а не указатель.

```c
HANDLE h = CreateEventW(NULL, TRUE, FALSE, L"MyEvent");
if (h == NULL) { /* ошибка, GetLastError() */ }
WaitForSingleObject(h, INFINITE);
CloseHandle(h);          // ОБЯЗАТЕЛЬНО, иначе утечка handle
```

Типы объектов: `Event`, `Mutex`, `Semaphore`, `File`, `Directory`, `Key`,
`Process`, `Thread`, `Section` (shared memory), `Job`, `Timer`, `Token`.

**Пространства имён** — путь вида `\BaseNamedObjects\MyEvent` (глобальный) или
`\Sessions\1\BaseNamedObjects\MyEvent` (сессия). `Global\` и `Local\` — префиксы.

## Процессы и потоки

```c
STARTUPINFOW si = { .cb = sizeof(si) };
PROCESS_INFORMATION pi;
CreateProcessW(L"C:\\app.exe", NULL, NULL, NULL, FALSE,
               0, NULL, NULL, &si, &pi);
WaitForSingleObject(pi.hProcess, INFINITE);
DWORD code;
GetExitCodeProcess(pi.hProcess, &code);
CloseHandle(pi.hThread);   // оба handle закрываем
CloseHandle(pi.hProcess);
```

- Каждый поток имеет **TEB** (Thread Environment Block), процесс — **PEB**;
- Приоритеты: 0–31 (6 idle, 8 normal, 13 high, 24 realtime) — не ставь realtime;
- **Job-объекты** — группы процессов с лимитами памяти/CPU, убиваются вместе;
- **Fibers** — кооперативные потоки (устарели, используй async);
- Изоляция: **AppContainer** (UWP), **Sandbox** (Windows Sandbox).

## Виртуальная память

| Концепция | Размер | Комментарий |
|---|---|---|
| Страница | 4 КБ | базовая единица |
| Large page | 2 МБ | нужна привилегия SeLockMemory |
| Регион | — | аллокация `VirtualAlloc` |
| Heap | — | `HeapAlloc`, для мелких объектов |
| Commit | — | физическая память выделена |
| Reserve | — | адресное пространство зарезервировано |

User-процесс 64-bit видит **128 ТБ** (48-битное адресное пространство).
`VirtualAlloc(MEM_RESERVE)` → `MEM_COMMIT` — двухфазное выделение.
Файл как память: `CreateFileMapping` + `MapViewOfFile` (shared memory между
процессами). **ASLR**, **DEP**, **CFG** (Control Flow Guard) — защиты по умолчанию.

## Подсистемы и API

| API | Когда использовать |
|---|---|
| **Win32** | классические приложения, максимум контроля |
| **WinRT / UWP** | магазинные приложения, sandbox |
| **.NET / WinUI 3** | современный десктоп на C# |
| **WSL2** | Linux-инструменты, контейнеры |
| **NT native** | ntdll, только для исследований/драйверов |

Приложение Win32 может быть консольным (`/SUBSYSTEM:CONSOLE`) или GUI
(`/SUBSYSTEM:WINDOWS`, точка входа `WinMain`).

## Драйверы

- **KMDF** (Kernel-Mode Driver Framework) — предпочтительно, C.
- **UMDF** — user-mode драйверы (USB, устройства без ядра).
- Драйвер получает **IRP** (I/O Request Packet) через `DriverEntry`.
- Подпись драйвера обязательна (EV-сертификат), иначе не загрузится на x64.
- **WDM** — старый стиль, только для legacy.

## Реестр как часть ядра

`Cm` управляет кустами (hives): `HKLM\SYSTEM`, `HKLM\SOFTWARE`, `HKU\<SID>`.
Файлы: `SYSTEM`, `SOFTWARE`, `NTUSER.DAT`, `UsrClass.dat` в
`C:\Windows\System32\config\` и `C:\Users\<user>\NTUSER.DAT`.
Транзакции реестра (KTM) устарели — используй `RegSaveKey` для бэкапа.

## Отличия от Linux (для переходящих)

| | Windows | Linux |
|---|---|---|
| Права | токен + ACL (DACL) | uid/gid + mode bits |
| Мьютекс | kernel object | futex |
| Файл | handle | fd (int) |
| Пути | `\`, drive letters, UNC | `/`, единое дерево |
| Регистр | не важен, но сохраняется | важен |
| Симлинки | junction, symlink, hardlink | symlink, hardlink |
| Службы | SCM | systemd |
| Обновления | WinSxS, servicing stack | пакетный менеджер |

## Инструменты исследования

- **Process Explorer / Process Monitor** (Sysinternals) — процессы, handle, файлы;
- **WinDbg / WinDbg Preview** — ядро и user-mode отладка;
- **x64dbg** — дизассемблер;
- **Autoruns** — автозапуск;
- **TCPView**, **PsExec**, **Handle** (Sysinternals);
- **Windows Performance Recorder/Analyzer (WPR/WPA)** — трассировка ETW;
- **API Monitor**, **Spy++**, **AccessChk**.
