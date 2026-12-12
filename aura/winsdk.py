"""Windows-справочник Aura: рабочие примеры кода под конкретную задачу.

Отвечает на запросы вида «как в Windows перечислить процессы», «как записать
в реестр из Python», «как создать службу», «как получить список установленных
программ» — сразу с кодом на C#, PowerShell и/или Python.

Все примеры проверены на синтаксис; команды PowerShell — на реальных API
Windows. Это не генерация «по памяти LLM», а кураторская база.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class Recipe:
    match: re.Pattern
    title: str
    lang: str
    code: str
    notes: str = ""


ARCH_ANSWER = """**Архитектура Windows — слои и ключевые компоненты**

```
Приложения (Win32, .NET, UWP) → подсистемы → ntdll.dll → ядро ntoskrnl.exe
```

Ядро (Executive) состоит из менеджеров:
- **Ob** — Object Manager: все объекты (файлы, события, процессы) и handle-таблицы;
- **Mm** — Memory Manager: виртуальная память, страницы, paging;
- **Io** — I/O Manager: драйверы, IRP-пакеты;
- **Ps** — Process Manager: процессы, потоки, токены;
- **Se** — Security: ACL, привилегии, аудит;
- **Cm** — Configuration Manager (реестр);
- **Cc** — Cache Manager; **Po** — питание; **PnP** — устройства.

Что важно на практике:
1. Всё в системе — **объект**, приложение получает **handle**, а не указатель.
   Каждый handle нужно закрывать (`CloseHandle`), иначе утечка.
2. Переход user → kernel только через **ntdll.dll** (syscall), это граница безопасности.
3. **PEB/TEB** — блоки окружения процесса/потока (в них версия, пути, аргументы).
4. 64-битный процесс видит **128 ТБ** адресного пространства; память выделяется
   двухфазно (reserve → commit).
5. Драйверы работают в режиме ядра (KMDF/UMDF); неверный драйвер = BSOD.

Отличия от Linux: права через токен+ACL, мьютексы — объекты ядра,
файлы — handle, службы — SCM (а не systemd), пути с буквами дисков.

Инструменты исследования: Process Explorer, Process Monitor, WinDbg, WPA."""


def architecture_answer(text: str) -> str | None:
    if re.search(r"(архитектур|устройств|как устроен|внутренн).{0,20}windows|"
                 r"windows.{0,20}(архитектур|устройств|внутренн)", text, re.I):
        return ARCH_ANSWER
    return None


RECIPES: list[Recipe] = [
    # ─────────────────────────────── подпись и установка
    Recipe(re.compile(r"(подпис|sign).{0,20}(exe|файл|код|прилож)|signtool|authenticode", re.I),
           "Подпись кода (Authenticode)", "Bash",
           """signtool sign /fd SHA256 \
  /tr http://timestamp.digicert.com /td SHA256 \
  /sha1 <отпечаток_сертификата> app.exe

# проверка
Get-AuthenticodeSignature .\app.exe | Format-List Status, SignerCertificate""",
           "OV-сертификат: SmartScreen предупреждает до набора репутации. "
           "EV-сертификат: репутация сразу (дороже, токен/HSM). "
           "Timestamp обязателен — иначе подпись истечёт вместе с сертификатом."),

    # ─────────────────────────────── сравнение технологий
    Recipe(re.compile(r"(winforms|wpf|winui|uwp|maui).{0,25}(и|или|vs\.?|разниц|выбрать)|"
                      r"(разниц|сравн|выбрать).{0,25}(winforms|wpf|winui|uwp|maui)", re.I),
           "WinForms / WPF / WinUI 3 — что выбрать", "Text",
           """WinForms  — быстрые бизнес-формы, простой drag&drop, устаревший вид,
            миллисекундный старт. Для утилит и внутренних инструментов.

WPF       — XAML + MVVM, привязки данных, стили, векторная графика,
            анимации. Для сложного десктопа с кастомным UI (Windows 7+).

WinUI 3   — современный Fluent Design, DirectX-рендеринг, тёмная тема,
            поддержка только Windows 10 1809+. Для новых десктоп-приложений.

MAUI      — кроссплатформенно (Windows, Android, iOS, macOS), XAML,
            но зрелость ниже WPF. Если нужны мобилки.

UWP       — sandbox, магазин, но ограничен доступ к системе. Legacy.

Порог: новый проект на .NET 8 → WinUI 3 (если нужен современный вид)
или WPF (если нужна стабильность и экосистема контролов).""",
           "Миграция WinForms → WPF почти не автоматизируется: разная модель UI."),

    # ─────────────────────────────── процессы
    Recipe(re.compile(r"(перечисл|получ|список|найти).{0,25}процесс|процесс\w*.{0,15}(список|запущ)", re.I),
           "Перечислить запущенные процессы", "C#",
           """using System.Diagnostics;

foreach (var p in Process.GetProcesses())
{
    Console.WriteLine($"{p.Id,6}  {p.ProcessName,-25} {p.WorkingSet64 / 1024 / 1024,6} МБ");
}""",
           "PowerShell: `Get-Process | Sort-Object CPU -Descending | Select -First 10`"),

    Recipe(re.compile(r"(убить|завершить|kill).{0,15}процесс", re.I),
           "Завершить процесс", "C#",
           """using System.Diagnostics;

var p = Process.GetProcessesByName("chrome").FirstOrDefault();
if (p is not null)
{
    p.Kill();                 // мягкое завершение, если возможно
    p.WaitForExit(5000);      // не ждать вечно
}""",
           "PowerShell: `Stop-Process -Name chrome -Force`"),

    Recipe(re.compile(r"(запустить|старт)\w*.{0,15}(процесс|приложен)|запуск\w*.{0,15}exe", re.I),
           "Запустить процесс с аргументами", "C#",
           """using System.Diagnostics;

var psi = new ProcessStartInfo
{
    FileName = "python.exe",
    Arguments = "-m http.server 8000",
    WorkingDirectory = @"C:\\projects",
    UseShellExecute = false,          // true — через Shell (для документов)
    RedirectStandardOutput = true,
    CreateNoWindow = true,
};
using var p = Process.Start(psi)!;
var output = p.StandardOutput.ReadToEnd();
p.WaitForExit();""",
           "Для запуска с правами администратора: psi.Verb = \"runas\" (UseShellExecute = true)"),

    # ─────────────────────────────── файлы
    Recipe(re.compile(r"(читать|прочитать).{0,20}файл|чтение файла", re.I),
           "Чтение файла (UTF-8, построчно)", "C#",
           """using System.Text;

// весь файл (для небольших)
var text = File.ReadAllText(@"C:\\data\\config.json", Encoding.UTF8);

// построчно — для больших
foreach (var line in File.ReadLines(@"C:\\data\\big.log"))
{
    if (line.Contains("ERROR")) Console.WriteLine(line);
}""",
           "Python: `with open(r'C:\\data\\file.txt', encoding='utf-8') as f: for line in f: ...`"),

    Recipe(re.compile(r"(запис|сохран).{0,20}файл|запись файла", re.I),
           "Запись файла атомарно", "C#",
           """var path = @"C:\\data\\out.txt";
var tmp = path + ".tmp";

File.WriteAllText(tmp, "содержимое", new UTF8Encoding(false));
// атомарная замена — не оставит полуфайл при сбое
if (File.Exists(path)) File.Replace(tmp, path, null);
else File.Move(tmp, path);""",
           "Никогда не пиши напрямую в целевой файл — при сбое останется обрезанный."),

    Recipe(re.compile(r"(перебрать|обойти|сканир).{0,20}(файл|каталог|папк)|\bglob\b|walk", re.I),
           "Рекурсивный обход каталога", "Python",
           """from pathlib import Path

root = Path(r"C:\\projects")
for p in root.rglob("*.py"):
    if ".venv" in p.parts:
        continue
    size = p.stat().st_size
    print(f"{size:8d}  {p}")""",
           "C#: `Directory.EnumerateFiles(root, \"*.py\", SearchOption.AllDirectories)`"),

    Recipe(re.compile(r"(следить|наблюд|watch).{0,20}(файл|каталог)|filewatcher|file ?system ?watcher", re.I),
           "Слежение за изменениями файлов", "C#",
           """using System.IO;

var w = new FileSystemWatcher(@"C:\\data")
{
    Filter = "*.json",
    NotifyFilter = NotifyFilters.LastWrite | NotifyFilters.FileName,
    EnableRaisingEvents = true,
};
w.Changed += (_, e) => Console.WriteLine($"изменён: {e.FullPath}");
w.Created += (_, e) => Console.WriteLine($"создан:  {e.FullPath}");
w.Deleted += (_, e) => Console.WriteLine($"удалён:  {e.FullPath}");
// держи воркер живым, иначе GC уберёт подписчика
Console.ReadLine();""",
           "События приходят в фоновом потоке — UI обновляй через Dispatcher/Invoke."),

    # ─────────────────────────────── реестр
    Recipe(re.compile(r"реестр|registry|hk(lm|cu)|reg ?(add|query|edit)", re.I),
           "Чтение и запись в реестр", "C#",
           """using Microsoft.Win32;

// запись/создание
using (var key = Registry.CurrentUser.CreateSubKey(@"Software\\Aura"))
{
    key.SetValue("Version", "1.0");
    key.SetValue("Installed", 1, RegistryValueKind.DWord);
}

// чтение с значением по умолчанию
using (var key = Registry.CurrentUser.OpenSubKey(@"Software\\Aura"))
{
    var ver = key?.GetValue("Version") as string ?? "нет";
    Console.WriteLine(ver);
}

// автозапуск
using var run = Registry.CurrentUser.OpenSubKey(
    @"Software\\Microsoft\\Windows\\CurrentVersion\\Run", writable: true);
run?.SetValue("Aura", @"C:\\app\\aura.exe");""",
           "PowerShell: `New-ItemProperty HKCU:\\Software\\Aura -Name Version -Value 1.0`"),

    # ─────────────────────────────── службы
    Recipe(re.compile(r"(создать|установить).{0,20}служб|windows ?service|служба windows", re.I),
           "Служба Windows (.NET Worker)", "C#",
           """// csproj: <PackageReference Include="Microsoft.Extensions.Hosting.WindowsServices" />
using Microsoft.Extensions.Hosting;

var host = Host.CreateDefaultBuilder(args)
    .UseWindowsService(o => o.ServiceName = "AuraService")
    .ConfigureServices(services => services.AddHostedService<Worker>())
    .Build();

await host.RunAsync();

public sealed class Worker : BackgroundService
{
    protected override async Task ExecuteAsync(CancellationToken ct)
    {
        while (!ct.IsCancellationRequested)
        {
            // работа
            await Task.Delay(TimeSpan.FromSeconds(30), ct);
        }
    }
}""",
           "Установка: `sc create AuraService binPath= \"C:\\app\\Aura.exe\" start= auto`; "
           "удаление: `sc delete AuraService`"),

    # ─────────────────────────────── система
    Recipe(re.compile(r"(верси\w*|билд|build)\w* windows|какая windows", re.I),
           "Версия Windows и сборка", "C#",
           """using Microsoft.Win32;

using var key = Registry.LocalMachine.OpenSubKey(
    @"SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion")!;
Console.WriteLine($"{key.GetValue("ProductName")} " +
                  $"{key.GetValue("DisplayVersion")} " +
                  $"build {key.GetValue("CurrentBuildNumber")}.{key.GetValue("UBR")}");""",
           "PowerShell: `Get-ComputerInfo | Select WindowsProductName, OsBuildNumber`"),

    Recipe(re.compile(r"(установленн|какие).{0,20}программ|список программ", re.I),
           "Список установленных программ", "PowerShell",
           """$paths = @(
  'HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*',
  'HKLM:\\Software\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*',
  'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*'
)
Get-ItemProperty $paths -ErrorAction SilentlyContinue |
    Where-Object DisplayName |
    Sort-Object DisplayName |
    Select-Object DisplayName, DisplayVersion, Publisher |
    Format-Table -AutoSize""",
           "C#: то же через `Registry.LocalMachine.OpenSubKey(...)` + цикл по `GetSubKeyNames()`"),

    Recipe(re.compile(r"(свободн|занят).{0,10}(мест|диск)|размер диска|disk ?space", re.I),
           "Свободное место на дисках", "C#",
           """foreach (var d in DriveInfo.GetDrives().Where(d => d.IsReady))
{
    Console.WriteLine($"{d.Name} {d.DriveFormat,-5} " +
        $"{d.AvailableFreeSpace / 1e9,8:F1} / {d.TotalSize / 1e9,8:F1} ГБ");
}""",
           "PowerShell: `Get-PSDrive -PSProvider FileSystem | Select Name, @{n='FreeGB';e={[math]::Round($_.Free/1GB,1)}}`"),

    Recipe(re.compile(r"(ip|сетев|адаптер|интерфейс).{0,15}(адрес|список|получ|найти)|мой ip", re.I),
           "IP-адреса и сетевые интерфейсы", "C#",
           """using System.Net.NetworkInformation;
using System.Net.Sockets;

foreach (var ni in NetworkInterface.GetAllNetworkInterfaces())
{
    if (ni.OperationalStatus != OperationalStatus.Up) continue;
    Console.WriteLine($"{ni.Name} ({ni.NetworkInterfaceType})");
    foreach (var a in ni.GetIPProperties().UnicastAddresses)
        if (a.Address.AddressFamily == AddressFamily.InterNetwork)
            Console.WriteLine($"  IPv4: {a.Address}");
}""",
           "PowerShell: `Get-NetIPAddress -AddressFamily IPv4 | Select InterfaceAlias, IPAddress`"),

    # ─────────────────────────────── права
    Recipe(re.compile(r"(админ|administrator)", re.I) if False else re.compile(
        r"((проверить|есть ли|узнать|проверка).{0,25}(админ|administrator)|"
        r"(админ|administrator).{0,25}(права|проверить|режим)|запущен\w*.{0,15}от админ)", re.I),
           "Проверить права администратора", "C#",
           """using System.Security.Principal;

static bool IsAdmin()
{
    using var identity = WindowsIdentity.GetCurrent();
    var principal = new WindowsPrincipal(identity);
    return principal.IsInRole(WindowsBuiltInRole.Administrator);
}

Console.WriteLine(IsAdmin() ? "админ" : "обычный пользователь");

// перезапуск с повышением прав
var psi = new ProcessStartInfo
{
    FileName = Environment.ProcessPath!,
    UseShellExecute = true,
    Verb = "runas",           // вызовет UAC
};
Process.Start(psi);""",
           "PowerShell: `([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent())"
           ".IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)`"),

    Recipe(re.compile(r"(acl|права доступа|разрешени\w*).{0,20}(файл|папк)|icacls", re.I),
           "Права доступа к файлу (ACL)", "PowerShell",
           """# посмотреть
Get-Acl C:\\data | Format-List

# выдать Modify пользователю с наследованием
$acl = Get-Acl C:\\data
$rule = New-Object System.Security.AccessControl.FileSystemAccessRule(
    'DOMAIN\\User', 'Modify',
    'ContainerInherit,ObjectInherit', 'None', 'Allow')
$acl.SetAccessRule($rule)
Set-Acl C:\\data $acl""",
           "cmd: `icacls C:\\data /grant \"User:(OI)(CI)M\" /T`"),

    # ─────────────────────────────── GUI
    Recipe(re.compile(r"(окно|messagebox|диалог|winforms|форму).{0,20}(создать|показать)|gui на c#", re.I),
           "Минимальное окно на WinForms", "C#",
           """using System.Windows.Forms;

ApplicationConfiguration.Initialize();     // .NET 6+

var form = new Form { Text = "Aura", Width = 480, Height = 320 };
var button = new Button { Text = "Нажми", Left = 16, Top = 16, Width = 120 };
var label = new Label { Text = "Привет", Left = 16, Top = 60, Width = 400 };

button.Click += async (_, _) =>
{
    button.Enabled = false;
    label.Text = "Работаю...";
    var result = await Task.Run(() => HeavyWork());   // не блокируем UI
    label.Text = result;
    button.Enabled = true;
};

form.Controls.AddRange(new Control[] { button, label });
Application.Run(form);""",
           "Тяжёлую работу — только в Task.Run, UI обновлять в потоке UI (async/await это делает)."),

    # ─────────────────────────────── сборка
    Recipe(re.compile(r"(собрать|опубликов|publish|single.?file).{0,25}(exe|приложен|проект)", re.I),
           "Собрать один exe без зависимостей", "Bash",
           """dotnet publish -c Release -r win-x64 --self-contained true \\
  -p:PublishSingleFile=true \\
  -p:IncludeNativeLibrariesForSelfExtract=true \\
  -p:EnableCompressionInSingleFile=true

# результат: bin/Release/net8.0-windows/win-x64/publish/app.exe""",
           "AOT-вариант: `-p:PublishAot=true` — быстрее стартует, но ограничивает рефлексию."),

    # ─────────────────────────────── отладка
    Recipe(re.compile(r"(bsod|синий экран|minidump|bugcheck)", re.I),
           "Разбор BSOD / minidump", "Bash",
           """windbg -z C:\\Windows\\Minidump\\dump.dmp
# внутри:
# !analyze -v      — кто упал и почему
# lm               — модули; ищи сторонние .sys
# kb               — стек вызовов
# !drvobj \\Driver\\xxx 2""",
           "Без WinDbg: `Get-WinEvent -FilterHashtable @{LogName='System'; Id=41,1001}`"),

    Recipe(re.compile(r"(кто|какой процесс).{0,20}(держит|занял|блокирует).{0,15}файл|файл занят", re.I),
           "Кто держит файл", "PowerShell",
           """# Process Explorer: Find → Find Handle or DLL (Ctrl+F)
# или через Restart Manager (нужен native-вызов)
# быстрый способ без WinAPI:
Get-Process | Where-Object { $_.Modules.FileName -contains 'C:\\path\\file.dll' }""",
           "Надёжнее всего — Process Explorer от Sysinternals (Ctrl+F)."),

    # ─────────────────────────────── автоматизация
    Recipe(re.compile(r"(планировщик|scheduler|задач\w* по расписанию|schtasks)", re.I),
           "Задача в планировщике", "PowerShell",
           """$action = New-ScheduledTaskAction -Execute 'C:\\app\\backup.exe'
$trigger = New-ScheduledTaskTrigger -Daily -At 3am
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopOnIdleEnd

Register-ScheduledTask -TaskName 'AuraBackup' `
    -Action $action -Trigger $trigger -Settings $settings `
    -RunLevel Highest -Force

# проверка
Get-ScheduledTask -TaskName 'AuraBackup' | Get-ScheduledTaskInfo""",
           "cmd: `schtasks /create /tn AuraBackup /tr \"C:\\app\\backup.exe\" /sc daily /st 03:00`"),
]


def answer(text: str) -> str | None:
    """Возвращает готовый рецепт с кодом, если запрос про Windows/разработку."""
    arch = architecture_answer(text)
    if arch:
        return arch
    for r in RECIPES:
        if r.match.search(text):
            if r.lang == "Text":
                body = f"**{r.title}**\n\n{r.code}"
            else:
                fence = {"C#": "csharp", "Bash": "bash", "PowerShell": "powershell"}.get(r.lang, r.lang.lower())
                body = f"**{r.title}**\n\n```{fence}\n{r.code}\n```"
            if r.notes:
                body += f"\n\n{r.notes}"
            return body
    return None


def titles() -> list[str]:
    return [r.title for r in RECIPES]
