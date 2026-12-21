FROM python:3.12-slim AS deps
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
FROM node:24-alpine AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend .
RUN npm run build
FROM deps
COPY backend backend
COPY --from=web /web/dist frontend/dist
ENV OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
CMD ["uvicorn","backend.main:app","--host","0.0.0.0","--port","8096"]
