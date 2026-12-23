export const meta = {
  name: 'audit-harness-causality',
  description: 'Adversarial audit of the walk-forward harness for lookahead/correctness — the 5 dimensions that stalled under CPU contention',
  phases: [
    { title: 'Find', detail: 'one auditor per harness concern' },
    { title: 'Verify', detail: 'skeptic tries to refute each finding' },
  ],
}

// Root of the project (session cwd is the parent "D:\algo claude 5").
const ROOT = 'D:/algo claude 5/profitmax algo trading'

// Each dimension: a specific file + a specific, falsifiable concern. The auditor
// must cite exact line numbers and state the DIRECTION of any bias (does it inflate
// or deflate OOS results?) because that determines whether it threatens the KILL
// verdict (only upward bias can) or a future KEEP verdict (downward bias can).
const DIMENSIONS = [
  {
    key: 'wfa-boundary',
    prompt: `Audit ${ROOT}/backtest/walk_forward.py for train/test LEAKAGE across the window boundary.
Focus: run_walk_forward slices train_df = df[train_start:train_end_date] and test_df = df[test_start_date:test_end_date] with test_start_date == train_end_date. pandas LABEL slicing is inclusive on both ends, so the boundary bar may appear in BOTH slices. Determine: (1) does the boundary bar leak? (2) are signals generated on train and test slices independently (no fit carried over)? (3) does any indicator precomputed on the FULL df (in validate_all.py, compute_all_indicators runs before slicing) let a test-window bar see future information that a live trader would not have had at that bar? State the direction of any bias.`,
  },
  {
    key: 'engine-fills',
    prompt: `Audit ${ROOT}/backtest/engine.py for fill-price lookahead and cost realism.
Focus: (1) are entries/exits filled at prices available at or AFTER the signal bar (no same-bar close used to decide then filled at that same close)? (2) are SL/TP fills gap-aware and pessimistic (e.g. fill at min(sl_price, low) for longs)? (3) is the equity curve / Sharpe computed on realized daily returns without peeking ahead? (4) are Zerodha fees actually applied per trade? Cite exact lines. State the direction of any bias.`,
  },
  {
    key: 'stats-math',
    prompt: `Audit ${ROOT}/backtest/validation_stats.py for statistical correctness of the multiple-testing corrections.
Focus: (1) deflated_sharpe_ratio — is the expected-max-of-N-noise-Sharpe hurtle E[max] ≈ sqrt(2 ln N)·sigma_SR implemented correctly, and is the DSR CDF/variance term right (skew/kurtosis adjustment of Bailey & Lopez de Prado)? (2) pbo_cscv — is the CSCV split/rank logic a faithful PBO implementation? (3) any degenerate cases (n<=1, sigma=0, all-equal Sharpes) that silently return a misleadingly good number? Cite exact lines. Is the number it produces conservative or optimistic?`,
  },
  {
    key: 'momentum-leak',
    prompt: `Audit ${ROOT}/proven_momentum.py — the claimed Sharpe 1.21 cross-sectional momentum core — for lookahead and survivorship beyond the already-known hardcoded-current-Nifty50 universe issue.
Focus: (1) is the 12-1 momentum signal formed only from data available at the rebalance date (no shift(-k), no using month-end close to trade at that same close)? (2) is the eligible_at / universe membership point-in-time, or does it use end-of-sample membership? (3) are returns computed on the NEXT period after signal formation (no same-bar execution)? (4) are costs applied on turnover? Cite exact lines. State the direction of any bias and whether it could manufacture the 1.21 Sharpe.`,
  },
  {
    key: 'aggregation',
    prompt: `Audit ${ROOT}/scripts/validate_all.py aggregation and verdict statistics for correctness.
Focus: (1) WFE = OOS_mean / IS_mean — is dividing means (rather than per-window ratio) sound, and is the sign handled (negative IS mean flips WFE)? (2) the DSR trial count uses median OOS trades as n_obs and len(sharpes) as n_trials — is that the right N for the best-of-N correction across 31 strategies pooled over 81 symbols? (3) the PBO matrix is [year x strategy] mean OOS Sharpe — is a per-YEAR (not per-window) matrix a valid CSCV input? (4) does pooling windows across 81 symbols into one per-strategy mean hide cross-sectional overfit? Cite exact lines. State whether each choice biases the final keep/kill toward KEEP or KILL.`,
  },
]

const FINDINGS_SCHEMA = {
  type: 'object',
  properties: {
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          title: { type: 'string' },
          file: { type: 'string' },
          line: { type: 'integer' },
          severity: { type: 'string', enum: ['HIGH', 'MED', 'LOW', 'NONE'] },
          claim: { type: 'string' },
          evidence: { type: 'string' },
          bias_direction: { type: 'string', enum: ['inflates_oos', 'deflates_oos', 'neutral', 'unknown'] },
        },
        required: ['title', 'file', 'severity', 'claim', 'evidence', 'bias_direction'],
      },
    },
  },
  required: ['findings'],
}

const VERDICT_SCHEMA = {
  type: 'object',
  properties: {
    refuted: { type: 'boolean' },
    corrected_severity: { type: 'string', enum: ['HIGH', 'MED', 'LOW', 'NONE'] },
    reasoning: { type: 'string' },
  },
  required: ['refuted', 'corrected_severity', 'reasoning'],
}

// Pipeline: each dimension is audited, then EACH surfaced finding (severity != NONE)
// is handed to an independent skeptic instructed to refute it. No barrier — a slow
// dimension does not hold up verification of a fast one.
const results = await pipeline(
  DIMENSIONS,
  d => agent(d.prompt + `\n\nReturn every concrete concern as a finding. If the code is clean on a point, do not invent a finding — return an empty list or severity NONE.`,
             { label: `audit:${d.key}`, phase: 'Find', schema: FINDINGS_SCHEMA })
        .then(r => ({ key: d.key, findings: (r?.findings || []).filter(f => f.severity !== 'NONE') })),
  ({ key, findings }) => parallel(findings.map(f => () =>
    agent(`You are a skeptical reviewer. Try to REFUTE this audit finding about the trading harness. Read the cited code yourself at ${ROOT} and decide if it is REAL.
Finding: "${f.title}" in ${f.file}:${f.line}
Claim: ${f.claim}
Evidence given: ${f.evidence}
Claimed bias direction: ${f.bias_direction}
If the finding is wrong, misreads the code, or the "bug" is actually handled elsewhere, set refuted=true. If real, set refuted=false and give the corrected severity. Default to refuted=true when genuinely uncertain — we do not want false alarms.`,
          { label: `verify:${key}:${f.title.slice(0, 20)}`, phase: 'Verify', schema: VERDICT_SCHEMA })
      .then(v => ({ dimension: key, ...f, verdict: v }))
  )),
)

// Flatten, keep only findings that survived refutation.
const all = results.flat().filter(Boolean)
const confirmed = all.filter(f => f.verdict && !f.verdict.refuted)
  .map(f => ({ dimension: f.dimension, title: f.title, file: f.file, line: f.line,
               severity: f.verdict.corrected_severity, bias_direction: f.bias_direction,
               claim: f.claim, why_real: f.verdict.reasoning }))
  .sort((a, b) => ({ HIGH: 0, MED: 1, LOW: 2, NONE: 3 }[a.severity] - { HIGH: 0, MED: 1, LOW: 2, NONE: 3 }[b.severity]))

const refuted = all.filter(f => f.verdict && f.verdict.refuted).map(f => ({ dimension: f.dimension, title: f.title }))

return {
  dimensions_audited: DIMENSIONS.map(d => d.key),
  confirmed_findings: confirmed,
  refuted_findings: refuted,
  summary: `${confirmed.length} confirmed (${confirmed.filter(f => f.bias_direction === 'inflates_oos').length} inflate OOS — the only kind that could threaten a KILL verdict), ${refuted.length} refuted.`,
}
