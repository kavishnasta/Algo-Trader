"""
ProfitMax v6 — Enhanced Telegram Alerts
=========================================
Rich, actionable Telegram notifications for all trading events.
Includes:
  - Signal entry/exit alerts with ML score and regime
  - Daily P&L summary with circuit breaker + capital scaler status
  - Critical alerts (circuit breaker trigger, capital halt)
  - Weekly performance reports
  - Paper validation progress
"""
import sys
import requests
from datetime import datetime
from loguru import logger
import os

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
if hasattr(sys.stderr, "reconfigure"):
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")


def send_message(text: str):
    """Send a message via Telegram. Falls back to log if credentials not set."""
    token = TELEGRAM_TOKEN
    chat_id = TELEGRAM_CHAT_ID

    if not token or not chat_id:
        try:
            from config.settings import settings
            token = token or getattr(settings, "TELEGRAM_TOKEN", "")
            chat_id = chat_id or getattr(settings, "TELEGRAM_CHAT_ID", "")
        except Exception:
            pass

    try:
        if not token or not chat_id:
            safe_text = text.encode("ascii", "replace").decode("ascii")[:200]
            logger.info(f"TELEGRAM (Simulated): {safe_text}")
            return

        url = f"https://api.telegram.org/bot{token}/sendMessage"
        payload = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        resp = requests.post(url, json=payload, timeout=5)
        if resp.status_code != 200:
            logger.warning(f"Telegram send failed: HTTP {resp.status_code}")
    except Exception as e:
        logger.error(f"Telegram error: {e}")


def send_signal_alert(signal, qty: int = 1, regime: dict = None,
                       explanation: str = "", fill_price: float = 0.0):
    """Rich signal entry alert."""
    regime = regime or {}
    action = getattr(signal, 'action', 'BUY')
    symbol = getattr(signal, 'symbol', '')
    entry = getattr(signal, 'entry', 0)
    sl = getattr(signal, 'stop_loss', 0)
    target = getattr(signal, 'target', 0)
    strat = getattr(signal, 'strategy_name', '')
    rr = getattr(signal, 'risk_reward', 0)
    conf = getattr(signal, 'confidence', 0)

    icon = "🟢" if action == "BUY" else "🔴"
    text = (
        f"{icon} <b>{action} — {symbol}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📋 Strategy: {strat}\n"
        f"💰 Entry: ₹{entry:,.2f}\n"
        f"🛡️ Stop: ₹{sl:,.2f}\n"
        f"🎯 Target: ₹{target:,.2f}\n"
        f"📊 R:R: {rr:.2f} | Confidence: {conf:.0%}\n"
        f"📦 Qty: {qty}\n"
    )

    if fill_price > 0:
        slippage_bps = abs(fill_price - entry) / entry * 10000 if entry > 0 else 0
        text += f"✅ Fill: ₹{fill_price:,.2f} (slippage: {slippage_bps:.1f}bps)\n"

    if explanation:
        text += f"\n🧠 ML: {explanation[:100]}\n"

    send_message(text)


def send_trade_closed(symbol: str, pnl: float = 0.0, held_days: int = 0,
                       reason: str = "", charges: float = 0.0):
    """Trade exit alert with P&L breakdown."""
    icon = "✅" if pnl > 0 else "❌"
    pnl_str = f"+₹{pnl:,.2f}" if pnl > 0 else f"-₹{abs(pnl):,.2f}"
    text = (
        f"{icon} <b>CLOSED — {symbol}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"💰 P&L: {pnl_str} (net of ₹{charges:,.0f} fees)\n"
        f"⏱️ Held: {held_days} days | Reason: {reason}\n"
    )
    send_message(text)


def send_daily_summary(pnl_today: float = 0.0, wins: int = 0, losses: int = 0,
                        month_pnl: float = 0.0, open_positions: int = 0,
                        trades: int = 0, win_rate: float = 0.0,
                        circuit_breaker_status: dict = None,
                        capital_scaler_status: dict = None):
    """Enhanced daily summary with circuit breaker and capital scaler info."""
    pnl_icon = "📈" if pnl_today >= 0 else "📉"
    pnl_str = f"+₹{pnl_today:,.0f}" if pnl_today >= 0 else f"-₹{abs(pnl_today):,.0f}"
    total_trades = trades or (wins + losses)

    text = (
        f"{pnl_icon} <b>DAILY SUMMARY — {datetime.now().strftime('%d %b %Y')}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"💰 Today P&L: {pnl_str}\n"
        f"📊 Trades: {total_trades} | Win Rate: {win_rate:.0f}%\n"
    )

    if open_positions > 0:
        text += f"📂 Open positions: {open_positions}\n"

    # Circuit breaker status
    if circuit_breaker_status:
        cb = circuit_breaker_status
        daily_pct = cb.get('daily_loss_pct', 0)
        text += f"\n🔒 Circuit Breaker: {daily_pct:.0f}% of daily limit used\n"
        if cb.get('warning'):
            text += f"⚠️ {cb.get('warning_message', '')}\n"

    # Capital scaler status
    if capital_scaler_status:
        cs = capital_scaler_status
        text += (
            f"\n💎 Capital Stage {cs.get('current_stage', '?')}: "
            f"{cs.get('stage_name', '?')}\n"
            f"   Deployed: ₹{cs.get('deployed_capital', 0):,.0f}\n"
        )
        action = cs.get('scaling_action', 'HOLD')
        if action != 'HOLD':
            text += f"   📢 Scaling: {action}\n"

    send_message(text)


def send_critical_alert(title: str, message: str):
    """High-priority alert for circuit breaker triggers, system errors, etc."""
    text = (
        f"🚨 <b>{title}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{message}\n"
        f"\n⏰ {datetime.now().strftime('%H:%M:%S IST')}"
    )
    send_message(text)


def send_weekly_report(total_pnl: float, total_trades: int, win_rate: float,
                        best_strategy: str = "", worst_day_pnl: float = 0.0,
                        sharpe: float = 0.0, max_dd_pct: float = 0.0):
    """Weekly performance summary sent on Saturday morning."""
    icon = "🟢" if total_pnl >= 0 else "🔴"
    pnl_str = f"+₹{total_pnl:,.0f}" if total_pnl >= 0 else f"-₹{abs(total_pnl):,.0f}"

    text = (
        f"{icon} <b>WEEKLY REPORT</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"💰 Week P&L: {pnl_str}\n"
        f"📊 Trades: {total_trades} | Win Rate: {win_rate:.0f}%\n"
        f"📈 Sharpe: {sharpe:.2f} | Max DD: {max_dd_pct:.1f}%\n"
    )

    if best_strategy:
        text += f"🏆 Best strategy: {best_strategy}\n"
    if worst_day_pnl != 0:
        text += f"📉 Worst day: -₹{abs(worst_day_pnl):,.0f}\n"

    send_message(text)


def send_validation_progress(report: dict):
    """Paper validation progress update."""
    status = report.get('status', 'UNKNOWN')
    days = report.get('trading_days', 0)
    total_pnl = report.get('total_pnl', 0)

    icon = "🧪"
    if status == "PASS":
        icon = "✅"
    elif status == "FAIL":
        icon = "❌"

    text = (
        f"{icon} <b>Paper Validation: {status}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📅 Days: {days}/20\n"
        f"💰 Net P&L: {'+'if total_pnl>=0 else ''}₹{total_pnl:,.0f}\n"
    )

    criteria = report.get('criteria', {})
    for key, val in criteria.items():
        check = "✅" if val.get('pass') else "❌"
        text += f"  {check} {key}: {val.get('actual', '?')} (need {val.get('required', '?')})\n"

    if report.get('ready_for_live'):
        text += "\n🎯 <b>READY FOR LIVE TRADING!</b>\n"

    send_message(text)


class TelegramBot:
    """Class wrapper expected by TradingEngine and other modules."""

    def __init__(self):
        self.token = TELEGRAM_TOKEN
        self.chat_id = TELEGRAM_CHAT_ID

    def signal_alert(self, signal, qty: int = 1, regime: dict = None,
                     explanation: str = "", fill_price: float = 0.0):
        send_signal_alert(signal, qty, regime, explanation, fill_price)

    def trade_closed(self, symbol: str, pnl: float = 0.0, held_days: int = 0,
                     reason: str = "", charges: float = 0.0):
        send_trade_closed(symbol, pnl, held_days, reason, charges)

    def daily_summary(self, pnl: float = 0.0, trades: int = 0, win_rate: float = 0.0,
                      circuit_breaker_status: dict = None, capital_scaler_status: dict = None):
        send_daily_summary(pnl_today=pnl, trades=trades, win_rate=win_rate,
                           circuit_breaker_status=circuit_breaker_status,
                           capital_scaler_status=capital_scaler_status)

    def critical_alert(self, title: str, message: str):
        send_critical_alert(title, message)

    def send_message(self, text: str):
        """Direct message sending — used for ad-hoc alerts."""
        send_message(text)

    def weekly_report(self, **kwargs):
        send_weekly_report(**kwargs)

    def validation_progress(self, report: dict):
        send_validation_progress(report)
