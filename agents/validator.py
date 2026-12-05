import json
import os
from pathlib import Path

import pyodbc
from dotenv import load_dotenv
from openai import APIError, OpenAI

from agents.schema import get_schema

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

client = OpenAI(
    base_url=os.environ["AZURE_OPENAI_ENDPOINT"],
    api_key=os.environ["AZURE_OPENAI_API_KEY"],
)


def validate(source_sql: str, dialect: str, translated_sql: str) -> dict:
    connection_string = (
        "Driver={ODBC Driver 18 for SQL Server};"
        f"Server={os.environ['SQL_SERVER']};"
        f"Database={os.environ['SQL_DATABASE']};"
        f"Uid={os.environ['SQL_USER']};"
        f"Pwd={os.environ['SQL_PASSWORD']};"
        "Encrypt=yes;"
    )
    connection = None
    execution_error = None
    sample_rows = []

    try:
        connection = pyodbc.connect(
            connection_string,
            autocommit=False,
            timeout=30,
        )
        cursor = connection.cursor()
        cursor.execute(translated_sql)
        if cursor.description is not None:
            sample_rows = [
                [str(value) for value in row]
                for row in cursor.fetchmany(5)
            ]
    except pyodbc.Error as error:
        execution_error = error
    finally:
        if connection is not None:
            try:
                connection.rollback()
            except pyodbc.Error as error:
                if execution_error is None:
                    execution_error = error
            finally:
                try:
                    connection.close()
                except pyodbc.Error as error:
                    if execution_error is None:
                        execution_error = error

    if execution_error is not None:
        return {
            "valid": False,
            "stage": "execution",
            "error": str(execution_error),
            "sample_rows": sample_rows,
        }

    schema = get_schema()
    try:
        response = client.chat.completions.create(
            model=os.environ["AZURE_OPENAI_DEPLOYMENT"],
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Judge equivalence of the original SQL and Azure SQL "
                        "(T-SQL) translation based on results and intent, not "
                        "syntax. Treat these as EQUIVALENT: ROWNUM vs TOP "
                        "without ORDER BY; SYSDATE vs GETDATE()/SYSDATETIME(); "
                        "NVL vs ISNULL/COALESCE; TO_CHAR vs CONVERT/FORMAT "
                        "when they produce the same text; DECODE vs CASE; (+) "
                        "vs LEFT JOIN; QUALIFY vs a subquery filter; and "
                        "differences in formatting, aliases, or semicolons. "
                        "Only mark NOT equivalent if the results would "
                        "actually differ. "
                        "Target database schema (use ONLY these tables and columns):\n"
                        f"{schema}\n"
                        "Reply with JSON only in this format: "
                        '{"equivalent": true/false, "reason": "..."}'
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Original {dialect} SQL:\n{source_sql}\n\n"
                        f"Translated T-SQL:\n{translated_sql}"
                    ),
                },
            ],
            max_completion_tokens=1000,
            response_format={"type": "json_object"},
        )
    except APIError as error:
        return {
            "valid": False,
            "stage": "semantic",
            "error": str(error),
            "sample_rows": sample_rows,
        }

    content = response.choices[0].message.content
    try:
        judgment = json.loads(content)
    except (json.JSONDecodeError, TypeError) as error:
        return {
            "valid": False,
            "stage": "semantic",
            "error": f"Invalid semantic validation response: {error}",
            "sample_rows": sample_rows,
        }

    if (
        not isinstance(judgment, dict)
        or not isinstance(judgment.get("equivalent"), bool)
        or not isinstance(judgment.get("reason"), str)
    ):
        return {
            "valid": False,
            "stage": "semantic",
            "error": "Semantic response must include boolean 'equivalent' and string 'reason'.",
            "sample_rows": sample_rows,
        }

    if not judgment["equivalent"]:
        return {
            "valid": False,
            "stage": "semantic",
            "error": judgment["reason"],
            "sample_rows": sample_rows,
        }

    return {
        "valid": True,
        "stage": "semantic",
        "error": None,
        "sample_rows": sample_rows,
    }
