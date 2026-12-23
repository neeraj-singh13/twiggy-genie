FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
RUN python -c "import subprocess,sys,tomllib; d=tomllib.load(open('pyproject.toml','rb')); subprocess.check_call([sys.executable,'-m','pip','install','--no-cache-dir',*d['project']['dependencies']])"
COPY app ./app
COPY evals ./evals
COPY seed.py migrate.py schema.sql restaurants.json dishes.json intents.json ./
RUN useradd --create-home appuser
USER appuser
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
