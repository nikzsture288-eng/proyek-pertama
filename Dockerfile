FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DATABASE_PATH=/data/levels.db

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY bot.py .
COPY assets ./assets

# Database SQLite disimpan di volume Railway yang dimount ke /data
# supaya data level, koin, dan race tidak hilang saat redeploy.
CMD ["python", "bot.py"]
