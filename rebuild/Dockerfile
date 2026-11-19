# Run the backend with the same Python version used during local development.
FROM python:3.12-slim

WORKDIR /app

# Avoid writing Python cache files into the mounted source directory.
ENV PYTHONDONTWRITEBYTECODE=1

# Reuse the installed-package layer when only application code changes.
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY backend ./backend

# Listen on the container's network interface so the published port can reach Uvicorn.
CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
