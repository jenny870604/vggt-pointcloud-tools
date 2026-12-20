"""Run either stability or gravity sensitivity on an A/B pair."""
import sys
from evaluation_metrics import metrics
import argparse
from rotation import parser, load, methods, trial, table, np, plt, angle

def stability(argv):
    p=parser()
    p.add_argument('--angles',help='例如 "5,0;-5,0;0,10;10,10"')
    a=p.parse_args(argv)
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
    for k,color,marker in zip(base,['#526477','#09847d','#996012','#ec8023','#3580ce','#7149a2','#be3156'],'osv^+Dx'):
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
        rec.update(metrics('sync', k, group, 'error_deg', a.threshold, ok))
        summary.append(rec)
        print(k,'有效',len(valid),'/',n,'整體穩定率',f'{rate:.1f}%' if ok else '基準失敗')
        ax.plot(range(n),errs,marker=marker,label=k,color=color,linestyle='--' if k=='E' else '-',fillstyle='none')
        bx.bar(k,rate or 0,color=color)
        bx.text(k,(rate or 0)+2,f'{rate:.1f}%' if ok else 'N/A',ha='center')
    table(out/'summary.csv',summary)
    ax.axhline(a.threshold,color='grey',ls=':',label='Threshold')
    ax.set_xticks(range(n),[f'{r:g},{h:g}' for r,h in pairs],rotation=45)
    ax.set(xlabel='Roll, Pitch (deg)',ylabel='Relative drift (deg)',title='Rotation equivariance check | gaps = unavailable')
    ax.legend(ncol=6)
    bx.set(ylim=(0,115),ylabel='Overall stability (%)',title=f'Drift ≤ {a.threshold:g}° including failed trials in denominator')
    fig.savefig(out/'stability.png',dpi=160)
    plt.close(fig)
    print('完成',out)
def gravity(argv):
    p=parser()
    p.add_argument('--angles',default='1,3,5,10',help='Positive gravity error magnitudes in degrees')
    a=p.parse_args(argv)
    try:
        levels=sorted(set(float(x) for x in a.angles.split(',')))
        if not all(0<x<=90 for x in levels): raise ValueError
    except ValueError:
        p.error('請輸入 0 至 90 度間的正數，例如 --angles 1,3,5,10')
    ply,x,s,up,out=load(a)
    del ply,x
    # Input cloud unchanged. Use two perpendicular tangent directions for exact angular offsets.
    eye=np.eye(3)
    base=methods(s,up,eye,a)
    common=base['C'][0]
    print('未擾動 E 選擇',base['E'][2])
    table(out/'baseline.csv',[dict(method=k,status=v[2],correction_deg=v[3]) for k,v in base.items()])
    rows=[]
    for degree in levels:
        for label,direction in zip(['+X','-X','+Y','-Y'],[base['B'][0][0],-base['B'][0][0],base['B'][0][1],-base['B'][0][1]]):
            rad=np.radians(degree)
            noisy=np.cos(rad)*up+np.sin(rad)*direction
            assert abs(angle(up,noisy)-degree)<1e-7
            res=methods(s,noisy,eye,a)
            for k in ('B','C0','C','D0','D','E'):
                R,_,msg,delta=res[k]
                ref=base[k][0]
                err=None if ref is None or R is None else angle(ref[2],R[2])
                gap=None if common is None or R is None else angle(common[2],R[2])
                rows.append(dict(bias_deg=degree,direction=label,method=k,status=msg,
                    correction_deg=delta,drift_deg=err,gap_to_fixed_C_deg=gap,
                    success=int(err is not None and err<=a.threshold+1e-9)))
        print(f'{degree:g}° 完成',flush=True)
    table(out/'gravity_details.csv',rows)
    stats=[]
    fig,axes=plt.subplots(1,2,figsize=(11,4.5),layout='constrained')
    for k,color,marker in zip(('B','C0','C','D0','D','E'),['#17786d','#996012','#ec8023','#3580ce','#6548a0','#bd3b43'],'ov^+sx'):
        values=[];rates=[]
        for degree in levels+[None]:
            g=[r for r in rows if r['method']==k and (degree is None or r['bias_deg']==degree)]
            errs=[r['drift_deg'] for r in g if r['drift_deg'] is not None]
            gaps=[r['gap_to_fixed_C_deg'] for r in g if r['gap_to_fixed_C_deg'] is not None]
            n=len(g)
            rate=100*sum(r['success'] for r in g)/n if base[k][0] is not None else None
            mean=float(np.mean(errs)) if errs else None
            stats.append(dict(method=k,bias_deg=degree or 'ALL',tests=n,valid=len(errs),
                MAE_deg=mean,STD_deg=np.std(errs) if errs else None,Max_deg=max(errs,default=None),
                success_pct=rate,mean_gap_to_fixed_C_deg=np.mean(gaps) if gaps else None,
                fallback_count=sum(r['status'].startswith('B:') for r in g) if k=='E' else None))
            stats[-1].update(metrics('gravity', k, g, 'drift_deg', a.threshold, base[k][0] is not None))
            if degree is not None:
                values.append(mean);rates.append(rate)
        if k in ('C0','C'):
            color = '#84909c'
        for ax,y in zip(axes,[values,rates]):
            ax.plot(levels,y,color=color,marker=marker,ms=8,label=(k+' (Fixed Control)' if k in ('C0','C') else k),
                    linestyle='--' if k=='E' else '-',fillstyle='none')
            ax.set_xticks(levels)
            ax.set_xlabel('Injected gravity error (deg)')
            ax.legend()
    axes[0].set_ylabel('Mean drift from own baseline (deg)')
    axes[0].axhline(a.threshold,ls=':',color='gray')
    axes[1].set(ylabel=f'Drift ≤ {a.threshold:g}° (%)',ylim=(-5,105))
    fig.suptitle('Gravity sensitivity | Fixed cloud, four directions per angle')
    fig.savefig(out/'gravity.png',dpi=160)
    table(out/'gravity_summary.csv',stats)
    print('完成',out)

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("experiment", choices=["stability","gravity"])
    mode = cli.parse_args(sys.argv[1:2]).experiment
    {"stability": stability, "gravity": gravity}[mode](sys.argv[2:])
