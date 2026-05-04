"""
Alpha-Beta decomposition and risk analysis for investment-team agent.
Pure computation, no API dependencies. All functions take JSON and return JSON.

Usage:
  python3 workspaces/_shared/scripts/alpha_beta_decomposition.py alpha_beta \\
    --current <price> --entry <price> --benchmark_return <pct> --sector_return <pct>
  python3 workspaces/_shared/scripts/alpha_beta_decomposition.py purity \\
    --ai_revenue <amount> --total_revenue <amount>
  python3 workspaces/_shared/scripts/alpha_beta_decomposition.py dilution \\
    --net_margin <pct> --debt_ratio <pct> --inventory_turnover <days> \\
    --operating_cf <amount> --market_cap <amount> --last_placement_pct <pct>
  python3 workspaces/_shared/scripts/alpha_beta_decomposition.py tech_discount \\
    --tech_generation <str> --replacement_months <num> --holding_months <num>
  python3 workspaces/_shared/scripts/alpha_beta_decomposition.py path_matrix \\
    --paths_json '<json_array>'
"""
import json
import sys
import math


# ---------------------------------------------------------------------------
# Alpha-Beta Decomposition
# ---------------------------------------------------------------------------

def calc_alpha_beta(current_price, entry_price, benchmark_return, sector_return):
    """
    Decompose expected return into Alpha (stock-specific) vs Beta (market/systemic).

    Alpha = total_expected_return - (market_beta * benchmark_return + sector_beta * sector_return)

    Returns dict with:
      - stock_return: raw return from entry to current
      - market_beta: sensitivity to broad market
      - sector_beta: sensitivity to sector
      - alpha: stock-specific excess return (can be negative)
      - beta_contribution: return attributable to market + sector
      - interpretation: qualitative interpretation
    """
    if entry_price <= 0:
        return {"error": "entry_price must be > 0"}

    stock_return = ((current_price - entry_price) / entry_price) * 100

    # Default beta estimates (can be overridden by user input):
    # market beta ~1.0 (broad market), sector beta ~1.2 (tech/AI higher sensitivity)
    market_beta = 1.0
    sector_beta = 1.2

    beta_contribution = market_beta * benchmark_return + sector_beta * sector_return
    alpha = stock_return - beta_contribution

    # Interpretation
    if alpha > 5:
        interp = "显著正向Alpha: 个股跑赢市场+板块的幅度超过5pp, 存在未被定价的个股特异优势"
    elif alpha > 1:
        interp = "轻微正向Alpha: 个股小幅跑赢基准, 但幅度有限, 可能是噪音"
    elif alpha > -1:
        interp = "Alpha中性: 个股表现与市场和板块预期一致, 无超额收益"
    elif alpha > -5:
        interp = "轻微负向Alpha: 个股小幅跑输基准, 需要检查是否存在结构性问题"
    else:
        interp = "显著负向Alpha: 个股大幅跑输市场+板块, 选股逻辑可能存在问题"

    return {
        "stock_return_pct": round(stock_return, 2),
        "benchmark_return_pct": benchmark_return,
        "sector_return_pct": sector_return,
        "market_beta": market_beta,
        "sector_beta": sector_beta,
        "beta_contribution_pct": round(beta_contribution, 2),
        "alpha_pct": round(alpha, 2),
        "interpretation": interp,
    }


# ---------------------------------------------------------------------------
# Purity Filter (>15% AI-innovation revenue threshold for Davis Double)
# ---------------------------------------------------------------------------

def purity_filter(ai_revenue, total_revenue):
    """
    Calculate AI-innovation revenue as % of total revenue.
    Thresholds from quant3_2 Risk Agent:
      < 5%  → 价值陷阱 (value trap)
      5-15% → 有限弹性 (limited elasticity)
      > 15% → 戴维斯双击潜力 (Davis Double potential)

    Returns dict with ratio, classification, and eligibility.
    """
    if total_revenue <= 0:
        return {"error": "total_revenue must be > 0"}

    ratio = (ai_revenue / total_revenue) * 100

    if ratio < 5:
        classification = "价值陷阱"
        eligible = False
        detail = "AI增量利润/总营收 < 5%, Alpha被传统主业Beta完全吞噬"
    elif ratio <= 15:
        classification = "有限弹性"
        eligible = False
        detail = "AI增量占比5-15%, 有一定弹性但不足以驱动戴维斯双击. "
        detail += "传统主业(汽车/消费电子等)的周期性拖累需进一步评估"
    else:
        classification = "戴维斯双击潜力"
        eligible = True
        detail = "AI增量利润/总营收 > 15%, 市值有望因盈利增长+估值扩张双轮驱动"

    return {
        "ai_revenue": ai_revenue,
        "total_revenue": total_revenue,
        "purity_pct": round(ratio, 2),
        "classification": classification,
        "eligible_for_davis_double": eligible,
        "detail": detail,
    }


# ---------------------------------------------------------------------------
# Dilution Risk (5-dimension scoring)
# ---------------------------------------------------------------------------

def check_dilution_risk(
    net_margin,
    debt_ratio,
    inventory_turnover,
    operating_cf,
    market_cap,
    last_placement_pct=0,
):
    """
    Score dilution risk across 5 dimensions (from quant3_2 Risk Agent Dimension 3).

    Dimensions:
      1. 净利率 (Net Margin)        — < 3% → 微利企业, Capex Trap风险
      2. 资产负债率 (Debt Ratio)     — > 50% → 杠杆空间收窄
      3. 存货周转天数 (Inventory Turnover) — > 180天 → 产能爬坡→库存积压信号
      4. 经营性现金流 (Operating CF)  — 负值 → 内生造血能力不足
      5. 定增/配售历史 (Placement)    — 存在大额定增 → "抽血"前科

    Returns overall risk level and per-dimension scores.
    """
    risk_flags = []
    risk_score = 0  # 0-100, higher = more risk

    results = {}

    # Dimension 1: Net Margin
    if net_margin < 0:
        results["净利率"] = {"value": net_margin, "status": "RED", "detail": "亏损企业, 内生现金流为负"}
        risk_flags.append("亏损企业")
        risk_score += 25
    elif net_margin < 3:
        results["净利率"] = {"value": net_margin, "status": "YELLOW", "detail": "微利企业(<3%), 接大单时面临Capex Trap"}
        risk_flags.append("微利Capex Trap")
        risk_score += 15
    else:
        results["净利率"] = {"value": net_margin, "status": "GREEN", "detail": "利润率健康"}

    # Dimension 2: Debt Ratio
    if debt_ratio > 70:
        results["资产负债率"] = {"value": debt_ratio, "status": "RED", "detail": "超高杠杆(>70%), 财务脆弱"}
        risk_flags.append("超高杠杆")
        risk_score += 25
    elif debt_ratio > 50:
        results["资产负债率"] = {"value": debt_ratio, "status": "YELLOW", "detail": "负债率>50%, 杠杆空间收窄"}
        risk_flags.append("杠杆空间收窄")
        risk_score += 10
    else:
        results["资产负债率"] = {"value": debt_ratio, "status": "GREEN", "detail": "杠杆水平可控"}

    # Dimension 3: Inventory Turnover
    if inventory_turnover > 360:
        results["存货周转天数"] = {"value": inventory_turnover, "status": "RED", "detail": "极度异常(>360天), 大量滞销或虚假库存"}
        risk_flags.append("存货异常")
        risk_score += 25
    elif inventory_turnover > 180:
        results["存货周转天数"] = {"value": inventory_turnover, "status": "YELLOW", "detail": "偏高(>180天), 产能爬坡→库存积压先行信号"}
        risk_flags.append("库存积压风险")
        risk_score += 12
    else:
        results["存货周转天数"] = {"value": inventory_turnover, "status": "GREEN", "detail": "周转正常"}

    # Dimension 4: Operating Cash Flow
    if operating_cf < 0:
        results["经营性现金流"] = {"value": operating_cf, "status": "RED", "detail": "负现金流, 内生造血能力不足"}
        risk_flags.append("经营现金流为负")
        risk_score += 20
    else:
        results["经营性现金流"] = {"value": operating_cf, "status": "GREEN", "detail": "现金流向好"}

    # Dimension 5: Placement History
    if last_placement_pct > 15:
        results["定增/配售历史"] = {"value": f"{last_placement_pct}%", "status": "RED", "detail": "大额定增(>市值15%), 抽血前科"}
        risk_flags.append("大额定增抽血")
        risk_score += 15
    elif last_placement_pct > 5:
        results["定增/配售历史"] = {"value": f"{last_placement_pct}%", "status": "YELLOW", "detail": "存在定增记录, 需关注募投进度"}
        risk_flags.append("定增记录")
        risk_score += 5
    else:
        results["定增/配售历史"] = {"value": f"{last_placement_pct}%", "status": "GREEN", "detail": "无大额抽血记录"}

    # Overall risk level
    if risk_score >= 50:
        risk_level = "HIGH"
    elif risk_score >= 25:
        risk_level = "MEDIUM"
    else:
        risk_level = "LOW"

    return {
        "overall_risk_level": risk_level,
        "risk_score": risk_score,
        "risk_flags": risk_flags,
        "dimensions": results,
    }


# ---------------------------------------------------------------------------
# Tech Discount (next-gen obsolescence risk)
# ---------------------------------------------------------------------------

def tech_discount_estimate(tech_generation, replacement_months, holding_months):
    """
    Estimate risk that next-gen technology will obsolete current position.

    If replacement_months < holding_months:
      Current technology will likely be replaced before position matures →
      apply tech discount to valuation.

    Returns discount factor and safety window analysis.
    """
    if replacement_months <= 0:
        return {"error": "replacement_months must be > 0"}

    if holding_months <= 0:
        return {"error": "holding_months must be > 0"}

    safety_window = replacement_months - holding_months
    discount_factor = max(0, 1 - (holding_months / max(replacement_months, 1)))

    if safety_window > 12:
        risk = "LOW"
        detail = f"安全窗口充足(>{safety_window:.0f}个月), 无需技术折现"
    elif safety_window > 6:
        risk = "MEDIUM"
        detail = f"安全窗口适中({safety_window:.0f}个月), 建议设技术代差止盈"
    elif safety_window > 0:
        risk = "HIGH"
        detail = f"安全窗口紧张({safety_window:.0f}个月), 必须设技术代差止盈, 替代技术良率达标即无条件清仓"
    else:
        risk = "CRITICAL"
        detail = f"持有期({holding_months}月)超过技术寿命({replacement_months}月), "
        detail += "当前标的将在持有期内被淘汰. 建议: 不参与."

    return {
        "tech_generation": tech_generation,
        "replacement_months": replacement_months,
        "holding_months": holding_months,
        "safety_window_months": round(safety_window, 1),
        "discount_factor": round(discount_factor, 2),
        "risk_level": risk,
        "detail": detail,
    }


# ---------------------------------------------------------------------------
# Path Matrix Builder
# ---------------------------------------------------------------------------

def build_path_matrix(paths):
    """
    Format and validate a path matrix from strategy phase data.

    Each path is a dict with:
      - name: path description (max 50 chars)
      - return_level: "低"/"中"/"中高"/"高"/"极高"
      - time_months: expected months to payoff
      - failure_prob: estimated failure probability (0-1)
      - prerequisites: list of conditions that must be met

    Max 5 paths. Returns formatted matrix + recommended path.
    """
    if not paths or len(paths) == 0:
        return {"error": "at least 1 path required"}

    if len(paths) > 5:
        return {"error": f"max 5 paths, got {len(paths)}"}

    # Score each path for ranking
    def score_path(p):
        return_level_map = {"低": 1, "中": 2, "中高": 3, "高": 4, "极高": 5}
        r_score = return_level_map.get(p.get("return_level", "低"), 1)
        t = max(p.get("time_months", 36), 1)
        f = 1 - min(max(p.get("failure_prob", 0.5), 0.05), 0.95)
        # Score = return / (time * failure_prob adjusted)
        return (r_score * f) / math.sqrt(t)

    scored = [(score_path(p), i, p) for i, p in enumerate(paths)]
    scored.sort(key=lambda x: x[0], reverse=True)

    formatted = []
    for s, i, p in scored:
        formatted.append({
            "rank_score": round(s, 3),
            "name": p.get("name", f"路径{i+1}"),
            "return_level": p.get("return_level", "中"),
            "time_months": p.get("time_months", 12),
            "failure_prob": p.get("failure_prob", 0.5),
            "prerequisites": p.get("prerequisites", []),
        })

    recommended = formatted[0]

    return {
        "paths": formatted,
        "recommended_path": {
            "name": recommended["name"],
            "reason": f"综合得分最高({recommended['rank_score']:.3f}): "
                      f"回报={recommended['return_level']}, "
                      f"时间={recommended['time_months']}月, "
                      f"失效概率={recommended['failure_prob']:.0%}",
        },
        "total_paths": len(paths),
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: alpha_beta_decomposition.py <command> [options]")
        print("Commands: alpha_beta, purity, dilution, tech_discount, path_matrix")
        sys.exit(1)

    cmd = sys.argv[1]
    args = sys.argv[2:]

    def get_arg(name, convert=float):
        for i, a in enumerate(args):
            if a == name and i + 1 < len(args):
                return convert(args[i + 1])
        return None

    if cmd == "alpha_beta":
        current = get_arg("--current") or 0
        entry = get_arg("--entry") or 1
        benchmark = get_arg("--benchmark_return") or 0
        sector = get_arg("--sector_return") or 0
        result = calc_alpha_beta(current, entry, benchmark, sector)
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif cmd == "purity":
        ai = get_arg("--ai_revenue") or 0
        total = get_arg("--total_revenue") or 1
        result = purity_filter(ai, total)
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif cmd == "dilution":
        nm = get_arg("--net_margin") or 0
        dr = get_arg("--debt_ratio") or 0
        it = get_arg("--inventory_turnover") or 0
        ocf = get_arg("--operating_cf") or 0
        mc = get_arg("--market_cap") or 1
        lp = get_arg("--last_placement_pct") or 0
        result = check_dilution_risk(nm, dr, it, ocf, mc, lp)
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif cmd == "tech_discount":
        gen = sys.argv[sys.argv.index("--tech_generation") + 1] if "--tech_generation" in sys.argv else "unknown"
        rep = get_arg("--replacement_months") or 24
        hold = get_arg("--holding_months") or 12
        result = tech_discount_estimate(gen, rep, hold)
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif cmd == "path_matrix":
        paths_idx = None
        for i, a in enumerate(args):
            if a == "--paths_json":
                paths_idx = i + 1
                break
        if paths_idx:
            paths = json.loads(args[paths_idx])
            result = build_path_matrix(paths)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(json.dumps({"error": "--paths_json required"}, ensure_ascii=False))

    else:
        print(f"Unknown command: {cmd}")
        sys.exit(1)
