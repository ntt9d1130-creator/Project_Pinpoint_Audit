"""
Database module — SQLite setup and query helpers.
Tables: projects, plan_metrics, actual_metrics, audit_results
"""

import sqlite3
import os
from contextlib import contextmanager

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "pinpoint.db")


def get_connection() -> sqlite3.Connection:
    """Get a database connection with row factory."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def get_db():
    """Context manager for database connections."""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Initialize database tables."""
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS projects (
                charge_code TEXT PRIMARY KEY,
                client TEXT NOT NULL,
                vertical TEXT,
                vertical2 TEXT,
                function TEXT,
                campaign TEXT,
                brand TEXT,
                selling_price_model TEXT,
                sheet_id TEXT,
                sheet_url TEXT,
                synced_at TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS plan_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                charge_code TEXT NOT NULL,
                date TEXT NOT NULL,
                channel TEXT NOT NULL,
                subchannel TEXT NOT NULL,
                system_spending REAL DEFAULT 0,
                funnel_1 REAL DEFAULT 0,
                funnel_2 REAL DEFAULT 0,
                funnel_3 REAL DEFAULT 0,
                FOREIGN KEY (charge_code) REFERENCES projects(charge_code),
                UNIQUE(charge_code, date, channel, subchannel)
            );

            CREATE TABLE IF NOT EXISTS actual_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                charge_code TEXT NOT NULL,
                date TEXT NOT NULL,
                channel TEXT NOT NULL,
                subchannel TEXT NOT NULL,
                system_spending REAL DEFAULT 0,
                funnel_1 REAL DEFAULT 0,
                funnel_2 REAL DEFAULT 0,
                funnel_3 REAL DEFAULT 0,
                revenue REAL DEFAULT 0,
                cost REAL DEFAULT 0,
                profit REAL DEFAULT 0,
                day INTEGER,
                week INTEGER,
                month INTEGER,
                year INTEGER,
                FOREIGN KEY (charge_code) REFERENCES projects(charge_code),
                UNIQUE(charge_code, date, channel, subchannel)
            );

            CREATE TABLE IF NOT EXISTS audit_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                charge_code TEXT NOT NULL,
                rule_name TEXT NOT NULL,
                rule_description TEXT,
                passed INTEGER DEFAULT 0,
                details TEXT,
                score REAL DEFAULT 0,
                total_score REAL DEFAULT 0,
                rating TEXT,
                audited_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (charge_code) REFERENCES projects(charge_code)
            );

            CREATE TABLE IF NOT EXISTS sheet_registry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sheet_id TEXT NOT NULL UNIQUE,
                sheet_name TEXT,
                sheet_url TEXT,
                plan_tab TEXT DEFAULT 'KPIs',
                actual_tab TEXT DEFAULT 'Raw Data',
                last_synced TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            );

            CREATE INDEX IF NOT EXISTS idx_plan_charge ON plan_metrics(charge_code);
            CREATE INDEX IF NOT EXISTS idx_actual_charge ON actual_metrics(charge_code);
            CREATE INDEX IF NOT EXISTS idx_audit_charge ON audit_results(charge_code);
            CREATE INDEX IF NOT EXISTS idx_actual_date ON actual_metrics(date);
            CREATE INDEX IF NOT EXISTS idx_plan_date ON plan_metrics(date);
        """)


def clear_project_data(charge_code: str):
    """Clear all metrics for a project before re-sync."""
    with get_db() as conn:
        conn.execute("DELETE FROM plan_metrics WHERE charge_code = ?", (charge_code,))
        conn.execute("DELETE FROM actual_metrics WHERE charge_code = ?", (charge_code,))


def clear_all_data():
    """Clear all data for full re-sync."""
    with get_db() as conn:
        conn.execute("DELETE FROM plan_metrics")
        conn.execute("DELETE FROM actual_metrics")
        conn.execute("DELETE FROM projects")
        conn.execute("DELETE FROM audit_results")


# ─── Sheet Registry CRUD ────────────────────────────────────────

def add_sheet(sheet_id: str, sheet_name: str = "", plan_tab: str = "KPIs", actual_tab: str = "Raw Data"):
    """Register a new Google Sheet."""
    sheet_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}"
    with get_db() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO sheet_registry (sheet_id, sheet_name, sheet_url, plan_tab, actual_tab)
            VALUES (?, ?, ?, ?, ?)
        """, (sheet_id, sheet_name or sheet_id[:12], sheet_url, plan_tab, actual_tab))
    return {"sheet_id": sheet_id, "sheet_name": sheet_name, "sheet_url": sheet_url, "plan_tab": plan_tab, "actual_tab": actual_tab}


def get_all_sheets():
    """Get all registered sheets."""
    with get_db() as conn:
        rows = conn.execute("""
            SELECT sr.*,
                   COUNT(DISTINCT p.charge_code) as project_count
            FROM sheet_registry sr
            LEFT JOIN projects p ON p.sheet_id = sr.sheet_id
            GROUP BY sr.id
            ORDER BY sr.created_at DESC
        """).fetchall()
        return [dict(row) for row in rows]


def get_sheet(sheet_id: str):
    """Get a single sheet by ID."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM sheet_registry WHERE sheet_id = ?", (sheet_id,)).fetchone()
        return dict(row) if row else None


def update_sheet(sheet_id: str, sheet_name: str = None, plan_tab: str = None, actual_tab: str = None):
    """Update sheet info."""
    with get_db() as conn:
        fields = []
        vals = []
        if sheet_name is not None:
            fields.append("sheet_name = ?")
            vals.append(sheet_name)
        if plan_tab is not None:
            fields.append("plan_tab = ?")
            vals.append(plan_tab)
        if actual_tab is not None:
            fields.append("actual_tab = ?")
            vals.append(actual_tab)
        if not fields:
            return
        vals.append(sheet_id)
        conn.execute(f"UPDATE sheet_registry SET {', '.join(fields)} WHERE sheet_id = ?", vals)


def delete_sheet(sheet_id: str):
    """Remove a sheet and all its project data."""
    with get_db() as conn:
        # Get projects from this sheet
        codes = [r["charge_code"] for r in conn.execute(
            "SELECT charge_code FROM projects WHERE sheet_id = ?", (sheet_id,)
        ).fetchall()]
        # Delete related data
        for code in codes:
            conn.execute("DELETE FROM plan_metrics WHERE charge_code = ?", (code,))
            conn.execute("DELETE FROM actual_metrics WHERE charge_code = ?", (code,))
            conn.execute("DELETE FROM audit_results WHERE charge_code = ?", (code,))
        conn.execute("DELETE FROM projects WHERE sheet_id = ?", (sheet_id,))
        conn.execute("DELETE FROM sheet_registry WHERE sheet_id = ?", (sheet_id,))
    return {"deleted_sheet": sheet_id, "deleted_projects": len(codes)}


def update_sheet_sync_time(sheet_id: str):
    """Update last_synced timestamp for a sheet."""
    with get_db() as conn:
        conn.execute(
            "UPDATE sheet_registry SET last_synced = datetime('now') WHERE sheet_id = ?",
            (sheet_id,)
        )


def get_all_projects():
    """Get all projects with summary metrics."""
    with get_db() as conn:
        rows = conn.execute("""
            SELECT 
                p.*,
                COALESCE(plan_agg.total_plan_spend, 0) as total_plan_spend,
                COALESCE(plan_agg.total_plan_funnel1, 0) as total_plan_funnel1,
                COALESCE(plan_agg.total_plan_funnel2, 0) as total_plan_funnel2,
                COALESCE(actual_agg.total_actual_spend, 0) as total_actual_spend,
                COALESCE(actual_agg.total_actual_funnel1, 0) as total_actual_funnel1,
                COALESCE(actual_agg.total_actual_funnel2, 0) as total_actual_funnel2,
                COALESCE(actual_agg.total_revenue, 0) as total_revenue,
                COALESCE(actual_agg.total_cost, 0) as total_cost,
                COALESCE(actual_agg.total_profit, 0) as total_profit,
                ar.total_score as audit_score,
                ar.rating as audit_rating
            FROM projects p
            LEFT JOIN (
                SELECT charge_code,
                       SUM(system_spending) as total_plan_spend,
                       SUM(funnel_1) as total_plan_funnel1,
                       SUM(funnel_2) as total_plan_funnel2
                FROM plan_metrics GROUP BY charge_code
            ) plan_agg ON p.charge_code = plan_agg.charge_code
            LEFT JOIN (
                SELECT charge_code,
                       SUM(system_spending) as total_actual_spend,
                       SUM(funnel_1) as total_actual_funnel1,
                       SUM(funnel_2) as total_actual_funnel2,
                       SUM(revenue) as total_revenue,
                       SUM(cost) as total_cost,
                       SUM(profit) as total_profit
                FROM actual_metrics GROUP BY charge_code
            ) actual_agg ON p.charge_code = actual_agg.charge_code
            LEFT JOIN (
                SELECT charge_code, total_score, rating
                FROM audit_results
                WHERE id IN (SELECT MAX(id) FROM audit_results GROUP BY charge_code)
            ) ar ON p.charge_code = ar.charge_code
            ORDER BY p.client
        """).fetchall()
        return [dict(row) for row in rows]


def get_project_detail(charge_code: str):
    """Get detailed plan vs actual for a specific project."""
    with get_db() as conn:
        project = conn.execute(
            "SELECT * FROM projects WHERE charge_code = ?", (charge_code,)
        ).fetchone()
        if not project:
            return None

        plan = conn.execute(
            "SELECT * FROM plan_metrics WHERE charge_code = ? ORDER BY date, channel",
            (charge_code,),
        ).fetchall()

        actual = conn.execute(
            "SELECT * FROM actual_metrics WHERE charge_code = ? ORDER BY date, channel",
            (charge_code,),
        ).fetchall()

        # Aggregated by channel
        plan_by_channel = conn.execute("""
            SELECT channel, 
                   SUM(system_spending) as spending,
                   SUM(funnel_1) as funnel1,
                   SUM(funnel_2) as funnel2
            FROM plan_metrics WHERE charge_code = ?
            GROUP BY channel
        """, (charge_code,)).fetchall()

        actual_by_channel = conn.execute("""
            SELECT channel,
                   SUM(system_spending) as spending,
                   SUM(funnel_1) as funnel1,
                   SUM(funnel_2) as funnel2,
                   SUM(revenue) as revenue,
                   SUM(cost) as cost,
                   SUM(profit) as profit
            FROM actual_metrics WHERE charge_code = ?
            GROUP BY channel
        """, (charge_code,)).fetchall()

        # Aggregated by month
        actual_by_month = conn.execute("""
            SELECT month, year,
                   SUM(system_spending) as spending,
                   SUM(funnel_1) as funnel1,
                   SUM(funnel_2) as funnel2,
                   SUM(revenue) as revenue,
                   SUM(profit) as profit
            FROM actual_metrics WHERE charge_code = ?
            GROUP BY year, month ORDER BY year, month
        """, (charge_code,)).fetchall()

        return {
            "project": dict(project),
            "plan": [dict(r) for r in plan],
            "actual": [dict(r) for r in actual],
            "plan_by_channel": [dict(r) for r in plan_by_channel],
            "actual_by_channel": [dict(r) for r in actual_by_channel],
            "actual_by_month": [dict(r) for r in actual_by_month],
        }


def get_audit_results():
    """Get latest audit results for all projects."""
    with get_db() as conn:
        rows = conn.execute("""
            SELECT ar.*, p.client
            FROM audit_results ar
            JOIN projects p ON ar.charge_code = p.charge_code
            WHERE ar.id IN (
                SELECT MAX(id) FROM audit_results GROUP BY charge_code
            )
            ORDER BY ar.total_score ASC
        """).fetchall()
        return [dict(row) for row in rows]


def save_audit_result(charge_code: str, rules_results: list, total_score: float, rating: str):
    """Save audit results for a project."""
    with get_db() as conn:
        # Delete old results for this project
        conn.execute("DELETE FROM audit_results WHERE charge_code = ?", (charge_code,))
        for rule in rules_results:
            conn.execute("""
                INSERT INTO audit_results (charge_code, rule_name, rule_description, passed, details, score, total_score, rating)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                charge_code,
                rule["name"],
                rule["description"],
                1 if rule["passed"] else 0,
                rule.get("details", ""),
                rule["score"],
                total_score,
                rating,
            ))
