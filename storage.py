import os
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from azure.cosmos import CosmosClient
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))


@lru_cache(maxsize=1)
def _get_container():
    client = CosmosClient(
        os.environ["COSMOS_ENDPOINT"],
        credential=os.environ["COSMOS_KEY"],
    )
    return client.get_database_client("sqlmigrate").get_container_client("runs")


def save_run(run: dict) -> None:
    try:
        item = dict(run)
        item["type"] = "run"
        _get_container().upsert_item(item)
    except Exception as error:
        print(f"Warning: Cosmos DB save_run failed: {error}")


def save_error(context: str, error: str) -> None:
    try:
        item = {
            "id": str(uuid4()),
            "type": "error",
            "context": context,
            "error": error,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        _get_container().upsert_item(item)
    except Exception as error:
        print(f"Warning: Cosmos DB save_error failed: {error}")


def list_runs(limit: int = 20) -> list:
    try:
        return list(
            _get_container().query_items(
                query=(
                    "SELECT TOP @limit * FROM c "
                    "WHERE c.type = 'run' ORDER BY c.timestamp DESC"
                ),
                parameters=[{"name": "@limit", "value": limit}],
                enable_cross_partition_query=True,
            )
        )
    except Exception as error:
        print(f"Warning: Cosmos DB list_runs failed: {error}")
        return []


def get_stats() -> dict:
    try:
        runs = list(
            _get_container().query_items(
                query=(
                    "SELECT c.status, c.attempt_count FROM c "
                    "WHERE c.type = 'run'"
                ),
                enable_cross_partition_query=True,
            )
        )
        total_runs = len(runs)
        attempt_count = sum(run.get("attempt_count", 0) or 0 for run in runs)
        return {
            "total_runs": total_runs,
            "successes": sum(run.get("status") == "success" for run in runs),
            "failures": sum(run.get("status") == "failed" for run in runs),
            "average_attempt_count": (
                attempt_count / total_runs if total_runs else 0
            ),
        }
    except Exception as error:
        print(f"Warning: Cosmos DB get_stats failed: {error}")
        return {
            "total_runs": 0,
            "successes": 0,
            "failures": 0,
            "average_attempt_count": 0,
        }
