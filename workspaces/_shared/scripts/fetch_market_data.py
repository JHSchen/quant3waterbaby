"""
Market data fetcher for quant-trader + ai-sector-strategy + investment-team agents.
Uses free APIs (Sina Finance + Eastmoney) via curl, no API key required.
Usage:
  python3 workspaces/_shared/scripts/fetch_market_data.py index           # A-share indices
  python3 workspaces/_shared/scripts/fetch_market_data.py benchmark       # A-share benchmark
  python3 workspaces/_shared/scripts/fetch_market_data.py index_json      # A-share indices JSON
  python3 workspaces/_shared/scripts/fetch_market_data.py quote <code>    # A-share stock quote
  python3 workspaces/_shared/scripts/fetch_market_data.py multi_quote <c1> <c2> ...  # batch A-share quotes
  python3 workspaces/_shared/scripts/fetch_market_data.py fundamental <code>  # PE/PB/market cap
  python3 workspaces/_shared/scripts/fetch_market_data.py hk_index        # HK indices table
  python3 workspaces/_shared/scripts/fetch_market_data.py hk_benchmark    # HK benchmark data
  python3 workspaces/_shared/scripts/fetch_market_data.py hk_index_json   # HK indices JSON
  python3 workspaces/_shared/scripts/fetch_market_data.py hk_quote <code> # HK stock quote
  python3 workspaces/_shared/scripts/fetch_market_data.py hk_multi_quote <c1> <c2> ...  # batch HK quotes
  python3 workspaces/_shared/scripts/fetch_market_data.py fund <code>     # single fund NAV
"""
import json
import re
import subprocess
import sys

SINA_INDICES = {
    "上证指数": "s_sh000001",
    "沪深300": "s_sh000300",
    "深证成指": "s_sz399001",
    "创业板指": "s_sz399006",
    "科创50": "s_sh000688",
}

SINA_HK_INDICES = {
    "恒生指数": "rt_hkHSI",
    "恒生科技指数": "rt_hkHSTECH",
    "国企指数": "rt_hkHSCEI",
}

SINA_FIELDS = ["name", "price", "change", "pct_change", "volume", "amount"]


def fetch_sina_indices(codes=None):
    """Fetch index quotes from Sina Finance. Returns dict of index data."""
    if codes is None:
        codes = list(SINA_INDICES.values())
    code_list = ",".join(codes)
    url = f"https://hq.sinajs.cn/list={code_list}"
    result = subprocess.run(
        ["curl", "-s", "-H", "Referer: https://finance.sina.com.cn", url],
        capture_output=True,
        timeout=10,
    )
    raw = result.stdout.decode("gb2312", errors="replace")
    data = {}
    for line in raw.strip().split("\n"):
        match = re.search(r'var hq_str_(\S+)="(.+)"', line)
        if not match:
            continue
        code, values = match.group(1), match.group(2)
        parts = values.split(",")
        reverse_map = {v: k for k, v in SINA_INDICES.items()}
        name = reverse_map.get(code, code)
        if len(parts) < 4:
            continue
        data[name] = {
            "代码": code,
            "名称": parts[0],
            "当前": float(parts[1]) if parts[1] else None,
            "涨跌额": float(parts[2]) if parts[2] else None,
            "涨跌幅": f"{float(parts[3]):+.2f}%" if parts[3] else None,
        }
    return data


def fetch_sina_hk_indices(codes=None):
    """Fetch HK index quotes from Sina Finance. Returns dict of index data."""
    if codes is None:
        codes = list(SINA_HK_INDICES.values())
    code_list = ",".join(codes)
    url = f"https://hq.sinajs.cn/list={code_list}"
    result = subprocess.run(
        ["curl", "-s", "-H", "Referer: https://finance.sina.com.cn", url],
        capture_output=True,
        timeout=10,
    )
    raw = result.stdout.decode("gb2312", errors="replace")
    data = {}
    for line in raw.strip().split("\n"):
        match = re.search(r'var hq_str_(\S+)="(.+)"', line)
        if not match:
            continue
        code, values = match.group(1), match.group(2)
        parts = values.split(",")
        reverse_map = {v: k for k, v in SINA_HK_INDICES.items()}
        name = reverse_map.get(code, code)
        # HK format: name_en, name_cn, open, prev_close, high, low, latest, change, pct, ...
        if len(parts) < 9:
            continue
        data[name] = {
            "代码": code,
            "名称": parts[1],
            "当前": float(parts[6]) if parts[6] else None,
            "涨跌额": float(parts[7]) if parts[7] else None,
            "涨跌幅": f"{float(parts[8]):+.2f}%" if parts[8] else None,
        }
    return data


def print_hk_benchmark():
    data = fetch_sina_hk_indices()
    print("=== HK_BENCHMARK_DATA ===")
    for name in ["恒生指数", "恒生科技指数", "国企指数"]:
        d = data.get(name, {})
        print(f"{name}: 当前={d.get('当前')} 涨跌幅={d.get('涨跌幅')}")
    print("=== END_HK_BENCHMARK_DATA ===")


def _a_share_sina_code(stock_code):
    """Convert user-facing stock code to Sina code.
    688xxx/60xxxx -> s_sh, 00xxxx/30xxxx -> s_sz
    """
    code = stock_code.strip()
    if code.startswith("688") or code.startswith("60"):
        return f"s_sh{code}"
    elif code.startswith("00") or code.startswith("30"):
        return f"s_sz{code}"
    elif code.startswith("8"):
        return f"s_sh{code}"
    else:
        return f"s_sh{code}"  # default to Shanghai


def _hk_sina_code(stock_code):
    """Convert HK stock code to Sina code. Zero-pad to 5 digits."""
    code = stock_code.strip().zfill(5)
    return f"rt_hk{code}"


def fetch_a_share_quote(stock_code):
    """Fetch single A-share stock quote from Sina. Returns dict."""
    sina_code = _a_share_sina_code(stock_code)
    url = f"https://hq.sinajs.cn/list={sina_code}"
    result = subprocess.run(
        ["curl", "-s", "-H", "Referer: https://finance.sina.com.cn", url],
        capture_output=True,
        timeout=10,
    )
    raw = result.stdout.decode("gb2312", errors="replace")
    match = re.search(r'var hq_str_\S+="(.+)"', raw)
    if not match:
        return None
    parts = match.group(1).split(",")
    if len(parts) < 4:
        return None
    # A-share stock format: name, price, change, pct_change, volume, amount
    return {
        "代码": stock_code,
        "sina_code": sina_code,
        "名称": parts[0],
        "当前": float(parts[1]) if parts[1] and parts[1] != "" else None,
        "涨跌额": float(parts[2]) if parts[2] and parts[2] != "" else None,
        "涨跌幅": f"{float(parts[3]):+.2f}%" if parts[3] and parts[3] != "" else None,
        "成交量": int(parts[4]) if len(parts) > 4 and parts[4] else None,
        "成交额": int(parts[5]) if len(parts) > 5 and parts[5] else None,
    }


def fetch_hk_stock_quote(stock_code):
    """Fetch single HK stock quote from Sina. Returns dict."""
    sina_code = _hk_sina_code(stock_code)
    url = f"https://hq.sinajs.cn/list={sina_code}"
    result = subprocess.run(
        ["curl", "-s", "-H", "Referer: https://finance.sina.com.cn", url],
        capture_output=True,
        timeout=10,
    )
    raw = result.stdout.decode("gb2312", errors="replace")
    match = re.search(r'var hq_str_\S+="(.+)"', raw)
    if not match:
        return None
    parts = match.group(1).split(",")
    # HK stock format: en_name, cn_name, open, prev_close, high, low, latest, change, pct, ...
    if len(parts) < 9:
        return None
    return {
        "代码": stock_code.strip().zfill(5),
        "sina_code": sina_code,
        "英文名": parts[0],
        "名称": parts[1],
        "今开": float(parts[2]) if parts[2] else None,
        "昨收": float(parts[3]) if parts[3] else None,
        "最高": float(parts[4]) if parts[4] else None,
        "最低": float(parts[5]) if parts[5] else None,
        "当前": float(parts[6]) if parts[6] else None,
        "涨跌额": float(parts[7]) if parts[7] else None,
        "涨跌幅": f"{float(parts[8]):+.2f}%" if parts[8] else None,
    }


def fetch_capital_flow(market="north"):
    """Fetch northbound/southbound capital flow summary.
    Uses Eastmoney API with fallback to daily summary via Sina.
    Returns recent flow data or error indicator.
    """
    # Northbound = klt=101 (沪股通+深股通), Southbound = klt=105 (港股通沪+港股通深)
    klt = "101" if market == "north" else "105"
    label = "北向资金" if market == "north" else "南向资金"

    # Try Eastmoney push2 API (HTTP, with retry)
    url = (
        f"http://push2.eastmoney.com/api/qt/kamt.kline/get?"
        f"fields1=f1,f2,f3,f4&fields2=f51,f52,f53,f54&klt={klt}&lmt=5"
    )
    try:
        result = subprocess.run(
            ["curl", "-s", "--max-time", "8", url],
            capture_output=True, timeout=10
        )
        raw = result.stdout.decode("utf-8", errors="replace")
        if raw and raw.strip():
            data = json.loads(raw)
            if data.get("data") and data["data"].get("klineInfos"):
                records = []
                for line in data["data"]["klineInfos"]:
                    parts = line.split(",")
                    if len(parts) >= 4:
                        records.append({
                            "日期": parts[0],
                            "当日净流入_亿": float(parts[1]) if parts[1] != "-" else 0,
                            "累计净流入_亿": float(parts[3]) if len(parts) > 3 and parts[3] != "-" else 0,
                        })
                return {"来源": "eastmoney_push2", "资金类型": label, "最近记录": records}
    except Exception:
        pass

    # Fallback: return unavailable indicator
    return {
        "来源": "unavailable",
        "资金类型": label,
        "状态": "API不可达",
        "提示": "请手动查看东方财富网沪深港通资金流向页面",
        "url": "https://data.eastmoney.com/hsgt/index.html",
    }


def fetch_multi_quote(stock_codes):
    """Fetch multiple A-share stock quotes in a single batch call.
    Returns dict keyed by stock code.
    """
    sina_codes = [_a_share_sina_code(c) for c in stock_codes]
    code_list = ",".join(sina_codes)
    url = f"https://hq.sinajs.cn/list={code_list}"
    result = subprocess.run(
        ["curl", "-s", "-H", "Referer: https://finance.sina.com.cn", url],
        capture_output=True,
        timeout=15,
    )
    raw = result.stdout.decode("gb2312", errors="replace")
    results = {}
    for line in raw.strip().split("\n"):
        match = re.search(r'var hq_str_(\S+)="(.+)"', line)
        if not match:
            continue
        code, values = match.group(1), match.group(2)
        parts = values.split(",")
        if len(parts) < 4:
            continue
        # Reverse-map sina code back to user code
        user_code = None
        for c in stock_codes:
            if _a_share_sina_code(c) == code:
                user_code = c
                break
        if user_code is None:
            user_code = code
        results[user_code] = {
            "代码": user_code,
            "名称": parts[0],
            "当前": float(parts[1]) if parts[1] else None,
            "涨跌额": float(parts[2]) if parts[2] else None,
            "涨跌幅": f"{float(parts[3]):+.2f}%" if parts[3] else None,
            "成交量": int(parts[4]) if len(parts) > 4 and parts[4] else None,
            "成交额": int(parts[5]) if len(parts) > 5 and parts[5] else None,
        }
    return results


def fetch_hk_multi_quote(stock_codes):
    """Fetch multiple HK stock quotes in a single batch call.
    Returns dict keyed by stock code (5-digit zero-padded).
    """
    sina_codes = [_hk_sina_code(c) for c in stock_codes]
    code_list = ",".join(sina_codes)
    url = f"https://hq.sinajs.cn/list={code_list}"
    result = subprocess.run(
        ["curl", "-s", "-H", "Referer: https://finance.sina.com.cn", url],
        capture_output=True,
        timeout=15,
    )
    raw = result.stdout.decode("gb2312", errors="replace")
    results = {}
    for line in raw.strip().split("\n"):
        match = re.search(r'var hq_str_(\S+)="(.+)"', line)
        if not match:
            continue
        code, values = match.group(1), match.group(2)
        parts = values.split(",")
        if len(parts) < 9:
            continue
        user_code = None
        for c in stock_codes:
            if _hk_sina_code(c) == code:
                user_code = c.strip().zfill(5)
                break
        if user_code is None:
            user_code = code.replace("rt_hk", "")
        results[user_code] = {
            "代码": user_code,
            "英文名": parts[0],
            "名称": parts[1],
            "今开": float(parts[2]) if parts[2] else None,
            "昨收": float(parts[3]) if parts[3] else None,
            "当前": float(parts[6]) if parts[6] else None,
            "涨跌额": float(parts[7]) if parts[7] else None,
            "涨跌幅": f"{float(parts[8]):+.2f}%" if parts[8] else None,
        }
    return results


def fetch_fundamental(stock_code):
    """Fetch basic fundamental data (PE, PB, market cap) from Eastmoney.
    Uses the same push2 API as capital flow.
    Returns dict with PE/PB/market_cap or error indicator.
    """
    code = stock_code.strip()
    # Determine market: SH (1) or SZ (0)
    if code.startswith("688") or code.startswith("60") or code.startswith("8"):
        secid = f"1.{code}"
    elif code.startswith("00") or code.startswith("30"):
        secid = f"0.{code}"
    else:
        secid = f"1.{code}"

    url = (
        f"https://push2.eastmoney.com/api/qt/stock/get?"
        f"secid={secid}&fields=f43,f44,f45,f46,f47,f48,f170,f115,f116,f117,f162"
    )
    try:
        result = subprocess.run(
            ["curl", "-s", "-H", "User-Agent: Mozilla/5.0", "--max-time", "8", url],
            capture_output=True, timeout=10,
        )
        raw = result.stdout.decode("utf-8", errors="replace")
        if raw and raw.strip():
            data = json.loads(raw)
            d = data.get("data", {})
            if d:
                return {
                    "代码": code,
                    "名称": d.get("f58", ""),
                    "当前": d.get("f43", None),
                    "涨跌幅": f"{d.get('f170', 0):+.2f}%" if d.get("f170") is not None else None,
                    "总市值": d.get("f116", None),  # 总市值(元)
                    "流通市值": d.get("f117", None),  # 流通市值(元)
                    "PE_TTM": d.get("f162", None),  # 市盈率(TTM)
                    "PB": d.get("f167", None),  # 市净率
                    "来源": "eastmoney_push2",
                }
    except Exception:
        pass

    return {
        "代码": code,
        "状态": "API不可达",
        "来源": "unavailable",
        "提示": "请手动查看东方财富个股页面",
        "url": f"https://quote.eastmoney.com/concept/sh{code}.html",
    }


def fetch_fund_nav(fund_code):
    """Fetch single fund NAV from Eastmoney. Returns dict."""
    url = f"https://fundgz.1234567.com.cn/js/{fund_code}.js"
    result = subprocess.run(
        ["curl", "-s", url], capture_output=True, timeout=10
    )
    raw = result.stdout.decode("utf-8", errors="replace")
    match = re.search(r"jsonpgz\((.*)\)", raw)
    if not match:
        return None
    fund = json.loads(match.group(1))
    return {
        "代码": fund.get("fundcode"),
        "名称": fund.get("name"),
        "净值日期": fund.get("jzrq"),
        "单位净值": float(fund.get("dwjz", 0)),
        "估算净值": float(fund.get("gsz", 0)),
        "估算涨跌幅": f"{float(fund.get('gszzl', 0)):+.2f}%" if fund.get("gszzl") else None,
    }


def print_indices():
    """Print major indices in table format."""
    data = fetch_sina_indices()
    print(f"{'指数':<10} {'当前':>10} {'涨跌幅':>10}")
    print("-" * 32)
    for name in ["上证指数", "沪深300", "深证成指", "创业板指", "科创50"]:
        d = data.get(name, {})
        price = d.get("当前", "N/A")
        pct = d.get("涨跌幅", "N/A")
        print(f"{name:<10} {str(price):>10} {str(pct):>10}")


def print_benchmark():
    """Print benchmark comparison data for agent use."""
    data = fetch_sina_indices()
    print("=== BENCHMARK_DATA ===")
    for name, d in data.items():
        print(f"{name}: 当前={d.get('当前')} 涨跌幅={d.get('涨跌幅')}")
    print("=== END_BENCHMARK_DATA ===")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print_indices()
    elif sys.argv[1] == "index":
        print_indices()
    elif sys.argv[1] == "benchmark":
        print_benchmark()
    elif sys.argv[1] == "fund" and len(sys.argv) >= 3:
        nav = fetch_fund_nav(sys.argv[2])
        if nav:
            print(json.dumps(nav, ensure_ascii=False, indent=2))
        else:
            print(f"无法获取基金 {sys.argv[2]} 的数据")
    elif sys.argv[1] == "index_json":
        data = fetch_sina_indices()
        print(json.dumps(data, ensure_ascii=False, indent=2))
    elif sys.argv[1] == "hk_index":
        data = fetch_sina_hk_indices()
        print(f"{'指数':<14} {'当前':>10} {'涨跌幅':>10}")
        print("-" * 36)
        for name, d in data.items():
            price = d.get("当前", "N/A")
            pct = d.get("涨跌幅", "N/A")
            print(f"{name:<14} {str(price):>10} {str(pct):>10}")
    elif sys.argv[1] == "hk_benchmark":
        print_hk_benchmark()
    elif sys.argv[1] == "hk_index_json":
        data = fetch_sina_hk_indices()
        print(json.dumps(data, ensure_ascii=False, indent=2))
    elif sys.argv[1] == "quote" and len(sys.argv) >= 3:
        result = fetch_a_share_quote(sys.argv[2])
        if result:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"无法获取 A 股 {sys.argv[2]} 的行情")
    elif sys.argv[1] == "hk_quote" and len(sys.argv) >= 3:
        result = fetch_hk_stock_quote(sys.argv[2])
        if result:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"无法获取港股 {sys.argv[2]} 的行情")
    elif sys.argv[1] == "northbound":
        result = fetch_capital_flow("north")
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif sys.argv[1] == "southbound":
        result = fetch_capital_flow("south")
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif sys.argv[1] == "multi_quote" and len(sys.argv) >= 3:
        codes = sys.argv[2:]
        result = fetch_multi_quote(codes)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif sys.argv[1] == "hk_multi_quote" and len(sys.argv) >= 3:
        codes = sys.argv[2:]
        result = fetch_hk_multi_quote(codes)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif sys.argv[1] == "fundamental" and len(sys.argv) >= 3:
        result = fetch_fundamental(sys.argv[2])
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("Usage: fetch_market_data.py [index|benchmark|index_json|quote <code>|"
              "multi_quote <c1> <c2> ...|fundamental <code>|"
              "hk_index|hk_benchmark|hk_index_json|hk_quote <code>|"
              "hk_multi_quote <c1> <c2> ...|northbound|southbound|fund <code>]")
