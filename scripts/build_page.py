import sys
from pathlib import Path
t=Path('dashboard/template.html').read_text()
d=Path('data/dashboard.json').read_text()
assert '/*DATA*/null/*END*/' in t
Path('dashboard/index.html').write_text(t.replace('/*DATA*/null/*END*/','/*DATA*/'+d+'/*END*/'))
print('ok', len(t)+len(d))
