# dataBank CI -- Customer 360 Intelligence Platform
# Analytics Engineer : Ibrahima TRAORE
FROM python:3.11.9-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# profiles.yml n'est jamais committe (peut contenir des identifiants sur
# d'autres backends) -- l'image genere une copie de travail depuis le
# template, sans valeurs sensibles pour DuckDB.
RUN cp dbt_project/profiles.yml.example dbt_project/profiles.yml \
    && dbt deps --project-dir dbt_project --profiles-dir dbt_project \
    && mkdir -p data/raw data/bronze data/seeds logs mlruns

EXPOSE 8501

# Forme shell (pas exec array) : necessaire pour resoudre $PORT, injecte par
# Cloud Run au runtime (defaut 8501 pour docker-compose / usage local).
CMD streamlit run dashboard/app.py --server.port=${PORT:-8501} --server.address=0.0.0.0
