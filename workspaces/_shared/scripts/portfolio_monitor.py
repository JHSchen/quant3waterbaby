"""
Portfolio state management for investment-team agent V2.0.
Persists execution protocols, builds aggregate views, computes correlation,
applies 5-factor scoring with decision bands, reads YAML audit framework.

All commands read/write to workspaces/investment-team/portfolio/

Usage:
  python3 workspaces/_shared/scripts/portfolio_monitor.py save \\
    --ticker <TICKER> --json '<protocol_json>'
  python3 workspaces/_shared/scripts/portfolio_monitor.py load --ticker <TICKER>
  python3 workspaces/_shared/scripts/portfolio_monitor.py list
  python3 workspaces/_shared/scripts/portfolio_monitor.py build_snapshot
  python3 workspaces/_shared/scripts/portfolio_monitor.py build_tp_matrix
  python3 workspaces/_shared/scripts/portfolio_monitor.py logical_overlap \\
    --new_ticker <TICKER> --themes '<theme1,theme2,...>'
  python3 workspaces/_shared/scripts/portfolio_monitor.py five_factor \\
    --logic_purity <N> --catalyst_certainty <N> --valuation_buffer <N> \\
    --liquidity <N> --bear_case_strength <N>
  python3 workspaces/_shared/scripts/portfolio_monitor.py correlation \\
    --tickers '<TICKER1,TICKER2,...>' [--days 60]
  python3 workspaces/_shared/scripts/portfolio_monitor.py read_yaml --key <dot.path>
"""
import json
import os
import sys
import math
from datetime import datetime
import numpy as np
import pandas as pd


PORTFOLIO_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "investment-team", "portfolio"
)
PROTOCOLS_DIR = os.path.join(PORTFOLIO_DIR, "protocols")
MONITOR_FILE = os.path.join(PORTFOLIO_DIR, "active_portfolio_monitor.json")
TP_MATRIX_FILE = os.path.join(PORTFOLIO_DIR, "take_profit_execution_matrix.json")


def _ensure_dirs():
    os.makedirs(PROTOCOLS_DIR, exist_ok=True)


def _protocol_path(ticker):
    ticker = ticker.strip().upper().replace(".", "_")
    return os.path.join(PROTOCOLS_DIR, f"{ticker}_protocol.json")


# ---------------------------------------------------------------------------
# Save Protocol
# ---------------------------------------------------------------------------

def save_protocol(ticker, protocol_data):
    """Persist a protocol JSON file for a given ticker."""
    _ensure_dirs()
    filepath = _protocol_path(ticker)
    protocol_data.setdefault("ticker", ticker)
    protocol_data.setdefault("updated_at", datetime.now().isoformat())
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(protocol_data, f, ensure_ascii=False, indent=2)
    return {"status": "saved", "ticker": ticker, "filepath": filepath}


# ---------------------------------------------------------------------------
# Load Protocol
# ---------------------------------------------------------------------------

def load_protocol(ticker):
    """Load a protocol JSON file for a given ticker."""
    filepath = _protocol_path(ticker)
    if not os.path.exists(filepath):
        return {"status": "not_found", "ticker": ticker, "filepath": filepath}
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    return {"status": "found", "ticker": ticker, "protocol": data}


# ---------------------------------------------------------------------------
# List Protocols
# ---------------------------------------------------------------------------

def list_protocols():
    """List all saved protocol files."""
    _ensure_dirs()
    protocols = []
    if os.path.exists(PROTOCOLS_DIR):
        for fname in sorted(os.listdir(PROTOCOLS_DIR)):
            if fname.endswith("_protocol.json"):
                ticker = fname.replace("_protocol.json", "")
                filepath = os.path.join(PROTOCOLS_DIR, fname)
                with open(filepath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                protocols.append({
                    "ticker": ticker,
                    "updated_at": data.get("updated_at", "unknown"),
                    "has_entry_plan": "entry" in str(data).lower(),
                })
    return {"count": len(protocols), "protocols": protocols}


# ---------------------------------------------------------------------------
# Build Portfolio Snapshot
# ---------------------------------------------------------------------------

def build_snapshot():
    """Aggregate all protocols into an active portfolio monitor JSON."""
    _ensure_dirs()
    snapshot = {
        "generated_at": datetime.now().isoformat(),
        "positions": [],
        "summary": {
            "total_positions": 0,
            "total_target_allocation_pct": 0,
            "markets": {},
        },
    }

    if not os.path.exists(PROTOCOLS_DIR):
        return snapshot

    for fname in sorted(os.listdir(PROTOCOLS_DIR)):
        if not fname.endswith("_protocol.json"):
            continue
        filepath = os.path.join(PROTOCOLS_DIR, fname)
        with open(filepath, "r", encoding="utf-8") as f:
            protocol = json.load(f)

        ticker = protocol.get("ticker", fname.replace("_protocol.json", ""))
        position = {
            "ticker": ticker,
            "updated_at": protocol.get("updated_at", "unknown"),
            "target_allocation_pct": protocol.get("target_allocation_pct", 0),
            "entry_zones": protocol.get("entry", {}),
            "stop_loss": protocol.get("stop_loss", {}),
            "take_profit": protocol.get("take_profit", {}),
            "kill_switch": protocol.get("kill_switch", {}),
        }

        snapshot["positions"].append(position)
        snapshot["summary"]["total_positions"] += 1
        snapshot["summary"]["total_target_allocation_pct"] += position["target_allocation_pct"]

        # Market detection
        market = protocol.get("market", "unknown")
        snapshot["summary"]["markets"][market] = (
            snapshot["summary"]["markets"].get(market, 0) + 1
        )

    # Write snapshot to file
    with open(MONITOR_FILE, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, ensure_ascii=False, indent=2)

    return snapshot


# ---------------------------------------------------------------------------
# Build Take-Profit Execution Matrix
# ---------------------------------------------------------------------------

def build_tp_matrix():
    """Extract take-profit rules from all protocols into an execution matrix."""
    _ensure_dirs()
    matrix = {
        "generated_at": datetime.now().isoformat(),
        "rules": [],
    }

    if not os.path.exists(PROTOCOLS_DIR):
        return matrix

    for fname in sorted(os.listdir(PROTOCOLS_DIR)):
        if not fname.endswith("_protocol.json"):
            continue
        filepath = os.path.join(PROTOCOLS_DIR, fname)
        with open(filepath, "r", encoding="utf-8") as f:
            protocol = json.load(f)

        tp = protocol.get("take_profit", {})
        if not tp:
            continue

        ticker = protocol.get("ticker", fname.replace("_protocol.json", ""))
        rule = {
            "ticker": ticker,
            "target_allocation_pct": protocol.get("target_allocation_pct", 0),
            "fundamental_tp": tp.get("fundamental", ""),
            "sentiment_tp": tp.get("sentiment", ""),
            "tech_disruption_tp": tp.get("tech_disruption", ""),
            "trailing_stop": tp.get("trailing_stop", ""),
        }
        matrix["rules"].append(rule)

    with open(TP_MATRIX_FILE, "w", encoding="utf-8") as f:
        json.dump(matrix, f, ensure_ascii=False, indent=2)

    return matrix


# ---------------------------------------------------------------------------
# Logical Overlap Audit
# ---------------------------------------------------------------------------

# Known thematic clusters for overlap detection
THEMATIC_CLUSTERS = {
    "AI芯片": ["GPU", "ASIC", "AI加速", "算力芯片", "AI_chip", "半导体", "芯片"],
    "AI基础设施": ["数据中心", "服务器", "液冷", "光模块", "PCB", "data_center", "infra"],
    "AI软件": ["SaaS", "PaaS", "AI应用", "大模型", "LLM", "软件", "platform"],
    "新能源": ["光伏", "锂电", "储能", "电动车", "EV", "solar", "battery"],
    "消费": ["电商", "零售", "品牌", "消费升级", "白酒", "consumer"],
    "金融": ["券商", "银行", "保险", "支付", "fintech"],
    "医药": ["创新药", "CXO", "医疗器械", "biotech", "pharma"],
    "自动驾驶": ["激光雷达", "ADAS", "高精地图", "robotaxi", "autonomous"],
}


def logical_overlap(new_ticker, new_themes, existing_tickers=None):
    """
    Check if a new protocol overlaps logically with existing portfolio.

    new_themes: list of theme keywords for the new ticker
    existing_tickers: optional list of tickers to check (default: all in portfolio)

    Returns overlap analysis with risk level.
    """
    _ensure_dirs()

    # Normalize new themes
    new_themes_normalized = [t.strip().lower() for t in new_themes.split(",") if t.strip()]

    # Map themes to clusters
    def find_clusters(themes):
        clusters = set()
        for theme in themes:
            for cluster_name, keywords in THEMATIC_CLUSTERS.items():
                for kw in keywords:
                    if kw.lower() in theme.lower() or theme.lower() in kw.lower():
                        clusters.add(cluster_name)
        return clusters

    new_clusters = find_clusters(new_themes_normalized)

    # Load existing protocols and check overlaps
    overlaps = []
    if os.path.exists(PROTOCOLS_DIR):
        for fname in sorted(os.listdir(PROTOCOLS_DIR)):
            if not fname.endswith("_protocol.json"):
                continue
            existing_ticker = fname.replace("_protocol.json", "")
            if existing_tickers and existing_ticker.upper() not in [t.upper() for t in existing_tickers]:
                continue

            filepath = os.path.join(PROTOCOLS_DIR, fname)
            with open(filepath, "r", encoding="utf-8") as f:
                protocol = json.load(f)

            existing_themes = protocol.get("themes", [])
            if isinstance(existing_themes, str):
                existing_themes = [t.strip() for t in existing_themes.split(",")]
            existing_clusters = find_clusters([t.lower() for t in existing_themes])

            shared = new_clusters & existing_clusters
            if shared:
                overlaps.append({
                    "existing_ticker": existing_ticker,
                    "shared_clusters": list(shared),
                    "existing_allocation_pct": protocol.get("target_allocation_pct", 0),
                    "existing_themes": existing_themes,
                })

    # Risk assessment
    total_overlap_allocation = sum(o["existing_allocation_pct"] for o in overlaps)

    if not overlaps:
        risk = "LOW"
        detail = "与新标的无主题重叠, 组合分散化良好"
    elif total_overlap_allocation < 15:
        risk = "MEDIUM"
        detail = f"存在主题重叠但总敞口可控({total_overlap_allocation}%). "
        detail += "需确认新标的在重叠主题中是否提供独立的Alpha来源"
    elif total_overlap_allocation < 30:
        risk = "HIGH"
        detail = f"主题集中度较高(总敞口{total_overlap_allocation}%). "
        detail += "若重叠主题出现系统性风险, 将同时冲击多个持仓"
    else:
        risk = "CRITICAL"
        detail = f"组合过度集中(总敞口{total_overlap_allocation}%). "
        detail += "强烈建议在增加新标的前削减重叠仓位, 或提供极强的独立Alpha论据"

    return {
        "new_ticker": new_ticker,
        "new_themes": new_themes_normalized,
        "detected_clusters": list(new_clusters),
        "overlaps": overlaps,
        "total_overlap_allocation_pct": total_overlap_allocation,
        "risk_level": risk,
        "detail": detail,
    }


YAML_CONFIG = os.path.join(PORTFOLIO_DIR, "..", "audit_framework_v2.yaml")
YAML_CONFIG = os.path.abspath(YAML_CONFIG)


# ---------------------------------------------------------------------------
# Read YAML Config (dot-separated key path)
# ---------------------------------------------------------------------------

def read_yaml_config(key_path):
    """Read a value from audit_framework_v2.yaml via dot-separated key path.

    Example: read_yaml_config("scoring.factors.logic_purity.red_flag_below") -> 5
    """
    try:
        import yaml
    except ImportError:
        return {"error": "PyYAML not installed. Run: pip3 install pyyaml"}
    if not os.path.exists(YAML_CONFIG):
        return {"error": f"YAML config not found at {YAML_CONFIG}"}
    with open(YAML_CONFIG, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)
    parts = key_path.split(".")
    node = config
    for i, part in enumerate(parts):
        if isinstance(node, dict):
            if part not in node:
                # Try integer key for list indices
                try:
                    idx = int(part)
                    if isinstance(node, list):
                        node = node[idx]
                        continue
                except ValueError:
                    pass
                return {"error": f"Key '{part}' not found at '{'.'.join(parts[:i])}'", "available_keys": list(node.keys())}
            node = node[part]
        elif isinstance(node, list):
            try:
                idx = int(part)
                node = node[idx]
            except (ValueError, IndexError):
                return {"error": f"List index '{part}' invalid at '{'.'.join(parts[:i])}'"}
        else:
            return {"error": f"Cannot descend into scalar at '{'.'.join(parts[:i])}'"}
    return {"key": key_path, "value": node}


# ---------------------------------------------------------------------------
# 5-Factor Scoring Engine
# ---------------------------------------------------------------------------

def compute_five_factor(logic_purity, catalyst_certainty, valuation_buffer,
                         liquidity, bear_case_strength, yaml_config=None,
                         active_window_months=3, industry=None):
    """
    Apply the V2.1 decision_bands logic to 5 factor scores.

    Each factor: 0-20. Total max: 100.
    Pulls red_flag_below thresholds and decision_bands from YAML config.
    V2.1: All 5 factors have red_flag_below (default 5).
    V2.1: bear_case_strength scores are window-scaled.
    V2.1: valuation_buffer uses cyclical_industry_override when applicable.

    Returns: total, band (deep_green/light_yellow/deep_red), action,
             red_flags (list of factors below threshold), veto status.
    """
    scores = {
        "logic_purity": logic_purity,
        "catalyst_certainty": catalyst_certainty,
        "valuation_buffer": valuation_buffer,
        "liquidity": liquidity,
        "bear_case_strength": bear_case_strength,
    }

    # Validate range
    for name, s in scores.items():
        if s < 0 or s > 20:
            return {"error": f"{name} score {s} out of range [0, 20]"}

    # V2.1: Apply window scaling to bear_case_strength
    bc_scaling_applied = None
    if yaml_config:
        try:
            bc_cfg = yaml_config["scoring"]["factors"]["bear_case_strength"]
            window_key = f"months_{active_window_months}"
            shift = bc_cfg["window_scaling"].get(window_key, {}).get("shift_tiers", 0)
            if shift > 0:
                original_bc = bear_case_strength
                # Tier shift: scores are 20, 15, 10, 5, 0
                tier_scores = [20, 15, 10, 5, 0]
                if bear_case_strength in tier_scores:
                    idx = tier_scores.index(bear_case_strength)
                    new_idx = min(idx + shift, len(tier_scores) - 1)
                    scores["bear_case_strength"] = tier_scores[new_idx]
                    bc_scaling_applied = {
                        "active_window_months": active_window_months,
                        "shift_tiers": shift,
                        "original_score": original_bc,
                        "scaled_score": scores["bear_case_strength"],
                    }
        except (KeyError, TypeError):
            pass

    total = sum(scores.values())

    # V2.1: Load red_flag thresholds from YAML — all 5 factors default to 5
    red_flag_thresholds = {
        "logic_purity": 5,
        "catalyst_certainty": 5,
        "valuation_buffer": 5,       # V2.1: 估值泡沫也能独立否决
        "liquidity": 5,
        "bear_case_strength": 5,     # V2.1: 无法证伪也能独立否决
    }
    if yaml_config:
        for factor_name in red_flag_thresholds:
            try:
                val = yaml_config["scoring"]["factors"][factor_name].get("red_flag_below")
                if val is not None:
                    red_flag_thresholds[factor_name] = val
            except (KeyError, TypeError):
                pass

    # Check red flags
    red_flags = []
    for name, s in scores.items():
        threshold = red_flag_thresholds.get(name)
        if threshold is not None and s < threshold:
            red_flags.append({
                "factor": name,
                "score": s,
                "threshold": threshold,
                "rule": f"scoring.factors.{name}.red_flag_below",
            })

    vetoed = len(red_flags) > 0

    # Decision bands (from YAML or defaults)
    deep_green_min = 80
    deep_green_all_min = 10
    light_yellow_min = 65
    light_yellow_all_min = 5

    if yaml_config:
        try:
            bands = yaml_config["scoring"]["decision_bands"]
            deep_green_min = bands["deep_green"]["total_min"]
            deep_green_all_min = bands["deep_green"]["all_factors_min"]
            light_yellow_min = bands["light_yellow"]["total_min"]
            light_yellow_all_min = bands["light_yellow"]["all_factors_min"]
        except (KeyError, TypeError):
            pass

    min_factor = min(scores.values())

    # V2.1: cyclical_industry_override note (valuation computed externally)
    cyclical_note = None
    if industry and yaml_config:
        try:
            cyclical_cfg = yaml_config["scoring"]["factors"]["valuation_buffer"]["cyclical_industry_override"]
            industry_lower = industry.lower().replace(" ", "_").replace("-", "_")
            applies = cyclical_cfg.get("applies_to_industries", [])
            if any(ind in industry_lower for ind in applies):
                cyclical_note = f"周期股覆盖: {industry} 使用PB+商品价格分位替代PE分位"
        except (KeyError, TypeError):
            pass

    if vetoed:
        band = "deep_red"
        action = "红牌否决: 任一因子低于 red_flag_below → 一票否决, 无论总分多少"
    elif total >= deep_green_min and min_factor >= deep_green_all_min:
        band = "deep_green"
        action = "核心锚点，按窗口上限集中"
    elif total >= light_yellow_min and min_factor >= light_yellow_all_min:
        band = "light_yellow"
        action = "博弈期权，仓位减半"
    else:
        band = "deep_red"
        if total >= light_yellow_min and min_factor < light_yellow_all_min:
            action = f"出局: 总分达标({total})但最低因子{min_factor}低于{light_yellow_all_min}"
        elif total < light_yellow_min:
            action = f"出局: 总分{total}低于{light_yellow_min}"
        else:
            action = "出局，禁止建仓"

    result = {
        "scores": scores,
        "total": total,
        "min_factor": min_factor,
        "band": band,
        "action": action,
        "vetoed": vetoed,
        "red_flags": red_flags,
        "decision_bands_applied": {
            "deep_green": f"total >= {deep_green_min} AND all >= {deep_green_all_min}",
            "light_yellow": f"total {light_yellow_min}-{deep_green_min - 1} AND all >= {light_yellow_all_min}",
            "deep_red": f"total < {light_yellow_min} OR any factor below red_flag_below",
        },
    }

    if bc_scaling_applied:
        result["bear_case_window_scaling"] = bc_scaling_applied
    if cyclical_note:
        result["cyclical_override_note"] = cyclical_note
    if industry:
        result["industry"] = industry

    return result


# ---------------------------------------------------------------------------
# Correlation Matrix
# ---------------------------------------------------------------------------

def compute_correlation(tickers_str, days=60):
    """
    Compute 60-day daily log returns Pearson correlation matrix.

    Uses yfinance to fetch historical close prices.
    Returns matrix + band classifications per the audit framework.
    """
    try:
        import yfinance as yf
    except ImportError:
        return {"error": "yfinance not installed. Run: pip3 install yfinance"}

    tickers = [t.strip().upper() for t in tickers_str.split(",") if t.strip()]
    if len(tickers) < 2:
        return {"error": "Need at least 2 tickers for correlation"}

    # Fetch historical close prices
    prices = {}
    fetch_errors = []
    for t in tickers:
        try:
            stock = yf.Ticker(t)
            hist = stock.history(period=f"{days + 5}d")  # extra buffer for weekends
            if len(hist) < 20:
                fetch_errors.append(f"{t}: insufficient data ({len(hist)} days)")
                prices[t] = None
            else:
                prices[t] = hist['Close'].tail(days)
        except Exception as e:
            fetch_errors.append(f"{t}: {str(e)[:80]}")
            prices[t] = None

    # Compute daily log returns
    log_returns = {}
    for t in tickers:
        if prices[t] is not None:
            lr = np.log(prices[t] / prices[t].shift(1)).dropna()
            if len(lr) >= 20:
                log_returns[t] = lr
            else:
                prices[t] = None

    # Compute Pearson correlation matrix
    valid_tickers = [t for t in tickers if t in log_returns]
    n = len(valid_tickers)
    matrix = {}
    for i in range(n):
        ti = valid_tickers[i]
        matrix[ti] = {}
        for j in range(n):
            tj = valid_tickers[j]
            if i == j:
                matrix[ti][tj] = 1.0
            else:
                corr = np.corrcoef(log_returns[ti], log_returns[tj])[0, 1]
                matrix[ti][tj] = round(float(corr), 4)

    # Band classification per audit framework
    pairs = []
    for i in range(n):
        for j in range(i + 1, n):
            ti, tj = valid_tickers[i], valid_tickers[j]
            corr = matrix[ti][tj]
            if corr >= 0.85:
                band = "merge_or_choose"
                note = "同卵双胞胎，必须二选一"
            elif corr >= 0.70:
                band = "cap_combined"
                note = "总仓位封顶 15%"
            else:
                band = "independent"
                note = "视为独立表达"
            pairs.append({
                "pair": [ti, tj],
                "correlation": corr,
                "band": band,
                "note": note,
            })

    return {
        "tickers": valid_tickers,
        "window_days": days,
        "matrix": matrix,
        "pairs": pairs,
        "errors": fetch_errors if fetch_errors else None,
    }


# ---------------------------------------------------------------------------
# V2.1: Correlation sanity check
# ---------------------------------------------------------------------------

def correlation_sanity_check(days=60):
    """
    Validate correlation computation by testing known high-correlation pairs.
    If these can't produce expected correlations, the data pipeline is broken.

    Returns pass/fail for each pair with expected vs actual.
    """
    KNOWN_PAIRS = [
        {"tickers": "601398.SS,601939.SS", "label": "工行vs建行", "expected_min": 0.80},
        {"tickers": "600519.SS,000858.SZ", "label": "茅台vs五粮液", "expected_min": 0.75},
        {"tickers": "300750.SZ,002594.SZ", "label": "宁德vs比亚迪", "expected_min": 0.60},
        {"tickers": "601985.SS,003816.SZ", "label": "中国核电vs中国广核", "expected_min": 0.85},
    ]

    results = []
    for pair in KNOWN_PAIRS:
        corr_result = compute_correlation(pair["tickers"], days)
        if corr_result.get("pairs"):
            actual = corr_result["pairs"][0]["correlation"]
            passed = actual >= pair["expected_min"]
            results.append({
                "label": pair["label"],
                "tickers": pair["tickers"],
                "expected_min": pair["expected_min"],
                "actual": actual,
                "pass": passed,
                "warning": None if passed else
                    f"相关性显著低于预期({actual:.3f} < {pair['expected_min']:.2f})，数据管道可能有问题"
            })
        else:
            results.append({
                "label": pair["label"],
                "tickers": pair["tickers"],
                "expected_min": pair["expected_min"],
                "actual": None,
                "pass": False,
                "warning": f"数据获取失败: {corr_result.get('errors', 'unknown')}"
            })

    return {
        "sanity_checks": results,
        "all_pass": all(r["pass"] for r in results),
        "note": "如果all_pass=false，相关性矩阵的所有数字都不可信，必须先修复数据管道"
    }


# ---------------------------------------------------------------------------
# V2.1: Beta-neutralized correlation
# ---------------------------------------------------------------------------

def beta_neutralize_correlation(tickers_str, days=60, benchmark_ticker="510300.SS"):
    """
    Remove market beta from correlation computation.
    Computes residual correlation after regressing out benchmark returns.

    This addresses the bug where market-wide moves create spurious correlations
    between unrelated industries (e.g. mining + gaming both benefit from a rising
    market, creating a false 0.615 correlation).
    """
    all_tickers = [t.strip().upper() for t in tickers_str.split(",") if t.strip()]
    all_tickers.append(benchmark_ticker.upper())

    prices = {}
    fetch_errors = []
    for t in all_tickers:
        try:
            import yfinance as yf
            stock = yf.Ticker(t)
            hist = stock.history(period=f"{days + 5}d")
            if len(hist) < 20:
                fetch_errors.append(f"{t}: insufficient data ({len(hist)} days)")
                prices[t] = None
            else:
                prices[t] = hist['Close'].tail(days)
        except Exception as e:
            fetch_errors.append(f"{t}: {str(e)[:80]}")
            prices[t] = None

    # Compute log returns
    log_returns = {}
    for t in all_tickers:
        if prices[t] is not None:
            lr = np.log(prices[t] / prices[t].shift(1)).dropna()
            if len(lr) >= 20:
                log_returns[t] = lr
            else:
                prices[t] = None

    if benchmark_ticker not in log_returns:
        return {"error": f"Benchmark {benchmark_ticker} data unavailable", "errors": fetch_errors}

    bench_returns = log_returns[benchmark_ticker]
    bench_var = np.var(bench_returns)

    # Beta-neutralize: r_i_residual = r_i - beta_i * r_benchmark
    residuals = {}
    betas = {}
    for t in log_returns:
        if t == benchmark_ticker:
            continue
        aligned = pd.concat([log_returns[t], bench_returns], axis=1).dropna()
        if len(aligned) < 20:
            continue
        cov = np.cov(aligned.iloc[:, 0], aligned.iloc[:, 1])[0, 1]
        beta_i = cov / bench_var
        betas[t] = round(float(beta_i), 4)
        residuals[t] = aligned.iloc[:, 0] - beta_i * aligned.iloc[:, 1]

    # Compute Pearson correlation on residuals
    valid_tickers = list(residuals.keys())
    n = len(valid_tickers)
    residual_matrix = {}
    raw_matrix = {}
    pairs = []

    for i in range(n):
        ti = valid_tickers[i]
        residual_matrix[ti] = {}
        raw_matrix[ti] = {}
        for j in range(n):
            tj = valid_tickers[j]
            if i == j:
                residual_matrix[ti][tj] = 1.0
                raw_matrix[ti][tj] = 1.0
            else:
                # Residual correlation
                aligned_res = pd.concat([residuals[ti], residuals[tj]], axis=1).dropna()
                res_corr = np.corrcoef(aligned_res.iloc[:, 0], aligned_res.iloc[:, 1])[0, 1]
                residual_matrix[ti][tj] = round(float(res_corr), 4)
                # Raw correlation
                aligned_raw = pd.concat([log_returns[ti], log_returns[tj]], axis=1).dropna()
                raw_corr = np.corrcoef(aligned_raw.iloc[:, 0], aligned_raw.iloc[:, 1])[0, 1]
                raw_matrix[ti][tj] = round(float(raw_corr), 4)

    # Build pairs with comparison
    for i in range(n):
        for j in range(i + 1, n):
            ti, tj = valid_tickers[i], valid_tickers[j]
            raw_c = raw_matrix[ti][tj]
            res_c = residual_matrix[ti][tj]
            diff = raw_c - res_c
            if res_c >= 0.85:
                band = "merge_or_choose"
            elif res_c >= 0.70:
                band = "cap_combined"
            else:
                band = "independent"
            pairs.append({
                "pair": [ti, tj],
                "raw_correlation": raw_c,
                "beta_neutralized_correlation": res_c,
                "beta_contribution": round(float(diff), 4),
                "band": band,
            })

    return {
        "benchmark": benchmark_ticker,
        "window_days": days,
        "betas": betas,
        "raw_matrix": raw_matrix,
        "beta_neutralized_matrix": residual_matrix,
        "pairs": sorted(pairs, key=lambda x: abs(x["beta_contribution"]), reverse=True),
        "errors": fetch_errors if fetch_errors else None,
    }


# ---------------------------------------------------------------------------
# V2.1: Fund scoring
# ---------------------------------------------------------------------------

def score_fund(fund_code, fund_type, top10_holdings, nav_data, yaml_config=None):
    """
    Apply five-factor scoring to fund holdings.

    fund_type: "public_fund" | "etf" | "lof"
    top10_holdings: list of {"ticker": str, "weight": float, "industry": str,
                              "pe_percentile": float | None, "has_catalyst": bool}
    nav_data: {"current_nav": float, "avg_volume_20d": float | None,
               "manager_alpha_sharpe": float | None, "fund_size_yi": float}

    Returns five-factor score dict compatible with stock scoring output.
    """
    fund_cfg = yaml_config.get("fund_scoring", {}) if yaml_config else {}

    # 1. Logic purity: sector concentration of top10 holdings
    sector_weights = {}
    for h in top10_holdings:
        ind = h.get("industry", "unknown")
        sector_weights[ind] = sector_weights.get(ind, 0) + h.get("weight", 0)
    max_sector_concentration = max(sector_weights.values()) if sector_weights else 0

    lp_cfg = fund_cfg.get("logic_purity", {}).get("rubric", [
        {"primary_sector_concentration_min": 0.60, "score": 20},
        {"primary_sector_concentration_min": 0.40, "score": 15},
        {"primary_sector_concentration_min": 0.20, "score": 10},
        {"primary_sector_concentration_min": 0.10, "score": 5},
        {"primary_sector_concentration_min": 0.00, "score": 0},
    ])
    lp_score = 0
    for tier in lp_cfg:
        if max_sector_concentration >= tier["primary_sector_concentration_min"]:
            lp_score = tier["score"]
            break

    # 2. Catalyst certainty: % of top5 with active catalyst
    top5 = sorted(top10_holdings, key=lambda x: x.get("weight", 0), reverse=True)[:5]
    catalyst_count = sum(1 for h in top5 if h.get("has_catalyst", False))
    if catalyst_count >= 3: cc_score = 20
    elif catalyst_count >= 2: cc_score = 15
    elif catalyst_count >= 1: cc_score = 10
    else: cc_score = 5

    # 3. Valuation buffer: weighted PE percentile of top10
    weighted_pe_pct = 0
    total_weight = 0
    for h in top10_holdings:
        pe_pct = h.get("pe_percentile")
        w = h.get("weight", 0)
        if pe_pct is not None:
            weighted_pe_pct += pe_pct * w
            total_weight += w
    if total_weight > 0:
        weighted_pe_pct /= total_weight
    else:
        weighted_pe_pct = 0.5  # default to median if no data

    vb_cfg = fund_cfg.get("valuation_buffer", {}).get("rubric", [
        {"weighted_percentile_max": 0.20, "score": 20},
        {"weighted_percentile_max": 0.40, "score": 15},
        {"weighted_percentile_max": 0.60, "score": 10},
        {"weighted_percentile_max": 0.80, "score": 5},
        {"weighted_percentile_max": 1.00, "score": 0},
    ])
    vb_score = 0
    for tier in vb_cfg:
        if weighted_pe_pct <= tier["weighted_percentile_max"]:
            vb_score = tier["score"]
            break

    # 4. Liquidity: target_amount / avg_volume or redemption rule
    avg_vol = nav_data.get("avg_volume_20d")
    fund_size = nav_data.get("fund_size_yi", 1)
    if fund_type in ("etf", "lof") and avg_vol and avg_vol > 0:
        # Position assumed to be 5% of fund size for impact calculation
        impact = (fund_size * 0.05 * 1e8) / (avg_vol * 1e8) if avg_vol > 0 else 1.0
    else:
        impact = 0.001  # 场外公募一般流动性充足

    liq_cfg = fund_cfg.get("liquidity", {}).get("rubric", [
        {"impact_max": 0.005, "score": 20},
        {"impact_max": 0.010, "score": 15},
        {"impact_max": 0.020, "score": 10},
        {"impact_max": 0.050, "score": 5},
        {"impact_max": 1.000, "score": 0},
    ])
    liq_score = 20
    for tier in liq_cfg:
        if impact <= tier["impact_max"]:
            liq_score = tier["score"]
            break

    # 5. Bear case: manager alpha as proxy
    alpha_sharpe = nav_data.get("manager_alpha_sharpe")
    if alpha_sharpe is not None:
        if alpha_sharpe >= 1.0: bc_score = 20
        elif alpha_sharpe >= 0.5: bc_score = 15
        elif alpha_sharpe >= 0.0: bc_score = 10
        else: bc_score = 5
    else:
        bc_score_score = 10  # 无数据默认中等

    # Holdings overlap check
    overlap_warning = None
    # This would check against current stock positions — done at call site

    return {
        "fund_code": fund_code,
        "fund_type": fund_type,
        "scores": {
            "logic_purity": lp_score,
            "catalyst_certainty": cc_score,
            "valuation_buffer": vb_score,
            "liquidity": liq_score,
            "bear_case_strength": bc_score,
        },
        "total": lp_score + cc_score + vb_score + liq_score + bc_score,
        "sector_concentration": max_sector_concentration,
        "weighted_pe_percentile": round(weighted_pe_pct, 4),
        "catalyst_coverage_top5": catalyst_count,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: portfolio_monitor.py <command> [options]")
        print("Commands: save, load, list, build_snapshot, build_tp_matrix, logical_overlap")
        sys.exit(1)

    cmd = sys.argv[1]
    args = sys.argv[2:]

    def get_str_arg(name):
        for i, a in enumerate(args):
            if a == name and i + 1 < len(args):
                return args[i + 1]
        return None

    if cmd == "save":
        ticker = get_str_arg("--ticker")
        json_str = get_str_arg("--json")
        if not ticker or not json_str:
            print(json.dumps({"error": "--ticker and --json required"}, ensure_ascii=False))
            sys.exit(1)
        protocol = json.loads(json_str)
        result = save_protocol(ticker, protocol)
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif cmd == "load":
        ticker = get_str_arg("--ticker")
        if not ticker:
            print(json.dumps({"error": "--ticker required"}, ensure_ascii=False))
            sys.exit(1)
        result = load_protocol(ticker)
        if result["status"] == "found":
            print(json.dumps(result["protocol"], ensure_ascii=False, indent=2))
        else:
            print(json.dumps(result, ensure_ascii=False, indent=2))

    elif cmd == "list":
        result = list_protocols()
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif cmd == "build_snapshot":
        result = build_snapshot()
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif cmd == "build_tp_matrix":
        result = build_tp_matrix()
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif cmd == "logical_overlap":
        ticker = get_str_arg("--new_ticker")
        themes = get_str_arg("--themes")
        if not ticker or not themes:
            print(json.dumps({"error": "--new_ticker and --themes required"}, ensure_ascii=False))
            sys.exit(1)
        existing = get_str_arg("--existing")
        existing_list = existing.split(",") if existing else None
        result = logical_overlap(ticker, themes, existing_list)
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif cmd == "five_factor":
        scores = {}
        for fn in ["logic_purity", "catalyst_certainty", "valuation_buffer",
                    "liquidity", "bear_case_strength"]:
            val = get_str_arg(f"--{fn}")
            if val is None:
                print(json.dumps({"error": f"--{fn} required"}, ensure_ascii=False))
                sys.exit(1)
            try:
                scores[fn] = int(val)
            except ValueError:
                print(json.dumps({"error": f"--{fn} must be integer"}, ensure_ascii=False))
                sys.exit(1)

        window_str = get_str_arg("--window")
        active_window_months = int(window_str) if window_str else 3
        industry = get_str_arg("--industry")

        # Try loading YAML for thresholds
        yaml_config = None
        try:
            import yaml
            if os.path.exists(YAML_CONFIG):
                with open(YAML_CONFIG, "r", encoding="utf-8") as f:
                    yaml_config = yaml.safe_load(f)
        except Exception:
            pass

        result = compute_five_factor(
            scores["logic_purity"], scores["catalyst_certainty"],
            scores["valuation_buffer"], scores["liquidity"],
            scores["bear_case_strength"], yaml_config,
            active_window_months=active_window_months,
            industry=industry,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif cmd == "correlation":
        sub = args[0] if args else "raw"
        if sub == "sanity":
            days_str = get_str_arg("--days")
            days = int(days_str) if days_str else 60
            result = correlation_sanity_check(days)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif sub == "beta_neutral":
            tickers = get_str_arg("--tickers")
            if not tickers:
                print(json.dumps({"error": "--tickers required"}, ensure_ascii=False))
                sys.exit(1)
            days_str = get_str_arg("--days")
            days = int(days_str) if days_str else 60
            benchmark = get_str_arg("--benchmark") or "510300.SS"
            result = beta_neutralize_correlation(tickers, days, benchmark)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            tickers = sub if "," in sub else get_str_arg("--tickers")
            if not tickers:
                print(json.dumps({"error": "--tickers required"}, ensure_ascii=False))
                sys.exit(1)
            days_str = get_str_arg("--days")
            days = int(days_str) if days_str else 60
            result = compute_correlation(tickers, days)
            print(json.dumps(result, ensure_ascii=False, indent=2))

    elif cmd == "score_fund":
        fund_code = get_str_arg("--code")
        fund_type = get_str_arg("--type") or "public_fund"
        top10_json = get_str_arg("--top10")
        nav_json = get_str_arg("--nav")
        if not fund_code or not top10_json:
            print(json.dumps({"error": "--code and --top10 required"}, ensure_ascii=False))
            sys.exit(1)
        top10 = json.loads(top10_json)
        nav_data = json.loads(nav_json) if nav_json else {}

        yaml_config = None
        try:
            import yaml
            if os.path.exists(YAML_CONFIG):
                with open(YAML_CONFIG, "r", encoding="utf-8") as f:
                    yaml_config = yaml.safe_load(f)
        except Exception:
            pass

        result = score_fund(fund_code, fund_type, top10, nav_data, yaml_config)
        print(json.dumps(result, ensure_ascii=False, indent=2))

    elif cmd == "read_yaml":
        key = get_str_arg("--key")
        if not key:
            print(json.dumps({"error": "--key required (dot-separated path)"}, ensure_ascii=False))
            sys.exit(1)
        result = read_yaml_config(key)
        print(json.dumps(result, ensure_ascii=False, indent=2))

    else:
        print(f"Unknown command: {cmd}")
        print("Commands: save, load, list, build_snapshot, build_tp_matrix, "
              "logical_overlap, five_factor, correlation, correlation sanity, "
              "correlation beta_neutral, score_fund, read_yaml")
        sys.exit(1)
