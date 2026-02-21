"""
Pydantic models / schemas for API request/response.
"""

from pydantic import BaseModel
from typing import Optional
from datetime import datetime


# ─── Project ────────────────────────────────────────────────────

class ProjectBase(BaseModel):
    charge_code: str
    client: str
    vertical: Optional[str] = None
    vertical2: Optional[str] = None
    function: Optional[str] = None
    campaign: Optional[str] = None
    brand: Optional[str] = None
    selling_price_model: Optional[str] = None


class ProjectSummary(ProjectBase):
    total_plan_spend: float = 0
    total_plan_funnel1: float = 0
    total_plan_funnel2: float = 0
    total_actual_spend: float = 0
    total_actual_funnel1: float = 0
    total_actual_funnel2: float = 0
    total_revenue: float = 0
    total_cost: float = 0
    total_profit: float = 0
    audit_score: Optional[float] = None
    audit_rating: Optional[str] = None
    spend_achievement: Optional[float] = None  # actual/plan %


# ─── Metrics ────────────────────────────────────────────────────

class MetricRow(BaseModel):
    charge_code: str
    date: str
    channel: str
    subchannel: str
    system_spending: float = 0
    funnel_1: float = 0
    funnel_2: float = 0
    funnel_3: float = 0


class ActualMetricRow(MetricRow):
    revenue: float = 0
    cost: float = 0
    profit: float = 0
    day: Optional[int] = None
    week: Optional[int] = None
    month: Optional[int] = None
    year: Optional[int] = None


# ─── Audit ──────────────────────────────────────────────────────

class AuditRuleResult(BaseModel):
    name: str
    description: str
    passed: bool
    score: float
    details: str = ""


class AuditResult(BaseModel):
    charge_code: str
    client: Optional[str] = None
    rules: list[AuditRuleResult] = []
    total_score: float = 0
    rating: str = ""  # "good", "average", "alert"


# ─── Sheets ─────────────────────────────────────────────────────

class SheetSyncRequest(BaseModel):
    sheet_id: str
    sheet_name: Optional[str] = None
    plan_tab: str = "KPIs"
    actual_tab: str = "Raw Data"


class SheetSyncResponse(BaseModel):
    sheet_id: str
    projects_synced: int = 0
    plan_rows: int = 0
    actual_rows: int = 0
    errors: list[str] = []
    status: str = "success"


# ─── Analysis ───────────────────────────────────────────────────

class ProjectAnalysis(BaseModel):
    charge_code: str
    client: str
    status: str  # "on_track", "at_risk", "off_track"
    spend_variance: float = 0  # % difference (actual - plan) / plan
    funnel1_variance: float = 0
    funnel2_variance: float = 0
    roi: Optional[float] = None
    recommendation: str = ""


class OverviewAnalysis(BaseModel):
    total_projects: int = 0
    on_track: int = 0
    at_risk: int = 0
    off_track: int = 0
    total_plan_spend: float = 0
    total_actual_spend: float = 0
    total_revenue: float = 0
    total_profit: float = 0
    overall_spend_achievement: float = 0
    projects: list[ProjectAnalysis] = []


# ─── Google Chat ────────────────────────────────────────────────

class ChatMessage(BaseModel):
    webhook_url: Optional[str] = None
    message_type: str = "summary"  # "summary", "alert", "recommendation"
    project_codes: list[str] = []  # empty = all projects
