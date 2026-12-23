import importlib, pkgutil
from pathlib import Path
from typing import Dict, Type, Optional
from loguru import logger
from .base import BaseStrategy

REGISTRY: Dict[str, Type[BaseStrategy]] = {}

def register_strategy(cls: Type[BaseStrategy]) -> Type[BaseStrategy]:
    """Decorator — one line above class definition = auto-registered."""
    if not hasattr(cls, 'name') or cls.name == 'unnamed':
        raise ValueError(f'{cls.__name__} must define a unique name attribute')
    REGISTRY[cls.name] = cls
    return cls

def load_all_strategies() -> None:
    """Auto-discovers ALL .py files in pa/ indicator/ hybrid/ volatility/"""
    folders = ["pa", "indicator", "hybrid", "volatility", "core", "factor", "options", "custom"]
    base = Path(__file__).parent
    
    # Clear registry before reloading to avoid duplicates
    REGISTRY.clear()
    
    for folder in folders:
        folder_path = base / folder
        if not folder_path.exists():
            continue
            
        # Ensure __init__.py exists in each folder for pkgutil
        init_file = folder_path / "__init__.py"
        if not init_file.exists():
            init_file.touch()

        # pkgutil.iter_modules expects a list of string paths
        for _, module_name, _ in pkgutil.iter_modules([str(folder_path)]):
            
            full_module = f'strategies.{folder}.{module_name}'
            try:
                # Force reload if already imported
                if full_module in importlib.sys.modules:
                    importlib.reload(importlib.sys.modules[full_module])
                else:
                    importlib.import_module(full_module)
            except Exception as e:
                logger.exception(f'Failed to load {full_module}: {e}')
                
    logger.info(f'Loaded {len(REGISTRY)} strategies: {list(REGISTRY.keys())}')

def get_strategy(name: str) -> Optional[BaseStrategy]:
    """Returns an instance of the requested strategy."""
    if name in REGISTRY:
        return REGISTRY[name]()
    return None

def get_all_strategies():
    """Returns instances of ALL registered strategies."""
    if not REGISTRY:
        load_all_strategies()
    return [cls() for cls in REGISTRY.values()]
