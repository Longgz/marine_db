#!/bin/sh
set -e
# Chờ CSDL sẵn sàng
until python - <<'PY'
import os, sys, psycopg
try:
    psycopg.connect(host=os.environ.get("DB_HOST", "db"), dbname=os.environ.get("DB_NAME", "marine"),
                    user=os.environ.get("DB_USER", "marine"), password=os.environ.get("DB_PASSWORD", "marine"), connect_timeout=3).close()
except Exception as e:
    print("Chờ CSDL:", e, file=sys.stderr); sys.exit(1)
PY
do sleep 2; done

mkdir -p "${DATA_ROOT:-/data}/store" "${DATA_ROOT:-/data}/staging"

if [ "$1" = "gunicorn" ]; then          # chỉ dịch vụ web mới migrate; worker đợi migrate xong
  python manage.py migrate --noinput
  if [ "${SEED_DEMO_USERS:-0}" = "1" ]; then python manage.py seed_users; fi
else
  until python manage.py migrate --check >/dev/null 2>&1; do echo "Chờ migrate…"; sleep 3; done
fi
exec "$@"
