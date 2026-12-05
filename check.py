import os
from pathlib import Path

from dotenv import load_dotenv


def check_azure_openai():
    from openai import OpenAI

    client = OpenAI(
        base_url=os.environ["AZURE_OPENAI_ENDPOINT"],
        api_key=os.environ["AZURE_OPENAI_API_KEY"],
    )
    response = client.chat.completions.create(
        model=os.environ["AZURE_OPENAI_DEPLOYMENT"],
        messages=[{"role": "user", "content": "Say hi"}],
        max_completion_tokens=100,
    )
    print(f"✅ Azure OpenAI: {response.choices[0].message.content}")


def check_azure_sql():
    import pyodbc

    connection_string = (
        "Driver={ODBC Driver 18 for SQL Server};"
        f"Server={os.environ['SQL_SERVER']};"
        f"Database={os.environ['SQL_DATABASE']};"
        f"Uid={os.environ['SQL_USER']};"
        f"Pwd={os.environ['SQL_PASSWORD']};"
        "Encrypt=yes;"
    )
    with pyodbc.connect(connection_string) as connection:
        cursor = connection.cursor()
        cursor.execute("SELECT COUNT(*) FROM employees")
        count = cursor.fetchone()[0]
    print(f"✅ Azure SQL: employees count = {count}")


def check_cosmos_db():
    from azure.cosmos import CosmosClient

    client = CosmosClient(
        os.environ["COSMOS_ENDPOINT"],
        credential=os.environ["COSMOS_KEY"],
    )
    container = client.get_database_client("sqlmigrate").get_container_client("runs")
    count_result = container.query_items(
        query="SELECT VALUE COUNT(1) FROM c",
        enable_cross_partition_query=True,
    )
    count = next(iter(count_result))
    print(f"✅ Cosmos DB: runs count = {count}")


def run_check(name, check):
    try:
        check()
    except Exception as error:
        print(f"❌ {name}: {error}")


def main():
    load_dotenv(Path(__file__).with_name(".env"))
    run_check("Azure OpenAI", check_azure_openai)
    run_check("Azure SQL", check_azure_sql)
    run_check("Cosmos DB", check_cosmos_db)


if __name__ == "__main__":
    main()
