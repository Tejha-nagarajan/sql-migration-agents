import os
from functools import lru_cache
from pathlib import Path

import pyodbc
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


@lru_cache(maxsize=1)
def get_schema() -> str:
    connection_string = (
        "Driver={ODBC Driver 18 for SQL Server};"
        f"Server={os.environ['SQL_SERVER']};"
        f"Database={os.environ['SQL_DATABASE']};"
        f"Uid={os.environ['SQL_USER']};"
        f"Pwd={os.environ['SQL_PASSWORD']};"
        "Encrypt=yes;"
    )
    connection = pyodbc.connect(connection_string)
    try:
        cursor = connection.cursor()
        cursor.execute(
            "SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE "
            "FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_SCHEMA = 'dbo' "
            "ORDER BY TABLE_NAME, ORDINAL_POSITION"
        )
        rows = cursor.fetchall()
    finally:
        connection.close()

    tables = {}
    for table_name, column_name, data_type in rows:
        tables.setdefault(table_name, []).append(
            f"{column_name} {data_type.upper()}"
        )

    return "\n".join(
        f"{table_name}({', '.join(columns)})"
        for table_name, columns in tables.items()
    )
