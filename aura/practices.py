"""Экспертные ответы по инженерным практикам (без LLM, проверенные знания).

Покрывает то, что чаще всего спрашивают у кодера-наставника:
тестирование (фикстуры, моки, flaky, покрытие, пирамида), архитектура (SOLID,
DRY, KISS, слоистая), производительность (профилирование, N+1, индексы, кэш),
Git-практики, код-ревью, отладка, безопасность, Docker, логи,
монолит/микросервисы, rate limiting, feature flags, REST vs GraphQL, деплой.
Каждый ответ — конкретика с примерами кода, а не общие слова.
"""
from __future__ import annotations

import re

TOPICS: list[tuple[re.Pattern, str, str]] = [
    # ─────────────────────────────── базовые концепции
    (re.compile(r"рекурси\w*|recursion", re.I), "Рекурсия",
     """**Рекурсия** — функция вызывает саму себя, пока не дойдёт до **базового случая**.

**Два обязательных элемента:**
1. **Базовый случай** — когда останавливаться (`n == 0`), иначе `RecursionError`.
2. **Шаг приближения** — каждый вызов уменьшает задачу (`n - 1`), иначе бесконечность.

```python
def factorial(n: int) -> int:
    if n <= 1:          # базовый случай
        return 1
    return n * factorial(n - 1)   # шаг приближения

def walk(node):         # обход дерева — естественная рекурсия
    visit(node)
    for child in node.children:
        walk(child)
```

**Как работает:** каждый вызов кладётся в стек вызовов (call stack). Глубина Python
по умолчанию ~1000 — для глубоких структур используй явный стек:

```python
def walk_iter(root):
    stack = [root]
    while stack:
        node = stack.pop()
        visit(node)
        stack.extend(node.children)
```

**Когда не надо:** линейная задача (факториал, сумма списка) проще циклом;
рекурсия оправдана для деревьев, графов, «разделяй и властвуй» (quicksort, mergesort).
**Мемоизация** (`@lru_cache`) превращает экспоненциальную рекурсию в линейную.

```python
from functools import lru_cache

@lru_cache(maxsize=None)
def fib(n: int) -> int:
    return n if n < 2 else fib(n - 1) + fib(n - 2)   # O(n) вместо O(2**n)
```
"""),
    # ─────────────────────────────── принципы
    (re.compile(r"\bSOLID\b", re.I), "SOLID",
     """**SOLID** — 5 принципов объектного дизайна (Robert Martin):

1. **S** — Single Responsibility: у класса одна причина для изменения.
2. **O** — Open/Closed: расширяй поведение, не меняя существующий код (стратегии, плагины).
3. **L** — Liskov Substitution: наследник не ломает контракт родителя (не бросает новые исключения, уважает предусловия/пост-условия).
4. **I** — Interface Segregation: много маленьких интерфейсов лучше одного «толстого».
5. **D** — Dependency Inversion: код зависит от абстракций, а не от конкретных классов.

```python
# Плохо: жёсткая зависимость
class OrderService:
    def __init__(self):
        self.db = PostgresDB()      # нельзя заменить в тесте

# Хорошо: инверсия зависимостей
class OrderService:
    def __init__(self, repo: OrderRepository):
        self.repo = repo            # в тестах — FakeRepository
```

⚠️ Не применяй SOLID фанатично: для скрипта на 100 строк это оверинжиниринг.
Смысл — в тестируемости и дешёвых изменениях, а не в количестве классов."""),

    (re.compile(r"\b(DRY|KISS|YAGNI)\b|принцип\w* (DRY|KISS|YAGNI)", re.I), "DRY / KISS / YAGNI",
     """**Три практичных принципа:**

- **DRY** (Don't Repeat Yourself) — дублирование *знаний*, а не строк. Два похожих
  блока с разной бизнес-логикой — нормально; если меняешь одно и то же в двух
  местах — выноси. Преждевременная абстракция хуже дублирования.
- **KISS** (Keep It Simple) — простейшее решение, которое работает. 40 строк
  вместо фреймворка на 4 слоя.
- **YAGNI** (You Aren't Gonna Need It) — не пиши «на будущее». Параметр, который
  «может пригодиться», — это баг, который ещё не случился.

Правило: **три раза** повторил — выноси в функцию; **два** — оставь как есть."""),

    # ─────────────────────────────── тестирование
    (re.compile(r"(пирамид\w*\s+тест|сколько\s+тест|виды\s+тест|какие\s+тест\w*\s+писать)", re.I),
     "Пирамида тестов",
     """**Пирамида тестов** (снизу вверх):

| Уровень | Доля | Скорость | Что проверяет |
|---|---|---|---|
| Юнит | ~70% | мс | функции/классы изолированно |
| Интеграционные | ~20% | секунды | БД, HTTP, очередь, файлы |
| E2E | ~10% | минуты | сценарии пользователя в браузере |

Антипаттерн «мороженое»: много медленных E2E и почти нет юнитов → CI на час,
падения непонятные. Начинай с юнитов на бизнес-логику, E2E — только на критические пути
(логин, оплата, регистрация)."""),

    (re.compile(r"(flaky|нестабильн\w+ тест|тест\w* падают случайно|случайно падает)", re.I),
     "Flaky-тесты",
     """**Flaky-тест** (падает не всегда) — хуже отсутствующего: ему перестают верить.

Причины и лечение:
1. **Время** — `datetime.now()`, `time.sleep`, часовые пояса → `freezegun`, инъекция
   «часов» как зависимости.
2. **Общий стейт** — тесты зависят от порядка → изоляция: своя БД/схема/транзакция
   на тест, `pytest-forked`/`-p no:cacheprovider`.
3. **Гонки** — асинхронность без ожидания → `await`, `pytest-asyncio`, явные
   `wait_for`, а не `sleep`.
4. **Сеть/внешние API** → мокать (`responses`, `msw`, `vcrpy`).
5. **Случайность** → фиксированный seed, `pytest-randomly` для обнаружения.

Диагностика: запусти `pytest -x --lf -p no:cacheprovider` 50 раз подряд —
воспроизводится? Если да, локализуй по логам с таймстампами."""),

    (re.compile(r"(замокать|мок\w*|mock\w*|подмен\w* баз|fake)", re.I),
     "Моки и подмены",
     """**Что мокать, а что нет:**

| Мокай | Не мокай |
|---|---|
| Внешние HTTP API | Свой код (лучше протестировать реально) |
| Время, random | Слой БД целиком (интеграционный тест честнее) |
| Отправку email/SMS | Простые чистые функции |
| Биллинг/платежи | ORM-запросы (используй тестовую БД) |

```python
# pytest-mock
def test_send_email(mocker):
    smtp = mocker.patch("app.email.smtp_client")
    send_welcome("a@b.ru")
    smtp.send.assert_called_once()

# Подмена зависимости через фикстуру — чище, чем patch
@pytest.fixture
def fake_repo():
    class FakeRepo:
        def get(self, id): return User(id=1, name="Test")
    return FakeRepo()

def test_user(fake_repo):
    assert get_user(1, repo=fake_repo).name == "Test"
```

Правило: мокируй **границу системы** (I/O), а не внутренности. Если для теста
нужно 5 патчей — код слишком связан."""),

    (re.compile(r"(покрыти\w*|coverage|cov\b)", re.I), "Покрытие кода",
     """**Покрытие** показывает, какие строки исполнились, но не качество проверок.

Ориентиры:
- бизнес-логика — **90–100%** (деньги, права, расчёты);
- API-слои — 70–80%;
- утилиты/конфиги — можно ниже;
- **100% везде — цель вредная**: растёт время, появляются «тесты ради галочки».

Полезнее:
```bash
pytest --cov=app --cov-report=term-missing --cov-fail-under=70
```
`Missing` показывает непокрытые строки — начинай с них, а не гонись за цифрой.
Мутационное тестирование (`mutmut`) проверяет, ловят ли тесты реальные баги."""),

    (re.compile(r"(fixture|фикстур)", re.I), "Фикстуры pytest",
     """**Фикстуры** — подготовка окружения с автоочисткой:

```python
import pytest

@pytest.fixture
def db():
    conn = create_test_db()          # setup
    yield conn                        # тест работает с conn
    conn.close()                      # teardown — всегда выполнится

@pytest.fixture(scope="session")      # один раз на весь прогон (быстро)
def app_client():
    with TestClient(app) as c:
        yield c

def test_create_user(db):
    db.insert(User(name="A"))
    assert db.count(User) == 1
```

Ключевое:
- `yield` вместо `return` — гарантированная очистка;
- `scope` (`function`/`module`/`session`) — баланс скорости и изоляции;
- `conftest.py` — общие фикстуры для папки;
- `autouse=True` — только для действительно глобального (настройка логов)."""),

    (re.compile(r"(параметриз|parametrize)", re.I), "Параметризация",
     """**Параметризация** — один тест, много случаев:

```python
import pytest

@pytest.mark.parametrize("a,b,expected", [
    (2, 3, 5),
    (0, 0, 0),
    (-1, 1, 0),
    (10**9, 10**9, 2 * 10**9),
])
def test_add(a, b, expected):
    assert add(a, b) == expected

# с идентификаторами для читаемого отчёта
@pytest.mark.parametrize("email", ["a@b.ru", "x@y.z"], ids=["short", "long"])
def test_valid_email(email):
    assert is_valid(email)
```

Плюс: сразу видно, какой кейс упал, без дублирования кода.
Используй для границ: 0, -1, пустая строка, None, максимумы."""),

    (re.compile(r"(тест\w*\s+на\s+fastapi|тестир\w*\s+(api|endpoint|эндпоинт)|testclient)", re.I),
     "Тесты FastAPI",
     """**Тестирование FastAPI** через `TestClient` (или `httpx.AsyncClient`):

```python
from fastapi.testclient import TestClient
from app.main import app
import pytest

@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c

def test_create_user(client):
    r = client.post("/users", json={"name": "A", "email": "a@b.ru"})
    assert r.status_code == 201
    assert r.json()["id"] == 1

def test_validation_error(client):
    r = client.post("/users", json={"name": ""})
    assert r.status_code == 422          # pydantic отклонил

def test_auth_required(client):
    assert client.get("/me").status_code == 401
```

Подменяй БД через `dependency_overrides`:
```python
app.dependency_overrides[get_db] = lambda: test_db
```
Для async — `httpx.AsyncClient(transport=ASGITransport(app=app))`."""),

    # ─────────────────────────────── производительность
    (re.compile(r"(код\w* медленн|медленн\w* код|оптимизир\w* код|ускор\w* код|профилир)", re.I),
     "Оптимизация кода",
     """**Сначала измерь, потом оптимизируй** — иначе оптимизируешь не то:

```bash
python -m cProfile -s cumtime script.py | head -20     # где время
python -m timeit -s "import x" "x.f()"                  # микробенчмарк
py-spy record -o prof.svg -- python app.py              # живой профиль
```

Типичные источники медленности (по частоте):
1. **N+1 запросы к БД** — самое частое. Решение: `selectinload`/`prefetch_related`.
2. Лишние сетевые вызовы в цикле → батчинг, асинхронность.
3. Неправильные структуры данных → множество вместо списка для `in`.
4. Повторные вычисления → кэш (`functools.lru_cache`, Redis).
5. Сериализация JSON в цикле → `orjson`.

```python
# O(n²) → O(n)
seen = set(items)               # вместо `if x in list(...)`
# или
from functools import lru_cache
@lru_cache(maxsize=1024)
def expensive(n): ...
```

Правило: ускорение в 10 раз без измерения — редкая удача. Сначала профиль."""),

    (re.compile(r"(медленн\w*\s+(sql|запрос)|оптимизир\w*\s+(sql|запрос)|индекс\w*|explain)", re.I),
     "Оптимизация SQL",
     """**Порядок оптимизации SQL:**

1. `EXPLAIN ANALYZE` — смотри, что реально происходит (Seq Scan? Nested Loop?).
2. **Индексы** — по колонкам в `WHERE`, `JOIN`, `ORDER BY`:
   ```sql
   CREATE INDEX idx_users_email ON users(email);
   CREATE INDEX idx_orders_user_created ON orders(user_id, created_at DESC);
   ```
   В составном индексе порядок важен: сначала равенство, потом диапазон/сортировка.
3. **N+1** — один запрос с `JOIN` или `IN (...)` вместо цикла.
4. **Пагинация keyset** вместо `OFFSET` на глубине:
   ```sql
   SELECT * FROM posts WHERE id < :last_id ORDER BY id DESC LIMIT 20;
   ```
5. `SELECT` только нужных колонок, не `SELECT *`.
6. `COUNT(*)` на больших таблицах — дорого; кэшируй или оценивай.

Не создавай индекс «на всякий случай»: он замедляет вставку и занимает память.
Проверяй план после изменений — цифры должны упасть."""),

    (re.compile(r"(кэш|кеш|cache|redis)", re.I), "Кэширование",
     """**Кэширование** — быстрый ответ ценой свежести данных. Слои:

| Слой | Инструмент | Что кэшировать |
|---|---|---|
| В процессе | `lru_cache`, dict | чистые функции, конфиги |
| Распределённый | Redis, Memcached | сессии, результаты тяжёлых запросов |
| HTTP | `Cache-Control`, ETag | статика, ответы API |
| БД | materialized view | агрегаты для дашбордов |

```python
from functools import lru_cache
@lru_cache(maxsize=4096)
def get_settings(): ...

# Redis с TTL и защитой от «промаха стаи»
value = r.get(key)
if value is None:
    value = compute()
    r.setex(key, 300, value)     # 5 минут
```

Главные проблемы:
- **Инвалидация** — как понять, что данные устарели? TTL проще всего.
- **«Промах стаи»** — 1000 запросов одновременно пересчитывают → блокировка
  или stale-while-revalidate.
- Кэшируй только то, что дорого **и** читается часто."""),

    # ─────────────────────────────── архитектура и код
    (re.compile(r"(слоист\w* архитектур|гексагональн|clean architecture|чистая архитектур|"
                r"структур\w* проект|как организовать код)", re.I),
     "Архитектура проекта",
     """**Практичная структура** (без оверинжиниринга):

```
src/
  domain/          # чистые сущности и правила (без фреймворков)
    models.py
    services.py
  application/     # сценарии: use cases
    create_order.py
  infrastructure/ # БД, HTTP, кэш, внешние API
    db/
    api/
  interfaces/      # роутеры, CLI, обработчики событий
    http/
tests/
  unit/            # домен без БД — быстро
  integration/     # с БД/HTTP
```

Правило зависимостей: **внутрь** (инфраструктура → домен), никогда обратно.
Домен не знает про FastAPI/SQLAlchemy — его тестируешь без них.

Когда усложнять: команда 3+ человека, жизнь продукта 1+ год, несколько входных
точек (API, CLI, очереди). Для MVP хватит `models.py` + `api.py`."""),

    (re.compile(r"(code.?review|код.?ревью|ревью код)", re.I), "Код-ревью",
     """**Как ревьюить (и как проходить ревью):**

Автор:
- PR **< 400 строк** — большие не ревьюят, их «одобряют на веру»;
- описание: что/зачем/как проверить, скриншоты для UI;
- один PR — одна логическая задача; рефакторинг отдельно от фичи.

Ревьюер:
- сначала **смысл**, потом стиль (стиль должен ловить линтер, не человек);
- конкретика: «на строке 42 упадёт, если users пустой» вместо «как-то не так»;
- теги: `[blocking]` (нельзя мержить), `[nit]` (мелочь), `[question]`;
- хвали удачные решения — это тоже часть ревью.

Чек-лист: краевые случаи? ошибки обработаны? тесты есть? секреты не утекли?
N+1? индексы? логи для отладки? совместимость API?"""),

    (re.compile(r"(git|ветк|мерж|коммит|rebase|конфликт)", re.I), "Git-практики",
     """**Git на практике:**

- Ветки: `feat/…`, `fix/…`, `chore/…`; живут < 3 дней.
- Коммиты атомарные: `feat(auth): add refresh token`, `fix(api): handle empty body`.
  Conventional Commits → авто-changelog и semver.
- `rebase` перед PR (чистая история), `merge --no-ff` в main (видно фичу).
- Конфликты: `git fetch && git rebase origin/main`, правь по одному файлу.
- Откат: `git revert <sha>` (безопасно в общей ветке), `git reset --hard` — только локально.
- Нашёл баг в проде: `git bisect start; git bisect good <old>; git bisect bad HEAD` —
  бинарный поиск коммита за log₂(n) шагов.

```bash
git add -p                     # коммить осмысленные куски
git commit --amend             # поправить последний (до push)
git stash -u                   # отложить, включая новые файлы
```

Никогда: force-push в общую ветку, коммит `.env`, «fix» на 500 строк без описания."""),

    (re.compile(r"(отлад|debug|баг не могу|не работает|почему падает|traceback)", re.I),
     "Отладка",
     """**Системная отладка** (а не «потыкать и надеяться»):

1. **Воспроизведи** стабильно: минимальный вход, фиксированное окружение.
2. **Сузь** локализацию: `print`/логи бинарным поиском по пути выполнения
   (или `git bisect`, если работало раньше).
3. **Сформулируй гипотезу** и проверь её, а не всё сразу.
4. Используй инструменты:
   ```python
   breakpoint()                 # pdb: n(шаг), s(внутрь), p(выражение), c(дальше)
   ```
   ```bash
   python -X faulthandler app.py    # где зависло
   pytest -x --lf -vv               # первый упавший, подробно
   ```
5. Прочитай **traceback снизу вверх** — последняя строка твоего кода и есть место.
6. Закрепи фикс тестом, который падал до исправления.

Типичные «глупые» причины: старый процесс/кэш, не тот venv, опечатка в имени
переменной окружения, гонка, `None` от API."""),

    (re.compile(r"(безопасн\w*\s+(api|приложен|код)|owasp|sql.?инъекц|xss|csrf|jwt)", re.I),
     "Безопасность кода",
     """**Минимальный чек-лист безопасности:**

1. **SQL-инъекции** — только параметризованные запросы:
   ```python
   cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))   # ✅
   # cur.execute(f"... WHERE id = {user_id}")                     # ❌
   ```
2. **XSS** — экранируй вывод; в HTML не вставляй пользовательские данные
   (`textContent` вместо `innerHTML`, DOMPurify для HTML).
3. **CSRF** — токены для cookie-аутентификации, `SameSite=Lax/Strict`.
4. **Пароли** — `bcrypt`/`argon2`, никогда md5/sha1, никогда в открытом виде.
5. **JWT** — короткий `exp`, проверяй `alg`, refresh-токены отдельно, не храни в localStorage.
6. **Секреты** — только env/vault; `gitleaks` в pre-commit.
7. **Зависимости** — `pip-audit`, `npm audit`, Dependabot/Renovate.
8. **Загрузка файлов** — проверяй тип по содержимому, лимит размера, храни вне webroot.
9. **Ошибки** — не отдавай стектрейсы пользователю.
10. **Права** — проверяй на каждом эндпоинте, а не только в UI."""),

    # ─────────────────────────────── инфраструктура
    (re.compile(r"(dockerfile|докерфайл|образ\w* докер|multi.?stage)", re.I), "Dockerfile",
     """**Продакшен-Dockerfile для Python:**

```dockerfile
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt   # кэшируемый слой
COPY . .
RUN adduser --disabled-password app && chown -R app /app
USER app
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

Правила:
- зависимости **отдельным слоем** от кода — пересборка в разы быстрее;
- **non-root** пользователь;
- `.dockerignore` с `.venv`, `.git`, `__pycache__`, тестами;
- multi-stage, если нужна сборка (wheel/фронтенд) — финальный образ без компиляторов;
- не `pip install -r` + `COPY . .` в одном слое — теряется кэш."""),

    (re.compile(r"(логгир|logging|структурн\w* лог|логи\b)", re.I), "Логирование",
     """**Логи, по которым можно отлаживать:**

```python
import logging, json
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s %(levelname)s %(name)s %(message)s')
log = logging.getLogger(__name__)

log.info("order created", extra={"order_id": 42, "user_id": 7, "amount": 1990})
```

Правила:
- **структурные** логи (JSON) в проде — машиночитаемо, поиск по полям;
- уровни: DEBUG (локально), INFO (бизнес-события), WARNING (деградация),
  ERROR (сломалось, но работаем), CRITICAL (всё лежит);
- **никогда** не логируй пароли, токены, номера карт, персональные данные;
- correlation/request id — чтобы собрать цепочку по сервисам;
- в исключениях — `log.exception(...)` (со стектрейсом).

Антипаттерн: `print` вместо логов, логирование в цикле на каждый элемент
(100k строк за минуту), «Error» без контекста."""),

    (re.compile(r"(микросервис|monolith|монолит|что выбрать.*архитектур)", re.I), "Монолит или микросервисы",
     """**Монолит или микросервисы?**

Начинай с **модульного монолита**: один деплой, но чёткие границы модулей
(пакеты с публичным API, без «залезания» внутрь). Это 95% проектов до
серьёзного масштаба.

Микросервисы оправданы, когда:
- команды 10+ человек и мешают друг другу в одном репозитории;
- разные части требуют разного масштабирования (видео-транскодинг vs CRUD);
- разные релизные циклы и языки.

Цена микросервисов: сетевые ошибки, распределённые транзакции (saga),
наблюдаемость, локальная разработка, деплой-оркестрация. Всё это нужно уметь.

Промежуточный вариант: выдели 1–2 сервиса, которые реально страдают
(например, обработка файлов), остальное — в монолите."""),

    # ─────────────────────────────── дополнения
    (re.compile(r"(n\s*\+\s*1|nплюс1)", re.I), "Проблема N+1",
     """**Проблема N+1 запросов** — самый частый баг производительности в ORM.

Суть: 1 запрос за списком, затем ещё N запросов за связанными данными в цикле.

```python
# ❌ N+1: 1 + N запросов
posts = session.query(Post).all()          # 1
for p in posts:
    print(p.author.name)                   # ещё N

# ✅ жадная загрузка: 1–2 запроса
from sqlalchemy.orm import selectinload
posts = session.query(Post).options(selectinload(Post.author)).all()

# ✅ Django
posts = Post.objects.select_related("author").all()      # FK
posts = Post.objects.prefetch_related("tags").all()      # M2M
```

Как заметить: логируй SQL (`echo=True`, Django Debug Toolbar, `django-silk`),
считай запросы на страницу. Норма — 5–15 запросов, не 200."""),

    (re.compile(r"(rate.?limit|лимит\w* запрос|ограничени\w* запросо)", re.I), "Rate limiting",
     """**Rate limiting** — защита от злоупотреблений и перегрузки.

```python
# fixed window в Redis
import time
def allow(user_id: str, limit: int = 100, window: int = 60) -> bool:
    key = f"rl:{user_id}:{int(time.time()) // window}"
    n = r.incr(key)
    if n == 1:
        r.expire(key, window)
    return n <= limit
```

Что важно:
- алгоритмы: fixed window (просто), sliding window (точнее), token bucket (плавные всплески);
- лимиты по пользователю, IP и API-ключу; отдельно для «дорогих» эндпоинтов;
- возвращай `429` + `Retry-After`, заголовки `X-RateLimit-*`;
- в кластере — общий счётчик в Redis, а не в памяти процесса."""),

    (re.compile(r"(feature.?flag|фиче.?флаг|фича.?флаг|фиче.?тогл)", re.I), "Feature flags",
     """**Feature flags** — включать код без релиза.

```python
if flags.enabled("new_checkout", user_id=user.id, percent=10):
    return new_checkout(...)
return old_checkout(...)
```

Зачем: канареечный релиз (10% пользователей), откат за секунды без деплоя,
A/B-тесты, отключение тяжёлой фичи при инциденте.

Правила:
- флаг живёт недели, не годы — иначе мёртвые ветки кода;
- удаляй после полного раската;
- не прячь за флагами изменения схемы БД — нужны миграции;
- сервисы: Unleash, Flagsmith (self-host), LaunchDarkly; просто — таблица в БД."""),

    (re.compile(r"(rest\s+(или|vs\.?)\s+graphql|graphql\s+(или|vs\.?)\s+rest)", re.I),
     "REST или GraphQL",
     """**REST или GraphQL** — зависит от клиентов:

| | REST | GraphQL |
|---|---|---|
| Клиенты | простые, много разных | сложный SPA/мобилка |
| Проблема | over/under-fetching | сложность кэша и авторизации |
| Кэш | HTTP-кэш из коробки | нужен Apollo/urql + persist |
| Файлы/стримы | естественно | неуклюже |
| Простота | высокая | средняя (схема, N+1) |

Практика: REST для публичного API и CRUD; GraphQL — когда клиентов много и
наборы полей часто меняются. Гибрид тоже нормален.
Для внутренних сервисов рассмотри gRPC (бинарный, строгая схема)."""),

    (re.compile(r"(как\s+депло|деплой|развернут\w*|выкат\w*|rollout)", re.I), "Деплой",
     """**Деплой без боли:**

1. **Артефакт** — Docker-образ, собранный один раз; тег = git sha.
2. **Окружения** — dev/staging/prod, одинаковые; различаются только значения конфигурации.
3. **Миграции БД** — отдельным шагом, обратно совместимые (добавить колонку → код → удалить старое).
4. **Стратегии**: rolling (по умолчанию), blue-green (мгновенный откат), canary (10% → 100%).
5. **Health-check** + readiness/liveness — трафик только после старта.
6. **Откат** — предыдущий образ + совместимая схема; проверь заранее.
7. **Секреты** — из хранилища, не в образе.
8. **Наблюдаемость** — логи/метрики/алерты до релиза.

```bash
docker build -t app:$(git rev-parse --short HEAD) .
docker push registry/app:$(git rev-parse --short HEAD)
```"""),
]


def answer(text: str) -> str | None:
    """Возвращает экспертный ответ, если вопрос про практику инженерии."""
    for rx, title, body in TOPICS:
        if rx.search(text):
            # тело уже начинается с жирного заголовка — не дублируем
            if body.lstrip().startswith("**"):
                return body
            return f"**{title}**\n\n{body}"
    return None


def topics() -> list[str]:
    return [t for _, t, _ in TOPICS]
