FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY config ./config
RUN pip install --no-cache-dir .
# Mount ./data:/app/data so news_digest.db survives; run via host crontab
CMD ["python", "-m", "src.main"]
