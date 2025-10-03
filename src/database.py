import sqlite3
from .employee import Employee


def initialize_db(db_name: str) -> None:
    """
    Create the database and tables if they don't exist.
    """

    conn = sqlite3.connect(db_name)
    cursor = conn.cursor()

    # Create employee table
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS employees (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            total_hours FLOAT NOT NULL
        )
        """
    )

    conn.commit()
    conn.close()


def add_employee(db_name: str, name: str, total_hours: int) -> None:
    conn = sqlite3.connect(db_name)
    cursor = conn.cursor()

    cursor.execute(
        "INSERT INTO employees (name, total_hours) VALUEs (?, ?)", (name, total_hours)
    )

    conn.commit()
    conn.close()


def get_all_employees(db_name: str) -> list[Employee]:
    """
    Fetch all employees from the database.
    """
    conn = sqlite3.connect(db_name)

    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT id, name, total_hours FROM employees")
    rows = cursor.fetchall()
    conn.close()

    return [Employee(**row) for row in rows]
