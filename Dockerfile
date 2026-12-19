# Official lightweight Python base image
FROM python:3.12-slim

# Prevent Python from writing .pyc files and enable unbuffered container logs
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Set working directory inside the container
WORKDIR /app

# Install Python dependencies first to leverage Docker layer caching
COPY requirements.txt /app/
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Copy application source code into the container
COPY . /app/

# Normalize line endings (Windows-safe) and make entrypoint executable
RUN sed -i 's/\r$//' /app/entrypoint.sh \
    && chmod +x /app/entrypoint.sh

# Expose Django/Gunicorn application port
EXPOSE 8000

# Run migrations and collectstatic before launching the WSGI server
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3"]
