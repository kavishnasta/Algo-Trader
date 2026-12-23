"""
ProfitMax — System Entry Point
Starts the scheduler for automated market scanning,
or launches the Streamlit dashboard.
"""
import sys
from loguru import logger

# Configure loguru — rotate daily, keep 30 days
logger.add(
    "logs/profitmax_{time:YYYY-MM-DD}.log",
    rotation="00:00",
    retention="30 days",
    level="INFO",
    format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {module}:{function}:{line} | {message}",
)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == 'dashboard':
        # Launch Streamlit dashboard
        import subprocess
        subprocess.run(['streamlit', 'run', 'dashboard.py'])
    elif len(sys.argv) > 1 and sys.argv[1] == 'research':
        # Run research pipeline
        from run_research import main as research_main
        research_main()
    else:
        # Default: start the trading scheduler
        from scheduler import start_scheduler
        logger.info('Starting ProfitMax automated trading system...')
        start_scheduler()


if __name__ == '__main__':
    main()
