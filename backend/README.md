# CareQueue FastAPI backend

This backend uses FastAPI for HTTP endpoints and MySQL for persistent storage. SQL is written directly in `main.py` with parameterized statements; there is no ORM.

## Setup

1. Install MySQL 8 and create a database user with permission to create/use `carequeue_db`.
2. From the repository root, create a local backend environment file:

   ```powershell
   Copy-Item backend\.env.example backend\.env
   ```

3. Edit `backend\.env` and set your MySQL username and password.
4. Install the Python packages:

   ```powershell
   py -m venv backend\.venv
   backend\.venv\Scripts\Activate.ps1
   py -m pip install -r backend\requirements.txt
   ```

5. Create the tables and insert the starter providers, services, and two days of slots:

   ```powershell
   mysql -u root -p < backend\schema.sql
   ```

6. Start the API from the repository root:

   ```powershell
   py -m uvicorn main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
   ```

7. Check `http://127.0.0.1:8000/health` and open `http://127.0.0.1:8000/docs` to try the endpoints.

## Endpoints in this first backend step

- `GET /api/providers` — list active providers.
- `GET /api/services?provider_id=1` — list services, optionally filtered by provider.
- `GET /api/slots?provider_id=1&slot_date=YYYY-MM-DD` — list unbooked slots.
- `POST /api/appointments` — reserve a slot and create an appointment in one transaction.
- `GET /api/appointments?appointment_date=YYYY-MM-DD` — list appointments for a date.
- `PATCH /api/appointments/{id}/status?status=checked_in` — update an appointment status. Cancelling also releases its slot.

Booking uses `SELECT ... FOR UPDATE` to lock the chosen slot, parameterized SQL to keep user input separate from SQL code, and a transaction so a failed booking does not leave a slot reserved.
