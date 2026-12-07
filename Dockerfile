# Single shared image for every Python service in the lab (plant simulator,
# HMI, SCADA dashboard, scoreboard, MQTT bridge, corporate web, soft-PLC).
# Built once; each docker-compose service runs it with a different command.
# No flag plaintext is ever baked in - flags are injected at runtime via env.
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app/common

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Application code + the shared otlab package (regmap, challenges, helpers).
COPY common/ ./common/
COPY services/ ./services/
COPY plc/softplc/ ./plc/softplc/
COPY scripts/ ./scripts/

# Each service overrides this in docker-compose.
CMD ["python3", "-c", "print('set a command in docker-compose.yml')"]
