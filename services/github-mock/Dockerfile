# Build context: services/github-mock. `runtime` precedes `test` for the classic builder.
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY github_mock ./github_mock

FROM base AS runtime
RUN useradd --system --uid 10001 app && mkdir /data && chown app /data
USER 10001
EXPOSE 8090
CMD ["uvicorn", "github_mock.main:app", "--host", "0.0.0.0", "--port", "8090", "--no-access-log"]

FROM base AS test
RUN pip install --no-cache-dir "pytest>=8,<9"
COPY tests ./tests
RUN python -m pytest -q
