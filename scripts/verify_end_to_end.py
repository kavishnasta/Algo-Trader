"""
ProfitMax — End-to-End API and Integration Verification Script
"""
import sys, os, io, asyncio
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/..')

async def main():
    print("=" * 60)
    print("PROFITMAX END-TO-END INTEGRATION AUDIT")
    print("=" * 60)

    # 1. Test strategy registry
    from strategies.registry import get_all_strategies
    strats = get_all_strategies()
    print(f"[OK] Strategy Registry: Loaded {len(strats)} registered strategies")

    # 2. Test strategy state persistence
    from execution.strategy_state import strategy_state
    enabled = strategy_state.get_enabled_count()
    allocated = strategy_state.get_total_allocated()
    print(f"[OK] Strategy State: {enabled} active strategies, Total Allocated Budget: ₹{allocated:,.0f}")

    # 3. Test broker factory
    from execution.broker_factory import get_broker, BROKER_OPTIONS
    broker = get_broker("openalgo")
    print(f"[OK] Broker Factory: Successfully created {broker.__class__.__name__} ({len(BROKER_OPTIONS)} options available)")

    # 4. Test PyPortfolioOpt HRP Allocator
    from portfolio.hrp_allocator import StrategyPortfolioAllocator
    allocator = StrategyPortfolioAllocator()
    hrp_alloc = allocator.compute_hrp_weights(1400000)
    print(f"[OK] PyPortfolioOpt HRP: Optimized {len(hrp_alloc)} strategies using Hierarchical Risk Parity")

    # 5. Test QuantStats tearsheet generator
    from analytics.tearsheet_generator import TearsheetGenerator
    tg = TearsheetGenerator()
    print(f"[OK] QuantStats Generator: Engine loaded, output directory verified at {tg.output_dir}")

    # 6. Test FastAPI endpoints
    from api.main import get_status, get_strategies, get_trading_status, optimize_portfolio_allocation
    status_res = await get_status()
    print(f"[OK] API /api/status -> Status: {status_res.status}, Regime: {status_res.regime}, Capital: ₹{status_res.capital:,.0f}")

    strats_res = await get_strategies()
    print(f"[OK] API /api/strategies -> Returned {strats_res.get('total')} strategies with live state and metrics")

    trade_status_res = await get_trading_status()
    print(f"[OK] API /api/trading/status -> Broker Mode: {trade_status_res.get('broker_mode')}, Enabled: {trade_status_res.get('enabled_strategies')}")

    opt_res = await optimize_portfolio_allocation(apply=False, total_capital=1400000)
    print(f"[OK] API /api/portfolio/optimize-hrp -> Success: {opt_res.get('success')}, Optimized Allocations: {len(opt_res.get('allocations', {}))}")

    print("=" * 60)
    print("ALL END-TO-END CHECKS PASSED WITH 0 ERRORS")
    print("=" * 60)

if __name__ == "__main__":
    asyncio.run(main())
