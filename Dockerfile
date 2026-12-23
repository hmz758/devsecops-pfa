# Le tag est epingle par digest par scripts/pin-images.sh (puis mis a jour par Dependabot).
FROM python:3.13-alpine@sha256:2dafa4c95926379dcc636436837cce19e084c7c42cf65f141e011529febca06e AS build
WORKDIR /src
COPY requirements.txt .
RUN python -m venv /venv \
 && /venv/bin/pip install --no-cache-dir --require-hashes -r requirements.txt \
 && /venv/bin/pip uninstall -y pip

FROM python:3.13-alpine@sha256:2dafa4c95926379dcc636436837cce19e084c7c42cf65f141e011529febca06e
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH=/venv/bin:$PATH
# pip ne sert a rien a l'execution : on le retire pour reduire la surface d'attaque.
RUN apk upgrade --no-cache && pip uninstall -y pip && adduser -D -H -u 10001 app
WORKDIR /srv
COPY --from=build /venv /venv
COPY gunicorn.conf.py .
COPY app ./app
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/healthz', timeout=2)"]
CMD ["gunicorn", "app.main:create_app()"]
