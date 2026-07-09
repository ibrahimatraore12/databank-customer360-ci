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
RUN cp dbt_project/profiles.yml.example dbt_project/profiles.yml \
    && dbt deps --project-dir dbt_project --profiles-dir dbt_project \
    && mkdir -p data/raw data/bronze data/seeds mlruns
EXPOSE 8501
CMD streamlit run dashboard/app.py --server.port=${PORT:-8501} --server.address=0.0.0.0
