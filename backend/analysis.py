"""
Analysis Engine — Plan vs Actual variance, ROI, project classification.
Generates recommendations for each project.
"""

from backend.database import get_db, get_all_projects


def get_overview_analysis() -> dict:
    """
    Generate overview analysis across all projects.
    Returns summary stats + per-project analysis.
    """
    projects = get_all_projects()

    total_plan_spend = 0
    total_actual_spend = 0
    total_revenue = 0
    total_profit = 0
    on_track = 0
    at_risk = 0
    off_track = 0
    project_analyses = []

    for p in projects:
        plan_spend = p.get("total_plan_spend", 0) or 0
        actual_spend = p.get("total_actual_spend", 0) or 0
        revenue = p.get("total_revenue", 0) or 0
        profit = p.get("total_profit", 0) or 0

        total_plan_spend += plan_spend
        total_actual_spend += actual_spend
        total_revenue += revenue
        total_profit += profit

        # Calculate variances
        spend_var = _calc_variance(actual_spend, plan_spend)
        f1_var = _calc_variance(
            p.get("total_actual_funnel1", 0) or 0,
            p.get("total_plan_funnel1", 0) or 0,
        )
        f2_var = _calc_variance(
            p.get("total_actual_funnel2", 0) or 0,
            p.get("total_plan_funnel2", 0) or 0,
        )

        # ROI
        roi = None
        if actual_spend > 0:
            roi = round((revenue - actual_spend) / actual_spend * 100, 1)

        # Status classification
        status = _classify_project(spend_var, f1_var, roi)

        if status == "on_track":
            on_track += 1
        elif status == "at_risk":
            at_risk += 1
        else:
            off_track += 1

        # Generate recommendation
        recommendation = _generate_recommendation(
            p.get("client", p["charge_code"]),
            spend_var, f1_var, f2_var, roi, status,
            actual_spend, plan_spend, revenue,
        )

        project_analyses.append({
            "charge_code": p["charge_code"],
            "client": p.get("client", ""),
            "status": status,
            "spend_variance": round(spend_var, 1),
            "funnel1_variance": round(f1_var, 1),
            "funnel2_variance": round(f2_var, 1),
            "roi": roi,
            "plan_spend": plan_spend,
            "actual_spend": actual_spend,
            "revenue": revenue,
            "profit": profit,
            "audit_score": p.get("audit_score"),
            "audit_rating": p.get("audit_rating"),
            "recommendation": recommendation,
        })

    # Sort by status priority (off_track first)
    status_order = {"off_track": 0, "at_risk": 1, "on_track": 2}
    project_analyses.sort(key=lambda x: status_order.get(x["status"], 3))

    overall_spend_ach = round(total_actual_spend / total_plan_spend * 100, 1) if total_plan_spend > 0 else 0

    return {
        "total_projects": len(projects),
        "on_track": on_track,
        "at_risk": at_risk,
        "off_track": off_track,
        "total_plan_spend": total_plan_spend,
        "total_actual_spend": total_actual_spend,
        "total_revenue": total_revenue,
        "total_profit": total_profit,
        "overall_spend_achievement": overall_spend_ach,
        "projects": project_analyses,
    }


def _calc_variance(actual: float, plan: float) -> float:
    """Calculate percentage variance: (actual - plan) / plan * 100"""
    if plan == 0:
        if actual == 0:
            return 0.0
        return 100.0  # Over by 100% if no plan but has actual
    return (actual - plan) / plan * 100


def _classify_project(spend_var: float, funnel1_var: float, roi: float = None) -> str:
    """
    Classify project status:
    - on_track: spend within ±20% of plan AND roi > 0
    - at_risk: spend within ±40% OR roi between -20% and 0
    - off_track: severe overspend or very negative ROI
    """
    # Spend check
    spend_ok = -20 <= spend_var <= 20
    spend_warning = -40 <= spend_var <= 40

    # ROI check
    roi_ok = roi is not None and roi > 0
    roi_warning = roi is not None and roi > -20

    if spend_ok and roi_ok:
        return "on_track"
    elif spend_warning and (roi_warning or roi is None):
        return "at_risk"
    else:
        return "off_track"


def _generate_recommendation(
    client: str,
    spend_var: float, f1_var: float, f2_var: float,
    roi: float, status: str,
    actual_spend: float, plan_spend: float, revenue: float,
) -> str:
    """Generate a human-readable recommendation for a project."""
    parts = []

    if status == "on_track":
        parts.append(f"✅ {client}: Dự án đang chạy tốt.")
        if roi and roi > 50:
            parts.append(f"ROI xuất sắc ({roi}%). Xem xét tăng budget.")
    elif status == "at_risk":
        parts.append(f"⚠️ {client}: Cần theo dõi sát.")
        if spend_var > 20:
            parts.append(f"Chi tiêu vượt plan {spend_var:.0f}%.")
        elif spend_var < -20:
            parts.append(f"Chi tiêu thấp hơn plan {abs(spend_var):.0f}%. Tăng tốc delivery.")
        if roi is not None and roi < 0:
            parts.append(f"ROI âm ({roi}%). Review chiến lược.")
    else:
        parts.append(f"🔴 {client}: CẦN CAN THIỆP NGAY.")
        if spend_var > 40:
            parts.append(f"Chi tiêu VƯỢT plan {spend_var:.0f}%! Kiểm soát budget.")
        if roi is not None and roi < -20:
            parts.append(f"ROI rất thấp ({roi}%). Dừng hoặc điều chỉnh campaign.")
        if actual_spend > 0 and revenue == 0:
            parts.append("Đã chi nhưng chưa có revenue. Kiểm tra tracking.")

    if f1_var < -30:
        parts.append(f"Impressions thấp hơn plan {abs(f1_var):.0f}%.")
    if f2_var < -30:
        parts.append(f"Sessions thấp hơn plan {abs(f2_var):.0f}%.")

    return " ".join(parts)


def generate_chat_summary(project_codes: list = None) -> str:
    """
    Generate a formatted summary for Google Chat.
    """
    analysis = get_overview_analysis()

    lines = [
        "📊 *PROJECT PINPOINT AUDIT — Daily Report*",
        "",
        f"📁 Tổng: *{analysis['total_projects']}* dự án",
        f"✅ On Track: *{analysis['on_track']}* | ⚠️ At Risk: *{analysis['at_risk']}* | 🔴 Off Track: *{analysis['off_track']}*",
        "",
        f"💰 Tổng Spend: *{_fmt_number(analysis['total_actual_spend'])}* / Plan: *{_fmt_number(analysis['total_plan_spend'])}*",
        f"📈 Achievement: *{analysis['overall_spend_achievement']}%*",
        f"💵 Revenue: *{_fmt_number(analysis['total_revenue'])}*",
        "",
    ]

    # Filter projects if specific codes requested
    projects = analysis["projects"]
    if project_codes:
        projects = [p for p in projects if p["charge_code"] in project_codes]

    # Show top alerts
    alerts = [p for p in projects if p["status"] in ("off_track", "at_risk")]
    if alerts:
        lines.append("🚨 *Dự án cần chú ý:*")
        for p in alerts[:10]:  # Max 10
            status_icon = "🔴" if p["status"] == "off_track" else "⚠️"
            lines.append(f"{status_icon} `{p['charge_code']}` — {p['client']}: {p['recommendation']}")
        lines.append("")

    # Top performers
    top = [p for p in projects if p["status"] == "on_track" and (p.get("roi") or 0) > 0]
    top.sort(key=lambda x: x.get("roi", 0), reverse=True)
    if top[:5]:
        lines.append("🏆 *Top Performers:*")
        for p in top[:5]:
            lines.append(f"✅ `{p['charge_code']}` — {p['client']}: ROI {p['roi']}%")

    return "\n".join(lines)


def _fmt_number(n: float) -> str:
    """Format number with comma separators."""
    if abs(n) >= 1_000_000_000:
        return f"{n/1_000_000_000:.1f}B"
    elif abs(n) >= 1_000_000:
        return f"{n/1_000_000:.1f}M"
    elif abs(n) >= 1_000:
        return f"{n/1_000:.1f}K"
    return f"{n:.0f}"
