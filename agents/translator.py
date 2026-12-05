import os
import re
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from agents.schema import get_schema

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

client = OpenAI(
    base_url=os.environ["AZURE_OPENAI_ENDPOINT"],
    api_key=os.environ["AZURE_OPENAI_API_KEY"],
)


def translate(source_sql: str, dialect: str, feedback: str | None = None) -> str:
    schema = get_schema()
    system_prompt = (
        f"You are an expert database migration engineer. Convert the given "
        f"{dialect} SQL to Azure SQL (T-SQL). Keep the same meaning. "
        "The target tables are employees and departments. "
        "Target database schema (use ONLY these tables and columns):\n"
        f"{schema}\n"
        "If the source references a column not in the schema, map it to the "
        "closest matching real column (for example emp_name -> name) and never "
        "invent column names. Return ONLY the SQL, "
        "with no explanation and no markdown fences."
    )
    user_message = source_sql
    if feedback is not None:
        user_message = (
            f"{source_sql}\n\n"
            f"The previous attempt failed with: {feedback}. Fix it."
        )

    response = client.chat.completions.create(
        model=os.environ["AZURE_OPENAI_DEPLOYMENT"],
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        max_completion_tokens=2000,
    )
    translated_sql = response.choices[0].message.content
    if translated_sql is None:
        raise ValueError("The model returned an empty response.")

    return re.sub(r"```[A-Za-z0-9_+-]*", "", translated_sql).strip()
