FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Avval paketlar (kesh uchun alohida qatlam)
COPY packages/ /app/packages/
COPY web/requirements.txt /app/web/requirements.txt
RUN pip install --upgrade pip \
 && pip install -e /app/packages/edumind-io -e /app/packages/django-quizkit \
 && pip install -r /app/web/requirements.txt

COPY web/ /app/web/
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

WORKDIR /app/web
EXPOSE 8000
ENTRYPOINT ["/entrypoint.sh"]
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
