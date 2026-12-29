# دستیار هلو — server image.
# Build from the REPO ROOT (fonts are reused from برنامه/static/fonts):
#   docker build -f "دستیار هلو/Dockerfile" -t holoo-assistant .
# or simply:  cd دستیار هلو && docker compose up -d --build
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    APP_HOST=0.0.0.0 \
    APP_PORT=5005 \
    PIP_NO_CACHE_DIR=1

# pyodbc on Linux needs the unixODBC driver manager library.
RUN apt-get update \
    && apt-get install -y --no-install-recommends unixodbc libodbc2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv

# Program + the shared Vazirmatn fonts (../برنامه/static/fonts relative path).
COPY دستیار هلو/requirements.txt ./دستیار-هلو/requirements.txt
COPY برنامه/static/fonts ./برنامه/static/fonts
COPY دستیار هلو/ ./دستیار هلو/

WORKDIR /srv/دستیار هلو
RUN pip install -r requirements.txt

EXPOSE 5005
CMD ["python", "run_app.py"]
