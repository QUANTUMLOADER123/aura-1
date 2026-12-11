# Python

Категория: разработка · Python, качество кода, backend

## Основы
- PEP 8, чёрный (black/ruff format), линтеры: ruff, mypy.
- Виртуальные окружения: venv, uv (быстрее).
- f-строки для форматирования.
- Type hints — везде, где возможно: `def get_user(uid: int) -> User | None:`.

## Коллекции
list, dict, set, tuple. Comprehensions: `[x*2 for x in items if x > 0]`. `collections`: Counter, defaultdict, deque. Генераторы для больших данных. dataclasses/Pydantic для структур.

## Контекстные менеджеры
`with open(...) as f:`, свои — через `contextlib.contextmanager`. Ресурсы освобождаются.

## Функции
Аргументы: позиционные, именованные, `*args`, `**kwargs`. Значения по умолчанию — immutable (`None`, не `[]`). Docstrings (Google/NumPy стиль). Декораторы для сквозной логики.

## ООП
dataclass для данных, обычные классы для поведения. `__slots__`, properties, `@staticmethod/@classmethod`. Наследование — только при реальной иерархии, композиция чаще.

## Асинхронность
asyncio для I/O-bound: `async def`, `await`, `asyncio.gather`, TaskGroup. Не блокируй event loop CPU-тяжёлым — ProcessPool. `httpx.AsyncClient` для HTTP. `aiofiles` для файлов.

## FastAPI
- Pydantic-модели для валидации.
- Dependency Injection: Depends для БД/аутентификации.
- Router'ы по доменам, префиксы, теги.
- Async эндпоинты для I/O, sync — для CPU (или def в threadpool).
- Middleware для CORS/логов/ошибок.
- BackgroundTasks/очереди (Celery, arq, Dramatiq) для долгого.
- OpenAPI бесплатно — используй.

## Django
ORM, миграции, админка, DRF для API. Celery для фона. Кэш (Redis). Индексы в БД, select_related/prefetch_related против N+1.

## Базы данных
PostgreSQL — по умолчанию. Индексы под запросы, транзакции, миграции (Alembic/Django migrations). SQLAlchemy 2.x для SQLAlchemy-проектов. Redis для кэша/очередей. Не храни секреты в коде — env.

## Тесты
pytest + fixtures, parametrize, coverage. testcontainers/tmp DB. Юниты + интеграционные. Мокай внешние сервисы (respx, pytest-mock).

## Производительность
Профилирование: cProfile, py-spy. `functools.lru_cache`. Пакетные операции вместо N+1. Векторизация (numpy) где возможно. Пул соединений (asyncpg, psycopg_pool).

## Частые ошибки
- `except Exception: pass`.
- `is` для сравнения значений.
- Изменяемые дефолтные аргументы.
- Глобальное состояние.
- Конкатенация строк в цикле (+=) для больших объёмов — join.
- Импорт `*`.
- Секреты в репозитории.
