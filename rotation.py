"""Rotate a matching run_all A.ply/B.ply pair. Coordinates are Z-up."""
from pathlib import Path
import argparse, csv, datetime
import numpy as np
from plyfile import PlyData
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
from alignment_geometry import compare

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
        dirs=[p.parent for p in (ROOT/'outputs').rglob('A.ply')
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
    from run_paths import owner, OUTPUTS
    out=(owner(a.folder) or OUTPUTS/'external')/'experiments'/datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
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
    return compare(s@Q.T, Q@up, a.tol, a.max_angle, np.eye(3))

def table(path,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)

def trial(s,up,a,base,roll,pitch):
    Q=rotation_xy(roll,pitch)
    results=methods(s,up,Q,a)
    rows=[]
    for key,(R,t,msg,delta) in results.items():
        ref=base[key][0]
        err=None if ref is None or R is None else angle(ref[2],Q.T@R[2])
        rows.append(dict(roll=roll,pitch=pitch,method=key,status=msg,
                         ransac_deg=delta,error_deg=err,
                         success=int(err is not None and err<=a.threshold+1e-9)))
    return Q,results,rows

def demo():
    p=parser()
    p.add_argument('--roll',type=float)
    p.add_argument('--pitch',type=float)
    a=p.parse_args()
    ply,x,s,up,out=load(a)
    def ask(name):
        while True:
            try:
                v=float(input(name+' 角度（Enter = 0） ') or 0)
                if np.isfinite(v): return v
            except ValueError: pass
            print('請輸入數字，例如 -10')
    r=a.roll if a.roll is not None else ask('Roll / X')
    pch=a.pitch if a.pitch is not None else ask('Pitch / Y')
    base=methods(s,up,np.eye(3),a)
    Q,results,rows=trial(s,up,a,base,r,pch)
    table(out/'demo.csv',rows)
    v=ply['vertex'].data
    normals=None
    if all(k in v.dtype.names for k in ('nx','ny','nz')):
        normals=np.column_stack([v[k] for k in ('nx','ny','nz')])
    fig,axs=plt.subplots(2,len(rows),figsize=(23,7),layout='constrained')
    radius=np.percentile(np.linalg.norm(s-s.mean(0),axis=1),99.7)
    for j,row in enumerate(rows):
        key=row['method']
        R,t,msg,_=results[key]
        err=row['error_deg']
        label='N/A' if err is None else f'{err:.3f}°'
        print(key,msg,'恢復誤差',label)
        axs[0,j].set_title(f'{key}   {label}')
        if R is None:
            for ax in axs[:,j]: ax.set_axis_off()
            axs[0,j].text(.1,.5,'Fit failed',transform=axs[0,j].transAxes)
            continue
        H=R@Q
        for k,col in zip('xyz',(x@H.T+t).T): v[k]=col
        if normals is not None:
            for k,col in zip(('nx','ny','nz'),(normals@H.T).T): v[k]=col
        ply.write(str(out/(key+'.ply')))
        y=(s-s.mean(0))@H.T
        for i,ax in enumerate(axs[:,j]):
            ax.scatter(y[:,i],y[:,2],s=.03,color='#134965',alpha=.35)
            ax.axhline(0,color='#d75525',lw=.8)
            ax.set(xlim=(-radius,radius),ylim=(-radius,radius),aspect='equal',
                   xlabel='XY'[i],ylabel='Z')
    fig.suptitle(f'Roll {r:g}°   Pitch {pch:g}°   |   Recovery error vs. own baseline   |   E = {results["E"][2]}')
    fig.savefig(out/'preview.png',dpi=130)
    plt.close(fig)
    print('完成',out/'preview.png')

if __name__=='__main__':
    demo()
