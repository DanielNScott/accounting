"""SQLite database operations for payroll and revenue tracking."""

import os
import sqlite3
from datetime import datetime

from accounting.configs import (
    DB_PATH, DATA_DIR, DEFAULT_TAX_PARAMS_2026, DEFAULT_FIT_BRACKETS_2026,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS revenue (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    year            INTEGER NOT NULL,
    month           INTEGER NOT NULL,
    gross_revenue   REAL NOT NULL,
    date_received   TEXT NOT NULL,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(year, month)
);

CREATE TABLE IF NOT EXISTS payroll (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    revenue_id              INTEGER NOT NULL REFERENCES revenue(id),
    year                    INTEGER NOT NULL,
    month                   INTEGER NOT NULL,
    gross_wage              REAL NOT NULL,
    employee_ss             REAL NOT NULL,
    employee_medicare       REAL NOT NULL,
    employee_fit            REAL NOT NULL,
    employee_401k           REAL NOT NULL,
    employee_401k_roth      REAL NOT NULL,
    employer_ss             REAL NOT NULL,
    employer_medicare       REAL NOT NULL,
    employer_futa           REAL NOT NULL,
    employer_401k           REAL NOT NULL,
    net_pay                 REAL NOT NULL,
    total_tax_deposit       REAL NOT NULL,
    distribution            REAL NOT NULL,
    ytd_gross_wages         REAL NOT NULL,
    ytd_employee_401k       REAL NOT NULL,
    ytd_futa_wages          REAL NOT NULL,
    created_at              TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(year, month)
);

CREATE TABLE IF NOT EXISTS actions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    payroll_id      INTEGER NOT NULL REFERENCES payroll(id),
    description     TEXT NOT NULL,
    amount          REAL NOT NULL,
    destination     TEXT NOT NULL,
    completed       INTEGER NOT NULL DEFAULT 0,
    completed_at    TEXT,
    UNIQUE(payroll_id, description)
);

CREATE TABLE IF NOT EXISTS tax_params (
    year                    INTEGER PRIMARY KEY,
    annual_salary           REAL NOT NULL,
    employee_401k_pct       REAL NOT NULL,
    employee_401k_cap       REAL NOT NULL,
    ss_wage_base            REAL NOT NULL,
    filing_status           TEXT NOT NULL DEFAULT 'mfj',
    standard_deduction      REAL NOT NULL,
    employee_401k_cap_url   TEXT,
    ss_wage_base_url        TEXT,
    fit_brackets_url        TEXT,
    created_at              TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS fit_brackets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    year        INTEGER NOT NULL REFERENCES tax_params(year),
    upper_bound REAL NOT NULL,
    rate        REAL NOT NULL,
    UNIQUE(year, upper_bound)
);
"""


def ensure_initialized(db_path: str = DB_PATH) -> None:
    """Create data directory and tables if they don't exist. Seeds default tax params."""
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(SCHEMA)
        p = DEFAULT_TAX_PARAMS_2026
        conn.execute("""
            INSERT OR IGNORE INTO tax_params
                (year, annual_salary, employee_401k_pct, employee_401k_cap,
                 ss_wage_base, filing_status, standard_deduction,
                 employee_401k_cap_url, ss_wage_base_url, fit_brackets_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            p['year'], p['annual_salary'], p['employee_401k_pct'],
            p['employee_401k_cap'], p['ss_wage_base'],
            p['filing_status'], p['standard_deduction'],
            p['employee_401k_cap_url'], p['ss_wage_base_url'],
            p['fit_brackets_url'],
        ))

        # Seed brackets if none exist for this year
        existing = conn.execute(
            "SELECT 1 FROM fit_brackets WHERE year = ?", (p['year'],)
        ).fetchone()
        if existing is None:
            for upper_bound, rate in DEFAULT_FIT_BRACKETS_2026:
                # Store infinity as -1 in the database
                bound = -1 if upper_bound == float('inf') else upper_bound
                conn.execute(
                    "INSERT INTO fit_brackets (year, upper_bound, rate) VALUES (?, ?, ?)",
                    (p['year'], bound, rate),
                )


def get_tax_params(db_path: str, year: int) -> dict | None:
    """Retrieve tax parameters and FIT brackets for a given year."""
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM tax_params WHERE year = ?", (year,)
        ).fetchone()

        if row is None:
            return None

        bracket_rows = conn.execute(
            "SELECT upper_bound, rate FROM fit_brackets WHERE year = ? ORDER BY CASE WHEN upper_bound = -1 THEN 1e18 ELSE upper_bound END",
            (year,),
        ).fetchall()

    params = dict(row)
    params['monthly_gross_wage'] = round(params['annual_salary'] / 12, 2)

    # Convert brackets: -1 means infinity (unbounded top bracket)
    params['fit_brackets'] = [
        (float('inf') if r['upper_bound'] == -1 else r['upper_bound'], r['rate'])
        for r in bracket_rows
    ]

    return params


def check_month_exists(db_path: str, year: int, month: int) -> bool:
    """Check whether a given month has already been processed."""
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT 1 FROM revenue WHERE year = ? AND month = ?",
            (year, month)
        ).fetchone()
    return row is not None


def get_ytd_figures(db_path: str, year: int, month: int) -> dict:
    """Sum YTD payroll figures for all months before the given month."""
    with sqlite3.connect(db_path) as conn:
        row = conn.execute("""
            SELECT
                COALESCE(SUM(gross_wage), 0),
                COALESCE(SUM(employee_401k), 0),
                COALESCE(MAX(ytd_futa_wages), 0)
            FROM payroll
            WHERE year = ? AND month < ?
        """, (year, month)).fetchone()

    return {
        'ytd_gross_wages': row[0],
        'ytd_401k': row[1],
        'ytd_futa_wages': row[2],
    }


def insert_month(db_path: str, year: int, month: int, gross_revenue: float,
                 date_received: str, payroll: dict, actions: list[dict]) -> None:
    """Insert revenue, payroll, and action rows in a single transaction."""
    with sqlite3.connect(db_path) as conn:
        cursor = conn.execute(
            "INSERT INTO revenue (year, month, gross_revenue, date_received) VALUES (?, ?, ?, ?)",
            (year, month, gross_revenue, date_received)
        )
        revenue_id = cursor.lastrowid

        cursor = conn.execute("""
            INSERT INTO payroll (
                revenue_id, year, month, gross_wage,
                employee_ss, employee_medicare, employee_fit,
                employee_401k, employee_401k_roth,
                employer_ss, employer_medicare, employer_futa, employer_401k,
                net_pay, total_tax_deposit, distribution,
                ytd_gross_wages, ytd_employee_401k, ytd_futa_wages
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            revenue_id, year, month, payroll['gross_wage'],
            payroll['employee_ss'], payroll['employee_medicare'], payroll['employee_fit'],
            payroll['employee_401k'], payroll['employee_401k_roth'],
            payroll['employer_ss'], payroll['employer_medicare'],
            payroll['employer_futa'], payroll['employer_401k'],
            payroll['net_pay'], payroll['total_tax_deposit'], payroll['distribution'],
            payroll['ytd_gross_wages'], payroll['ytd_employee_401k'], payroll['ytd_futa_wages'],
        ))
        payroll_id = cursor.lastrowid

        for action in actions:
            conn.execute(
                "INSERT INTO actions (payroll_id, description, amount, destination) VALUES (?, ?, ?, ?)",
                (payroll_id, action['description'], action['amount'], action['destination'])
            )


def get_month_status(db_path: str, year: int, month: int) -> dict | None:
    """Retrieve payroll and actions for a given month."""
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row

        payroll_row = conn.execute(
            "SELECT * FROM payroll WHERE year = ? AND month = ?",
            (year, month)
        ).fetchone()
        if payroll_row is None:
            return None

        revenue_row = conn.execute(
            "SELECT * FROM revenue WHERE year = ? AND month = ?",
            (year, month)
        ).fetchone()

        action_rows = conn.execute(
            "SELECT * FROM actions WHERE payroll_id = ? ORDER BY id",
            (payroll_row['id'],)
        ).fetchall()

    return {
        'revenue': dict(revenue_row),
        'payroll': dict(payroll_row),
        'actions': [dict(r) for r in action_rows],
    }


def get_months_with_incomplete_actions(db_path: str) -> list[tuple[int, int]]:
    """Return (year, month) pairs for all months with at least one incomplete action."""
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute("""
            SELECT DISTINCT p.year, p.month
            FROM payroll p
            JOIN actions a ON a.payroll_id = p.id
            WHERE a.completed = 0
            ORDER BY p.year, p.month
        """).fetchall()
    return [(r[0], r[1]) for r in rows]


def get_latest_month(db_path: str) -> dict | None:
    """Retrieve the most recently processed month."""
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT year, month FROM payroll ORDER BY year DESC, month DESC LIMIT 1"
        ).fetchone()

    if row is None:
        return None
    return get_month_status(db_path, row['year'], row['month'])


def complete_action(db_path: str, action_id: int) -> dict | None:
    """Mark an action as completed. Returns the action row, or None if not found."""
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row

        row = conn.execute("SELECT * FROM actions WHERE id = ?", (action_id,)).fetchone()
        if row is None:
            return None

        action = dict(row)
        if not action['completed']:
            conn.execute(
                "UPDATE actions SET completed = 1, completed_at = ? WHERE id = ?",
                (datetime.now().isoformat(), action_id)
            )
            action['completed'] = 1
            action['completed_at'] = datetime.now().isoformat()

        return action


def delete_month(db_path: str, year: int, month: int) -> bool:
    """Delete all records for a given month. Returns True if anything was deleted."""
    with sqlite3.connect(db_path) as conn:

        # Find payroll id to delete actions
        row = conn.execute(
            "SELECT id FROM payroll WHERE year = ? AND month = ?",
            (year, month)
        ).fetchone()
        if row is None:
            return False

        payroll_id = row[0]
        conn.execute("DELETE FROM actions WHERE payroll_id = ?", (payroll_id,))
        conn.execute("DELETE FROM payroll WHERE id = ?", (payroll_id,))
        conn.execute("DELETE FROM revenue WHERE year = ? AND month = ?", (year, month))

    return True


def get_year_summary(db_path: str, year: int) -> dict | None:
    """Aggregate all payroll data for a given year."""
    with sqlite3.connect(db_path) as conn:
        row = conn.execute("""
            SELECT
                COUNT(*) as months_processed,
                COALESCE(SUM(r.gross_revenue), 0) as total_revenue,
                COALESCE(SUM(p.gross_wage), 0) as total_wages,
                COALESCE(SUM(p.distribution), 0) as total_distributions,
                COALESCE(SUM(p.total_tax_deposit), 0) as total_tax_deposits,
                COALESCE(SUM(p.employee_ss), 0) as total_employee_ss,
                COALESCE(SUM(p.employee_medicare), 0) as total_employee_medicare,
                COALESCE(SUM(p.employee_fit), 0) as total_employee_fit,
                COALESCE(SUM(p.employee_401k), 0) as total_employee_401k,
                COALESCE(SUM(p.employee_401k_roth), 0) as total_employee_401k_roth,
                COALESCE(SUM(p.employer_ss), 0) as total_employer_ss,
                COALESCE(SUM(p.employer_medicare), 0) as total_employer_medicare,
                COALESCE(SUM(p.employer_futa), 0) as total_employer_futa,
                COALESCE(SUM(p.employer_401k), 0) as total_employer_401k,
                COALESCE(SUM(p.net_pay), 0) as total_net_pay
            FROM payroll p
            JOIN revenue r ON r.id = p.revenue_id
            WHERE p.year = ?
        """, (year,)).fetchone()

    if row[0] == 0:
        return None

    keys = [
        'months_processed', 'total_revenue', 'total_wages',
        'total_distributions', 'total_tax_deposits',
        'total_employee_ss', 'total_employee_medicare', 'total_employee_fit',
        'total_employee_401k', 'total_employee_401k_roth',
        'total_employer_ss', 'total_employer_medicare',
        'total_employer_futa', 'total_employer_401k', 'total_net_pay',
    ]
    return dict(zip(keys, row))
