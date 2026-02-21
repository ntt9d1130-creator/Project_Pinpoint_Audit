"""
MCP (Model Context Protocol) Server — 
Allows AI assistants (Claude, Cursor) to access project data and tools directly.
"""

import sys
import os
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    Resource,
    Tool,
    TextContent,
    Prompt,
    PromptMessage,
    PromptArgument,
    GetPromptResult,
)
import json

from backend.database import init_db, get_all_projects, get_project_detail, get_audit_results
from backend.audit_engine import run_audit, run_audit_all
from backend.analysis import get_overview_analysis, generate_chat_summary
from backend.sheets_connector import sync_sheet

# ─── Server Setup ───────────────────────────────────────────────

server = Server("pinpoint-audit")


# ─── Resources ──────────────────────────────────────────────────

@server.list_resources()
async def list_resources() -> list[Resource]:
    return [
        Resource(
            uri="pinpoint://projects",
            name="All Projects",
            description="List all projects with summary metrics (plan vs actual spend, revenue, audit scores)",
            mimeType="application/json",
        ),
        Resource(
            uri="pinpoint://audit-results",
            name="Audit Results",
            description="Latest audit results for all projects (5-point scoring system)",
            mimeType="application/json",
        ),
        Resource(
            uri="pinpoint://analysis",
            name="Analysis Overview",
            description="Plan vs Actual analysis with ROI, variance, and recommendations for all projects",
            mimeType="application/json",
        ),
    ]


@server.read_resource()
async def read_resource(uri: str) -> str:
    if uri == "pinpoint://projects":
        projects = get_all_projects()
        return json.dumps(projects, ensure_ascii=False, indent=2)
    elif uri == "pinpoint://audit-results":
        results = get_audit_results()
        return json.dumps(results, ensure_ascii=False, indent=2)
    elif uri == "pinpoint://analysis":
        analysis = get_overview_analysis()
        return json.dumps(analysis, ensure_ascii=False, indent=2)
    else:
        # Try project-specific resource
        if uri.startswith("pinpoint://projects/"):
            charge_code = uri.split("/")[-1]
            detail = get_project_detail(charge_code)
            if detail:
                return json.dumps(detail, ensure_ascii=False, indent=2)
        raise ValueError(f"Unknown resource: {uri}")


# ─── Tools ──────────────────────────────────────────────────────

@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="sync_sheets",
            description="Sync data from Google Sheets (KPIs + Raw Data) into the database. Provide sheet_id to sync.",
            inputSchema={
                "type": "object",
                "properties": {
                    "sheet_id": {
                        "type": "string",
                        "description": "Google Sheet ID (from the URL)",
                    },
                },
                "required": ["sheet_id"],
            },
        ),
        Tool(
            name="run_audit",
            description="Run quality audit on a specific project or all projects. Returns 5-rule scoring (0-5 points).",
            inputSchema={
                "type": "object",
                "properties": {
                    "charge_code": {
                        "type": "string",
                        "description": "Charge code of the project to audit. Leave empty to audit all.",
                    },
                },
            },
        ),
        Tool(
            name="get_project_detail",
            description="Get detailed Plan vs Actual breakdown for a specific project by charge code.",
            inputSchema={
                "type": "object",
                "properties": {
                    "charge_code": {
                        "type": "string",
                        "description": "Charge code of the project",
                    },
                },
                "required": ["charge_code"],
            },
        ),
        Tool(
            name="generate_report",
            description="Generate a summary report suitable for Google Chat. Optional: filter by project codes.",
            inputSchema={
                "type": "object",
                "properties": {
                    "project_codes": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of charge codes to include (empty = all)",
                    },
                },
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name == "sync_sheets":
        sheet_id = arguments.get("sheet_id", "")
        result = await sync_sheet(sheet_id)
        return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False, indent=2))]

    elif name == "run_audit":
        charge_code = arguments.get("charge_code")
        if charge_code:
            result = run_audit(charge_code)
        else:
            result = run_audit_all()
        return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False, indent=2))]

    elif name == "get_project_detail":
        charge_code = arguments["charge_code"]
        detail = get_project_detail(charge_code)
        if not detail:
            return [TextContent(type="text", text=f"Project {charge_code} not found")]
        return [TextContent(type="text", text=json.dumps(detail, ensure_ascii=False, indent=2))]

    elif name == "generate_report":
        codes = arguments.get("project_codes", [])
        report = generate_chat_summary(codes or None)
        return [TextContent(type="text", text=report)]

    else:
        raise ValueError(f"Unknown tool: {name}")


# ─── Prompts ────────────────────────────────────────────────────

@server.list_prompts()
async def list_prompts() -> list[Prompt]:
    return [
        Prompt(
            name="analyze_project",
            description="Phân tích chi tiết một dự án: Plan vs Actual, ROI, recommendations",
            arguments=[
                PromptArgument(
                    name="charge_code",
                    description="Charge code của dự án cần phân tích",
                    required=True,
                ),
            ],
        ),
        Prompt(
            name="portfolio_review",
            description="Review toàn bộ portfolio: tổng quan projects, audit scores, top/bottom performers",
            arguments=[],
        ),
    ]


@server.get_prompt()
async def get_prompt(name: str, arguments: dict = None) -> GetPromptResult:
    if name == "analyze_project":
        charge_code = arguments.get("charge_code", "")
        detail = get_project_detail(charge_code)
        if not detail:
            return GetPromptResult(
                messages=[
                    PromptMessage(
                        role="user",
                        content=TextContent(type="text", text=f"Project {charge_code} not found in the database."),
                    )
                ]
            )

        return GetPromptResult(
            messages=[
                PromptMessage(
                    role="user",
                    content=TextContent(
                        type="text",
                        text=f"""Hãy phân tích chi tiết dự án {charge_code} dựa trên dữ liệu sau:

{json.dumps(detail, ensure_ascii=False, indent=2)}

Vui lòng cho biết:
1. Tình trạng Plan vs Actual (spend, impressions, sessions)
2. ROI và hiệu quả tổng thể
3. Các channel nào hoạt động tốt/kém
4. Khuyến nghị cụ thể để cải thiện""",
                    ),
                ),
            ]
        )

    elif name == "portfolio_review":
        analysis = get_overview_analysis()
        return GetPromptResult(
            messages=[
                PromptMessage(
                    role="user",
                    content=TextContent(
                        type="text",
                        text=f"""Hãy review toàn bộ portfolio dựa trên dữ liệu sau:

{json.dumps(analysis, ensure_ascii=False, indent=2)}

Vui lòng cho biết:
1. Tổng quan sức khỏe portfolio
2. Top 5 dự án tốt nhất và tệ nhất
3. Xu hướng spend vs plan
4. Khuyến nghị chiến lược""",
                    ),
                ),
            ]
        )

    raise ValueError(f"Unknown prompt: {name}")


# ─── Run ────────────────────────────────────────────────────────

async def main():
    init_db()
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream)


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
