"""
scripts/quarantine_killed.py — reversibly remove the strategies that failed Phase 1
====================================================================================
MASTER_PLAN Phase 1 step 5: "Run all 41 on the 23-year data. Delete everything that
fails." This repo has NO git history, so a hard `rm` has zero safety net — and the
PA-family logic is explicitly slated to survive as continuous features in
features/price_action.py (Phase 4). We therefore QUARANTINE rather than delete:

  * Move each failed strategy's source file OUT of the auto-discovery folders into
    strategies/_quarantine/ (registry.load_all_strategies only scans
    pa/indicator/hybrid/volatility/core/factor/options/custom, so a file under
    _quarantine/ is neither validated, imported, nor tradable — operationally gone).
  * Record every move in strategies/_quarantine/QUARANTINE_MANIFEST.json with the
    strategy code, name, verdict, the OOS numbers that condemned it, and the reason.
  * `--restore` reverses every move from the manifest. Fully reversible.

Decision rule (per FILE, because one .py can define a long+short pair):
    QUARANTINE the file  iff  every strategy code it defines is either
        (a) verdict == "KILL"/"SKIP" in the walk-forward report, or
        (b) in STRUCTURAL_DROP (index-option logic on equities / wrong timeframe —
            MASTER_PLAN §3, condemned on structural grounds, not on a metric),
    AND no code it defines is in PROTECT.
A file that mixes a survivor (KEEP) with a failure is never moved — it is reported
for manual splitting instead. Nothing is moved unless --apply is passed.

Usage:
    python scripts/quarantine_killed.py                 # dry-run: show the plan
    python scripts/quarantine_killed.py --apply          # execute the quarantine
    python scripts/quarantine_killed.py --restore        # undo from the manifest
"""
import os, sys, json, shutil, inspect, argparse, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/..")

from strategies.registry import load_all_strategies, REGISTRY

REPORT = os.path.join("report", "output", "walk_forward_results.json")
QDIR = os.path.join("strategies", "_quarantine")
MANIFEST = os.path.join(QDIR, "QUARANTINE_MANIFEST.json")

# Codes condemned on STRUCTURAL grounds (MASTER_PLAN §3) — they never get a fair
# metric because the harness can't even represent them on daily single-equity bars.
STRUCTURAL_DROP = {
    "OPT-02": "index short-straddle run on individual equities — structurally meaningless",
    "OPT-03": "index strangle run on individual equities — structurally meaningless",
    "HY-11":  "declares timeframe_required=15m; validated on 1d — wrong-timeframe signals",
    "HY-11S": "declares timeframe_required=15m; validated on 1d — wrong-timeframe signals",
}

# NEVER move these — the proven momentum core's path and shared infrastructure.
# proven_momentum.py lives at repo root (not registry-discovered) so it is safe
# regardless; base.py/registry.py/__init__.py never appear in REGISTRY.
PROTECT = set()   # add strategy codes here to force-keep a survivor


def atomic_write_json(obj, path):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".", suffix=".tmp")
    os.close(fd)
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2, default=str); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try: os.remove(tmp)
            except OSError: pass


def restore():
    if not os.path.exists(MANIFEST):
        print(f"No manifest at {MANIFEST} — nothing to restore.");  return
    man = json.load(open(MANIFEST, encoding="utf-8"))
    n = 0
    for m in man.get("moved_files", []):
        src = os.path.join(QDIR, m["basename"])
        dst = m["original_path"]
        if os.path.exists(src):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst); n += 1
            print(f"  restored {m['basename']} -> {dst}")
    print(f"\nRestored {n} file(s). Delete {MANIFEST} manually if you are done.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="actually move files (default: dry-run)")
    ap.add_argument("--restore", action="store_true", help="undo a prior quarantine from the manifest")
    args = ap.parse_args()

    if args.restore:
        restore();  return

    if not os.path.exists(REPORT):
        sys.exit(f"ERROR: {REPORT} not found — run scripts/validate_all.py first.")
    report = json.load(open(REPORT, encoding="utf-8"))
    verdicts = {c: r.get("verdict", "?") for c, r in report.get("strategies", {}).items()}
    meta = report.get("strategies", {})
    excluded_reason = {e["code"]: e["reason"] for e in report.get("excluded", [])}

    # Authoritative code -> source file, via the live registry (handles codes set in __init__).
    load_all_strategies()
    code_file, code_name = {}, {}
    for cls in REGISTRY.values():
        inst = cls()
        code_file[inst.code] = os.path.abspath(inspect.getfile(cls))
        code_name[inst.code] = inst.name

    # Group codes by file.
    file_codes = {}
    for code, path in code_file.items():
        file_codes.setdefault(path, []).append(code)

    def classify(c):
        """Return (removable, kind, reason) for one strategy code.
        A code is a SURVIVOR (not removable) only if it earned KEEP or is force-PROTECTed.
        Everything else is removable, tagged by WHY so the manifest is honest:
          killed     — validated and failed the OOS gate
          structural — index-option-on-equity / wrong-timeframe (MASTER_PLAN §3)
          untested   — excluded from validation (no 23y intraday data); cannot earn KEEP
        """
        v = verdicts.get(c)
        if v == "KEEP" or c in PROTECT:
            return (False, "survivor", f"KEEP verdict / protected ({c})")
        if c in STRUCTURAL_DROP:
            return (True, "structural", STRUCTURAL_DROP[c])
        if v in ("KILL", "SKIP"):
            oos = meta.get(c, {})
            return (True, "killed", f"OOS CAGR {oos.get('oos_cagr_mean')}%, Sharpe {oos.get('oos_sharpe_mean')}, "
                                    f"WFE {oos.get('wfe_cagr')}, {oos.get('oos_total_trades')} trades — {v}")
        if c in excluded_reason:
            return (True, "untested", f"excluded from validation: {excluded_reason[c]}")
        return (True, "unknown", f"no verdict and not in excluded list ({c}) — treat as removable")

    to_move, mixed = [], []
    for path, codes in sorted(file_codes.items()):
        rows = [(c,) + classify(c) for c in codes]   # (code, removable, kind, reason)
        if all(removable for _, removable, _, _ in rows):
            to_move.append((path, rows))
        else:
            mixed.append((path, rows))   # a real survivor shares this file with a failure

    print("=" * 96)
    print(f"QUARANTINE PLAN  (report: {REPORT})")
    print(f"  data range : {report.get('data', {}).get('start')} -> {report.get('data', {}).get('end')}")
    print(f"  symbols    : {report.get('data', {}).get('symbols_processed')}   "
          f"daily strategies validated: {report.get('n_daily_validated')}")
    print("=" * 96)
    from collections import Counter
    kinds = Counter(kind for _, rows in to_move for _, _, kind, _ in rows)
    print(f"\nWILL QUARANTINE {len(to_move)} file(s)  "
          f"[killed={kinds.get('killed',0)}, structural={kinds.get('structural',0)}, untested={kinds.get('untested',0)}]:")
    manifest_files = []
    for path, rows in to_move:
        print(f"  {os.path.relpath(path)}")
        for c, _, kind, reason in rows:
            print(f"      {c:11s} {code_name.get(c, '')[:32]:32s} [{kind}] {reason}")
        manifest_files.append({
            "basename": os.path.basename(path), "original_path": path,
            "codes": [{"code": c, "name": code_name.get(c), "kind": kind, "reason": reason,
                       "oos": {k: meta.get(c, {}).get(k) for k in
                               ("oos_cagr_mean", "oos_sharpe_mean", "wfe_cagr", "oos_total_trades")}}
                      for c, _, kind, reason in rows],
        })

    if mixed:
        print(f"\n!! {len(mixed)} file(s) contain a SURVIVOR alongside a failure — NOT moved (split by hand):")
        for path, rows in mixed:
            print(f"  {os.path.relpath(path)}: " + ", ".join(f"{c}[{kind}]" for c, _, kind, _ in rows))

    survivors = [c for c, v in verdicts.items() if v == "KEEP"]
    print(f"\nSURVIVORS kept active: {survivors or '(none)'}")
    print(f"Proven core proven_momentum.py: repo-root module, not registry-discovered — untouched.")

    if not args.apply:
        print(f"\n(DRY-RUN) {len(to_move)} file(s) would move to {QDIR}/. Re-run with --apply to execute.")
        return

    os.makedirs(QDIR, exist_ok=True)
    open(os.path.join(QDIR, "__init__.py"), "a").close()  # keep it an importable no-op pkg, but it's NOT in the scan list
    moved = []
    for path, _ in to_move:
        dst = os.path.join(QDIR, os.path.basename(path))
        shutil.move(path, dst)
        moved.append(os.path.basename(path))
        print(f"  moved {os.path.relpath(path)} -> {os.path.relpath(dst)}")
    atomic_write_json({
        "generated": report.get("generated"),
        "source_report": REPORT,
        "data_range": report.get("data"),
        "n_quarantined_files": len(moved),
        "moved_files": manifest_files,
        "survivors_kept": survivors,
    }, MANIFEST)
    print(f"\nQuarantined {len(moved)} file(s). Manifest: {MANIFEST}")
    print("Verify with: python -c \"from strategies.registry import get_all_strategies as g; "
          "print(len(g()), 'strategies still load')\"")
    print("Undo with:  python scripts/quarantine_killed.py --restore")


if __name__ == "__main__":
    main()
