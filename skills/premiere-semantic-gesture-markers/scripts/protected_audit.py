"""Read-only saved-project content graph audit. Conservative: unknown changes fail."""
import argparse, gzip, hashlib, json
from pathlib import Path
from xml.etree import ElementTree as ET

IDENTITY={'ObjectID','ObjectUID','ObjectRef','ObjectURef'}

def snapshot(path):
    raw=Path(path).read_bytes();root=ET.fromstring(gzip.decompress(raw) if raw[:2]==b'\x1f\x8b' else raw)
    ix={x.get('ObjectID'):x for x in root.iter() if x.get('ObjectID')}
    ux={x.get('ObjectUID'):x for x in root.iter() if x.get('ObjectUID')}
    memo={}
    def graph(x,seen=(),parent=''):
        key=x.get('ObjectID') or x.get('ObjectUID')
        if key and key in seen:return ('cycle',x.tag)
        # Only known runtime Node/ID is ignored; all Node/Properties remain protected.
        if parent=='Node' and x.tag=='ID':return ('runtime-node-id',)
        chain=seen+(key,) if key else seen
        children=[graph(c,chain,x.tag) for c in x]
        for field,table in [('ObjectRef',ix),('ObjectURef',ux)]:
            if x.get(field):
                if x.get(field) not in table:raise ValueError('Unresolved reference '+x.get(field))
                children.append(graph(table[x.get(field)],chain,x.tag))
        return (x.tag,tuple(sorted((k,v) for k,v in x.attrib.items() if k not in IDENTITY)),(x.text or '').strip(),children)
    out={}
    for uid,seq in ux.items():
        if seq.tag!='Sequence':continue
        # Sequence marker changes are verified separately by native readback.
        content=[graph(c) for c in seq if 'marker' not in c.tag.lower()]
        out[uid]=hashlib.sha256(json.dumps(content,ensure_ascii=True).encode()).hexdigest()
    if not out:raise ValueError('No sequences found')
    return {'file_sha256':hashlib.sha256(raw).hexdigest(),'sequences':out}


def audit(before,after):
    a=snapshot(before);b=snapshot(after)
    if a['sequences']!=b['sequences']:
        changed=sorted(k for k in set(a['sequences'])|set(b['sequences']) if a['sequences'].get(k)!=b['sequences'].get(k))
        raise ValueError('Protected sequence graphs changed; inspect, do not waive: '+','.join(changed))
    return {'protected_sequence_graphs_equal':True,'sequence_count':len(a['sequences']),
            'before_sha256':a['file_sha256'],'after_sha256':b['file_sha256'],
            'marker_verification_required_separately':True,'native_open_or_save_proven':False}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('before');p.add_argument('after');p.add_argument('report');a=p.parse_args()
    result=audit(a.before,a.after)
    with Path(a.report).open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
