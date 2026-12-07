FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY agent.py .
EXPOSE 9000
# Runs as root inside the container only because it must read /var/run/docker.sock (see docs/security).
CMD ["uvicorn", "agent:app", "--host", "0.0.0.0", "--port", "9000"]
