# Навыки разработчика: DevOps и инфраструктура

Категория: разработка · Docker, Linux, CI/CD, мониторинг

## Docker: практические рецепты

```dockerfile
# Python: кэш слоёв + non-root
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
RUN useradd -m app && chown -R app /app
USER app
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

```dockerfile
# Node: multi-stage
FROM node:20-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
```

```bash
docker build -t app:1.0 .
docker run -d --name app -p 8000:8000 --env-file .env app:1.0
docker logs -f app
docker exec -it app sh
docker stats
docker system prune -af --volumes     # осторожно: удаляет всё неиспользуемое
```

**docker-compose:**

```yaml
services:
  app:
    build: .
    ports: ["8000:8000"]
    environment:
      DATABASE_URL: postgresql://app:app@db:5432/app
    depends_on:
      db: { condition: service_healthy }
  db:
    image: postgres:16-alpine
    environment: { POSTGRES_USER: app, POSTGRES_PASSWORD: app, POSTGRES_DB: app }
    volumes: [pgdata:/var/lib/postgresql/data]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U app"]
      interval: 5s
volumes: { pgdata: {} }
```

Частые ошибки: `latest` в проде, секреты в образе, запуск от root,
нет `.dockerignore` (контекст в гигабайтах).

## Linux: минимум для разработчика

```bash
# процессы
ps aux | grep python
top -p $(pgrep -f app.py)
kill -TERM <pid>            # сначала TERM, потом KILL

# порты
ss -tlnp | grep 8000
lsof -i :8000

# диск
df -h
du -sh * | sort -h | tail
ncdu

# логи
journalctl -u myservice -f
tail -f /var/log/nginx/error.log

# права
ls -la
chmod 644 file
chown user:group file
sudo -u nobody id

# сеть
curl -v https://example.com
dig example.com
traceroute example.com
```

systemd unit:

```ini
[Unit]
Description=Aura API
After=network.target

[Service]
User=app
WorkingDirectory=/opt/aura
ExecStart=/opt/aura/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=on-failure
RestartSec=3
EnvironmentFile=/etc/aura/env

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now aura
journalctl -u aura -f
```

## CI/CD: этапы

```
lint → unit tests → build → security scan → deploy staging → e2e → deploy prod
```

- **кэшируй** зависимости и слои;
- **артефакт** собирается один раз, деплоится тот же образ;
- **миграции** до переключения трафика, обратно совместимые;
- **откат** — предыдущий тег образа;
- **секреты** — в секрет-хранилище, не в логах.

## Мониторинг и алерты

| Сигнал | Инструмент | Алерт |
|---|---|---|
| метрики | Prometheus | p99 latency, error rate |
| логи | Loki/ELK | всплеск ошибок |
| трейсы | Jaeger/Tempo | медленные спаны |
| uptime | внешний пробник | недоступность |
| бизнес | счётчики | падение заказов |

Золотые сигналы (Google SRE): **latency, traffic, errors, saturation**.

Алерты — на симптомы для пользователей, не на CPU. «p95 > 500ms 5 минут» лучше
«CPU > 80%».

## Бэкапы

- правило 3-2-1: 3 копии, 2 носителя, 1 вне площадки;
- проверяй **восстановление**, а не только создание бэкапа;
- для БД — `pg_dump`/`pg_basebackup` + WAL-архив для PITR;
- шифруй бэкапы, храни ключи отдельно.

```bash
pg_dump -Fc app > app_$(date +%F).dump
pg_restore -d app_new app_2026-01-01.dump
```

## Безопасность инфраструктуры

- SSH: только ключи, `PermitRootLogin no`, `fail2ban`;
- firewall: закрыто всё, что не нужно (`ufw default deny incoming`);
- контейнеры: non-root, read-only ФС где можно, лимиты памяти/CPU;
- зависимости: `pip-audit`, `npm audit`, Dependabot;
- сканеры образов: Trivy;
- секреты: Vault/SOPS/Doppler, не `.env` в git;
- TLS везде, HSTS, сертификаты автоматом (Caddy/Let's Encrypt).

## Kubernetes: минимум

```yaml
apiVersion: apps/v1
kind: Deployment
metadata: { name: aura }
spec:
  replicas: 2
  selector: { matchLabels: { app: aura } }
  template:
    metadata: { labels: { app: aura } }
    spec:
      containers:
        - name: aura
          image: registry/aura:1.0
          ports: [{ containerPort: 8000 }]
          resources:
            requests: { cpu: 100m, memory: 256Mi }
            limits: { cpu: 500m, memory: 512Mi }
          readinessProbe:
            httpGet: { path: /health, port: 8000 }
```

```bash
kubectl get pods -w
kubectl logs -f deploy/aura
kubectl exec -it deploy/aura -- sh
kubectl rollout undo deploy/aura
```
