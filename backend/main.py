import os
from datetime import date
from enum import Enum
from pathlib import Path
from typing import Annotated

import mysql.connector
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from mysql.connector import MySQLConnection
from pydantic import BaseModel, EmailStr, Field

load_dotenv(Path(__file__).with_name(".env"))

app = FastAPI(title="CareQueue API", version="1.0.0")

allowed_origins = [
    origin.strip()
    for origin in os.getenv("FRONTEND_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_connection() -> MySQLConnection:
    """Open one MySQL connection using the backend environment settings."""
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "carequeue_user"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "carequeue"),
        connection_timeout=5,
    )


class AppointmentStatus(str, Enum):
    confirmed = "confirmed"
    checked_in = "checked_in"
    in_consultation = "in_consultation"
    completed = "completed"
    cancelled = "cancelled"
    no_show = "no_show"


class AppointmentCreate(BaseModel):
    patient_name: Annotated[str, Field(min_length=1, max_length=120)]
    patient_phone: Annotated[str, Field(min_length=1, max_length=30)]
    patient_email: EmailStr
    provider_id: int = Field(gt=0)
    service_id: int = Field(gt=0)
    slot_id: int = Field(gt=0)
    notes: str | None = Field(default=None, max_length=2000)


@app.get("/")
def root() -> dict[str, str]:
    return {"message": "CareQueue API is running"}


@app.get("/health")
def health() -> dict[str, str]:
    try:
        connection = get_connection()
        connection.close()
    except mysql.connector.Error as error:
        raise HTTPException(status_code=503, detail="MySQL is unavailable") from error
    return {"status": "ok", "database": "connected"}


@app.get("/api/providers")
def list_providers() -> list[dict]:
    connection = get_connection()
    try:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                """
                SELECT id, name, specialty, department, room_number, avatar_url,
                       available_days
                FROM providers
                WHERE is_active = 1
                ORDER BY id
                """
            )
            return cursor.fetchall()
    finally:
        connection.close()


@app.get("/api/services")
def list_services(
    provider_id: int | None = Query(default=None, gt=0),
) -> list[dict]:
    connection = get_connection()
    try:
        with connection.cursor(dictionary=True) as cursor:
            if provider_id is None:
                cursor.execute(
                    """
                    SELECT id, provider_id, title, duration_minutes, price, description
                    FROM services
                    ORDER BY provider_id, id
                    """
                )
            else:
                cursor.execute(
                    """
                    SELECT id, provider_id, title, duration_minutes, price, description
                    FROM services
                    WHERE provider_id = %s
                    ORDER BY id
                    """,
                    (provider_id,),
                )
            return cursor.fetchall()
    finally:
        connection.close()


@app.get("/api/slots")
def list_available_slots(
    slot_date: date,
    provider_id: int = Query(gt=0),
) -> list[dict]:
    connection = get_connection()
    try:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                """
                SELECT id, provider_id, slot_date, start_time, end_time, is_booked
                FROM time_slots
                WHERE provider_id = %s
                  AND slot_date = %s
                  AND is_booked = 0
                  AND slot_date >= CURRENT_DATE
                  AND (slot_date > CURRENT_DATE OR start_time > CURRENT_TIME)
                ORDER BY start_time
                """,
                (provider_id, slot_date),
            )
            slots = cursor.fetchall()
            for slot in slots:
                slot["start_time"] = str(slot["start_time"])
                slot["end_time"] = str(slot["end_time"])
            return slots
    finally:
        connection.close()


@app.post("/api/appointments", status_code=201)
def create_appointment(appointment: AppointmentCreate) -> dict:
    connection = get_connection()
    try:
        connection.start_transaction()
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                """
                SELECT id, provider_id, slot_date, start_time, is_booked
                FROM time_slots
                WHERE id = %s AND provider_id = %s
                FOR UPDATE
                """,
                (appointment.slot_id, appointment.provider_id),
            )
            slot = cursor.fetchone()
            if slot is None:
                raise HTTPException(status_code=404, detail="Time slot not found")
            if slot["is_booked"]:
                raise HTTPException(status_code=409, detail="Time slot is already booked")

            cursor.execute(
                """
                SELECT id
                FROM services
                WHERE id = %s AND provider_id = %s
                """,
                (appointment.service_id, appointment.provider_id),
            )
            if cursor.fetchone() is None:
                raise HTTPException(
                    status_code=422,
                    detail="Service does not belong to the selected provider",
                )

            cursor.execute(
                """
                INSERT INTO patients (full_name, phone, email)
                VALUES (%s, %s, %s)
                ON DUPLICATE KEY UPDATE
                  id = LAST_INSERT_ID(id),
                  full_name = %s,
                  phone = %s
                """,
                (
                    appointment.patient_name.strip(),
                    appointment.patient_phone.strip(),
                    str(appointment.patient_email),
                    appointment.patient_name.strip(),
                    appointment.patient_phone.strip(),
                ),
            )
            patient_id = cursor.lastrowid

            cursor.execute(
                """
                INSERT INTO token_counters (provider_id, next_number)
                VALUES (%s, %s)
                ON DUPLICATE KEY UPDATE next_number = next_number
                """,
                (appointment.provider_id, 100),
            )
            cursor.execute(
                """
                SELECT next_number
                FROM token_counters
                WHERE provider_id = %s
                FOR UPDATE
                """,
                (appointment.provider_id,),
            )
            token_number_value = cursor.fetchone()["next_number"] + 1
            cursor.execute(
                """
                UPDATE token_counters
                SET next_number = %s
                WHERE provider_id = %s
                """,
                (token_number_value, appointment.provider_id),
            )

            prefix = chr(ord("A") + (appointment.provider_id - 1) % 26)
            token_number = f"{prefix}-{token_number_value}"
            cursor.execute(
                """
                UPDATE time_slots
                SET is_booked = 1
                WHERE id = %s
                """,
                (appointment.slot_id,),
            )
            cursor.execute(
                """
                INSERT INTO appointments
                  (token_number, patient_id, provider_id, service_id, slot_id,
                   appointment_date, appointment_time, status, notes)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'confirmed', %s)
                """,
                (
                    token_number,
                    patient_id,
                    appointment.provider_id,
                    appointment.service_id,
                    appointment.slot_id,
                    slot["slot_date"],
                    slot["start_time"],
                    appointment.notes,
                ),
            )
            appointment_id = cursor.lastrowid

        connection.commit()
        return {
            "id": appointment_id,
            "token_number": token_number,
            "provider_id": appointment.provider_id,
            "service_id": appointment.service_id,
            "slot_id": appointment.slot_id,
            "appointment_date": slot["slot_date"],
            "time": str(slot["start_time"]),
            "status": "confirmed",
        }
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


@app.get("/api/appointments")
def list_appointments(
    appointment_date: date | None = None,
) -> list[dict]:
    selected_date = appointment_date or date.today()
    connection = get_connection()
    try:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                """
                SELECT
                  a.id,
                  a.token_number,
                  p.full_name AS patient_name,
                  p.phone AS patient_phone,
                  p.email AS patient_email,
                  a.provider_id,
                  pr.name AS provider_name,
                  a.service_id,
                  s.title AS service_title,
                  a.slot_id,
                  a.appointment_date,
                  t.start_time AS time,
                  a.status,
                  a.check_in_time,
                  a.notes,
                  a.created_at
                FROM appointments AS a
                JOIN patients AS p ON p.id = a.patient_id
                JOIN providers AS pr ON pr.id = a.provider_id
                JOIN services AS s ON s.id = a.service_id
                JOIN time_slots AS t ON t.id = a.slot_id
                WHERE a.appointment_date = %s
                ORDER BY t.start_time, a.id
                """,
                (selected_date,),
            )
            appointments = cursor.fetchall()
            for appointment in appointments:
                appointment["time"] = str(appointment["time"])
            return appointments
    finally:
        connection.close()


@app.patch("/api/appointments/{appointment_id}/status")
def update_appointment_status(
    appointment_id: int,
    status: AppointmentStatus,
) -> dict[str, str]:
    connection = get_connection()
    try:
        connection.start_transaction()
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                """
                SELECT id, slot_id, status
                FROM appointments
                WHERE id = %s
                FOR UPDATE
                """,
                (appointment_id,),
            )
            appointment = cursor.fetchone()
            if appointment is None:
                raise HTTPException(status_code=404, detail="Appointment not found")

            cursor.execute(
                """
                UPDATE appointments
                SET status = %s,
                    check_in_time = CASE
                      WHEN %s = 'checked_in' THEN COALESCE(check_in_time, CURRENT_TIMESTAMP)
                      ELSE check_in_time
                    END
                WHERE id = %s
                """,
                (status.value, status.value, appointment_id),
            )
            if status is AppointmentStatus.cancelled:
                cursor.execute(
                    "UPDATE time_slots SET is_booked = 0 WHERE id = %s",
                    (appointment["slot_id"],),
                )
        connection.commit()
        return {"message": "Appointment status updated", "status": status.value}
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
