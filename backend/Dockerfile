# Dùng GDAL của Debian (apt) để tránh phải biên dịch binding Python.
FROM debian:bookworm-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DJANGO_SETTINGS_MODULE=config.settings
RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 python3-pip python-is-python3 python3-gdal python3-numpy gdal-bin libgeos-c1v5 libproj25 postgresql-client \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
# numpy<2 đã ghim trong requirements: python3-gdal của Debian biên dịch với NumPy 1.x
RUN pip install --no-cache-dir --break-system-packages -r requirements.txt
COPY . .
RUN chmod +x entrypoint.sh && python manage.py collectstatic --noinput
EXPOSE 8000
ENTRYPOINT ["./entrypoint.sh"]
CMD ["gunicorn", "config.wsgi", "-b", "0.0.0.0:8000", "--workers", "3", "--timeout", "600", "--worker-tmp-dir", "/dev/shm"]
