import os
import re
from loguru import logger

directories = ['pa', 'indicator', 'hybrid', 'volatility']
base_dir = 'd:/praxence_latest/demo/profitmax_research/strategies'

for d in directories:
    strat_file = os.path.join(base_dir, d, 'strategies.py')
    if not os.path.exists(strat_file):
        continue
    
    with open(strat_file, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Extract imports and header
    header_match = re.match(r'(.*?)(?=@register_strategy)', content, re.DOTALL)
    if not header_match:
        logger.info(f"No match in {d}")
        continue
    
    header = header_match.group(1).strip() + '\n\n'
    
    # Extract classes
    classes = re.finditer(r'(@register_strategy\nclass\s+(.*?)\(BaseStrategy\):.*?)(?=@register_strategy|$)', content, re.DOTALL)
    
    for match in classes:
        cls_content = match.group(1).strip() + '\n'
        cls_name = match.group(2).strip()
        
        file_name = cls_name.lower() + '.py'
        file_path = os.path.join(base_dir, d, file_name)
        
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(header + cls_content)
        logger.info(f"Created {file_path}")
        
    os.remove(strat_file)
    init_file = os.path.join(base_dir, d, '__init__.py')
    if not os.path.exists(init_file):
        with open(init_file, 'w', encoding='utf-8') as f:
            f.write('')
