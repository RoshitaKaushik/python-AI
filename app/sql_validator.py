# app/sql_validator.py
import re

# Forbidden SQL keywords
FORBIDDEN = [
    r"\bDROP\b", r"\bDELETE\b", r"\bUPDATE\b", r"\bALTER\b",
    r"\bTRUNCATE\b", r"\bINSERT\b"
]

def validate_sql(sql: str):
    if not sql:
        return False, "Empty SQL"

    upper_sql = sql.upper()

    for pattern in FORBIDDEN:
        if re.search(pattern, upper_sql):
            return False, f"Forbidden keyword detected: {pattern}"

    if not upper_sql.startswith("SELECT"):
        return False, "Only SELECT queries allowed"

    return True, None
