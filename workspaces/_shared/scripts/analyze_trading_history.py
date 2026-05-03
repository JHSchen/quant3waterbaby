"""
Week 1 — Data-Driven Trade Review (数据驱动的复盘)
Analyze past trading history from Longbridge API.
Computes P&L by symbol, monthly performance, and pattern detection.

Usage:
  python3 workspaces/_shared/scripts/analyze_trading_history.py
"""

import json
import sys
from datetime import datetime, timedelta
from collections import defaultdict
from longbridge.openapi import Config, TradeContext


def fmt_usd(v):
    return f"${v:+,.0f}"


def analyze():
    config = Config.from_apikey_env()
    ctx = TradeContext(config)

    # ── Fetch in monthly chunks to bypass 1,000 order API cap ──
    chunk_start = datetime(2025, 8, 1)
    chunk_end = min(datetime.now(), datetime(2026, 5, 3))

    seen_ids = set()
    orders = []
    current = chunk_start
    while current < chunk_end:
        next_month = current.replace(day=28) + timedelta(days=4)  # force into next month
        chunk_to = min(next_month.replace(day=1), chunk_end)
        try:
            raw = ctx.history_orders(start_at=current, end_at=chunk_to)
            chunk_orders = []
            if isinstance(raw, list):
                chunk_orders = raw
            elif hasattr(raw, 'channels') and raw.channels:
                for ch in raw.channels:
                    if hasattr(ch, 'orders') and ch.orders:
                        chunk_orders.extend(ch.orders)
            for o in chunk_orders:
                oid = str(o.order_id)
                if oid not in seen_ids:
                    seen_ids.add(oid)
                    orders.append(o)
        except Exception as e:
            print(f"  (fetch {current.strftime('%Y-%m')} failed: {e})")
        current = chunk_to

    if not orders:
        print("No orders found.")
        return

    print(f"# 2025-2026 交易真相\n")

    # ── Parse and sort by time ──
    recent = []
    for o in orders:
        try:
            dt = datetime.strptime(str(o.submitted_at)[:19], "%Y-%m-%d %H:%M:%S")
            recent.append((dt, o))
        except:
            continue
    recent.sort(key=lambda x: x[0])
    print(f"分析区间: {recent[0][0].strftime('%Y-%m-%d')} — {recent[-1][0].strftime('%Y-%m-%d')}")
    print(f"总订单数: {len(recent)} 笔（去重后）\n")

    # ═══════════════════════════════════════════
    # 1. Order summary stats
    # ═══════════════════════════════════════════
    buys = [(t, o) for t, o in recent if str(o.side) == 'OrderSide.Buy']
    sells = [(t, o) for t, o in recent if str(o.side) == 'OrderSide.Sell']
    filled = [(t, o) for t, o in recent if hasattr(o, 'status') and 'Filled' in str(o.status)]

    print("## 1. 基本统计\n")
    print(f"| 指标 | 数值 |")
    print(f"|------|------|")
    print(f"| 总订单 | {len(recent)} 笔 |")
    print(f"| 买入 | {len(buys)} 笔 |")
    print(f"| 卖出 | {len(sells)} 笔 |")
    print(f"| 成交 | {len(filled)} 笔 |")
    print(f"| 涉及标的 | {len(set(o.symbol for _, o in recent))} 个 |")
    print(f"| 当前仍持有 | {len(get_current_holdings(ctx))} 个 |")

    # ═══════════════════════════════════════════
    # 2. P&L by symbol (FIFO matching using filled orders)
    # ═══════════════════════════════════════════
    print("\n## 2. 按标的 P&L（FIFO 法估算）\n")

    # Use filled orders with executed_price for P&L
    # Filter to orders that have both side and executed_price
    filled_orders = []
    for t, o in recent:
        if hasattr(o, 'status') and 'Filled' in str(o.status):
            try:
                exec_price = float(o.executed_price) if hasattr(o, 'executed_price') and o.executed_price else None
                exec_qty = float(o.executed_quantity) if hasattr(o, 'executed_quantity') and o.executed_quantity else float(o.quantity) if hasattr(o, 'quantity') else None
                if exec_price and exec_qty:
                    filled_orders.append((t, o, exec_price, exec_qty))
            except (ValueError, TypeError):
                continue

    # Group filled orders by symbol
    symbol_orders = defaultdict(list)
    for t, o, exec_price, exec_qty in filled_orders:
        symbol_orders[o.symbol].append((t, o, exec_price, exec_qty))

    symbol_pnl = defaultdict(float)
    symbol_trades = defaultdict(int)

    for sym, ords in symbol_orders.items():
        ords.sort(key=lambda x: x[0])  # sort by time

        # Separate buys and sells
        buys = []
        sells = []
        for t, o, price, qty in ords:
            side_str = str(o.side)
            if 'Buy' in side_str:
                buys.append((t, o, price, qty))
            elif 'Sell' in side_str:
                sells.append((t, o, price, qty))

        # FIFO match
        buy_idx = 0
        buy_remaining = [b[3] for b in buys]  # track remaining qty per buy
        for t, o, sell_price, sell_qty in sells:
            remaining_sell = sell_qty
            while remaining_sell > 0.001 and buy_idx < len(buys):
                matched = min(remaining_sell, buy_remaining[buy_idx])
                buy_price = buys[buy_idx][2]
                pnl = matched * (sell_price - buy_price)
                symbol_pnl[sym] += pnl
                symbol_trades[sym] += 1
                remaining_sell -= matched
                buy_remaining[buy_idx] -= matched
                if buy_remaining[buy_idx] <= 0.001:
                    buy_idx += 1

    # Show top/bottom symbols
    ranked = sorted(symbol_pnl.items(), key=lambda x: x[1], reverse=True)
    print("| 标的 | 名称 | 交易笔数 | 估算 P&L |")
    print("|------|------|---------|---------|")
    holdings = {s.symbol: s for s in get_current_holdings(ctx)}
    for sym, pnl in ranked:
        name = sym
        if sym in holdings:
            name = holdings[sym].symbol_name
        else:
            for _, o in recent:
                if o.symbol == sym and hasattr(o, 'stock_name') and o.stock_name:
                    name = o.stock_name
                    break
        flag = " 📌持有" if sym in holdings else ""
        print(f"| {sym} | {name} | {symbol_trades[sym]} | {fmt_usd(pnl)}{flag} |")

    total_pnl = sum(symbol_pnl.values())
    print(f"\n> 总已实现盈亏（FIFO估算）: **{fmt_usd(total_pnl)}**")

    # ═══════════════════════════════════════════
    # 3. Monthly activity
    # ═══════════════════════════════════════════
    print("\n## 3. 月度交易频率\n")

    monthly_count = defaultdict(int)
    monthly_symbols = defaultdict(set)
    for t, o in recent:
        m = t.strftime('%Y-%m')
        monthly_count[m] += 1
        monthly_symbols[m].add(o.symbol)

    print("| 月份 | 订单数 | 活跃标的数 |")
    print("|------|--------|----------|")
    for m in sorted(monthly_count.keys()):
        print(f"| {m} | {monthly_count[m]} | {len(monthly_symbols[m])} |")

    # ═══════════════════════════════════════════
    # 4. Short-term trading detection
    # ═══════════════════════════════════════════
    print("\n## 4. 短线交易检测\n")

    # Find symbols with buy-then-sell within N days
    symbol_events = defaultdict(list)
    for t, o in recent:
        symbol_events[o.symbol].append((t, o))

    short_term_count = 0
    for sym, events in symbol_events.items():
        events.sort(key=lambda x: x[0])
        for i in range(len(events) - 1):
            t1, o1 = events[i]
            t2, o2 = events[i + 1]
            if str(o1.side) == 'OrderSide.Buy' and str(o2.side) == 'OrderSide.Sell':
                delta = (t2 - t1).days
                if delta <= 7:
                    short_term_count += 1

    print(f"- 持仓 < 7 天的买卖配对: {short_term_count} 次")
    total_pairs = len([o for _, o in recent if str(o.side) == 'OrderSide.Sell'])
    if total_pairs > 0:
        st_pct = short_term_count / total_pairs * 100
        print(f"- 短线交易占比: {st_pct:.0f}%（卖出中有 {short_term_count} 次持仓不足 7 天）")
    print(f"- 持仓 < 3 天的卖出配对: {sum(1 for sym, evts in symbol_events.items() for i in range(len(evts)-1) if str(evts[i][1].side)=='OrderSide.Buy' and str(evts[i+1][1].side)=='OrderSide.Sell' and (evts[i+1][0]-evts[i][0]).days<=3)} 次")

    # ═══════════════════════════════════════════
    # 5. Leveraged ETF check
    # ═══════════════════════════════════════════
    print("\n## 5. 杠杆/反向 ETF 交易\n")
    leveraged = ['AMZU', 'BABX', 'GGLL', 'MVLL', 'NVDL', 'TSLL', 'QLD', 'SPY', 'QQQ']
    lev_found = [(t, o) for t, o in recent if o.symbol in leveraged]
    if lev_found:
        lev_by_sym = defaultdict(list)
        for t, o in lev_found:
            lev_by_sym[o.symbol].append((t, o))
        print("| 标的 | 笔数 | 首笔 | 末笔 |")
        print("|------|------|------|------|")
        for sym in sorted(lev_by_sym.keys()):
            evts = lev_by_sym[sym]
            print(f"| {sym} | {len(evts)} | {evts[0][0].strftime('%Y-%m-%d')} | {evts[-1][0].strftime('%Y-%m-%d')} |")
    else:
        print("_无杠杆 ETF 交易_")

    # ═══════════════════════════════════════════
    # 6. Churn analysis
    # ═══════════════════════════════════════════
    print("\n## 6. 换手率分析\n")

    traded_symbols = set(o.symbol for _, o in recent)
    current_holdings_set = set(h.symbol for h in get_current_holdings(ctx))
    dropped = traded_symbols - current_holdings_set
    print(f"- 交易过的标的: {len(traded_symbols)} 个")
    print(f"- 当前仍持有: {len(current_holdings_set)} 个")
    print(f"- 已清仓: {len(dropped)} 个 ({len(dropped)/len(traded_symbols)*100:.0f}%)")

    # ═══════════════════════════════════════════
    # 7. Key takeaways
    # ═══════════════════════════════════════════
    print("\n---")
    print("\n## 7. 需要你回答\n")
    print("1. 盈亏 Top 3 和 Bottom 3 的交易，你还记得当时的论断吗？")
    print("2. 短线交易占比如果 > 30%，你同意'这不是持有型策略'这个判断吗？")
    print("3. 杠杆 ETF 是否继续作为你策略工具箱的一部分？")


def get_current_holdings(ctx):
    """Get list of currently held stocks."""
    holdings = []
    try:
        resp = ctx.stock_positions()
        if hasattr(resp, 'channels') and resp.channels:
            for ch in resp.channels:
                if hasattr(ch, 'positions') and ch.positions:
                    holdings.extend(ch.positions)
    except:
        pass
    return holdings


if __name__ == "__main__":
    analyze()
