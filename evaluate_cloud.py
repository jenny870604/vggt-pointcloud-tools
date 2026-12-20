"""Rotate only the cloud, keeping GeoCalib up fixed. Run beside rotation.py.
Direction labels match gravity trials via Q.T @ up. Drift is relative to each
method's unperturbed up vector, not an absolute leveling error.
"""
import sys
from evaluation_metrics import metrics
import numpy as np
from rotation import parser, load, methods, table, plt, angle
from alignment_geometry import compare


def main(argv):
    p=parser()
    p.add_argument('--angles',default='1,3,5,10',help='Positive cloud tilt magnitudes in degrees')
    p.description=__doc__
    a=p.parse_args(argv)
    a.experiment="cloud"
    try:
        levels=sorted(set(float(x) for x in a.angles.split(',')))
        if not all(0<x<=90 for x in levels): raise ValueError
    except ValueError:
        p.error('請輸入 0 至 90 度間的正數，例如 --angles 1,3,5,10')
    ply,x,s,up,out=load(a)
    del ply,x
    # Direction labels describe fixed up expressed in the original cloud frame.
    eye=np.eye(3)
    base=methods(s,up,eye,a)
    common=base['C'][0]
    print('未擾動 E 選擇',base['E'][2])
    table(out/'baseline.csv',[dict(method=k,status=v[2],correction_deg=v[3]) for k,v in base.items()])
    rows=[]
    for degree in levels:
        for label,direction in zip(['+X','-X','+Y','-Y'],[base['B'][0][0],-base['B'][0][0],base['B'][0][1],-base['B'][0][1]]):
            rad=np.radians(degree)
            # Q.T @ up matches the corresponding gravity-only perturbation.
            K = np.outer(up, direction) - np.outer(direction, up)
            Q = eye + np.sin(rad)*K + (1-np.cos(rad))*(K@K)
            if abs(angle(up, Q.T@up)-degree)>1e-7:
                raise ValueError("旋轉角度不符")
            res = compare(s @ Q.T, up, a.tol, a.max_angle, eye)
            for k in res:
                R,_,msg,delta=res[k]
                ref=base[k][0]
                err=None if ref is None or R is None else angle(ref[2],Q.T @ R[2])
                gap=None if common is None or R is None else angle(common[2],Q.T @ R[2])
                rows.append(dict(bias_deg=degree,direction=label,method=k,status=msg,
                    correction_deg=delta,drift_deg=err,gap_to_baseline_C_deg=gap,
                    success=int(err is not None and err<=a.threshold+1e-9)))
        print(f'{degree:g}° 完成',flush=True)
    table(out/'cloud_details.csv',rows)
    stats=[]
    fig,axes=plt.subplots(1,2,figsize=(11,4.5),layout='constrained')
    for k,color,marker in zip(('A','B','C0','C','D0','D','E'),['#444444','#17786d','#996012','#ec8023','#3580ce','#6548a0','#bd3b43'],'Dov^+sx'):
        values=[];rates=[]
        for degree in levels+[None]:
            g=[r for r in rows if r['method']==k and (degree is None or r['bias_deg']==degree)]
            errs=[r['drift_deg'] for r in g if r['drift_deg'] is not None]
            gaps=[r['gap_to_baseline_C_deg'] for r in g if r['gap_to_baseline_C_deg'] is not None]
            n=len(g)
            rate=100*sum(r['success'] for r in g)/n if base[k][0] is not None else None
            mean=float(np.mean(errs)) if errs else None
            stats.append(dict(method=k,bias_deg=degree or 'ALL',tests=n,valid=len(errs),
                MAE_deg=mean,STD_deg=np.std(errs) if errs else None,Max_deg=max(errs,default=None),
                success_pct=rate,mean_gap_to_baseline_C_deg=np.mean(gaps) if gaps else None,
                fallback_count=sum(r['status'].startswith('B:') for r in g) if k=='E' else None))
            stats[-1].update(metrics('cloud', k, g, 'drift_deg', a.threshold, base[k][0] is not None))
            if degree is not None:
                values.append(mean);rates.append(rate)
        for ax,y in zip(axes,[values,rates]):
            ax.plot(levels,y,color=color,marker=marker,ms=8,label=k,
                    linestyle='--' if k=='E' else '-',fillstyle='none')
            ax.set_xticks(levels)
            ax.set_xlabel('Applied cloud tilt (deg)')
            ax.legend()
    axes[0].set_ylabel('Mean drift from own baseline (deg)')
    axes[0].axhline(a.threshold,ls=':',color='gray')
    axes[1].set(ylabel=f'Drift ≤ {a.threshold:g}° (%)',ylim=(-5,105))
    fig.suptitle('Cloud tilt | Fixed gravity, four directions per angle')
    fig.savefig(out/'cloud.png',dpi=160)
    table(out/'cloud_summary.csv',stats)
    fig.savefig(out/'cloud.svg')
    plt.close(fig)
    print('完成',out)


if __name__ == '__main__':
    main(sys.argv[1:])
