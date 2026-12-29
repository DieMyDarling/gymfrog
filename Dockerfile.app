FROM node:22-alpine AS web
WORKDIR /build/frontend
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
COPY app/locales/en.json /build/app/locales/en.json
COPY app/report_regions.json /build/app/report_regions.json
RUN npm run build

FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock && useradd --uid 10001 --create-home fitness
COPY app/ app/
COPY migrations/ migrations/
COPY alembic.ini ./
COPY --from=web /build/frontend/dist/ frontend/dist/
RUN python -m app.animation_assets
USER fitness
EXPOSE 8000
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
