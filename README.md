# sql-migration-agents

A multi-agent SQL migration tool that converts legacy **Oracle**, **Teradata**, and **DB2** SQL into
**Azure SQL (T-SQL)**. Three cooperating agents — **Translator**, **Validator**, and **Optimizer** — use
**Azure OpenAI** (`gpt-5.4-mini` via Microsoft Foundry) with schema-aware prompts to translate, verify,
and tune each query before it's shown to the user.

## How it works

1. **Translator** converts the source dialect's SQL to T-SQL, grounding the prompt in the live target
   schema (table/column names and types) so it never invents columns.
2. **Validator** checks the translation in two stages:
   - **Execution** — runs the translated SQL against Azure SQL and captures sample result rows or the
     database error.
   - **Semantic** — asks the LLM to judge whether the translated query is equivalent in intent/results to
     the original (tolerating dialect-specific idioms like `ROWNUM` vs `TOP`, `NVL` vs `ISNULL`, `(+)` vs
     `LEFT JOIN`, etc.).
3. If validation fails, the error/feedback is fed back into the Translator and the loop retries, for up to
   **3 attempts** total.
4. Once a translation is valid, **Optimizer** rewrites it for readability/performance (explicit columns,
   sargable predicates, proper joins, `ORDER BY` with `TOP`) without changing results. The optimized SQL is
   re-validated; if it fails, the last validated (unoptimized) SQL is kept instead.
5. Every run (source SQL, final SQL, attempts, validation stages, optimizer notes, sample rows, status) is
   logged to **Azure Cosmos DB** for history and aggregate run statistics.
6. A **Streamlit** UI lets users pick a dialect, paste or load sample SQL, run a migration, inspect each
   attempt, and browse past runs.

## Architecture

```mermaid
flowchart TD
    User["User"] -->|Legacy SQL + dialect| UI["Streamlit UI (app.py)"]
    UI --> Pipeline["Pipeline orchestrator (pipeline.py)"]

    Pipeline --> Translator["Translator agent"]
    Translator -->|T-SQL candidate| Validator["Validator agent"]
    Validator -->|execution check| AzureSQL[("Azure SQL\n(target database)")]
    Validator -->|semantic check| AOAI["Azure OpenAI\ngpt-5.4-mini (Foundry)"]
    Validator -->|invalid: feedback| Translator
    Translator -->|schema context| Schema["Schema agent (agents/schema.py)"]
    Schema --> AzureSQL

    Validator -->|valid T-SQL| Optimizer["Optimizer agent"]
    Optimizer --> AOAI
    Optimizer -->|optimized T-SQL| Validator2["Re-validate"]
    Validator2 --> AzureSQL

    Pipeline -->|run record| Cosmos[("Azure Cosmos DB\n(run history)")]
    Pipeline -->|final SQL + attempts| UI

    subgraph Agents["agents/"]
        Translator
        Validator
        Optimizer
        Schema
    end

    subgraph Azure["Azure"]
        AzureSQL
        AOAI
        Cosmos
        ACA["Azure Container Apps\n(hosts the Streamlit app)"]
    end

    ACA -.-> UI
```

## Project structure

```text
sql-migration-agents/
├── app.py              # Streamlit UI: migrate tab + run history tab
├── pipeline.py          # Orchestrates translate -> validate -> optimize, with retry loop
├── storage.py           # Azure Cosmos DB persistence (save_run, save_error, list_runs, get_stats)
├── samples.py           # Built-in Oracle/Teradata example queries for the UI and CLI
├── run_pipeline.py       # CLI: run all samples through the full pipeline and print a summary
├── run_translate.py      # CLI: run only the Translator agent against the samples
├── check.py             # CLI: smoke-test Azure OpenAI, Azure SQL, and Cosmos DB connectivity
├── agents/
│   ├── translator.py     # Translator agent: dialect SQL -> T-SQL via Azure OpenAI
│   ├── validator.py      # Validator agent: execution check (pyodbc) + semantic check (LLM)
│   ├── optimizer.py      # Optimizer agent: rewrites validated T-SQL for performance/readability
│   └── schema.py         # Reads and caches the target Azure SQL schema for prompt grounding
├── Dockerfile            # Container image (installs ODBC driver, runs Streamlit on port 8501)
├── requirements.txt
└── .env                  # Local configuration (not committed; see below)
```

## Configuration (`.env`)

Create a `.env` file in the project root with the following variables (names only — fill in your own
values and never commit this file):

```text
AZURE_OPENAI_ENDPOINT
AZURE_OPENAI_API_KEY
AZURE_OPENAI_DEPLOYMENT
SQL_SERVER
SQL_DATABASE
SQL_USER
SQL_PASSWORD
COSMOS_ENDPOINT
COSMOS_KEY
```

| Variable | Purpose |
| --- | --- |
| `AZURE_OPENAI_ENDPOINT` | Base URL of your Microsoft Foundry / Azure OpenAI resource |
| `AZURE_OPENAI_API_KEY` | API key for the Azure OpenAI resource |
| `AZURE_OPENAI_DEPLOYMENT` | Deployment name of the model (e.g. `gpt-5.4-mini`) |
| `SQL_SERVER` | Azure SQL logical server hostname |
| `SQL_DATABASE` | Target Azure SQL database name |
| `SQL_USER` / `SQL_PASSWORD` | Credentials used to execute translated SQL and read the schema |
| `COSMOS_ENDPOINT` / `COSMOS_KEY` | Azure Cosmos DB account used to log runs (database `sqlmigrate`, container `runs`) |

> ⚠️ Treat `.env` as a secret. It is already excluded via `.gitignore` — keep it that way, and rotate any
> credentials that may have been exposed (e.g. pasted into chat, screenshots, or shared terminals).

## Running locally

**Prerequisites:** Python 3.12, the [ODBC Driver 18 for SQL Server](https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server),
and an Azure SQL database containing `employees`/`departments` tables, plus the Azure OpenAI and Cosmos DB
resources described above.

```powershell
# 1. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Create .env with the variables listed above

# 4. Verify connectivity to Azure OpenAI, Azure SQL, and Cosmos DB
python check.py

# 5. Launch the Streamlit UI
streamlit run app.py
```

Other useful entry points:

```powershell
python run_pipeline.py            # Run all sample queries through the full pipeline
python run_pipeline.py --broken   # Also include an intentionally invalid query
python run_translate.py           # Run only the Translator agent against the samples
```

## Deploying to Azure Container Apps

```powershell
# 1. Build and push the image to Azure Container Registry
az acr build --registry <your-acr-name> --image sql-migration-agents:latest .

# 2. Create (or update) the Container Apps environment
az containerapp env create `
  --name sql-migration-env `
  --resource-group <your-resource-group> `
  --location <your-region>

# 3. Deploy the container app, exposing Streamlit's port and wiring up secrets as env vars
az containerapp create `
  --name sql-migration-agents `
  --resource-group <your-resource-group> `
  --environment sql-migration-env `
  --image <your-acr-name>.azurecr.io/sql-migration-agents:latest `
  --target-port 8501 `
  --ingress external `
  --registry-server <your-acr-name>.azurecr.io `
  --secrets azure-openai-key=<value> sql-password=<value> cosmos-key=<value> `
  --env-vars `
    AZURE_OPENAI_ENDPOINT=<value> `
    AZURE_OPENAI_API_KEY=secretref:azure-openai-key `
    AZURE_OPENAI_DEPLOYMENT=gpt-5.4-mini `
    SQL_SERVER=<value> `
    SQL_DATABASE=<value> `
    SQL_USER=<value> `
    SQL_PASSWORD=secretref:sql-password `
    COSMOS_ENDPOINT=<value> `
    COSMOS_KEY=secretref:cosmos-key
```

Prefer Azure Container Registry's managed identity / `az acr build` over local Docker builds where
possible, and store all credentials as Container Apps **secrets** (referenced via `secretref:`) rather than
plain environment variables. After deployment, Azure Container Apps provides an HTTPS ingress URL serving
the Streamlit UI on port `8501`.
