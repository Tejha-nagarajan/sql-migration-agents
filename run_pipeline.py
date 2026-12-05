import argparse

from pipeline import run_pipeline
from samples import SAMPLES


BROKEN_SQL = "SELECT emp_name, NVL(salary,0) FROM employees WHERE ROWNUM <= 3"


def print_summary(results):
    name_width = max(len("name"), *(len(name) for name, _ in results))
    print(
        f"{'name':<{name_width}} | {'status':<7} | "
        f"{'attempts':>8} | optimized"
    )
    print("-" * (name_width + 7 + 8 + 10 + 9))
    for name, result in results:
        print(
            f"{name:<{name_width}} | {result['status']:<7} | "
            f"{result['attempt_count']:>8} | {result['optimized']}"
        )


def main():
    parser = argparse.ArgumentParser(description="Run the SQL migration pipeline.")
    parser.add_argument(
        "--broken",
        action="store_true",
        help="Also test a query with an intentionally invalid Oracle column.",
    )
    args = parser.parse_args()

    results = [
        (
            sample["name"],
            run_pipeline(sample["sql"], sample["dialect"]),
        )
        for sample in SAMPLES
    ]
    if args.broken:
        results.append(
            (
                "Broken Oracle column reference",
                run_pipeline(BROKEN_SQL, "Oracle"),
            )
        )

    print_summary(results)


if __name__ == "__main__":
    main()
