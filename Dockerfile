FROM python:3.11-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 SPORTS_DESK_DB=/data/sports_desk.db
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN bash scripts/fetch_geo.sh || echo "geo fetch failed; frontend will fall back to GitHub at runtime"
VOLUME /data
EXPOSE 8000
CMD ["sh", "-c", "python seed.py && uvicorn backend.app:app --host 0.0.0.0 --port 8000"]
