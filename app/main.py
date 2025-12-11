# app/main.py
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Any, Dict, List
import requests
import json

from app.db import get_connection
from app.sql_validator import validate_sql


# ---------------------------------------
# OLLAMA URL
# ---------------------------------------
OLLAMA_URL = "http://98.70.49.169:8081/chat"


app = FastAPI(title="NL2SQL Agent", version="2.0")


# ---------------------------------------
# CORS
# ---------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------
# Request Model
# ---------------------------------------
class PromptIn(BaseModel):
    prompt: str
    execute: bool = True



# ---------------------------------------
# FUNCTION — Ask Ollama
# ---------------------------------------
# ---------------------------------------
# FUNCTION — Ask Ollama
# ---------------------------------------
def ask_ollama(prompt: str) -> str:
    payload = {
        "query": f"""
    You are an NL2SQL generator.
    Return SQL only. No explanation.

    DATABASE SCHEMA:
    employees(employee_id, first_name, last_name, email, phone, department_id, job_title, joining_date, birth_date, active, created_at)
    attendance(attendance_id, employee_id, date, status, check_in, check_out, notes)
    departments(department_id, name)
    skills(skill_id, name)
    employee_skills(employee_id, skill_id, proficiency)
    salary(salary_id, employee_id, effective_from, effective_to, base_salary, bonus, currency, created_at)
    leave_records(leave_id, employee_id, leave_type, date_from, date_to, status, reason, created_at)

    RULES:
    - Only use these tables and columns.
    - Never invent columns or tables.
    - Only SELECT queries.

    User Request: {prompt}
    """
    }

    try:
        print("Sending to Ollama:", payload)

        response = requests.post(
            OLLAMA_URL,
            json=payload,
            stream=True,       # IMPORTANT
            timeout=60
        )

        print("Raw headers from Ollama:", response.headers)

        response.raise_for_status()

        final_text = ""

        # Read SSE Line-by-line
        for line in response.iter_lines(decode_unicode=True):
            if not line:
                continue

            # Debug
            print("LINE:", line)

            if line.startswith("data:"):
                try:
                    json_part = json.loads(line.replace("data:", "").strip())
                    delta = json_part.get("delta", "")
                    final_text += delta
                except:
                    continue

            if line.startswith("event: done"):
                break

        # Cleanup: remove markdown ```sql ```
        cleaned = (
            final_text
            .replace("```sql", "")
            .replace("```", "")
            .strip()
        )

        print("CLEANED SQL:", cleaned)

        return cleaned

    except Exception as e:
        print("OLLAMA ERROR:", str(e))
        raise HTTPException(status_code=500, detail=f"Ollama error: {e}")

# ---------------------------------------
# Main API — NL → SQL → Execute
# ---------------------------------------
@app.post("/api/generate_sql")
async def generate_sql(payload: PromptIn) -> Dict[str, Any]:

    # Step 1 — Convert NL → SQL
    sql = ask_ollama(payload.prompt)

    # Step 2 — Validate SQL (safety)
    valid, error = validate_sql(sql)
    if not valid:
        raise HTTPException(status_code=400, detail=f"Unsafe SQL: {error}")

    # Step 3 — If execute=false → Return only SQL
    if not payload.execute:
        return {"sql": sql, "params": [], "rows": []}

    # Step 4 — Execute SQL
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            cur.execute(sql)
            rows = cur.fetchall()
        conn.close()
    except Exception as e:
        print("DB ERROR:", str(e))
        raise HTTPException(status_code=500, detail=f"DB error: {e}")

    # Success
    return {"sql": sql, "params": [], "rows": rows}



# ---------------------------------------
# Health Check
# ---------------------------------------
@app.get("/api/health")
async def health():
    return {"status": "ok"}



# ---------------------------------------
# Serve Frontend
# ---------------------------------------
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")