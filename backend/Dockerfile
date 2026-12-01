FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml alembic.ini ./
RUN python -c "import subprocess, sys, tomllib; project = tomllib.load(open('pyproject.toml', 'rb')); subprocess.check_call([sys.executable, '-m', 'pip', 'install', '--no-cache-dir', *project['project']['dependencies']])"
RUN python -c "import subprocess, sys, tomllib; extras = tomllib.load(open('pyproject.toml', 'rb'))['project']['optional-dependencies']; subprocess.check_call([sys.executable, '-m', 'pip', 'install', '--no-cache-dir', *extras['reports']])"
COPY app ./app
COPY migrations ./migrations
RUN pip install --no-cache-dir --no-deps .
RUN mkdir -p /app/data/uploads /app/data/outputs

FROM base AS runtime
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]

FROM base AS test
RUN pip install --no-cache-dir "pytest>=8,<9"
COPY tests ./tests
CMD ["pytest", "-q"]
