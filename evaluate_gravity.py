"""Gravity sensitivity experiment using A.ply and B.ply from one run_all output."""
from pathlib import Path
import argparse, csv, datetime
import numpy as np
from plyfile import PlyData
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
def bed(points, tol):
    rng = np.random.default_rng(17)
    q = points[rng.choice(len(points), min(8000,len(points)), replace=False)]
    span = np.ptp(np.percentile(q,[2,98],axis=0),axis=0)
    scale = np.linalg.norm(span)
    if scale <= 0 or not 0 < tol < .1:
        raise ValueError("請檢查點雲或 --tol")
    eps = scale*tol
    low = q[q[:,2]<=np.percentile(q[:,2],65)]
    best = 0
    limit = np.cos(np.radians(25))
    for _ in range(800):
        a,b,c = low[rng.choice(len(low),3,replace=False)]
        n = np.cross(b-a,c-a)
        if np.linalg.norm(n)<1e-9*scale**2:
            continue
        n /= np.linalg.norm(n)
        if abs(n[2]) < limit:
            continue
        if n[2]<0:
            n = -n
        d = np.einsum("ij,j->i",q,n)-a@n
        mask = abs(d)<eps
        if mask.sum()<30 or np.mean(d < -2*eps)>.18:
            continue
        score = mask.sum()-2*(d < -2*eps).sum()
        if score>best:
            best, keep = score, mask
    if best<=0:
        raise ValueError("找不到可信的下方平面，請檢查原始方向或調整 --tol")
    for _ in range(4):
        if keep.mean()<.05 or keep.sum()<30:
            raise ValueError("候選點不足")
        center = q[keep].mean(0)
        _,sv,V = np.linalg.svd(q[keep]-center,full_matrices=False)
        n = V[-1]*np.sign(V[-1,2])
        offset = center@n
        dist = q@n-offset
        keep = abs(dist)<eps
    if n[2]<limit or sv[1]<2*sv[2] or keep.mean()<.05 or np.mean(dist < -2*eps)>.18:
        raise ValueError("平面可靠度不足，請檢查點雲或 --tol")
    # 最短旋轉，保留原水平朝向
    a,b,_ = np.cross(n,[0,0,1])
    K = np.array([[0,0,b],[0,0,-a],[-b,a,0]])
    B = np.eye(3)+K+K@K/(1+n[2])
    return B, np.array([0.,0.,-offset]), abs(points@n-offset)<eps

def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--folder',type=Path,help='含 A.ply、B.ply 的結果資料夾')
    p.add_argument('--tol',type=float,default=.012)
    p.add_argument('--max-angle',type=float,default=5.)
    p.add_argument('--threshold',type=float,default=2.)
    return p

def read(path):
    ply=PlyData.read(str(path),mmap="c")
    v=ply['vertex'].data
    x=np.column_stack([v[k] for k in 'xyz']).astype(float)
    if len(x)<60 or not np.isfinite(x).all():
        raise SystemExit(f'無效點雲 {path}')
    return ply,x

def load(a):
    if not (0<a.tol<.1 and 0<=a.max_angle<=90 and 0<=a.threshold<=180):
        raise SystemExit('請檢查 tol、max-angle、threshold')
    if a.folder is None:
        dirs=[p.parent for p in (ROOT/'output_compare').rglob('A.ply')
              if (p.parent/'B.ply').is_file()]
        if not dirs:
            raise SystemExit('找不到 A.ply、B.ply，請用 --folder 指定同一組結果資料夾')
        a.folder=max(dirs,key=lambda d:(d/'B.ply').stat().st_mtime_ns)
    a.folder=a.folder.resolve()
    print('本次來源',a.folder,flush=True)
    ply,x=read(a.folder/'A.ply')
    _,y=read(a.folder/'B.ply')
    if x.shape!=y.shape:
        raise SystemExit('A、B 點數不同')
    ids=np.random.default_rng(42).choice(len(x),min(100000,len(x)),replace=False)
    s=x[ids]
    # Recover the GeoCalib up vector from the rigid A -> B transformation.
    u,_,vt=np.linalg.svd(s.T@y[ids])
    R=(u@vt).T
    if np.linalg.det(R)<0 or not np.allclose(s@R.T,y[ids],atol=1e-5,rtol=1e-5):
        raise SystemExit('A、B 座標不相符，請確認同一次 run_all 輸出與點順序')
    out=ROOT/'rotation_results'/datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    out.mkdir(parents=True)
    (out/'source.txt').write_text(str(vars(a)),encoding='utf8')
    print('輸出位置',out)
    return ply,x,s,R[2],out

def rotation_xy(roll,pitch):
    if not np.isfinite([roll,pitch]).all():
        raise SystemExit('角度必須是有限數字')
    r,p=np.radians([roll,pitch])
    c,d=np.cos([r,p]); h,k=np.sin([r,p])
    return np.array([[d,0,k],[0,1,0],[-k,0,d]])@np.array([[1,0,0],[0,c,-h],[0,h,c]])

def angle(v,w):
    return float(np.degrees(np.arctan2(np.linalg.norm(np.cross(v,w)),v@w)))

def methods(s,up,Q,a):
    z=Q@up
    axis=np.cross([0.,1.,0.],z)
    if np.linalg.norm(axis)<1e-6:
        axis=np.cross([0.,0.,-1.],z)
    axis/=np.linalg.norm(axis)
    G=np.stack([axis,np.cross(z,axis),z])
    zero=np.zeros(3)
    def fit(R):
        try:
            M,t,_=bed(s@(R@Q).T,a.tol)
            return M@R,t,'OK',angle(M[2],np.eye(3)[2])
        except (ValueError,np.linalg.LinAlgError) as e:
            if "inhomogeneous" in str(e): raise
            return None,None,str(e),None
    A=(np.eye(3),zero,'input',None)
    B=(G,zero,'gravity',None)
    C,D=fit(A[0]),fit(G)
    if D[0] is None:
        E=(G,zero,'B: D failed',None)
    elif D[3]>a.max_angle:
        E=(G,zero,'B: over limit',D[3])
    else:
        E=(*D[:2],'D',D[3])
    return dict(zip('ABCDE',[A,B,C,D,E]))

def table(path,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)

def main():
    p=parser()
    p.add_argument('--angles',default='1,3,5,10',help='Positive gravity error magnitudes in degrees')
    a=p.parse_args()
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
            for k in 'BDE':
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
    for k,color,marker in zip('BDE',['#17786d','#6548a0','#bd3b43'],'osx'):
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
            if degree is not None:
                values.append(mean);rates.append(rate)
        for ax,y in zip(axes,[values,rates]):
            ax.plot(levels,y,color=color,marker=marker,ms=8,label=k,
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
if __name__=='__main__':
    main()
