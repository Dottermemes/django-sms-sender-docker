# Django SMS Sender System — Dockerized Application (IT 120 Final Project)

A containerized web-based **Django SMS Sender System** built for **IT 120 – Integrative Programming and Technologies 2 (1st Semester, AY 2026–2027)** using **Option 1 (Containerize an Existing Website/System)**.

The application lets users compose, validate, submit, filter, and manage SMS messages through an interchangeable **Strategy Pattern** provider layer (`SandboxSMSStrategy` and `TwilioSMSStrategy`), deployed as a multi-container **Django + PostgreSQL** stack using **Docker** and **Docker Compose**.

**Repository:** https://github.com/Dottermemes/django-sms-sender-docker

---

## Key Features
- **SMS Composition & Validation:** Server-side E.164 phone number normalization/validation and message length checks (up to 1,600 characters), paired with live preview and SMS segment counting (160 / 153 chars).
- **Strategy Pattern (`sms/strategies.py`):** Decouples SMS dispatch from vendor SDKs via `SMSProviderStrategy`, allowing runtime switching between **Sandbox Simulator** (offline/container testing) and **Twilio Gateway** (live REST API).
- **Persistent Message Log:** Stores every validated send attempt (`sent` / `failed`, provider used, reference SID, safe error summary, timestamp) in PostgreSQL with status filtering (`All`, `Sent`, `Failed`) and CSRF-protected deletion.
- **Honest User Feedback:** Distinguishes provider submission from confirmed carrier delivery and never exposes raw credentials or stack traces to the UI.
- **Multi-Container Docker Deployment:** Orchestrates a **Django/Gunicorn** web container and a **PostgreSQL 16** database container over a Docker Compose network with a named persistent volume (`postgres_data`).

---

## Architecture

```text
WEB BROWSER (http://localhost:8000)
        │  Port Mapping (8000:8000)
        ▼
DJANGO WEB CONTAINER (sms_sender_web · Gunicorn + WhiteNoise)
        ├── Strategy Pattern (SMSDispatcher → SandboxSMSStrategy / TwilioSMSStrategy)
        │       └── External HTTPS API (Twilio, when configured)
        │
        ▼  Docker Compose Network (DB_HOST=db:5432)
POSTGRESQL CONTAINER (sms_sender_db · postgres:16-alpine)
        │
        ▼  Named Volume (postgres_data:/var/lib/postgresql/data)
PERSISTENT STORAGE
```

---

## Prerequisites
- **Docker Desktop** (includes Docker Engine and Docker Compose v2)
- **Git**
- *(Optional for local non-Docker runs)* Python 3.12+

---

## Quick Start with Docker Compose (Recommended)

1. **Clone the repository:**
   ```bash
   git clone https://github.com/Dottermemes/django-sms-sender-docker.git
   cd django-sms-sender-docker
   ```

2. **Create your `.env` file from the safe template:**
   ```powershell
   copy .env.example .env
   ```
   *(On macOS/Linux: `cp .env.example .env`)*  
   Update `DJANGO_SECRET_KEY` and `DB_PASSWORD`. Add real `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and `TWILIO_FROM_NUMBER` only if you want to send live SMS via Twilio.

3. **Build and start the multi-container stack:**
   ```bash
   docker compose up --build -d
   ```

4. **Verify running containers:**
   ```bash
   docker compose ps
   ```

5. **Open the application in your browser:**
   ```text
   http://localhost:8000
   ```

---

## Useful Docker & Lifecycle Commands

| Purpose | Command |
| :--- | :--- |
| Check Docker & Compose versions | `docker --version` and `docker compose version` |
| Build standalone image | `docker build -t django-sms-sender .` |
| List images | `docker images` |
| Start Compose services | `docker compose up --build -d` |
| Check running / all containers | `docker ps` and `docker ps -a` |
| View application logs | `docker logs sms_sender_web` or `docker compose logs -f` |
| Inspect web container | `docker inspect sms_sender_web` |
| Stop / Start a container | `docker stop sms_sender_web` / `docker start sms_sender_web` |
| Stop Compose services (keeps DB volume) | `docker compose down` |
| Run Django automated tests in container | `docker compose exec web python manage.py test sms -v 2` |

> **Data Persistence Note:** `docker compose down` stops and removes containers while preserving PostgreSQL data in the `postgres_data` volume. Do **not** run `docker compose down -v` unless you intentionally want to wipe the database volume.

---

## Local Development (Without Docker)

```powershell
py -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py test sms -v 2
python manage.py runserver
```
