"""Explicit point+range planning, offline only. Input is a JSON candidate list."""
import argparse,json
from pathlib import Path
from marker_state import with_ranges

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('candidates');p.add_argument('output');a=p.parse_args()
    result=with_ranges(json.loads(Path(a.candidates).read_text('utf-8-sig')))
    with Path(a.output).open('x',encoding='utf8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
