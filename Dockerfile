FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend backend
COPY frontend frontend
COPY data data
# Accounts, results and cached voices live here. To keep them between deploys, mount a disk at /var/speechhab or set DATABASE_URL.
ENV SPEECHHAB_DB=/var/speechhab/speechhab.db SPEECHHAB_CACHE=/var/speechhab/cache PORT=8000
RUN useradd -m app && mkdir -p /var/speechhab && chown app /var/speechhab
USER app
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn backend.main:app --host 0.0.0.0 --port ${PORT}"]
