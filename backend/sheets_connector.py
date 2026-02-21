"""
Google Sheets connector — reads Plan (KPIs tab) and Actual (Raw Data tab) directly.
Uses public sheet access (no auth needed for shared sheets).
"""

import os
import re
import httpx
import csv
import io
from datetime import datetime
from typing import Optional
from backend.database import get_db


SHEETS_EXPORT_URL = "https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"
SHEETS_INFO_URL = "https://docs.google.com/spreadsheets/d/{sheet_id}/edit"


def _parse_number(value: str) -> float:
    """Parse number string, handling commas and special values."""
    if not value or value.strip() == "":
        return 0.0
    value = value.strip().replace('"', '').replace(",", "")
    # Handle percentage
    if value.endswith("%"):
        try:
            return float(value[:-1]) / 100.0
        except ValueError:
            return 0.0
    try:
        return float(value)
    except ValueError:
        return 0.0


def _parse_date(value: str) -> Optional[str]:
    """Parse date string to ISO format."""
    if not value:
        return None
    value = value.strip()
    for fmt in ("%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return value


async def get_sheet_tab_gids(sheet_id: str) -> dict:
    """
    Get tab name → gid mapping for a Google Sheet.
    We parse the HTML page to find tab names and their gids.
    """
    url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit"
    async with httpx.AsyncClient(follow_redirects=True) as client:
        resp = await client.get(url, timeout=30)
        html = resp.text

    # Find gid mappings from HTML
    tab_gids = {}

    # Try to find sheet info from the page source
    # Pattern: "name":"TabName"  ... "sheetId":123
    # Simpler approach: export each known gid
    # For public sheets, we can try common gids or parse from HTML
    gid_matches = re.findall(r'gid=(\d+)', html)
    # Also try to find tab names
    name_matches = re.findall(r'"name"\s*:\s*"([^"]+)"', html)

    if gid_matches and name_matches:
        for i, name in enumerate(name_matches):
            if i < len(gid_matches):
                tab_gids[name] = gid_matches[i]

    return tab_gids


async def fetch_sheet_csv(sheet_id: str, gid: str = "0") -> list[dict]:
    """Fetch a sheet tab as CSV and return list of dicts."""
    url = SHEETS_EXPORT_URL.format(sheet_id=sheet_id, gid=gid)
    async with httpx.AsyncClient(follow_redirects=True) as client:
        resp = await client.get(url, timeout=60)
        resp.raise_for_status()
    
    content = resp.text
    reader = csv.DictReader(io.StringIO(content))
    return [row for row in reader]


async def discover_tabs(sheet_id: str) -> dict:
    """
    Try to discover tabs by checking common gids.
    Returns dict with tab info.
    """
    # For a typical Google Sheet, gid=0 is first tab
    # We need to try fetching and checking headers to identify tabs
    tabs = {}

    # First, try to get all tab gids from the HTML
    try:
        url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/pubhtml"
        async with httpx.AsyncClient(follow_redirects=True) as client:
            resp = await client.get(url, timeout=30)
            html = resp.text

        # Parse tab names and gids
        tab_pattern = re.findall(r'id="sheet-button-(\d+)"[^>]*>([^<]+)<', html)
        for gid, name in tab_pattern:
            tabs[name.strip()] = gid
    except Exception:
        pass

    # If that didn't work, try sequential gids
    if not tabs:
        # Try common gids (0, and increments)
        for test_gid in ["0"]:
            try:
                rows = await fetch_sheet_csv(sheet_id, test_gid)
                if rows:
                    headers = list(rows[0].keys()) if rows else []
                    tabs[f"Sheet (gid={test_gid})"] = {
                        "gid": test_gid,
                        "headers": headers,
                        "row_count": len(rows),
                    }
            except Exception:
                pass

    return tabs


async def sync_sheet(sheet_id: str, plan_tab_gid: str = None, actual_tab_gid: str = None) -> dict:
    """
    Sync data from a Google Sheet into SQLite.
    
    Args:
        sheet_id: Google Sheet ID
        plan_tab_gid: GID for plan/KPIs tab (if None, try to find it)
        actual_tab_gid: GID for actual/raw data tab (if None, try to find it)
    
    Returns metadata about the sync.
    """
    result = {
        "sheet_id": sheet_id,
        "projects_synced": 0,
        "plan_rows": 0,
        "actual_rows": 0,
        "errors": [],
        "status": "success",
    }

    # Discover tabs if gids not provided
    if not plan_tab_gid or not actual_tab_gid:
        try:
            tabs = await discover_tabs(sheet_id)
            for name, info in tabs.items():
                name_lower = name.lower()
                if "kpi" in name_lower and not plan_tab_gid:
                    plan_tab_gid = info if isinstance(info, str) else info.get("gid", "")
                elif "raw" in name_lower and not actual_tab_gid:
                    actual_tab_gid = info if isinstance(info, str) else info.get("gid", "")
        except Exception as e:
            result["errors"].append(f"Tab discovery failed: {str(e)}")

    # Default fallback gids
    if not plan_tab_gid:
        plan_tab_gid = "0"
    if not actual_tab_gid:
        actual_tab_gid = "0"

    projects_seen = set()

    # ── Sync Actual Data (Raw Data tab) ──
    try:
        actual_rows = await fetch_sheet_csv(sheet_id, actual_tab_gid)
        result["actual_rows"] = len(actual_rows)

        with get_db() as conn:
            for row in actual_rows:
                # Map column names (flexible matching)
                charge_code = _get_column(row, ["Charge Code", "charge_code", "ChargeCode"])
                if not charge_code:
                    continue

                client = _get_column(row, ["Client", "client"])
                channel = _get_column(row, ["Channel", "channel"])
                subchannel = _get_column(row, ["SubChannel", "subchannel", "Sub Channel"])
                date_str = _get_column(row, ["Date", "date"])
                date_val = _parse_date(date_str)

                # Upsert project
                if charge_code not in projects_seen:
                    conn.execute("""
                        INSERT OR REPLACE INTO projects (charge_code, client, vertical, vertical2, function, campaign, brand, selling_price_model, sheet_id, synced_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
                    """, (
                        charge_code,
                        client or "",
                        _get_column(row, ["Vertical 1 (E-com/Non-com)", "Vertical 1", "vertical"]),
                        _get_column(row, ["Vertical 2", "vertical2"]),
                        _get_column(row, ["Function", "function"]),
                        _get_column(row, ["Campaign", "campaign"]),
                        _get_column(row, ["Brand", "brand"]),
                        _get_column(row, ["Selling Price Model", "selling_price_model"]),
                        sheet_id,
                    ))
                    projects_seen.add(charge_code)

                # Insert actual metric
                spending = _parse_number(_get_column(row, ["System Spending", "system_spending"]))
                funnel1 = _parse_number(_get_column(row, ["Funnel 1\n(Impressions)", "Funnel 1 (Impressions)", "Funnel 1", "funnel_1", "Impressions"]))
                funnel2 = _parse_number(_get_column(row, ["Funnel 2\n(Sessions)", "Funnel 2 (Sessions)", "Funnel 2", "funnel_2", "Sessions"]))
                funnel3 = _parse_number(_get_column(row, ["Funnel 3\n(Transaction)", "Funnel 3 (Transactions)", "Funnel 3", "funnel_3", "Transactions"]))
                revenue = _parse_number(_get_column(row, ["Revenue", "revenue"]))
                cost = _parse_number(_get_column(row, ["Cost", "cost"]))
                profit = _parse_number(_get_column(row, ["Profit", "profit"]))
                day = int(_parse_number(_get_column(row, ["Day", "day"]))) if _get_column(row, ["Day", "day"]) else None
                week = int(_parse_number(_get_column(row, ["Week", "week"]))) if _get_column(row, ["Week", "week"]) else None
                month = int(_parse_number(_get_column(row, ["Month", "month"]))) if _get_column(row, ["Month", "month"]) else None
                year = int(_parse_number(_get_column(row, ["Year", "year"]))) if _get_column(row, ["Year", "year"]) else None

                try:
                    conn.execute("""
                        INSERT OR REPLACE INTO actual_metrics 
                        (charge_code, date, channel, subchannel, system_spending, funnel_1, funnel_2, funnel_3, revenue, cost, profit, day, week, month, year)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (charge_code, date_val or "", channel or "", subchannel or "",
                          spending, funnel1, funnel2, funnel3, revenue, cost, profit,
                          day, week, month, year))
                except Exception as e:
                    result["errors"].append(f"Actual row error ({charge_code}): {str(e)}")

    except Exception as e:
        result["errors"].append(f"Actual data sync failed: {str(e)}")
        result["status"] = "partial"

    # ── Sync Plan Data (KPIs tab) ──
    try:
        plan_rows = await fetch_sheet_csv(sheet_id, plan_tab_gid)
        result["plan_rows"] = len(plan_rows)

        with get_db() as conn:
            for row in plan_rows:
                charge_code = _get_column(row, ["Charge Code", "charge_code", "ChargeCode"])
                if not charge_code:
                    continue

                channel = _get_column(row, ["Channel", "channel"])
                subchannel = _get_column(row, ["Subchannel", "subchannel", "SubChannel", "Sub Channel"])
                date_str = _get_column(row, ["Date", "date"])
                date_val = _parse_date(date_str)

                spending = _parse_number(_get_column(row, ["System Spending", "system_spending"]))
                funnel1 = _parse_number(_get_column(row, ["Funnel 1", "funnel_1"]))
                funnel2 = _parse_number(_get_column(row, ["Funnel 2", "funnel_2"]))

                # Upsert project if not seen yet
                if charge_code not in projects_seen:
                    client = _get_column(row, ["Client", "client"])
                    conn.execute("""
                        INSERT OR IGNORE INTO projects (charge_code, client, sheet_id, synced_at)
                        VALUES (?, ?, ?, datetime('now'))
                    """, (charge_code, client or "", sheet_id))
                    projects_seen.add(charge_code)

                try:
                    conn.execute("""
                        INSERT OR REPLACE INTO plan_metrics 
                        (charge_code, date, channel, subchannel, system_spending, funnel_1, funnel_2)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    """, (charge_code, date_val or "", channel or "", subchannel or "",
                          spending, funnel1, funnel2))
                except Exception as e:
                    result["errors"].append(f"Plan row error ({charge_code}): {str(e)}")

    except Exception as e:
        result["errors"].append(f"Plan data sync failed: {str(e)}")
        if result["status"] == "success":
            result["status"] = "partial"

    result["projects_synced"] = len(projects_seen)

    # Register sheet
    with get_db() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO sheet_registry (sheet_id, sheet_url, plan_tab, actual_tab, last_synced)
            VALUES (?, ?, ?, ?, datetime('now'))
        """, (sheet_id, f"https://docs.google.com/spreadsheets/d/{sheet_id}", plan_tab_gid, actual_tab_gid))

    return result


def _get_column(row: dict, possible_names: list) -> str:
    """Get column value by trying multiple possible column names."""
    for name in possible_names:
        if name in row:
            return row[name].strip() if row[name] else ""
        # Also try case-insensitive
        for key in row:
            if key.strip().lower() == name.lower():
                return row[key].strip() if row[key] else ""
    return ""
