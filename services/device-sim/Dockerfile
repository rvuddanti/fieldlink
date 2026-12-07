FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY device_sim.py .
RUN useradd --system --uid 10001 app
USER 10001
ENTRYPOINT ["python", "device_sim.py"]
CMD ["--count", "5", "--replay"]
