FROM python:3.11-slim

WORKDIR /app

COPY update_rate.py .
COPY data/margins.defaults.json ./data/margins.defaults.json

CMD ["python3", "update_rate.py"]