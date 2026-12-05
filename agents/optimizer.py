import json
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

client = OpenAI(
    base_url=os.environ["AZURE_OPENAI_ENDPOINT"],
    api_key=os.environ["AZURE_OPENAI_API_KEY"],
)


def optimize(tsql: str) -> dict:
    response = client.chat.completions.create(
        model=os.environ["AZURE_OPENAI_DEPLOYMENT"],
        messages=[
            {
                "role": "system",
                "content": (
                    "You are an Azure SQL performance expert. Improve "
                    "readability and performance using explicit column lists, "
                    "avoiding SELECT *, sargable WHERE clauses, proper JOINs, "
                    "and adding ORDER BY where TOP is used, WITHOUT changing "
                    'results. Reply as JSON: {"sql": "...", "notes": "short '
                    'bullet list of changes"}.'
                ),
            },
            {"role": "user", "content": tsql},
        ],
        max_completion_tokens=2000,
        response_format={"type": "json_object"},
    )
    content = response.choices[0].message.content
    if content is None:
        raise ValueError("The model returned an empty response.")

    result = json.loads(content)
    if not isinstance(result, dict):
        raise ValueError("The model response must be a JSON object.")

    sql = result.get("sql")
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("The model response must include a non-empty string 'sql' field.")

    notes = result.get("notes")
    if isinstance(notes, list) and all(isinstance(note, str) for note in notes):
        notes = "; ".join(notes)
    elif not isinstance(notes, str):
        raise ValueError("The model response 'notes' field must be a string or list of strings.")

    return {"sql": sql, "notes": notes}
