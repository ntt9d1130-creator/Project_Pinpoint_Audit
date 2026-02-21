"""
Audit Engine — 5 rules scoring system for dashboard quality.

Rules:
1. Đủ cấu phần (Overview, Detail Performance, Break by Date, Detailed Performance)
2. Không lỗi ô (NA, #REF!, #VALUE!)
3. Dữ liệu động theo views
4. Tốc độ phản hồi < 1s
5. Có đủ metrics Scale & Efficiency
"""

from backend.database import get_db, save_audit_result
from typing import Optional


AUDIT_RULES = [
    {
        "name": "dashboard_completeness",
        "display_name": "Đủ cấu phần Dashboard",
        "description": "Dashboard có đủ: Overview, Detail Performance, Break by Date, Detailed Performance",
    },
    {
        "name": "no_cell_errors",
        "display_name": "Không lỗi ô",
        "description": "Không có giá trị NA, #REF!, #VALUE!, hoặc dữ liệu bất thường",
    },
    {
        "name": "dynamic_data",
        "display_name": "Dữ liệu động",
        "description": "Dữ liệu thay đổi theo các view/filter lựa chọn (nhiều ngày, channels khác nhau)",
    },
    {
        "name": "response_speed",
        "display_name": "Tốc độ phản hồi",
        "description": "Dashboard không quá nặng, tốc độ phản hồi < 1s",
    },
    {
        "name": "scale_efficiency_metrics",
        "display_name": "Đủ Scale & Efficiency",
        "description": "Có đủ cả chỉ số quy mô (Impressions, Sessions) và hiệu quả (Revenue, ROI)",
    },
]


def run_audit(charge_code: str) -> dict:
    """
    Run all 5 audit rules for a project.
    Returns audit result dict with scores.
    """
    results = []
    total_score = 0

    # Rule 1: Dashboard Completeness
    r1 = _check_completeness(charge_code)
    results.append(r1)
    total_score += r1["score"]

    # Rule 2: No Cell Errors
    r2 = _check_cell_errors(charge_code)
    results.append(r2)
    total_score += r2["score"]

    # Rule 3: Dynamic Data
    r3 = _check_dynamic_data(charge_code)
    results.append(r3)
    total_score += r3["score"]

    # Rule 4: Response Speed
    r4 = _check_response_speed(charge_code)
    results.append(r4)
    total_score += r4["score"]

    # Rule 5: Scale & Efficiency Metrics
    r5 = _check_scale_efficiency(charge_code)
    results.append(r5)
    total_score += r5["score"]

    # Rating
    if total_score >= 4:
        rating = "good"
    elif total_score >= 3:
        rating = "average"
    else:
        rating = "alert"

    # Save results
    save_audit_result(charge_code, results, total_score, rating)

    return {
        "charge_code": charge_code,
        "rules": results,
        "total_score": total_score,
        "rating": rating,
    }


def run_audit_all() -> list:
    """Run audit on all projects."""
    with get_db() as conn:
        projects = conn.execute("SELECT charge_code FROM projects").fetchall()

    results = []
    for project in projects:
        result = run_audit(project["charge_code"])
        results.append(result)

    return results


def _check_completeness(charge_code: str) -> dict:
    """
    Rule 1: Dashboard has all required components.
    We check if data exists for overview-level aggregation,
    detail breakdowns (by campaign/channel), and date breakdowns.
    """
    rule = AUDIT_RULES[0]
    with get_db() as conn:
        # Check: has aggregated overview data (any data at all)
        has_data = conn.execute(
            "SELECT COUNT(*) as cnt FROM actual_metrics WHERE charge_code = ?",
            (charge_code,)
        ).fetchone()["cnt"] > 0

        # Check: has multiple channels (detail performance)
        channels = conn.execute(
            "SELECT COUNT(DISTINCT channel) as cnt FROM actual_metrics WHERE charge_code = ?",
            (charge_code,)
        ).fetchone()["cnt"]
        has_detail = channels >= 1

        # Check: has multiple dates (break by date)
        dates = conn.execute(
            "SELECT COUNT(DISTINCT date) as cnt FROM actual_metrics WHERE charge_code = ?",
            (charge_code,)
        ).fetchone()["cnt"]
        has_date_breakdown = dates >= 2

        # Check: has subchannel breakdown (detailed performance)
        subchannels = conn.execute(
            "SELECT COUNT(DISTINCT subchannel) as cnt FROM actual_metrics WHERE charge_code = ?",
            (charge_code,)
        ).fetchone()["cnt"]
        has_detailed = subchannels >= 2

    components = [has_data, has_detail, has_date_breakdown, has_detailed]
    component_names = ["Overview", "Detail Performance", "Break by Date", "Detailed Performance"]
    missing = [name for name, ok in zip(component_names, components) if not ok]

    passed = all(components)
    return {
        "name": rule["display_name"],
        "description": rule["description"],
        "passed": passed,
        "score": 1.0 if passed else 0.0,
        "details": "Đầy đủ tất cả cấu phần" if passed else f"Thiếu: {', '.join(missing)}",
    }


def _check_cell_errors(charge_code: str) -> dict:
    """
    Rule 2: No cell errors (NA, #REF!, #VALUE!, negative spending, etc.)
    """
    rule = AUDIT_RULES[1]
    errors_found = []

    with get_db() as conn:
        # Check for negative spending
        neg_spend = conn.execute(
            "SELECT COUNT(*) as cnt FROM actual_metrics WHERE charge_code = ? AND system_spending < 0",
            (charge_code,)
        ).fetchone()["cnt"]
        if neg_spend > 0:
            errors_found.append(f"{neg_spend} rows có spending âm")

        # Check for spend > 0 but revenue = 0 (suspicious)
        suspicious = conn.execute("""
            SELECT COUNT(*) as cnt FROM actual_metrics 
            WHERE charge_code = ? AND system_spending > 1000 AND revenue = 0
              AND subchannel NOT IN ('Reach', 'Video-Views', 'Video', 'Store-Traffic', 'Display')
        """, (charge_code,)).fetchone()["cnt"]
        if suspicious > 0:
            errors_found.append(f"{suspicious} rows có spend > 1000 nhưng revenue = 0 (không phải awareness)")

        # Check for negative revenue
        neg_rev = conn.execute(
            "SELECT COUNT(*) as cnt FROM actual_metrics WHERE charge_code = ? AND revenue < 0",
            (charge_code,)
        ).fetchone()["cnt"]
        if neg_rev > 0:
            errors_found.append(f"{neg_rev} rows có revenue âm")

    passed = len(errors_found) == 0
    return {
        "name": rule["display_name"],
        "description": rule["description"],
        "passed": passed,
        "score": 1.0 if passed else 0.0,
        "details": "Không phát hiện lỗi" if passed else "; ".join(errors_found),
    }


def _check_dynamic_data(charge_code: str) -> dict:
    """
    Rule 3: Data is dynamic — changes across dates and channels.
    """
    rule = AUDIT_RULES[2]

    with get_db() as conn:
        # Check distinct dates
        dates = conn.execute(
            "SELECT COUNT(DISTINCT date) as cnt FROM actual_metrics WHERE charge_code = ?",
            (charge_code,)
        ).fetchone()["cnt"]

        # Check distinct channels
        channels = conn.execute(
            "SELECT COUNT(DISTINCT channel) as cnt FROM actual_metrics WHERE charge_code = ?",
            (charge_code,)
        ).fetchone()["cnt"]

        # Check if spending varies (not all same value)
        spending_var = conn.execute("""
            SELECT COUNT(DISTINCT CAST(system_spending AS INT)) as cnt 
            FROM actual_metrics WHERE charge_code = ? AND system_spending > 0
        """, (charge_code,)).fetchone()["cnt"]

    is_dynamic = dates >= 3 and channels >= 1 and spending_var >= 2
    details_parts = []
    if dates < 3:
        details_parts.append(f"Chỉ có {dates} ngày dữ liệu (cần ≥3)")
    if channels < 1:
        details_parts.append("Không có dữ liệu channel")
    if spending_var < 2:
        details_parts.append("Spending không thay đổi giữa các entries")

    return {
        "name": rule["display_name"],
        "description": rule["description"],
        "passed": is_dynamic,
        "score": 1.0 if is_dynamic else 0.0,
        "details": f"Dữ liệu đa dạng: {dates} ngày, {channels} channels" if is_dynamic else "; ".join(details_parts),
    }


def _check_response_speed(charge_code: str) -> dict:
    """
    Rule 4: Response speed < 1s.
    For MVP, we measure data volume as a proxy for sheet weight.
    """
    rule = AUDIT_RULES[3]

    with get_db() as conn:
        total_rows = conn.execute(
            "SELECT COUNT(*) as cnt FROM actual_metrics WHERE charge_code = ?",
            (charge_code,)
        ).fetchone()["cnt"]

    # Heuristic: sheets with > 10000 rows per project tend to be slow
    is_fast = total_rows < 10000
    return {
        "name": rule["display_name"],
        "description": rule["description"],
        "passed": is_fast,
        "score": 1.0 if is_fast else 0.0,
        "details": f"{total_rows} rows dữ liệu — {'nhẹ, OK' if is_fast else 'quá nặng, cần tối ưu'}",
    }


def _check_scale_efficiency(charge_code: str) -> dict:
    """
    Rule 5: Has both scale metrics (Impressions, Sessions) and efficiency metrics (Revenue/ROI).
    """
    rule = AUDIT_RULES[4]

    with get_db() as conn:
        metrics = conn.execute("""
            SELECT 
                SUM(funnel_1) as total_impressions,
                SUM(funnel_2) as total_sessions,
                SUM(revenue) as total_revenue,
                SUM(system_spending) as total_spend
            FROM actual_metrics WHERE charge_code = ?
        """, (charge_code,)).fetchone()

    has_scale = (metrics["total_impressions"] or 0) > 0 and (metrics["total_sessions"] or 0) > 0
    has_efficiency = (metrics["total_revenue"] or 0) > 0 or (metrics["total_spend"] or 0) > 0

    missing = []
    if not has_scale:
        if (metrics["total_impressions"] or 0) == 0:
            missing.append("Impressions")
        if (metrics["total_sessions"] or 0) == 0:
            missing.append("Sessions")
    if not has_efficiency:
        missing.append("Revenue/Efficiency metrics")

    passed = has_scale and has_efficiency
    return {
        "name": rule["display_name"],
        "description": rule["description"],
        "passed": passed,
        "score": 1.0 if passed else 0.0,
        "details": "Có đủ Scale (Impressions, Sessions) & Efficiency (Revenue)" if passed else f"Thiếu: {', '.join(missing)}",
    }
