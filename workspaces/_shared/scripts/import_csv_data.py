"""
Import brokerage CSV data for quant-trader agent.
Reads Galaxy Securities (银河证券) export CSVs and outputs standardized JSON summaries.

Usage:
  python3 workspaces/_shared/scripts/import_csv_data.py holdings.csv          # holdings only
  python3 workspaces/_shared/scripts/import_csv_data.py -t trades.csv          # trades only
  python3 workspaces/_shared/scripts/import_csv_data.py holdings.csv trades.csv  # both
"""

import csv
import json
import sys
import os
from datetime import datetime

def detect_encoding(filepath):
    """Try common Chinese encodings."""
    for enc in ["gb2312", "gbk", "utf-8-sig", "utf-8"]:
        try:
            with open(filepath, encoding=enc) as f:
                f.read(200)
            return enc
        except (UnicodeDecodeError, UnicodeError):
            continue
    return "utf-8"

def read_csv(filepath):
    """Read CSV with auto-detected encoding. Returns (headers, rows)."""
    enc = detect_encoding(filepath)
    with open(filepath, encoding=enc) as f:
        # Sniff dialect
        sample = f.read(4096)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample)
        except csv.Error:
            dialect = "excel"
        reader = csv.DictReader(f, dialect=dialect)
        headers = reader.fieldnames
        rows = [row for row in reader]
    return headers, rows

def is_trades(headers):
    """Detect trade CSV first — more specific signals."""
    h = "".join(headers).lower()
    trade_kw = ["成交日期", "买卖方向", "tradedate", "direction"]
    return any(k in h for k in trade_kw)

def is_holdings(headers):
    """Detect holdings CSV — requires at minimum a quantity column."""
    h = "".join(headers).lower()
    holdings_kw = ["持仓数量", "持股数量", "hold_qty", "volume"]
    return any(k in h for k in holdings_kw)

def normalize_holdings(headers, rows):
    """Normalize holdings CSV to standard format."""
    # Try to map common column names
    col_map = {}
    for h in headers:
        h_lower = h.strip().lower().replace(" ", "")
        if any(k in h_lower for k in ["证券代码", "代码", "code", "symbol"]):
            col_map["code"] = h
        elif any(k in h_lower for k in ["证券名称", "名称", "name", "股票名称"]):
            col_map["name"] = h
        elif any(k in h_lower for k in ["持仓数量", "持股数量", "数量", "volume", "qty", "shares"]):
            col_map["shares"] = h
        elif any(k in h_lower for k in ["成本价", "成本", "cost", "买入均价"]):
            col_map["cost"] = h
        elif any(k in h_lower for k in ["现价", "最新价", "price", "当前价"]):
            col_map["price"] = h
        elif any(k in h_lower for k in ["市值", "market_value", "mv"]):
            col_map["market_value"] = h
        elif any(k in h_lower for k in ["盈亏比", "盈亏比例", "收益率", "pnl_pct", "return%"]):
            col_map["pnl_pct"] = h
        elif any(k in h_lower for k in ["浮动盈亏", "累计盈亏", "pnl", "profit"]):
            col_map["pnl"] = h

    holdings = []
    for row in rows:
        if not row.get(col_map.get("code", ""), "").strip():
            continue
        h = {
            "代码": row.get(col_map.get("code", ""), "").strip(),
            "名称": row.get(col_map.get("name", ""), "").strip(),
            "持仓数量": row.get(col_map.get("shares", ""), "").strip(),
            "成本价": row.get(col_map.get("cost", ""), "").strip(),
            "现价": row.get(col_map.get("price", ""), "").strip(),
            "市值": row.get(col_map.get("market_value", ""), "").strip(),
            "浮动盈亏": row.get(col_map.get("pnl", ""), "").strip(),
            "盈亏比例": row.get(col_map.get("pnl_pct", ""), "").strip(),
        }
        holdings.append(h)
    return holdings

def normalize_trades(headers, rows):
    """Normalize trade history CSV to standard format."""
    col_map = {}
    for h in headers:
        h_lower = h.strip().lower().replace(" ", "")
        if any(k in h_lower for k in ["成交日期", "日期", "date", "时间"]):
            col_map["date"] = h
        elif any(k in h_lower for k in ["证券代码", "代码", "code", "symbol"]):
            col_map["code"] = h
        elif any(k in h_lower for k in ["证券名称", "名称", "name"]):
            col_map["name"] = h
        elif any(k in h_lower for k in ["买卖方向", "方向", "操作", "direction", "side", "type"]):
            col_map["direction"] = h
        elif any(k in h_lower for k in ["成交价格", "价格", "price", "成交价"]):
            col_map["price"] = h
        elif any(k in h_lower for k in ["成交数量", "数量", "volume", "qty"]):
            col_map["shares"] = h
        elif any(k in h_lower for k in ["成交金额", "金额", "amount"]):
            col_map["amount"] = h

    trades = []
    for row in rows:
        if not row.get(col_map.get("code", ""), "").strip():
            continue
        t = {
            "日期": row.get(col_map.get("date", ""), "").strip(),
            "代码": row.get(col_map.get("code", ""), "").strip(),
            "名称": row.get(col_map.get("name", ""), "").strip(),
            "方向": row.get(col_map.get("direction", ""), "").strip(),
            "价格": row.get(col_map.get("price", ""), "").strip(),
            "数量": row.get(col_map.get("shares", ""), "").strip(),
            "金额": row.get(col_map.get("amount", ""), "").strip(),
        }
        trades.append(t)
    return trades

def print_summary(holdings, trades):
    """Print human-readable summary for agent consumption."""
    print("=" * 60)
    print(f"导入时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    if holdings:
        print(f"\n## 持仓 ({len(holdings)} 只)")
        print(f"{'代码':<10} {'名称':<16} {'持仓量':>10} {'成本':>8} {'现价':>8} {'盈亏':>10} {'盈亏%':>8}")
        print("-" * 74)
        for h in holdings:
            print(f"{h['代码']:<10} {h['名称']:<16} {h['持仓数量']:>10} "
                  f"{h['成本价']:>8} {h['现价']:>8} {h['浮动盈亏']:>10} {h['盈亏比例']:>8}")

    if trades:
        print(f"\n## 成交记录 ({len(trades)} 条)")
        print(f"{'日期':<12} {'代码':<10} {'名称':<12} {'方向':<6} {'价格':>8} {'数量':>8} {'金额':>12}")
        print("-" * 72)
        for t in trades:
            print(f"{t['日期']:<12} {t['代码']:<10} {t['名称']:<12} {t['方向']:<6} "
                  f"{t['价格']:>8} {t['数量']:>8} {t['金额']:>12}")

def print_json(holdings, trades):
    """Print machine-readable JSON for programmatic consumption."""
    output = {
        "import_time": datetime.now().isoformat(),
        "holdings_count": len(holdings),
        "trades_count": len(trades),
        "holdings": holdings,
        "trades": trades,
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    files = sys.argv[1:]
    if not files:
        print(__doc__)
        sys.exit(1)

    all_holdings = []
    all_trades = []
    for f in files:
        if not os.path.exists(f):
            print(f"文件不存在: {f}", file=sys.stderr)
            continue
        headers, rows = read_csv(f)
        if is_trades(headers):
            all_trades.extend(normalize_trades(headers, rows))
        elif is_holdings(headers):
            all_holdings.extend(normalize_holdings(headers, rows))
        else:
            print(f"无法识别文件类型: {f} (headers: {headers})", file=sys.stderr)

    print_summary(all_holdings, all_trades)
