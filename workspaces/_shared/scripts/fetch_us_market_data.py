"""
US market data fetcher for ai-sector-strategy + investment-team agents.
Uses yfinance (free, no API key) for US indices and stock quotes.
Usage:
  python3 workspaces/_shared/scripts/fetch_us_market_data.py indices       # US tech indices
  python3 workspaces/_shared/scripts/fetch_us_market_data.py benchmark     # benchmark table
  python3 workspaces/_shared/scripts/fetch_us_market_data.py quote <SYM>   # single stock
  python3 workspaces/_shared/scripts/fetch_us_market_data.py multi_quote <S1> <S2> ...  # batch quotes
  python3 workspaces/_shared/scripts/fetch_us_market_data.py fundamental <SYM>  # PE/PS/PEG/market cap
  python3 workspaces/_shared/scripts/fetch_us_market_data.py watchlist     # AI sector watchlist
"""
import json
import sys

try:
    import yfinance as yf
except ImportError:
    print("ERROR: yfinance not installed. Run: pip3 install yfinance")
    sys.exit(1)

US_INDICES = {
    "NASDAQ": "^IXIC",
    "SOX": "^SOX",
    "SPX": "^GSPC",
    "VIX": "^VIX",
    "QQQ": "QQQ",
}

AI_WATCHLIST = {
    "Mag7": ["AAPL", "MSFT", "GOOGL", "AMZN", "NVDA", "META", "TSLA"],
    "AI_Chips": ["AMD", "AVGO", "MRVL", "MU", "INTC", "QCOM", "TSM"],
    "AI_Software": ["PLTR", "SNOW", "CRM", "NOW", "MDB", "DDOG", "CRWD"],
    "AI_Infra": ["SMCI", "DELL", "HPE", "ANET", "VRT"],
    "AI_App": ["DUOL", "RBRK", "U"],
}


def _get_price_data(ticker):
    """Get current price and previous close for a ticker.
    Uses fast_info (snake_case) first, falls back to info dict (camelCase),
    then tries history for indices.
    """
    t = yf.Ticker(ticker)
    price = None
    prev_close = None

    # Try fast_info (snake_case attributes)
    try:
        fi = t.fast_info
        price = fi.last_price
        prev_close = fi.previous_close
    except Exception:
        pass

    # Fallback to info dict (camelCase keys)
    if price is None or prev_close is None:
        try:
            info = t.info
            if price is None:
                price = info.get('regularMarketPrice') or info.get('currentPrice')
            if prev_close is None:
                prev_close = info.get('regularMarketPreviousClose') or info.get('previousClose')
        except Exception:
            pass

    # Final fallback: use history for indices
    if price is None or prev_close is None:
        try:
            hist = t.history(period="5d")
            if len(hist) >= 2:
                price = float(hist['Close'].iloc[-1])
                prev_close = float(hist['Close'].iloc[-2])
        except Exception:
            pass

    return price, prev_close


def fetch_indices(codes=None):
    """Fetch US index quotes. Returns dict of index data."""
    if codes is None:
        codes = dict(US_INDICES)
    else:
        codes = {k: v for k, v in US_INDICES.items() if v in codes or k in codes}

    data = {}
    for name, ticker in codes.items():
        try:
            price, prev_close = _get_price_data(ticker)
            if price and prev_close:
                change = price - prev_close
                pct = (change / prev_close) * 100
            else:
                change, pct = None, None
            data[name] = {
                "代码": ticker,
                "名称": name,
                "当前": round(price, 2) if price else None,
                "涨跌额": round(change, 2) if change else None,
                "涨跌幅": f"{pct:+.2f}%" if pct is not None else None,
            }
        except Exception as e:
            data[name] = {
                "代码": ticker,
                "名称": name,
                "当前": None,
                "涨跌额": None,
                "涨跌幅": None,
                "错误": str(e)[:80],
            }
    return data


def fetch_quote(symbol):
    """Fetch single stock quote. Returns dict."""
    try:
        sym = symbol.upper()
        price, prev_close = _get_price_data(sym)
        # Get market cap separately from fast_info or info
        market_cap = None
        try:
            t = yf.Ticker(sym)
            market_cap = t.fast_info.market_cap
        except Exception:
            try:
                market_cap = t.info.get('marketCap')
            except Exception:
                pass

        if price and prev_close:
            change = price - prev_close
            pct = (change / prev_close) * 100
        else:
            change, pct = None, None

        # Get name from info
        name = symbol
        try:
            t = yf.Ticker(sym)
            name = t.info.get('shortName') or t.info.get('longName', symbol)
        except Exception:
            pass

        return {
            "代码": sym,
            "名称": name,
            "当前": round(price, 2) if price else None,
            "涨跌额": round(change, 2) if change else None,
            "涨跌幅": f"{pct:+.2f}%" if pct is not None else None,
            "市值": market_cap,
        }
    except Exception as e:
        return {"代码": symbol.upper(), "错误": str(e)[:120]}


def fetch_watchlist():
    """Fetch quotes for all AI watchlist stocks."""
    results = {}
    for category, symbols in AI_WATCHLIST.items():
        results[category] = {}
        for sym in symbols:
            results[category][sym] = fetch_quote(sym)
    return results


def fetch_multi_quote(symbols):
    """Fetch multiple US stock quotes in batch. Returns dict keyed by symbol."""
    results = {}
    for sym in symbols:
        results[sym.upper()] = fetch_quote(sym)
    return results


def fetch_fundamental(symbol):
    """Fetch fundamental data for a US stock from yfinance info dict.
    Returns PE, PS, PEG, market cap, float shares, and sector.
    """
    try:
        sym = symbol.upper()
        t = yf.Ticker(sym)
        info = t.info

        # Market cap
        market_cap = None
        try:
            market_cap = t.fast_info.market_cap
        except Exception:
            market_cap = info.get('marketCap')

        return {
            "代码": sym,
            "名称": info.get('shortName') or info.get('longName', sym),
            "行业": info.get('industry', ''),
            "板块": info.get('sector', ''),
            "市值": market_cap,
            "流通市值": info.get('floatShares'),
            "PE_TTM": info.get('trailingPE'),
            "PE_Forward": info.get('forwardPE'),
            "PS_TTM": info.get('priceToSalesTrailing12Months'),
            "PEG": info.get('pegRatio'),
            "PB": info.get('priceToBook'),
            "营收增长率": info.get('revenueGrowth'),
            "毛利率": info.get('grossMargins'),
            "净利率": info.get('profitMargins'),
            "资产负债率": info.get('debtToEquity'),
            "经营现金流": info.get('operatingCashflow'),
            "自由现金流": info.get('freeCashflow'),
            "Beta": info.get('beta'),
            "52周最高": info.get('fiftyTwoWeekHigh'),
            "52周最低": info.get('fiftyTwoWeekLow'),
            "来源": "yfinance",
        }
    except Exception as e:
        return {"代码": symbol.upper(), "错误": str(e)[:120], "来源": "yfinance"}


def print_indices():
    data = fetch_indices()
    print(f"{'指数':<10} {'当前':>10} {'涨跌幅':>10}")
    print("-" * 32)
    for name in ["NASDAQ", "SOX", "SPX", "VIX", "QQQ"]:
        d = data.get(name, {})
        price = d.get("当前", "N/A")
        pct = d.get("涨跌幅", "N/A")
        print(f"{name:<10} {str(price):>10} {str(pct):>10}")


def print_benchmark():
    data = fetch_indices()
    print("=== US_BENCHMARK_DATA ===")
    for name, d in data.items():
        print(f"{name}: 当前={d.get('当前')} 涨跌幅={d.get('涨跌幅')}")
    print("=== END_US_BENCHMARK_DATA ===")


def print_watchlist():
    results = fetch_watchlist()
    print("=== AI_WATCHLIST_DATA ===")
    for category, stocks in results.items():
        print(f"\n## {category}")
        for sym, d in stocks.items():
            err = d.get("错误", "")
            if err:
                print(f"  {sym}: 错误={err}")
            else:
                print(f"  {sym}: 当前={d.get('当前')} 涨跌幅={d.get('涨跌幅')}")
    print("\n=== END_AI_WATCHLIST_DATA ===")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print_indices()
    elif sys.argv[1] == "indices":
        print_indices()
    elif sys.argv[1] == "benchmark":
        print_benchmark()
    elif sys.argv[1] == "indices_json":
        data = fetch_indices()
        print(json.dumps(data, ensure_ascii=False, indent=2))
    elif sys.argv[1] == "watchlist":
        print_watchlist()
    elif sys.argv[1] == "watchlist_json":
        results = fetch_watchlist()
        print(json.dumps(results, ensure_ascii=False, indent=2))
    elif sys.argv[1] == "quote" and len(sys.argv) >= 3:
        result = fetch_quote(sys.argv[2])
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif sys.argv[1] == "multi_quote" and len(sys.argv) >= 3:
        result = fetch_multi_quote(sys.argv[2:])
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif sys.argv[1] == "fundamental" and len(sys.argv) >= 3:
        result = fetch_fundamental(sys.argv[2])
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("Usage: fetch_us_market_data.py [indices|benchmark|indices_json|watchlist|watchlist_json|quote <SYMBOL>|multi_quote <S1> <S2> ...|fundamental <SYMBOL>]")
