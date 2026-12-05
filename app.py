from contextlib import redirect_stdout

import streamlit as st

import storage
from pipeline import run_pipeline
from samples import SAMPLES

st.set_page_config(
    page_title="SQL Modernization: Multi-Agent Migration",
    layout="wide",
)

SAMPLE_BY_NAME = {sample["name"]: sample for sample in SAMPLES}
DIALECT_NAMES = {"oracle": "Oracle", "teradata": "Teradata", "db2": "DB2"}


class _StatusOutput:
    def __init__(self, status):
        self.status = status
        self.pending = ""

    def write(self, text):
        self.pending += text
        while "\n" in self.pending:
            line, self.pending = self.pending.split("\n", 1)
            if line:
                self.status.write(line)
        return len(text)

    def flush(self):
        if self.pending:
            self.status.write(self.pending)
            self.pending = ""


def _load_example():
    sample = SAMPLE_BY_NAME.get(st.session_state["example_selection"])
    if sample is not None:
        st.session_state["source_sql"] = sample["sql"]
        st.session_state["dialect"] = DIALECT_NAMES.get(
            sample["dialect"].lower(),
            st.session_state["dialect"],
        )


st.title("SQL Modernization: Multi-Agent Migration")

st.session_state.setdefault("source_sql", "")
st.session_state.setdefault("dialect", "Oracle")

with st.sidebar:
    st.header("Migration settings")
    dialect = st.selectbox(
        "Dialect",
        ["Oracle", "Teradata", "DB2"],
        key="dialect",
    )
    st.selectbox(
        "Load example",
        ["Choose an example", *SAMPLE_BY_NAME],
        key="example_selection",
        on_change=_load_example,
    )

    st.header("Run statistics")
    stats = storage.get_stats()
    st.metric("Total runs", stats.get("total_runs", 0))
    st.metric("Successes", stats.get("successes", 0))
    st.metric("Failures", stats.get("failures", 0))
    st.metric("Average attempts", stats.get("average_attempt_count", 0))

migrate_tab, history_tab = st.tabs(["Migrate", "History"])

with migrate_tab:
    source_sql = st.text_area(
        "Legacy SQL",
        key="source_sql",
        height=250,
        placeholder="Enter SQL to modernize or load an example from the sidebar.",
    )

    if st.button("Migrate", type="primary"):
        if not source_sql.strip():
            st.warning("Enter SQL or load an example before migrating.")
        else:
            st.session_state["last_run"] = None
            st.session_state["pipeline_error"] = None
            try:
                with st.status("Running migration...", expanded=True) as status:
                    output = _StatusOutput(status)
                    with redirect_stdout(output):
                        result = run_pipeline(source_sql, dialect)
                    output.flush()
                    status.update(
                        label=(
                            "Migration complete"
                            if result["status"] == "success"
                            else "Migration finished with validation failures"
                        ),
                        state=(
                            "complete"
                            if result["status"] == "success"
                            else "error"
                        ),
                    )
                st.session_state["last_run"] = result
            except Exception as error:
                st.session_state["pipeline_error"] = str(error)

    if st.session_state.get("pipeline_error"):
        st.error(f"Migration error: {st.session_state['pipeline_error']}")

    result = st.session_state.get("last_run")
    if result is not None:
        original_column, translated_column = st.columns(2)
        with original_column:
            st.subheader(f"Original ({result['dialect']})")
            st.code(result["source_sql"], language="sql")
        with translated_column:
            st.subheader("Azure SQL (T-SQL)")
            st.code(result["final_sql"], language="sql")

        status_column, attempts_column, optimized_column = st.columns(3)
        with status_column:
            if result["status"] == "success":
                st.success("Migration succeeded")
            else:
                st.error("Migration failed")
        attempts_column.metric("Attempts", result["attempt_count"])
        optimized_column.metric(
            "Optimized",
            "Yes" if result["optimized"] else "No",
        )

        with st.expander("Attempts"):
            for attempt in result["attempts"]:
                st.write(
                    f"Attempt {attempt['attempt']} — "
                    f"{attempt['stage']} — valid: {attempt['valid']}"
                )
                st.code(attempt["translated_sql"], language="sql")
                if attempt["error"]:
                    st.write(f"Error: {attempt['error']}")

        with st.expander("Optimizer notes"):
            st.write(result["optimizer_notes"] or "No optimizer notes.")

        st.subheader("Sample rows")
        st.dataframe(result["sample_rows"], width="stretch")

with history_tab:
    runs = storage.list_runs()
    history_columns = [
        "timestamp",
        "dialect",
        "status",
        "attempt_count",
        "optimized",
    ]
    st.dataframe(
        [{column: run.get(column) for column in history_columns} for run in runs],
        width="stretch",
    )

    if runs:
        selected_index = st.selectbox(
            "View a run",
            options=list(range(len(runs))),
            format_func=lambda index: (
                f"{runs[index].get('timestamp', '')} — "
                f"{runs[index].get('dialect', '')} — "
                f"{runs[index].get('id', '')}"
            ),
        )
        selected_run = runs[selected_index]
        source_column, final_column = st.columns(2)
        with source_column:
            st.subheader("Source SQL")
            st.code(selected_run.get("source_sql", ""), language="sql")
        with final_column:
            st.subheader("Final SQL")
            st.code(selected_run.get("final_sql", ""), language="sql")
    else:
        st.info("No saved runs yet.")
