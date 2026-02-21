"""
FastAPI Main Server — REST API + static frontend serving.
"""

import os
import sys
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

load_dotenv()

from backend.database import (
    init_db, get_all_projects, get_project_detail, get_audit_results,
    add_sheet, get_all_sheets, delete_sheet, update_sheet_sync_time,
)
from backend.sheets_connector import sync_sheet, discover_tabs
from backend.audit_engine import run_audit, run_audit_all
from backend.analysis import get_overview_analysis, generate_chat_summary
from backend.google_chat import send_to_google_chat

# ─── App Setup ──────────────────────────────────────────────────

app = FastAPI(
    title="Project Pinpoint Audit",
    description="Dashboard audit & project management analytics",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup():
    init_db()


# ─── Sheet Registry (multi-sheet CRUD) ──────────────────────────

@app.get("/api/sheets")
async def list_sheets():
    """Get all registered Google Sheets."""
    sheets = get_all_sheets()
    return {"sheets": sheets, "count": len(sheets)}


@app.post("/api/sheets")
async def register_sheet(
    sheet_id: str,
    sheet_name: str = "",
    plan_tab: str = "KPIs",
    actual_tab: str = "Raw Data",
):
    """Register (add) a new Google Sheet to the registry."""
    if not sheet_id or len(sheet_id) < 10:
        raise HTTPException(400, "Invalid sheet_id")
    result = add_sheet(sheet_id, sheet_name, plan_tab, actual_tab)
    return result


@app.delete("/api/sheets/{sheet_id}")
async def remove_sheet(sheet_id: str):
    """Delete a sheet and all its associated project data."""
    result = delete_sheet(sheet_id)
    return result


# ─── Sheets Sync ────────────────────────────────────────────────

@app.post("/api/sheets/sync")
async def sync_sheets(
    sheet_id: str = None,
    plan_gid: str = None,
    actual_gid: str = None,
):
    """Sync data from a single Google Sheet (by ID or .env default)."""
    sid = sheet_id or os.getenv("GOOGLE_SHEETS_ID", "")
    if not sid:
        raise HTTPException(400, "No sheet_id provided. Set GOOGLE_SHEETS_ID in .env")

    try:
        result = await sync_sheet(sid, plan_gid, actual_gid)
        # Auto-register in sheet_registry if not already there
        add_sheet(sid, sheet_name=sid[:20])
        update_sheet_sync_time(sid)
        return result
    except Exception as e:
        raise HTTPException(500, f"Sync failed: {str(e)}")


@app.post("/api/sheets/sync-all")
async def sync_all_sheets():
    """Batch sync ALL registered Google Sheets."""
    sheets = get_all_sheets()
    if not sheets:
        raise HTTPException(400, "No sheets registered. Add sheets first via POST /api/sheets")

    results = []
    errors = []
    for sheet in sheets:
        sid = sheet["sheet_id"]
        try:
            r = await sync_sheet(sid)
            update_sheet_sync_time(sid)
            results.append({"sheet_id": sid, "sheet_name": sheet["sheet_name"], **r})
        except Exception as e:
            errors.append({"sheet_id": sid, "sheet_name": sheet["sheet_name"], "error": str(e)})

    total_projects = sum(r.get("projects_synced", 0) for r in results)
    return {
        "synced": len(results),
        "failed": len(errors),
        "total_projects": total_projects,
        "results": results,
        "errors": errors,
    }


@app.get("/api/sheets/tabs")
async def get_sheet_tabs(sheet_id: str = None):
    """Discover tabs in a Google Sheet."""
    sid = sheet_id or os.getenv("GOOGLE_SHEETS_ID", "")
    if not sid:
        raise HTTPException(400, "No sheet_id provided")

    try:
        tabs = await discover_tabs(sid)
        return {"sheet_id": sid, "tabs": tabs}
    except Exception as e:
        raise HTTPException(500, f"Discovery failed: {str(e)}")


# ─── Projects ───────────────────────────────────────────────────

@app.get("/api/projects")
async def list_projects():
    """Get all projects with summary metrics."""
    try:
        projects = get_all_projects()
        return {"projects": projects, "count": len(projects)}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.get("/api/projects/{charge_code}")
async def get_project(charge_code: str):
    """Get detailed plan vs actual for a project."""
    detail = get_project_detail(charge_code)
    if not detail:
        raise HTTPException(404, f"Project {charge_code} not found")
    return detail


# ─── Audit ──────────────────────────────────────────────────────

@app.post("/api/audit/run")
async def audit_all_projects():
    """Run audit on all projects."""
    try:
        results = run_audit_all()
        return {
            "results": results,
            "count": len(results),
            "summary": {
                "good": len([r for r in results if r["rating"] == "good"]),
                "average": len([r for r in results if r["rating"] == "average"]),
                "alert": len([r for r in results if r["rating"] == "alert"]),
            },
        }
    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/api/audit/run/{charge_code}")
async def audit_project(charge_code: str):
    """Run audit on a specific project."""
    try:
        result = run_audit(charge_code)
        return result
    except Exception as e:
        raise HTTPException(500, str(e))


@app.get("/api/audit/results")
async def get_all_audit_results():
    """Get latest audit results."""
    try:
        results = get_audit_results()
        return {"results": results, "count": len(results)}
    except Exception as e:
        raise HTTPException(500, str(e))


# ─── Analysis ───────────────────────────────────────────────────

@app.get("/api/analysis/overview")
async def analysis_overview():
    """Get overview analysis with Plan vs Actual comparison."""
    try:
        analysis = get_overview_analysis()
        return analysis
    except Exception as e:
        raise HTTPException(500, str(e))


# ─── Google Chat ────────────────────────────────────────────────

@app.post("/api/chat/send")
async def send_chat(
    webhook_url: str = None,
    message_type: str = "summary",
    project_codes: list[str] = None,
):
    """Send analysis/recommendation to Google Chat."""
    try:
        if message_type == "summary":
            message = generate_chat_summary(project_codes)
        else:
            message = generate_chat_summary(project_codes)

        result = await send_to_google_chat(message, webhook_url)
        return {
            "chat_result": result,
            "message_preview": message[:500] + "..." if len(message) > 500 else message,
        }
    except Exception as e:
        raise HTTPException(500, str(e))


# ─── Static Frontend ────────────────────────────────────────────

FRONTEND_DIR = Path(__file__).parent.parent / "frontend"

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/")
    async def serve_frontend():
        return FileResponse(str(FRONTEND_DIR / "index.html"))


# ─── Run ────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    host = os.getenv("HOST", "0.0.0.0")
    uvicorn.run("backend.main:app", host=host, port=port, reload=True)
