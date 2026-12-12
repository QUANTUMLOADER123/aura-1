# Тестирование: рабочий плейбук

Категория: разработка · тестирование, pytest, моки, CI

## С чего начать проект

1. Установи `pytest`, `pytest-cov`, `pytest-mock`, `hypothesis`.
2. Создай `tests/conftest.py` с общими фикстурами.
3. Настрой `pyproject.toml`:

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-q --strict-markers"
markers = ["slow: медленные тесты", "integration: требуют БД/сети"]

[tool.coverage.run]
source = ["app"]
omit = ["*/tests/*"]
```

Запуск: `pytest -m "not slow"` локально, `pytest` в CI.

## Структура тестов

```
tests/
  conftest.py          # общие фикстуры
  unit/
    test_pricing.py    # чистая логика, без БД
  integration/
    test_users_api.py  # БД + HTTP
  e2e/
    test_checkout.py   # полный сценарий
```

Правило имени: `test_<что>_<условие>_<ожидание>`, например
`test_discount_negative_raises`.

## Фикстуры по уровням

```python
import pytest

@pytest.fixture(scope="session")
def engine():
    from sqlalchemy import create_engine
    eng = create_engine("postgresql://test:test@localhost/test")
    yield eng
    eng.dispose()

@pytest.fixture
def session(engine):
    from sqlalchemy.orm import Session
    with Session(engine) as s:
        yield s
        s.rollback()          # изоляция: каждый тест в своей транзакции

@pytest.fixture
def client(session):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.deps import get_db
    app.dependency_overrides[get_db] = lambda: session
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
```

## Частые сценарии

### Проверка исключения

```python
def test_divide_by_zero():
    with pytest.raises(ZeroDivisionError, match="ноль"):
        divide(1, 0)
```

### Параметризация

```python
@pytest.mark.parametrize("value,expected", [(0, 0), (1, 1), (-1, 1)])
def test_abs(value, expected):
    assert abs(value) == expected
```

### Тест с временем

```python
from freezegun import freeze_time

@freeze_time("2026-01-01 12:00:00")
def test_token_expiry():
    token = make_token(ttl=3600)
    assert token.expires_at.isoformat() == "2026-01-01T13:00:00"
```

### Тест сети

```python
def test_github_retry(requests_mock):
    requests_mock.get("https://api.github.com/x", [
        {"status_code": 500}, {"status_code": 200, "json": {"ok": True}},
    ])
    assert fetch_with_retry("x") == {"ok": True}
```

### Асинхронный тест

```python
import pytest

@pytest.mark.asyncio
async def test_fetch():
    assert await fetch_one() == 1
```

## Что тестировать в первую очередь

| Приоритет | Что |
|---|---|
| 1 | Деньги, скидки, налоги, права доступа |
| 2 | Парсинг и валидация входных данных |
| 3 | Границы: пусто, None, максимум, отрицательные |
| 4 | Обработка ошибок внешних сервисов (таймаут, 500) |
| 5 | Идемпотентность (повторный запрос не создаёт дубль) |

## Anti-patterns

- Тест зависит от другого теста (порядок запуска).
- `assert result` вместо конкретного значения.
- Мок того, что тестируешь (тест всегда зелёный).
- `time.sleep` в тестах вместо ожиданий.
- Тест «на всё» в 300 строк — падает непонятно где.
- Игнорируемый `pytest.skip` без причины.

## CI-минимум

```yaml
- run: pytest --cov --cov-fail-under=70
- run: pytest -m "not slow"       # быстрый прогон на каждый PR
```

Медленные тесты — отдельным job по расписанию.
