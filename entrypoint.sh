#!/bin/sh
set -e

if [ "${DB_ENGINE:-sqlite}" = "postgresql" ] || [ "${DB_ENGINE:-sqlite}" = "postgres" ]; then
  echo "Waiting for PostgreSQL at ${DB_HOST:-db}:${DB_PORT:-5432}..."
  python - <<'EOF'
import os, socket, time, sys

host = os.environ.get("DB_HOST", "db")
port = int(os.environ.get("DB_PORT", "5432"))

for attempt in range(30):
    try:
        with socket.create_connection((host, port), timeout=2):
            print("PostgreSQL is reachable.")
            sys.exit(0)
    except OSError:
        time.sleep(1)

print("Timed out waiting for PostgreSQL.", file=sys.stderr)
sys.exit(1)
EOF
fi

echo "Applying database migrations..."
python manage.py migrate --noinput

echo "Collecting static files..."
python manage.py collectstatic --noinput

echo "Starting application server..."
exec "$@"
