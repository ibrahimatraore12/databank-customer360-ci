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
# MLflow's local file store bakes the absolute path of mlruns/ (as it existed
# on the machine that ran the training) into every meta.yaml -- artifact_location,
# artifact_uri, source, storage_location. Rewrite that dev-machine path to this
# image's WORKDIR so ml/registry.py can load the champion model at runtime.
RUN if [ -f mlruns/0/meta.yaml ]; then \
      OLD_ROOT=$(sed -n 's#^artifact_location: \(.*\)/mlruns/0$#\1#p' mlruns/0/meta.yaml); \
      NEW_ROOT=$(pwd); \
      if [ -n "$OLD_ROOT" ] && [ "$OLD_ROOT" != "$NEW_ROOT" ]; then \
        find mlruns -name meta.yaml -exec sed -i "s#$OLD_ROOT#$NEW_ROOT#g" {} + ; \
      fi; \
    fi
RUN cp dbt_project/profiles.yml.example dbt_project/profiles.yml \
    && dbt deps --project-dir dbt_project --profiles-dir dbt_project \
    && mkdir -p data/raw data/bronze data/seeds mlruns
EXPOSE 8501
CMD streamlit run dashboard/APP.py --server.port=${PORT:-8501} --server.address=0.0.0.0
