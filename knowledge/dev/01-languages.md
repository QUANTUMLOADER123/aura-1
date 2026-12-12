# Навыки разработчика: языки и идиомы

Категория: разработка · языки, синтаксис, идиомы

## Как выбрать язык

| Задача | Язык | Почему |
|---|---|---|
| Бэкенд API | Python, Go, Node/TS, C# | экосистема, скорость разработки |
| Высокие нагрузки | Go, Rust, C++ | производительность, память |
| Данные/ML | Python | библиотеки |
| Фронтенд | TypeScript | типы, экосистема |
| Скрипты/DevOps | Python, Bash, PowerShell | скорость, доступность |
| Системное ПО | Rust, C, C++ | контроль памяти |
| Мобилки | Kotlin, Swift, Dart, TS | платформы |
| Игры | C#, C++, Rust | движки |

## Python: идиомы

```python
# множественные присваивания и распаковка
a, b = b, a
first, *rest = [1, 2, 3]

# списковые включения (быстрее цикла)
squares = [x * x for x in range(10) if x % 2 == 0]
by_id = {u.id: u for u in users}

# генераторы — экономят память
def read_lines(path):
    with open(path) as f:
        yield from (line.strip() for line in f)

# контекстные менеджеры
from contextlib import contextmanager

@contextmanager
def timer(label):
    import time
    t0 = time.perf_counter()
    yield
    print(f"{label}: {time.perf_counter() - t0:.3f}s")

# dataclass вместо ручного __init__
from dataclasses import dataclass, field

@dataclass(frozen=True, slots=True)
class Point:
    x: float
    y: float
    tags: list[str] = field(default_factory=list)

# match (3.10+)
match command:
    case {"type": "move", "x": x, "y": y}: move(x, y)
    case ["quit"]: quit()
    case _: print("неизвестно")

# walrus :=
if (n := len(data)) > 100:
    print(f"слишком много: {n}")
```

Что важно: **типизация** (`def f(x: int) -> str`), `ruff`+`black`, `asyncio` для I/O,
GIL обходится процессами (`multiprocessing`) или нативными расширениями.

## JavaScript / TypeScript

```typescript
// типы вместо комментариев
interface User { id: number; name: string; email?: string }

function greet(u: User): string {
  return `Привет, ${u.name}`;
}

// дженерики
function first<T>(items: T[]): T | undefined {
  return items[0];
}

// discriminated union — типобезопасные состояния
type Result<T> =
  | { ok: true; value: T }
  | { ok: false; error: string };

function unwrap<T>(r: Result<T>): T {
  if (!r.ok) throw new Error(r.error);
  return r.value;
}

// async: всегда обрабатывай ошибки
const data = await fetch(url).then(r => r.json()).catch(() => null);

// Promise.all — параллельно, не последовательно
const [users, posts] = await Promise.all([getUsers(), getPosts()]);
```

Частые ловушки:
- `==` vs `===` — только строгое;
- `this` в обычной функции vs стрелочной;
- мутация массивов (`sort` меняет исходный — копируй `[...arr]`);
- `0.1 + 0.2 !== 0.3` — деньги считай в копейках;
- `for...in` по массиву — только `for...of`;
- `JSON.parse` без try/catch.

## Go

```go
// ошибки — явно, без исключений
func readConfig(path string) (*Config, error) {
    data, err := os.ReadFile(path)
    if err != nil {
        return nil, fmt.Errorf("read config: %w", err)
    }
    var cfg Config
    if err := json.Unmarshal(data, &cfg); err != nil {
        return nil, fmt.Errorf("parse: %w", err)
    }
    return &cfg, nil
}

// горутины и контекст
ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
defer cancel()
go func() { ... }()
```

Идиомы: интерфейсы маленькие, `defer` для очистки, `error` последний,
`context` первым параметром.

## Rust

```rust
// владение и заимствование
fn first_word(s: &str) -> &str {
    s.split_whitespace().next().unwrap_or("")
}

// Result вместо исключений
fn read_number(s: &str) -> Result<i32, std::num::ParseIntError> {
    s.trim().parse()
}

// pattern matching
match read_number("42") {
    Ok(n) => println!("число {n}"),
    Err(e) => eprintln!("ошибка: {e}"),
}

// Option
let name = maybe_name.unwrap_or_else(|| "гость".into());
```

## SQL

```sql
-- CTE вместо вложенных запросов
WITH active AS (
    SELECT id, name FROM users WHERE deleted_at IS NULL
)
SELECT a.name, COUNT(o.id) AS orders
FROM active a
LEFT JOIN orders o ON o.user_id = a.id
GROUP BY a.id, a.name
HAVING COUNT(o.id) > 0
ORDER BY orders DESC
LIMIT 10;

-- оконные функции
SELECT name, salary,
       RANK() OVER (PARTITION BY dept ORDER BY salary DESC) AS rank
FROM employees;
```

## Bash

```bash
#!/usr/bin/env bash
set -euo pipefail        # ошибка → выход, неопределённые → ошибка, пайпы
IFS=$'\n\t'

main() {
    local file="${1:?нужен путь к файлу}"
    [[ -f "$file" ]] || { echo "нет файла: $file" >&2; exit 1; }
    while IFS= read -r line; do
        echo "$line"
    done < "$file"
}

main "$@"
```

Всегда: кавычки вокруг переменных, `"$@"` вместо `$*`, `[[ ]]` вместо `[ ]`.
