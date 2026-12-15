"""Batch evaluation. Keep rotation_demo.py in this directory."""
from rotation_demo import parser, load, methods, trial, table, np, plt

def main():
    p=parser()
    p.add_argument('--angles',help='例如 "5,0;-5,0;0,10;10,10"')
    a=p.parse_args()
    pairs=[(5,0),(-5,0),(10,0),(-10,0),(0,5),(0,-5),(0,10),(0,-10),(10,10),(-10,-10)]
    if a.angles:
        try:
            pairs=[tuple(map(float,t.split(','))) for t in a.angles.split(';')]
            if any(len(v)!=2 or not np.isfinite(v).all() for v in pairs): raise ValueError
        except ValueError:
            p.error('請使用 --angles="5,0;-5,0;0,10"')
    pairs=list(dict.fromkeys(v for v in pairs if v!=(0,0)))
    if not pairs: p.error('至少提供一組非零擾動')
    ply,x,s,up,out=load(a)
    del ply,x
    base=methods(s,up,np.eye(3),a)
    table(out/'baseline.csv',[dict(method=k,status=m[2],ransac_deg=m[3],
          available=int(m[0] is not None)) for k,m in base.items()])
    rows=[]
    for i,(r,h) in enumerate(pairs,1):
        print(f'{i}/{len(pairs)}  Roll {r}°  Pitch {h}°',flush=True)
        rows.extend(trial(s,up,a,base,r,h)[2])
    table(out/'details.csv',rows)
    summary=[]
    fig,(ax,bx)=plt.subplots(2,1,figsize=(10,7),layout='constrained')
    for k,color,marker in zip('ABCDE',['#526477','#09847d','#ec8023','#7149a2','#be3156'],'os^Dx'):
        group=[r for r in rows if r['method']==k]
        errs=np.array([r['error_deg'] for r in group],dtype=float)
        valid=errs[np.isfinite(errs)]
        n=len(group)
        ok=base[k][0] is not None
        rate=100*sum(r['success'] for r in group)/n if ok else None
        fallback=100*sum(r['status'].startswith('B:') for r in group)/n if k=='E' else None
        rec=dict(method=k,tests=n,valid=len(valid),baseline_available=int(ok),
                 MAE_deg=valid.mean() if valid.size else None,
                 STD_deg=valid.std() if valid.size else None,
                 Max_deg=valid.max() if valid.size else None,
                 success_pct=rate,fallback_pct=fallback)
        summary.append(rec)
        print(k,'有效',len(valid),'/',n,'成功率',f'{rate:.1f}%' if ok else '基準失敗')
        ax.plot(range(n),errs,marker=marker,label=k,color=color,linestyle='--' if k=='E' else '-',fillstyle='none')
        bx.bar(k,rate or 0,color=color)
        bx.text(k,(rate or 0)+2,f'{rate:.1f}%' if ok else 'N/A',ha='center')
    table(out/'summary.csv',summary)
    ax.axhline(a.threshold,color='grey',ls=':',label='Threshold')
    ax.set_xticks(range(n),[f'{r:g},{h:g}' for r,h in pairs],rotation=45)
    ax.set(xlabel='Roll, Pitch (deg)',ylabel='Recovery error (deg)',title='Stability relative to each method’s baseline | gaps = unavailable')
    ax.legend(ncol=6)
    bx.set(ylim=(0,115),ylabel='Success (%)',title=f'Error ≤ {a.threshold:g}° including failed trials in denominator')
    fig.savefig(out/'stability.png',dpi=160)
    plt.close(fig)
    print('完成',out)
if __name__=='__main__':
    main()
