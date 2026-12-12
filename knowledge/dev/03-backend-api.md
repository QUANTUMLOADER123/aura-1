# Навыки разработчика: бэкенд, API, базы данных

Категория: разработка · API, REST, gRPC, SQL, кэш

## REST: дизайн

| Ресурс | Метод | Путь | Код |
|---|---|---|---|
| список | GET | `/users?limit=20&cursor=...` | 200 |
| один | GET | `/users/{id}` | 200 / 404 |
| создать | POST | `/users` | 201 + Location |
| заменить | PUT | `/users/{id}` | 200 / 204 |
| обновить | PATCH | `/users/{id}` | 200 |
| удалить | DELETE | `/users/{id}` | 204 |

Правила:
- существительные во множественном числе, без глаголов (`/orders`, не `/getOrders`);
- вложенность ≤ 2 уровней (`/users/{id}/orders`);
- коды: 400 (валидация), 401 (не аутентифицирован), 403 (нет прав),
  404, 409 (конфликт), 422 (семантическая ошибка), 429 (лимит), 500;
- пагинация: `limit/offset` для простого, **cursor** для больших и стабильных;
- версионирование: `/v1/` или заголовок `Accept-Version`;
- ошибки единым форматом:

```json
{"error": {"code": "validation_error", "message": "email уже занят",
           "field": "email", "request_id": "abc"}}
```

## HTTP: что важно знать

- **идемпотентность**: GET, PUT, DELETE — повторяемы; POST — нет (нужен `Idempotency-Key`);
- **кэш**: `Cache-Control: max-age=60, private`, `ETag`/`If-None-Match` → 304;
- **CORS**: `Access-Control-Allow-Origin`, preflight `OPTIONS`;
- **таймауты**: клиент не должен ждать вечно (`connect` 2s, `read` 10s);
- **ретраи** с экспоненциальной задержкой и jitter для 5xx/429;
- **keep-alive** и пул соединений — иначе TLS handshake на каждый запрос.

## Пример API на FastAPI

```python
from fastapi import FastAPI, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field

app = FastAPI(title="Aura API", version="1.0")

class UserIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    age: int | None = Field(default=None, ge=0, le=150)

class UserOut(UserIn):
    id: int

_db: dict[int, UserOut] = {}

@app.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserIn):
    uid = max(_db, default=0) + 1
    user = UserOut(id=uid, **payload.model_dump())
    _db[uid] = user
    return user

@app.get("/users/{uid}", response_model=UserOut)
def get_user(uid: int):
    if uid not in _db:
        raise HTTPException(404, "user not found")
    return _db[uid]
```

Проверено: `POST /users {"name":"A","email":"a@b.ru"}` → 201; неверный email → 422.

## Аутентификация

| Способ | Когда | Детали |
|---|---|---|
| JWT | SPA, мобилки, API | короткий access (15 мин) + refresh |
| Сессии + cookie | серверный рендеринг | `HttpOnly`, `Secure`, `SameSite` |
| API-ключ | сервис-сервис | заголовок `X-API-Key`, ротация |
| OAuth2/OIDC | вход через Google/GitHub | `authorization_code` + PKCE |
| mTLS | внутренние сервисы | сертификаты |

JWT-правила: проверяй `alg` (только ожидаемый!), `exp`, `aud`, `iss`;
секрет не в коде; refresh-токен храни в httpOnly cookie, не в localStorage.

## Работа с БД: практика

```python
# параметризованный запрос — только так
cur.execute("SELECT id, name FROM users WHERE email = %s", (email,))

# транзакция: всё или ничего
with conn.transaction():
    conn.execute("UPDATE accounts SET balance = balance - %s WHERE id = %s", (amt, a))
    conn.execute("UPDATE accounts SET balance = balance + %s WHERE id = %s", (amt, b))
```

Индексы:
```sql
CREATE INDEX CONCURRENTLY idx_orders_user_created
    ON orders (user_id, created_at DESC);
```
- `CONCURRENTLY` — без блокировки таблицы (Postgres);
- составной индекс: равенства первыми, диапазоны/сортировка после;
- не индексируй всё подряд — вставки замедляются.

Миграции: **Alembic** (Python), **Prisma Migrate**, **golang-migrate**, **Flyway**.
Правило: миграции **обратно совместимы** (старый код работает с новой схемой).

## Кэш

```python
import redis, json
r = redis.Redis()

def get_user(uid):
    key = f"user:{uid}"
    if (cached := r.get(key)):
        return json.loads(cached)
    user = db.load_user(uid)
    r.setex(key, 300, json.dumps(user))
    return user
```

- ключи с версией (`user:v2:42`) — для инвалидации без поиска;
- TTL всегда, даже 1 час;
- не кэшируй персональные/платёжные данные без шифрования;
- «кеш-штампед»: блокировка через `SET NX` или stale-while-revalidate.

## Очереди и фоновые задачи

```python
# Celery
@app.task(bind=True, max_retries=3)
def send_email(self, to, subject):
    try:
        smtp.send(to, subject)
    except SMTPError as e:
        raise self.retry(exc=e, countdown=2 ** self.request.retries)
```

Правила:
- задачи **идемпотентны** (могут выполниться дважды);
- DLQ (dead letter queue) для сбоев;
- не кидай в очередь огромные объекты — передавай id;
- для простого — `arq`, `rq`, `dramatiq`.

## Наблюдаемость API

- **логи**: request_id, latency, status, user_id (без PII);
- **метрики**: RPS, p50/p95/p99 латентность, error rate, saturation;
- **трейсы**: OpenTelemetry → Jaeger/Tempo;
- **алерты** на SLO: «p95 < 300ms 99% времени», а не «CPU > 80%».

## Чек-лист бэкенда перед пролом

- [ ] валидация всех входов
- [ ] авторизация на каждом эндпоинте (не только аутентификация)
- [ ] параметризованный SQL
- [ ] таймауты и лимиты на внешние вызовы
- [ ] пагинация на всех списках
- [ ] rate limiting
- [ ] миграции обратимы
- [ ] health/readiness эндпоинты
- [ ] structured logs + request_id
- [ ] secrets из окружения
