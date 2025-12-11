import mysql.connector

def get_schema():
    conn = mysql.connector.connect(
        host="localhost",
        user="root",
        password=,
        database="company_db"
    )
    cur = conn.cursor(dictionary=True)

    # 1. Get all tables
    cur.execute("SHOW TABLES")
    tables = [row[f"Tables_in_company_db"] for row in cur.fetchall()]

    schema = {}

    for table in tables:
        # 2. Get all columns
        cur.execute(f"SHOW COLUMNS FROM {table}")
        columns = [col["Field"] for col in cur.fetchall()]

        # 3. Get foreign keys
        cur.execute(f"""
            SELECT
                COLUMN_NAME,
                REFERENCED_TABLE_NAME,
                REFERENCED_COLUMN_NAME
            FROM information_schema.KEY_COLUMN_USAGE
            WHERE TABLE_SCHEMA = 'company_db'
              AND TABLE_NAME = '{table}'
              AND REFERENCED_TABLE_NAME IS NOT NULL
        """)
        fks = cur.fetchall()

        relationships = [
            f"{fk['COLUMN_NAME']} → {fk['REFERENCED_TABLE_NAME']}.{fk['REFERENCED_COLUMN_NAME']}"
            for fk in fks
        ]

        schema[table] = {
            "columns": columns,
            "relationships": relationships
        }

    conn.close()
    return schema


if __name__ == "__main__":
    schema = get_schema()
    print(schema)
