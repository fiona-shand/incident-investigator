FROM python:3.13-slim
WORKDIR /app
RUN pip install --no-cache-dir "fastapi>=0.115" "uvicorn>=0.32" "httpx>=0.28" "psycopg[binary]>=3.2,<4" "psycopg_pool>=3.2,<4"
COPY shop ./shop
ENTRYPOINT ["python", "-m", "shop"]
