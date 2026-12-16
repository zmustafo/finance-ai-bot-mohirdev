# ── Stage 1: Собираем мини-апп (Node.js официальный образ — быстро) ──────────
FROM node:20-slim AS frontend-builder

WORKDIR /app/mini_app

# Сначала только package.json — кешируем node_modules отдельным слоем
# Пересборка только если изменились зависимости
COPY mini_app/package.json mini_app/package-lock.json ./
RUN npm ci --silent

# Копируем исходники и собираем
COPY mini_app/ ./
RUN npm run build

# ── Stage 2: Python backend + готовый dist из Stage 1 ────────────────────────
FROM python:3.12-slim

WORKDIR /app

# Python зависимости — кешируются если requirements.txt не менялся
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Копируем весь проект (без node_modules — они не нужны в prod)
COPY . .

# Берём собранный фронт из Stage 1 (без node_modules!)
COPY --from=frontend-builder /app/mini_app/dist ./mini_app/dist

CMD ["python", "main.py"]
