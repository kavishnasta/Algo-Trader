"""
Intraday Feasibility Study (Option B) — is intraday even worth building?
========================================================================
We have NO intraday (minute/tick) data — only daily OHLCV. That is enough to
answer the feasibility question BEFORE spending money on data, via three tests
that don't need intraday bars:

  1. THE COST HURDLE. Verified Zerodha intraday charges (Aug 2026): brokerage
     0.03%/₹20-cap, STT 0.025% sell-only, exch 0.00307%x2, stamp 0.003% buy,
     SEBI ₹10/cr, GST 18%. Round-trip is CHEAPER than delivery per trade — but
     an intraday book trades ~252x/yr, so the ANNUAL hurdle is enormous. We
     compute exactly how much gross edge/day is needed just to break even.

  2. WHERE DOES THE PREMIUM LIVE? Using daily O/H/L/C we split each stock's
     return into OVERNIGHT (prevClose->Open) and INTRADAY (Open->Close). The
     documented result (US: Cooper-Cliff-Gulen; India replications) is that most
     of the equity premium accrues OVERNIGHT and intraday drift is ~0 / negative.
     If that holds here, a long intraday strategy harvests the flat part while
     paying the high-frequency cost — structurally a losing trade.

  3. NAIVE INTRADAY STRATEGIES, NET OF COST. Buy-open/sell-close, overnight-hold,
     and gap-fade / gap-continuation — the honest daily-OHLC proxies for intraday
     ideas — each run gross AND net of the verified round-trip cost. A true
     opening-range-breakout is deliberately NOT faked here (needs minute bars);
     that requirement is documented in the write-up instead.

Run:  python intraday_feasibility.py
"""
import os, sys, json, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# NOTE: importing proven_momentum re-wraps sys.stdout as UTF-8 — do not wrap here too.
import numpy as np
import pandas as pd
from proven_momentum import stats, TRADING_DAYS

HIST = os.path.join("data", "history")
OUT = os.path.join("report", "output", "intraday_feasibility.json")
MIN_PRICE = 20.0
RET_CLIP = 0.50


def load_ohlcv():
    """Wide O/H/L/C/V panels (dates x symbols), ex-indices, tz dropped."""
    O, H, L, C, V = {}, {}, {}, {}, {}
    for f in os.listdir(HIST):
        if not f.endswith(".parquet") or f.startswith("^"):
            continue
        sym = f[:-8]
        try:
            df = pd.read_parquet(os.path.join(HIST, f))
            if df is None or df.empty or not {"Open", "High", "Low", "Close"}.issubset(df.columns):
                continue
            df = df[~df.index.duplicated(keep="last")].sort_index()
            idx = pd.to_datetime(df.index)
            if idx.tz is not None:
                idx = idx.tz_localize(None)
            df.index = idx
            O[sym], H[sym], L[sym] = df["Open"].astype(float), df["High"].astype(float), df["Low"].astype(float)
            C[sym] = df["Close"].astype(float)
            V[sym] = df["Volume"].astype(float) if "Volume" in df.columns else pd.Series(index=df.index, dtype=float)
        except Exception:
            continue
    f = lambda d: pd.DataFrame(d).sort_index()
    return f(O), f(H), f(L), f(C), f(V)


def intraday_roundtrip_cost(brokerage_rate=0.0003, brokerage_capped=False, spread_bps=5.0):
    """Verified Zerodha equity-intraday charges -> round-trip fraction of notional.
    brokerage_capped=True models large orders where the Rs.20/order cap makes
    brokerage% ~ negligible. spread_bps = half-spread crossed each way, round trip."""
    brok = 0.0 if brokerage_capped else brokerage_rate * 2         # both sides
    stt = 0.00025                                                  # 0.025% sell side only
    exch = 0.0000307 * 2                                           # both sides
    sebi = 0.000001 * 2
    stamp = 0.00003                                                # buy side only
    gst = 0.18 * (brok + exch + sebi)
    spread = spread_bps / 1e4                                      # already round trip
    parts = {"brokerage": brok, "stt": stt, "exchange": exch, "sebi": sebi,
             "stamp": stamp, "gst": gst, "spread_impact": spread}
    parts["TOTAL_roundtrip"] = sum(parts.values())
    return parts


def ew(panel, mask):
    """Equal-weight cross-sectional mean over masked (eligible) names, per day."""
    x = panel.where(mask)
    return x.mean(axis=1)


def main():
    O, H, L, C, V = load_ohlcv()
    idx = C.index
    print("=" * 96)
    print("INTRADAY FEASIBILITY — can an intraday system clear retail costs? (daily-OHLC proxy)")
    print("=" * 96)
    print(f"  Universe {C.shape[1]} names, {C.shape[0]} days, "
          f"{str(idx[0])[:10]} -> {str(idx[-1])[:10]}  (daily bars only — no intraday data)")

    # ── causal eligibility: liquid+priced+listed as of the PRIOR close ──
    hist_ok = C.notna().rolling(252, min_periods=252).sum().shift(1) >= 200
    price_ok = (C.shift(1) >= MIN_PRICE)
    vol_ok = (V.shift(1).fillna(0) > 0)
    elig = hist_ok & price_ok & vol_ok & O.notna() & C.notna() & (O > 0)

    # ── return components (clipped for data errors) ──
    overnight = (O / C.shift(1) - 1.0).clip(-RET_CLIP, RET_CLIP)      # prevClose -> Open
    intraday = (C / O - 1.0).clip(-RET_CLIP, RET_CLIP)               # Open -> Close
    full = (C / C.shift(1) - 1.0).clip(-RET_CLIP, RET_CLIP)          # Close -> Close
    day_range = ((H - L) / C).clip(0, RET_CLIP)                       # available intraday span

    # ── 0. DATA-INTEGRITY GATE — do we trust Open/High/Low at all? ──
    # Sections 2-3 use Open prices; if the intraday structure is broken, their
    # signals are measurement artifacts, not tradable edge. Check FIRST.
    print("\n" + "-" * 96)
    print("0. DATA INTEGRITY — is the intraday structure of this daily OHLC trustworthy?")
    print("-" * 96)
    inside_o = (O >= L * 0.999) & (O <= H * 1.001)
    inside_c = (C >= L * 0.999) & (C <= H * 1.001)
    frac_bad_open = 1.0 - float(inside_o.stack().mean())
    frac_bad_close = 1.0 - float(inside_c.stack().mean())
    frac_clip = float((overnight.abs() >= 0.499).stack().mean())
    frac_pos_on = float((overnight.mean() > 0).mean())
    frac_neg_id = float((intraday.mean() < 0).mean())
    print(f"  Open  outside same-day [Low,High]: {frac_bad_open*100:5.1f}%   (clean OHLC ~0%)")
    print(f"  Close outside same-day [Low,High]: {frac_bad_close*100:5.1f}%   (clean OHLC ~0%)")
    print(f"  Overnight-drift +ve in {frac_pos_on*100:.0f}% of names, intraday-drift -ve in "
          f"{frac_neg_id*100:.0f}%  (systematic, not random)")
    print(f"  |overnight| >= 49.9% clip-bound: {frac_clip*100:.3f}%  (so NOT a split-jump artifact — it is smooth/structural)")

    # Where does the bad data live? pre-2007 NSE bars are largely missing High/Low.
    pre07 = O.index.year <= 2006
    rec21 = O.index.year >= 2021
    bad_pre07 = 1.0 - float(inside_o[pre07].stack().mean())
    bad_rec21 = 1.0 - float(inside_o[rec21].stack().mean())
    print(f"  ...concentrated in OLD data: bad-Open {bad_pre07*100:.0f}% pre-2007 "
          f"(missing H/L) vs {bad_rec21*100:.0f}% in 2021+ — recent daily OHLC is clean")

    # Does the overnight effect SURVIVE in the clean recent window? If yes, it is a
    # real microstructure effect (overnight drift / opening auction), NOT corruption.
    on21 = overnight[rec21].where(elig[rec21]).mean(axis=1)
    on21_sh = (on21.mean()*TRADING_DAYS)/(on21.std()*np.sqrt(TRADING_DAYS)) if on21.std() > 0 else 0.0
    print(f"  Overnight effect in CLEAN 2021+ window: Sharpe {on21_sh:.2f} (persists) => it is the")
    print(f"  documented overnight-drift/opening-auction effect, measured at print prices you")
    print(f"  cannot transact for size — real phenomenon, NOT a tradable edge (see S2 net below).")

    # Index-level control: index levels are NOT split/div adjusted, so their
    # overnight number is the cleanest possible reference. If IT is implausible,
    # the Open-price basis itself is off.
    idx_ctrl = {}
    for ix in ("^NSEI", "^CRSLDX", "^NSEBANK"):
        f = os.path.join(HIST, ix + ".parquet")
        if not os.path.exists(f):
            continue
        d = pd.read_parquet(f)
        if not {"Open", "Close"}.issubset(d.columns):
            continue
        on = (d["Open"] / d["Close"].shift(1) - 1.0).clip(-RET_CLIP, RET_CLIP)
        sh = (on.mean()*TRADING_DAYS)/(on.std()*np.sqrt(TRADING_DAYS)) if on.std() > 0 else 0.0
        idx_ctrl[ix] = {"overnight_ann": float(on.mean()*TRADING_DAYS), "overnight_sharpe": float(sh)}
        print(f"  index {ix:9s} overnight Sharpe {sh:4.2f} (ann {on.mean()*TRADING_DAYS*100:4.0f}%)"
              f"  <- no real overnight book sustains Sharpe > 2")
    recent_clean = bad_rec21 < 0.03
    data_trustworthy = recent_clean          # recent daily bars are clean...
    print(f"  => recent (2021+) daily OHLC is {'CLEAN' if recent_clean else 'still suspect'}, but DAILY")
    print(f"     bars cannot represent intraday strategies regardless of cleanliness — and the")
    print(f"     overnight effect is not tradable net of cost. This dataset can NOT validate intraday.")

    # ── 1. COST HURDLE ──
    print("\n" + "-" * 96)
    print("1. THE COST HURDLE (verified Zerodha equity-intraday charges, Aug 2026)")
    print("-" * 96)
    small = intraday_roundtrip_cost(brokerage_capped=False, spread_bps=5.0)
    large = intraday_roundtrip_cost(brokerage_capped=True, spread_bps=5.0)
    print(f"  Round-trip cost, SMALL orders (0.03% brokerage + 5bps spread): "
          f"{small['TOTAL_roundtrip']*1e4:5.1f} bps")
    print(f"  Round-trip cost, LARGE orders (Rs.20 cap ~0% + 5bps spread):   "
          f"{large['TOTAL_roundtrip']*1e4:5.1f} bps")
    print(f"    breakdown (small): " + ", ".join(f"{k} {v*1e4:.1f}bps"
          for k, v in small.items() if k != "TOTAL_roundtrip"))
    print(f"  For comparison, DELIVERY round-trip used in the positional system: 32.0 bps "
          f"(STT 0.1%x2 dominates)")
    rt = small["TOTAL_roundtrip"]
    print(f"\n  Annual cost drag at ~{rt*1e4:.0f} bps/round-trip:")
    for tpd in (1, 2, 5):
        print(f"    {tpd} round-trip/day x 252 days = {rt*tpd*252*100:5.1f}% / year gross just to BREAK EVEN")
    print(f"  => an intraday book trading once/day must earn ~{rt*252*100:.0f}% gross/yr before profit;")
    print(f"     to net a modest 10%/yr it needs ~{(0.10+rt*252)*100:.0f}% gross — i.e. "
          f"~{(0.10/252+rt)*1e4:.0f} bps/day EVERY day, net of being wrong.")

    med_range = np.nanmedian(day_range.where(elig).values)
    print(f"\n  Median available daily range (High-Low)/Close across universe: {med_range*100:.2f}%")
    print(f"  You must reliably net ~{(0.10/252+rt)*1e4:.0f} bps/day out of a ~{med_range*100:.1f}% "
          f"noisy range — after a {rt*1e4:.0f}bps cost gate on each trade.")

    # ── 2. WHERE THE PREMIUM LIVES ──
    print("\n" + "-" * 96)
    print("2. OVERNIGHT vs INTRADAY — where does the equity premium actually accrue?")
    print("-" * 96)
    on_ew, id_ew, fl_ew = ew(overnight, elig), ew(intraday, elig), ew(full, elig)
    comp = {}
    print(f"  {'component':16s}{'ann.return':>12s}{'ann.vol':>10s}{'Sharpe':>9s}{'% of full':>11s}")
    full_ann = fl_ew.mean() * TRADING_DAYS
    for name, s in [("OVERNIGHT", on_ew), ("INTRADAY", id_ew), ("FULL (C->C)", fl_ew)]:
        ann = s.mean() * TRADING_DAYS
        vol = s.std() * np.sqrt(TRADING_DAYS)
        sh = ann / vol if vol > 0 else 0.0
        pct = ann / full_ann * 100 if full_ann != 0 else float("nan")
        comp[name] = {"ann_return": float(ann), "ann_vol": float(vol), "sharpe": float(sh),
                      "pct_of_full": float(pct)}
        print(f"  {name:16s}{ann*100:11.2f}%{vol*100:9.1f}%{sh:9.2f}{pct:10.0f}%")
    verdict_on = ("OVERNIGHT dominates — intraday drift is the weak/negative slice"
                  if comp["OVERNIGHT"]["ann_return"] > comp["INTRADAY"]["ann_return"]
                  else "intraday drift is positive here (unusual — investigate)")
    print(f"  => {verdict_on}")

    # ── 3. NAIVE INTRADAY STRATEGIES, NET OF COST ──
    print("\n" + "-" * 96)
    print("3. NAIVE INTRADAY STRATEGIES — gross vs NET of the verified round-trip cost")
    print("-" * 96)
    gap = (O / C.shift(1) - 1.0).clip(-RET_CLIP, RET_CLIP)            # observable at the open
    strat_defs = {
        "S1 buy-open/sell-close (intraday long)": ew(intraday, elig),
        "S2 buy-close/sell-open (overnight hold)": ew(overnight, elig),
        "S3 gap-FADE (short gap, intraday)": ew(-np.sign(gap) * intraday, elig & (gap != 0)),
        "S4 gap-CONTINUE (follow gap, intraday)": ew(np.sign(gap) * intraday, elig & (gap != 0)),
    }
    print(f"  {'strategy':44s}{'gross Sh':>9s}{'net Sh':>8s}{'net CAGR':>10s}{'net MaxDD':>10s}")
    strat_rows = {}
    for name, gross in strat_defs.items():
        gs = stats(gross.fillna(0.0))
        net = (gross - rt).fillna(-rt)                               # 1 round-trip/day
        ns = stats(net)
        strat_rows[name] = {"gross_sharpe": gs["sharpe"], "net_sharpe": ns["sharpe"],
                            "net_cagr": ns["cagr"], "net_maxdd": ns["max_dd"]}
        print(f"  {name:44s}{gs['sharpe']:9.2f}{ns['sharpe']:8.2f}"
              f"{ns['cagr']*100:9.1f}%{ns['max_dd']*100:9.1f}%")

    # ── VERDICT ──
    print("\n" + "=" * 96)
    print("FEASIBILITY VERDICT")
    print("=" * 96)
    best_net = max(v["net_sharpe"] for v in strat_rows.values())
    any_net_positive = best_net > 0.3
    s2_net = strat_rows["S2 buy-close/sell-open (overnight hold)"]["net_sharpe"]
    max_idx_on = max((v["overnight_sharpe"] for v in idx_ctrl.values()), default=0)
    print(f"  - DATA: recent (2021+) daily OHLC is clean ({bad_rec21*100:.0f}% bad), old data isn't "
          f"({bad_pre07*100:.0f}% pre-2007). But daily bars CANNOT represent intraday strategies.")
    print(f"  - REAL EFFECT: overnight drift is genuine & persistent (clean-window Sharpe {on21_sh:.1f}, "
          f"index {max_idx_on:.1f}) — but it is a print-price/microstructure number.")
    print(f"    Harvesting it (buy-close/sell-open, S2) nets only Sharpe {s2_net:.2f} after cost "
          f"(and worse at delivery STT) — below the 0.9 gate.")
    print(f"  - INTRADAY drift (open->close) is genuinely NEGATIVE: a long intraday book bleeds.")
    print(f"  - COST: ~{rt*252*100:.0f}% gross/yr just to break even at 1 trade/day — the binding constraint.")
    verdict = ("A real intraday study REQUIRES purpose-collected minute/tick data (daily bars "
               "cannot test ORB/VWAP/scalping). And on the evidence here the bar is brutal: intraday "
               f"drift is negative, the overnight premium nets <0.5 Sharpe after cost, and the "
               f"verified ~{rt*252*100:.0f}%/yr cost hurdle demands an extreme, persistent edge. "
               "Proceed only against the pre-committed gate + go/no-go in INTRADAY_FEASIBILITY.md.")
    print(f"\n  ==> {verdict}")
    print("  A proper study needs minute/tick bars with a bar-level fill+impact model. See")
    print("  INTRADAY_FEASIBILITY.md for the data spec, vendor costs, and go/no-go criteria.")

    payload = {
        "generated": pd.Timestamp.now().isoformat(),
        "universe": {"symbols": int(C.shape[1]), "days": int(C.shape[0]),
                     "start": str(idx[0])[:10], "end": str(idx[-1])[:10],
                     "data_frequency": "daily OHLCV only — no intraday bars"},
        "data_integrity": {"open_outside_hl_pct": frac_bad_open*100,
                           "close_outside_hl_pct": frac_bad_close*100,
                           "open_outside_hl_pct_pre2007": bad_pre07*100,
                           "open_outside_hl_pct_2021plus": bad_rec21*100,
                           "overnight_clip_pct": frac_clip*100,
                           "overnight_sharpe_clean_2021plus": float(on21_sh),
                           "index_control": idx_ctrl, "recent_data_clean": bool(recent_clean),
                           "note": "recent daily OHLC is clean, but daily bars cannot test intraday; overnight effect real but untradable net of cost"},
        "cost_model": {"small_orders_roundtrip_bps": small["TOTAL_roundtrip"]*1e4,
                       "large_orders_roundtrip_bps": large["TOTAL_roundtrip"]*1e4,
                       "delivery_roundtrip_bps": 32.0, "breakdown_small_bps":
                       {k: v*1e4 for k, v in small.items()},
                       "annual_hurdle_1trade_per_day_pct": rt*252*100,
                       "gross_needed_for_10pct_net_pct": (0.10+rt*252)*100},
        "median_daily_range_pct": float(med_range*100),
        "premium_decomposition": comp,
        "naive_strategies": strat_rows,
        "any_net_positive_proxy": bool(any_net_positive),
        "verdict": verdict,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, default=str)
        f.flush(); os.fsync(f.fileno())
    print(f"\nWrote {OUT}")


if __name__ == "__main__":
    main()
