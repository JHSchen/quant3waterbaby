"""
Longbridge portfolio data fetcher for review-ask-agent.
Fetches real holdings, account balance, and trade history from Longbridge API.

Authentication via environment variables or .env file:
  LONGBRIDGE_APP_KEY      - App key from Longbridge Open Platform
  LONGBRIDGE_APP_SECRET   - App secret
  LONGBRIDGE_ACCESS_TOKEN - Access token

Usage:
  python3 workspaces/_shared/scripts/fetch_longbridge_data.py holdings   # current positions
  python3 workspaces/_shared/scripts/fetch_longbridge_data.py balance    # account balance
  python3 workspaces/_shared/scripts/fetch_longbridge_data.py trades     # trade history (90 days)
  python3 workspaces/_shared/scripts/fetch_longbridge_data.py all        # everything above
  python3 workspaces/_shared/scripts/fetch_longbridge_data.py summary    # Phase 0 diagnostic summary
"""
import json
import os
import sys
from datetime import datetime, timedelta


def get_trade_context():
    from longbridge.openapi import Config, TradeContext
    config = Config.from_apikey_env()
    return TradeContext(config)


def get_holdings(ctx):
    """Fetch all stock and fund positions."""
    print("# 当前持仓\n")

    # Stock positions
    stock_resp = ctx.stock_positions()
    stocks = []
    if hasattr(stock_resp, 'channels') and stock_resp.channels:
        for ch in stock_resp.channels:
            if hasattr(ch, 'positions') and ch.positions:
                stocks.extend(ch.positions)

    # Fund positions
    fund_resp = ctx.fund_positions()
    funds = []
    if hasattr(fund_resp, 'channels') and fund_resp.channels:
        for ch in fund_resp.channels:
            if hasattr(ch, 'positions') and ch.positions:
                funds.extend(ch.positions)

    all_holdings = []

    if stocks:
        print("## 股票持仓\n")
        print("| 代码 | 名称 | 市场 | 持仓量 | 成本价 | 币种 |")
        print("|------|------|------|--------|--------|------|")
        for p in stocks:
            print(f"| {p.symbol} | {p.symbol_name} | {p.market} | {p.quantity} | {p.cost_price} | {p.currency} |")
            all_holdings.append({
                "type": "stock",
                "symbol": p.symbol,
                "name": p.symbol_name,
                "market": str(p.market),
                "quantity": float(p.quantity),
                "cost_price": float(p.cost_price),
                "currency": str(p.currency),
            })
    else:
        print("_No stock positions_\n")

    if funds:
        print("\n## 基金持仓\n")
        print("| 代码 | 名称 | 持仓量 | 成本价 | 币种 |")
        print("|------|------|--------|--------|------|")
        for p in funds:
            print(f"| {p.symbol} | {p.symbol_name} | {p.quantity} | {p.cost_price} | {p.currency} |")
            all_holdings.append({
                "type": "fund",
                "symbol": p.symbol,
                "name": p.symbol_name,
                "quantity": float(p.quantity),
                "cost_price": float(p.cost_price),
                "currency": str(p.currency),
            })
    else:
        print("_No fund positions_\n")

    print(f"\n> 共 {len(all_holdings)} 个持仓\n")
    return all_holdings


def get_balance(ctx):
    """Fetch account balance."""
    print("# 账户资产\n")
    bal_list = ctx.account_balance()
    balance = bal_list[0] if bal_list else None
    if not balance:
        print("无法获取账户余额")
        return None

    print(f"- 总资产 (net_assets): {balance.net_assets} {balance.currency}")
    print(f"- 现金 (total_cash): {balance.total_cash} {balance.currency}")
    print(f"- 购买力 (buy_power): {balance.buy_power} {balance.currency}")
    print(f"- 初始保证金: {balance.init_margin}")
    print(f"- 维持保证金: {balance.maintenance_margin}")
    print(f"- 风险等级: {balance.risk_level}")
    print(f"- 币种: {balance.currency}")

    if balance.cash_infos:
        print("\n现金明细:")
        for cash in balance.cash_infos:
            print(f"  {cash.currency}: {cash.available} / {cash.total}")

    # Cash to total ratio
    try:
        total = float(balance.net_assets)
        cash_total = float(balance.total_cash)
        ratio = (cash_total / total * 100) if total > 0 else 0
        print(f"\n现金占比: {ratio:.1f}%")
    except Exception:
        pass

    return balance


def get_trades(ctx, days=90):
    """Fetch historical orders and executions."""
    print(f"# 近 {days} 天交易记录\n")

    from_date = datetime.now() - timedelta(days=days)

    try:
        orders = ctx.history_orders(
            from_date=from_date.strftime("%Y-%m-%d"),
            to_date=datetime.now().strftime("%Y-%m-%d"),
        )
        # orders may return list or object with channels
        order_list = []
        if isinstance(orders, list):
            order_list = orders
        elif hasattr(orders, 'channels') and orders.channels:
            for ch in orders.channels:
                if hasattr(ch, 'orders') and ch.orders:
                    order_list.extend(ch.orders)

        if order_list:
            print(f"## 历史订单 ({len(order_list)} 笔)\n")
            print("| 时间 | 代码 | 名称 | 方向 | 价格 | 数量 | 状态 |")
            print("|------|------|------|------|------|------|------|")
            for o in order_list:
                direction = "买入" if hasattr(o, 'side') and str(o.side) == 'Buy' else "卖出"
                print(f"| {o.time} | {o.symbol} | {o.symbol_name} | {direction} | {o.price} | {o.quantity} | {o.status} |")
        else:
            print("_No orders found_\n")
    except Exception as e:
        print(f"获取订单失败: {e}\n")
    except Exception as e:
        print(f"获取订单失败: {e}\n")

    try:
        executions = ctx.history_executions(
            from_date=from_date.strftime("%Y-%m-%d"),
            to_date=datetime.now().strftime("%Y-%m-%d"),
        )
        exec_list = []
        if isinstance(executions, list):
            exec_list = executions
        elif hasattr(executions, 'channels') and executions.channels:
            for ch in executions.channels:
                if hasattr(ch, 'executions') and ch.executions:
                    exec_list.extend(ch.executions)

        if exec_list:
            print(f"\n## 成交记录 ({len(exec_list)} 笔)\n")
            print("| 时间 | 代码 | 名称 | 方向 | 价格 | 数量 |")
            print("|------|------|------|------|------|------|")
            for e in exec_list:
                direction = "买入" if hasattr(e, 'side') and str(e.side) == 'Buy' else "卖出"
                print(f"| {e.time} | {e.symbol} | {e.symbol_name} | {direction} | {e.price} | {e.quantity} |")
        else:
            print("_No executions found_\n")
    except Exception as e:
        print(f"获取成交失败: {e}\n")


def get_summary(ctx):
    """Phase 0 diagnostic summary — objective performance snapshot."""
    print("# Phase 0 客观数据摘要\n")
    print(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    # Balance (returns list, get first item)
    bal_list = ctx.account_balance()
    balance = bal_list[0] if bal_list else None
    if not balance:
        print("无法获取账户余额")
        return
    total_assets = float(balance.net_assets)
    total_cash = float(balance.total_cash)
    cash_ratio = (total_cash / total_assets * 100) if total_assets > 0 else 0

    print("## 资产概览")
    print(f"- 总资产: {total_assets:,.2f} {balance.currency}")
    print(f"- 现金: {total_cash:,.2f} ({cash_ratio:.1f}%)")
    print(f"- 已部署: {total_assets - total_cash:,.2f} ({100 - cash_ratio:.1f}%)")

    # Holdings — iterate through channels to get positions
    stock_resp = ctx.stock_positions()
    all_stocks = []
    if hasattr(stock_resp, 'channels') and stock_resp.channels:
        for ch in stock_resp.channels:
            if hasattr(ch, 'positions') and ch.positions:
                all_stocks.extend(ch.positions)

    fund_resp = ctx.fund_positions()
    all_funds = []
    if hasattr(fund_resp, 'channels') and fund_resp.channels:
        for ch in fund_resp.channels:
            if hasattr(ch, 'positions') and ch.positions:
                all_funds.extend(ch.positions)

    total_holdings = len(all_stocks) + len(all_funds)

    print(f"\n## 持仓概览")
    print(f"- 股票: {len(all_stocks)} 只")
    if all_stocks:
        for s in all_stocks:
            print(f"  - {s.symbol_name} ({s.symbol}) x{s.quantity} @{s.cost_price} {s.currency}")
    print(f"- 基金: {len(all_funds)} 只")
    if all_funds:
        for f in all_funds:
            print(f"  - {f.symbol_name} ({f.symbol}) x{f.quantity} @{f.cost_price} {f.currency}")
    print(f"- 总持仓数: {total_holdings}")

    # Market distribution
    if all_stocks:
        markets = {}
        for s in all_stocks:
            m = str(s.market)
            markets[m] = markets.get(m, 0) + 1
        print(f"\n## 市场分布")
        for m, count in markets.items():
            print(f"- {m}: {count} 只")

    print(f"\n> 以上数据来自长桥 API，不包含主观解读。")


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 fetch_longbridge_data.py [holdings|balance|trades|all|summary]")
        sys.exit(1)

    cmd = sys.argv[1]
    ctx = get_trade_context()

    if cmd == "holdings":
        get_holdings(ctx)
    elif cmd == "balance":
        get_balance(ctx)
    elif cmd == "trades":
        days = int(sys.argv[2]) if len(sys.argv) > 2 else 90
        get_trades(ctx, days)
    elif cmd == "all":
        get_balance(ctx)
        print("\n---\n")
        get_holdings(ctx)
        print("\n---\n")
        get_trades(ctx)
    elif cmd == "summary":
        get_summary(ctx)
    else:
        print(f"Unknown command: {cmd}")
        sys.exit(1)


if __name__ == "__main__":
    main()
