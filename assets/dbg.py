import sys; sys.path.insert(0,'.')
import generator
from pathlib import Path
p = generator.parse_wxs(Path('output/roundtrip/main.wxs').read_text(encoding='utf-8'))
for r in p.registry: print(r.describe())
