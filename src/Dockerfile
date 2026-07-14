FROM python:3.11-slim

WORKDIR /app

# Install dependencies first (layer-cached until requirements change)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source
COPY . .

# Log directories expected by instrument.py + non-root user for security
RUN mkdir -p logs/system logs/samples \
    && useradd --no-create-home --shell /bin/false appuser \
    && chown -R appuser:appuser /app
USER appuser

ENV LOGS_ROOT_DIR=/app/logs

EXPOSE 5000

# 2 workers sufficient for research/demo; increase for production load
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "app:app"]
