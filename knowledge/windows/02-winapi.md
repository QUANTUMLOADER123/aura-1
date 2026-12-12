# Windows API: практический справочник для разработчика

Категория: ОС · Windows, Win32, C, C++, P/Invoke

## Основы Win32

```c
#include <windows.h>

int WINAPI wWinMain(HINSTANCE hInst, HINSTANCE hPrev, PWSTR cmd, int show) {
    MessageBoxW(NULL, L"Привет, Windows!", L"Aura", MB_OK | MB_ICONINFORMATION);
    return 0;
}
```

Соглашения:
- **UTF-16 (Wide)** API — `...W`; ANSI — `...A`. Всегда используй `W`.
- `HRESULT` (COM) — `SUCCEEDED(hr)` / `FAILED(hr)`;
- `BOOL` — проверяй `!= FALSE`; `DWORD` — код ошибки `GetLastError()`;
- `LPVOID`, `LPCWSTR`, `HANDLE` — типы Win32 (венгерская нотация).

## Файлы

```c
HANDLE h = CreateFileW(
    L"C:\\data\\log.txt",
    GENERIC_READ | GENERIC_WRITE,      // доступ
    FILE_SHARE_READ,                    // совместное использование
    NULL,                               // security
    OPEN_ALWAYS,                        // создать или открыть
    FILE_ATTRIBUTE_NORMAL | FILE_FLAG_SEQUENTIAL_SCAN,
    NULL);
if (h == INVALID_HANDLE_VALUE) {
    DWORD err = GetLastError();       // ERROR_FILE_NOT_FOUND и т.д.
    return;
}

char buf[4096];
DWORD read;
while (ReadFile(h, buf, sizeof(buf), &read, NULL) && read > 0) {
    // обработать read байт
}
CloseHandle(h);
```

Асинхронный ввод-вывод — `OVERLAPPED` + `ReadFileEx`/`GetOverlappedResult`:

```c
OVERLAPPED ov = {0};
ov.hEvent = CreateEventW(NULL, TRUE, FALSE, NULL);
BOOL ok = ReadFile(h, buf, size, NULL, &ov);
if (!ok && GetLastError() == ERROR_IO_PENDING) {
    WaitForSingleObject(ov.hEvent, INFINITE);
}
DWORD transferred;
GetOverlappedResult(h, &ov, &transferred, FALSE);
```

Полезные флаги:
- `FILE_FLAG_BACKUP_SEMANTICS` — открыть директорию;
- `FILE_FLAG_DELETE_ON_CLOSE` — временный файл;
- `FILE_FLAG_NO_BUFFERING` — прямой I/O (нужен размер, кратный сектору);
- `FILE_ATTRIBUTE_HIDDEN`, `SYSTEM`, `READONLY`.

## Директории и пути

```c
WIN32_FIND_DATAW fd;
HANDLE hf = FindFirstFileW(L"C:\\projects\\*", &fd);
do {
    if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) continue;
    wprintf(L"%ls (%llu байт)\n", fd.cFileName, fd.nFileSizeLow);
} while (FindNextFileW(hf, &fd));
FindClose(hf);

// создание с вложенными папками
SHCreateDirectoryExW(NULL, L"C:\\a\\b\\c", NULL);  // Shell32

// путь к AppData
wchar_t path[MAX_PATH];
SHGetFolderPathW(NULL, CSIDL_APPDATA, NULL, 0, path);
// %APPDATA% = C:\Users\user\AppData\Roaming
```

Путь длиннее 260 символов: префикс `\\?\` (`\\?\C:\very\long\path`)
или манифест `longPathAware`.

## Реестр

```c
HKEY key;
if (RegCreateKeyExW(HKEY_CURRENT_USER, L"Software\\MyApp", 0, NULL,
                    0, KEY_WRITE, NULL, &key, NULL) == ERROR_SUCCESS) {
    const wchar_t* val = L"1.0";
    RegSetValueExW(key, L"Version", 0, REG_SZ,
                   (const BYTE*)val, (DWORD)((wcslen(val) + 1) * sizeof(wchar_t)));
    RegCloseKey(key);
}

// чтение
DWORD type, size = sizeof(buf);
RegQueryValueExW(key, L"Version", NULL, &type, (BYTE*)buf, &size);
```

Типы: `REG_SZ` (строка), `REG_EXPAND_SZ` (с %PATH%), `REG_DWORD` (32 бита),
`REG_QWORD` (64), `REG_BINARY`, `REG_MULTI_SZ` (список строк).

## Синхронизация

| Объект | API | Особенность |
|---|---|---|
| Мьютекс | `CreateMutex` | межпроцессный, owner-aware |
| Критическая секция | `InitializeCriticalSection` | быстрее, внутри процесса |
| Семафор | `CreateSemaphore` | счётчик |
| Event | `CreateEvent` | сигнал ручной/авто сброс |
| SRW lock | `InitializeSRWLock` | reader/writer, лёгкий |
| Condition var | `SleepConditionVariableSRW` | ожидание условия |

```c
CRITICAL_SECTION cs;
InitializeCriticalSection(&cs);
EnterCriticalSection(&cs);
// работа с общими данными
LeaveCriticalSection(&cs);
DeleteCriticalSection(&cs);
```

Всегда парный `Leave` — используй RAII в C++ (`std::lock_guard`).

## COM

```cpp
#include <wrl/client.h>
using Microsoft::WRL::ComPtr;

ComPtr<IShellItem> item;
HRESULT hr = SHCreateItemFromParsingName(L"C:\\file.txt", nullptr,
                                          IID_PPV_ARGS(&item));
// автоматический Release в деструкторе ComPtr
```

- `CoInitializeEx(NULL, COINIT_APARTMENTTHREADED)` — STA (UI), `MULTITHREADED` — MTA;
- Идентификаторы: `IID` (интерфейс), `CLSID` (класс), `GUID`;
- `IUnknown`: `QueryInterface`, `AddRef`, `Release`;
- `_com_ptr_t`, `ComPtr` — умные указатели; вручную `Release()` почти никогда.

## WMI (через COM)

```cpp
// Запрос всех процессов
IEnumWbemClassObject* pEnum = nullptr;
svc->ExecQuery(_bstr_t("WQL"),
    _bstr_t("SELECT ProcessId, Name FROM Win32_Process WHERE Name='chrome.exe'"),
    WBEM_FLAG_FORWARD_ONLY, nullptr, &pEnum);
```

Проще через PowerShell:

```powershell
Get-CimInstance Win32_Process -Filter "Name='chrome.exe'" |
    Select-Object ProcessId, Name, WorkingSetSize
```

## Службы (Services)

```c
SERVICE_STATUS_HANDLE hStatus;
SERVICE_STATUS status = {0};
status.dwServiceType = SERVICE_WIN32_OWN_PROCESS;

void WINAPI ServiceMain(DWORD argc, LPWSTR* argv) {
    hStatus = RegisterServiceCtrlHandlerW(L"MyService", Handler);
    status.dwCurrentState = SERVICE_RUNNING;
    SetServiceStatus(hStatus, &status);
    // работа...
}
```

Проще через `sc` и `nssm`, или .NET `Host.CreateDefaultBuilder().UseWindowsService()`.

```cmd
sc create MyService binPath= "C:\app\svc.exe" start= auto
sc config MyService obj= "NT AUTHORITY\LocalService"
sc start MyService
sc query MyService
sc delete MyService
```

## Уведомления и IPC

| Механизм | Когда |
|---|---|
| Named pipe | локальный IPC, простой |
| Shared memory (`MapViewOfFile`) | быстрый обмен большими данными |
| WM_COPYDATA | между окнами |
| RPC / gRPC | между машинами |
| Sockets | сеть |
| DDE | устарело |

```c
HANDLE pipe = CreateNamedPipeW(L"\\\\.\\pipe\\myapp",
    PIPE_ACCESS_DUPLEX, PIPE_TYPE_BYTE | PIPE_READMODE_BYTE,
    PIPE_UNLIMITED_INSTANCES, 4096, 4096, 0, NULL);
ConnectNamedPipe(pipe, NULL);
```

## Ошибки и диагностика

```c
FormatMessageW(FORMAT_MESSAGE_FROM_SYSTEM | FORMAT_MESSAGE_IGNORE_INSERTS,
               NULL, GetLastError(), 0, buf, 1024, NULL);
```

- **ETW** — трассировка (Event Tracing for Windows), `wpr`/`wpa`;
- **MiniDump** — `MiniDumpWriteDump` при краше;
- **WER** — Windows Error Reporting;
- **Application Verifier**, **GFlags** — поиск утечек и порчи кучи.
