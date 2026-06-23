# ── 阶段 1：前端构建 ──────────────────────────────────────────
FROM node:20-slim AS web

WORKDIR /web

COPY web/package.json web/package-lock.json ./
RUN npm install

COPY web/ ./
RUN npm run build

# ── 阶段 2：Python 业务层 ─────────────────────────────────────
FROM python:3.12-slim

WORKDIR /app

# 系统依赖：ffmpeg（CreateVideo/缩略图等，业务侧若需）；其余纯 python
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# 前端产物：从构建阶段拷进来，落到 /app/web/dist
COPY --from=web /web/dist ./web/dist

# 数据（SQLite + 产物）挂在 /data（compose 卷）
ENV DUANJU_DB=/data/duanju.db DUANJU_DATA_DIR=/data
EXPOSE 8190

CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8190"]
