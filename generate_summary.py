"""Refresh five-scene summaries from the archived 2-degree experiments."""
import csv
from pathlib import Path
from collections import defaultdict
from evaluation_metrics import counts

root = Path(__file__).resolve().parent
docs = root/'docs'
def read(path):
    with path.open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))

def write(path, rows):
    with path.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)

def aggregate():
    data=defaultdict(lambda:[0,0,0])
    def add(key,n,v,s):
        data[key]=[a+b for a,b in zip(data[key],(n,v,s))]
    for r in read(docs/'alignment-trials.csv'):
        # Cloud aggregates cover all five scenes. Archived cloud trials cover Stairs only.
        if r['test']=='cloud': continue
        x=r['drift_deg']
        passed=int(bool(x) and float(x)<=2+1e-9)
        if passed!=int(r['passed']):
            raise ValueError(r)
        add((r['scene'],r['test'],r['method']),1,int(bool(x)),passed)
    cloud=read(docs/'cloud-by-angle.csv')
    for r in cloud:
        n,v=int(r['tests']),int(r['valid'])
        s=round(float(r['success_pct'])*n/100)
        r.update(counts('cloud',r['method'],n,v,s))
        add((r['scene'],'cloud',r['method']),n,v,s)
    summary=read(root/'alignment-results.csv')
    totals=defaultdict(lambda:[0,0,0])
    for r in summary:
        t,m=r['test'],r['method']
        n,v,s=data.pop((r['scene'],t,m))
        if (n,v,s)!=tuple(int(r[k]) for k in ('trials','valid','passed')):
            raise ValueError(('Summary differs from source',r,n,v,s))
        r.update(counts(t,m,n,v,s))
        totals[t,m]=[a+b for a,b in zip(totals[t,m],(n,v,s))]
    if data:
        raise ValueError('Missing summary rows')
    write(root/'alignment-results.csv',summary)
    write(docs/'cloud-by-angle.csv',cloud)
    return totals

def render(name, tests, data):
    titles={'small':'01a   Rotation equivariance  /  small','wide':'01b   Rotation equivariance  /  wide',
            'gravity':'02   Gravity sensitivity  /  fixed cloud','cloud':'03   Cloud tilt  /  fixed gravity'}
    notes={'small':'Consistency check only. Cloud and gravity rotate together.',
           'wide':'Consistency check only. Cloud and gravity rotate together.',
           'gravity':'A was not tested. C0 and C ignore gravity and serve as fixed controls.',
           'cloud':'Coverage includes all available outputs. Conditional stability uses only those outputs.'}
    parts=[]
    def rect(x,y,w,h,c):
        parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{c}"/>')
    def label(x,y,msg,size=15,bold=400,c='#18344b'):
        parts.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{bold}" fill="{c}">{msg}</text>')
    colors=['#087f76','#db8735','#dfe6ed']
    label(32,40,'VGGT   /   Direction stability across five scenes',26,700)
    label(32,69,'Drift from each method’s own baseline. These tests do not measure absolute leveling accuracy.',16)
    for i,txt in enumerate(['Stable (≤ 2°)','Drift > 2°','No output']):
        rect(32+i*205,91,17,15,colors[i])
        label(57+i*205,104,txt)
    y=151
    for t in tests:
        label(32,y,titles[t],21,700)
        label(32,y+24,notes[t])
        y+=58
        for x,msg in zip([32,209,610,722,839,951],['Method','Share of all trials','Stable / all','Coverage','Conditional','Overall']):
            label(x,y,msg,14,700)
        for m in ['A','B','C0','C','D0','D','E']:
            if (t,m) not in data: continue
            y+=32
            n,v,s=data[t,m]
            fixed=t=='gravity' and m in ('C','C0')
            label(32,y,m,16,700)
            if fixed: label(70,y,'Fixed Control',14,600,'#586879')
            x=209
            for num,c in zip([s,v-s,n-v],colors):
                width=373*num/n
                rect(x,y-14,width,17,'#8595a5' if fixed else c)
                x+=width
            for x,msg in zip([610,722,839,951],[f'{s} / {n}',f'{v/n:.1%}',f'{s/v:.1%}' if v else 'N/A',f'{s/n:.1%}']):
                label(x,y,msg)
        y+=54
    (docs/name).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1060 {y}" font-family="Arial, sans-serif"><rect width="100%" height="100%" fill="white"/>\n'+'\n'.join(parts)+'</svg>',encoding='utf-8')

if __name__=='__main__':
    data=aggregate()
    for name,tests in [('alignment-summary','small wide gravity cloud'),('rotation-equivariance','small wide'),
                       ('gravity-sensitivity','gravity'),('cloud-stability','cloud')]:
        render(name+'.svg',tests.split(),data)
