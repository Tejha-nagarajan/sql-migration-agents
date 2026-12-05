SAMPLES = [
    {
        "name": "Oracle employee defaults and hire dates",
        "dialect": "oracle",
        "sql": """
SELECT
    e.id,
    e.name,
    NVL(e.salary, 0) AS salary,
    TO_CHAR(e.hire_date, 'YYYY-MM-DD') AS hire_date,
    SYSDATE AS checked_at
FROM employees e
WHERE ROWNUM <= 10
""".strip(),
    },
    {
        "name": "Oracle department status",
        "dialect": "oracle",
        "sql": """
SELECT
    e.id,
    e.name,
    DECODE(e.dept_id, NULL, 'Unassigned', 'Assigned') AS department_status
FROM employees e
""".strip(),
    },
    {
        "name": "Oracle outer join to departments",
        "dialect": "oracle",
        "sql": """
SELECT
    e.name AS employee_name,
    d.name AS department_name
FROM employees e, departments d
WHERE e.dept_id = d.id(+)
""".strip(),
    },
    {
        "name": "Teradata recent hires",
        "dialect": "teradata",
        "sql": """
SEL id, name, hire_date
FROM employees
WHERE hire_date >= CURRENT_DATE - INTERVAL '1' YEAR
""".strip(),
    },
    {
        "name": "Teradata top earners per department",
        "dialect": "teradata",
        "sql": """
SEL id, name, dept_id, salary
FROM employees
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY dept_id
    ORDER BY salary DESC
) <= 3
""".strip(),
    },
]
