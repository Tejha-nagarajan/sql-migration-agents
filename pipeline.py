from datetime import datetime, timezone
from uuid import uuid4

from agents.optimizer import optimize
from agents.translator import translate
from agents.validator import validate
import storage


def _run_pipeline_body(
    source_sql: str,
    dialect: str,
    max_attempts: int = 3,
) -> dict:
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least 1.")

    attempts = []
    feedback = None
    final_sql = ""
    sample_rows = []
    translation_valid = False

    for attempt_number in range(1, max_attempts + 1):
        print(f"[{attempt_number}/{max_attempts}] Translating {dialect} SQL...")
        translated_sql = translate(source_sql, dialect, feedback)

        print(f"[{attempt_number}/{max_attempts}] Validating translation...")
        validation = validate(source_sql, dialect, translated_sql)
        translation_valid = validation["valid"]
        final_sql = translated_sql
        sample_rows = validation["sample_rows"]
        attempts.append(
            {
                "attempt": attempt_number,
                "translated_sql": translated_sql,
                "valid": translation_valid,
                "stage": validation["stage"],
                "error": validation["error"],
            }
        )

        if translation_valid:
            print(f"[{attempt_number}/{max_attempts}] Translation validated.")
            break

        feedback = validation["error"]
        print(
            f"[{attempt_number}/{max_attempts}] Validation failed at "
            f"{validation['stage']}: {validation['error']}"
        )

    optimized = False
    optimizer_notes = ""
    if translation_valid:
        validated_sql = final_sql
        validated_sample_rows = sample_rows
        try:
            print("Optimizing validated SQL...")
            optimization = optimize(validated_sql)
            optimizer_notes = optimization["notes"]

            print("Validating optimized SQL...")
            optimized_validation = validate(
                source_sql,
                dialect,
                optimization["sql"],
            )
            if optimized_validation["valid"]:
                optimized_sample_rows = optimized_validation["sample_rows"]
                final_sql = optimization["sql"]
                optimized = True
                sample_rows = optimized_sample_rows
                print("Optimized SQL validated.")
            else:
                print(
                    f"Optimized SQL failed validation: "
                    f"{optimized_validation['error']}; keeping the validated "
                    "unoptimized SQL."
                )
        except Exception as error:
            final_sql = validated_sql
            sample_rows = validated_sample_rows
            optimized = False
            optimizer_notes = f"Optimizer skipped: {error}"
            print(
                f"{optimizer_notes}; keeping the validated unoptimized SQL."
            )

    return {
        "id": str(uuid4()),
        "dialect": dialect,
        "source_sql": source_sql,
        "final_sql": final_sql,
        "optimized": optimized,
        "optimizer_notes": optimizer_notes,
        "status": "success" if translation_valid else "failed",
        "attempts": attempts,
        "attempt_count": len(attempts),
        "sample_rows": sample_rows,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def run_pipeline(source_sql: str, dialect: str, max_attempts: int = 3) -> dict:
    try:
        result = _run_pipeline_body(source_sql, dialect, max_attempts)
        storage.save_run(result)
        return result
    except Exception as error:
        storage.save_error("run_pipeline", str(error))
        raise
