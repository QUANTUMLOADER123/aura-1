# Windows: разработка на C# / .NET и WinUI

Категория: разработка · Windows, C#, .NET, WinUI, WPF

## Ниши .NET

| Технология | Задача | Статус |
|---|---|---|
| **Console / library** | CLI, утилиты, библиотеки | актуально |
| **ASP.NET Core** | веб-API, бэкенд | актуально |
| **WPF** (.NET) | десктоп с богатым UI | поддерживается |
| **WinUI 3** | современный десктоп, Fluent | рекомендуемо |
| **WinForms** | быстрые бизнес-формы | поддерживается |
| **MAUI** | кроссплатформенные десктоп+мобилки | развивается |
| **UWP** | магазинные приложения | legacy |
| **Blazor** | веб-UI на C# | актуально |
| **Unity / Godot** | игры | отдельная экосистема |

## Язык C#: ключевое

```csharp
// records — неизменяемые данные с равенством
public record User(int Id, string Name, string Email);

// pattern matching
string Describe(object o) => o switch {
    int n when n < 0 => "отрицательное",
    int n => $"число {n}",
    string { Length: 0 } => "пустая строка",
    User { Name: "admin" } u => $"админ {u.Id}",
    null => "null",
    _ => "что-то ещё"
};

// async/await — не блокируй
public async Task<string> FetchAsync(HttpClient http, string url, CancellationToken ct = default)
{
    using var resp = await http.GetAsync(url, ct);
    resp.EnsureSuccessStatusCode();
    return await resp.Content.ReadAsStringAsync(ct);
}

// nullable reference types (включи в csproj: <Nullable>enable</Nullable>)
public string? TryFind(string key) => _map.TryGetValue(key, out var v) ? v : null;

// LINQ
var top = users
    .Where(u => u.IsActive)
    .OrderByDescending(u => u.Score)
    .Take(10)
    .Select(u => new { u.Name, u.Score })
    .ToList();

// Span для производительности
ReadOnlySpan<char> slice = "hello world".AsSpan(0, 5);
```

`IDisposable` / `using` — обязательны для файлов, соединений, handle:

```csharp
using var stream = File.OpenRead("data.bin");       // освободится в конце области
```

## WinForms — быстрый старт

```csharp
var form = new Form { Text = "Aura", Width = 500, Height = 300 };
var button = new Button { Text = "Нажми", Left = 20, Top = 20 };
var label = new Label { Text = "Привет", Left = 20, Top = 70, Width = 400 };

button.Click += (s, e) => label.Text = $"Время: {DateTime.Now:T}";

form.Controls.Add(button);
form.Controls.Add(label);
Application.Run(form);
```

Long-операции — в `Task.Run`, обновлять UI только через `Invoke`:

```csharp
button.Click += async (s, e) =>
{
    button.Enabled = false;
    var result = await Task.Run(() => HeavyWork());   // не блокирует UI
    label.Text = result;
    button.Enabled = true;
};
```

## WPF — XAML + MVVM

```xml
<Window x:Class="App.MainWindow"
        xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Aura" Height="300" Width="500">
  <Grid Margin="20">
    <Grid.RowDefinitions>
      <RowDefinition Height="Auto"/>
      <RowDefinition Height="*"/>
    </Grid.RowDefinitions>
    <TextBlock Text="{Binding Title}" FontSize="24"/>
    <ListBox Grid.Row="1" ItemsSource="{Binding Items}"
             SelectedItem="{Binding Selected}"/>
  </Grid>
</Window>
```

```csharp
public partial class MainWindow : Window
{
    public MainWindow()
    {
        InitializeComponent();
        DataContext = new MainViewModel();
    }
}

public class MainViewModel : INotifyPropertyChanged
{
    private string _title = "Aura";
    public string Title
    {
        get => _title;
        set { _title = value; PropertyChanged?.Invoke(this, new(nameof(Title))); }
    }
    public ObservableCollection<string> Items { get; } = new() { "a", "b" };
    public event PropertyChangedEventHandler? PropertyChanged;
}
```

MVVM-правило: **ViewModel не знает про控件** (нет `MessageBox`, `TextBlock`);
взаимодействие через команды и события. Библиотеки: CommunityToolkit.Mvvm,
ReactiveUI, Prism.

## WinUI 3 — современный десктоп

```xml
<Window x:Class="App.MainWindow"
        xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml">
  <StackPanel Padding="24" Spacing="12">
    <TextBlock Text="Aura" Style="{StaticResource TitleTextBlockStyle}"/>
    <Button Content="Нажми" Style="{StaticResource AccentButtonStyle}"
            Click="OnClick"/>
  </StackPanel>
</Window>
```

```csharp
// csproj: <UseWinUI>true</UseWinUI>, TargetFramework net8.0-windows10.0.19041.0
var window = new MainWindow();
window.Activate();
```

WinUI 3 = Fluent Design, тёмная тема, живые плитки NuGet `Microsoft.WindowsAppSDK`.

## Работа с системой из .NET

```csharp
// Реестр
using Microsoft.Win32;
using var key = Registry.CurrentUser.CreateSubKey(@"Software\MyApp");
key.SetValue("Version", "1.0");
var v = key.GetValue("Version") as string;

// Процессы
using var p = Process.Start(new ProcessStartInfo("notepad.exe") { UseShellExecute = true });
p!.WaitForExit();

// Служба Windows
// dotnet add package Microsoft.Extensions.Hosting.WindowsServices
Host.CreateDefaultBuilder(args)
    .UseWindowsService(o => o.ServiceName = "MyService")
    .ConfigureServices(s => s.AddHostedService<Worker>())
    .Build().Run();

// P/Invoke
[DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
static extern bool MoveFileEx(string oldName, string newName, uint flags);
const uint MOVEFILE_DELAY_UNTIL_REBOOT = 0x4;
MoveFileEx(@"C:\tmp\a.txt", null, MOVEFILE_DELAY_UNTIL_REBOOT);
```

Для сложных Win32 API — пакет **PInvoke.User32** или **Vanara**.

## Сборка и публикация

```bash
dotnet new console -n App
dotnet build -c Release
dotnet run
dotnet publish -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true
# одна exe без установленного .NET
```

Для AOT: `-p:PublishAot=true` (быстрый старт, меньше памяти, но ограничения рефлексии).

Установщики: **Inno Setup** (бесплатно, простой), **WiX Toolset** (MSI),
**MSIX** (магазин).

## Упаковка и MSIX

```xml
<Identity Name="Aura.App" Publisher="CN=Aura" Version="1.0.0.0"/>
```

MSIX: sandbox, автообновление, подпись сертификатом. Требует подписи,
для локальных тестов — `makeappx` + `signtool` с self-signed сертификатом.

## Отладка .NET

- `dotnet run` + `launchSettings.json` — профили;
- Visual Studio / Rider: точки останова, `DebuggerDisplay`;
- логирование: `Microsoft.Extensions.Logging` + Serilog;
- диагностика: `dotnet-counters`, `dotnet-dump`, `dotnet-trace`;
- `GC` и утечки: `dotnet-gcdump`, `CLR Profiler`.
