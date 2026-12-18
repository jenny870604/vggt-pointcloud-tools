"""單張 GeoCalib + VGGT。使用第一張照片的校正結果，輸出 Z 朝上的點雲。"""
from pathlib import Path
import argparse
from run_paths import current_run, OUTPUTS
import numpy as np
from plyfile import PlyData

ROOT = Path(__file__).resolve().parent

def rotation(up):
    """以相機前方在水平面的投影為 +Y，垂直向上為 +Z。"""
    up = np.asarray(up, dtype=float).reshape(3)
    length = np.linalg.norm(up)
    if not np.isfinite(length) or length < 1e-8:
        raise ValueError("gravity 必須是有限且非零的三維向量")
    z = up / length
    x = np.cross([0., 0., 1.], z)
    if np.linalg.norm(x) < 1e-6:
        x = np.cross([0., 1., 0.], z)
    x /= np.linalg.norm(x)
    return np.stack([x, np.cross(z, x), z])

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
    print(f"擬合平面傾角 {np.degrees(np.arccos(n[2].clip(-1,1))):.2f}°，樣本內點比例 {keep.mean():.1%}，距離門檻 {eps:.5g}")
    return B, np.array([0.,0.,-offset]), abs(points@n-offset)<eps

import csv
from datetime import datetime
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

def ceiling_normal(raw):
    # Only for this office sequence. Assumes ceiling above camera at -Y > 0.90.
    q=raw[::10]
    q=q[-q[:,1]>.90]
    if len(q)<100: return None
    x=q[:,[0,2,1]]*[1,1,-1]
    v=x
    for _ in range(5):
        if len(v)<100: return None
        c,_,rank,_=np.linalg.lstsq(np.c_[v[:,:2],np.ones(len(v))],v[:,2],rcond=None)
        if rank<3:return None
        v=x[np.abs(x@np.r_[c[:2],-1]+c[2])<.012]
    if len(v)<100:return None
    n=np.array([-c[0],-1.,-c[1]])
    return n/np.linalg.norm(n)

def main():
    p=argparse.ArgumentParser(description="比較 A–E 組，需同一場景的 VGGT PLY 和首張影像的 GeoCalib NPZ")
    p.add_argument('--ply',type=Path,default=None)
    p.add_argument('--params',type=Path,default=None)
    p.add_argument('--out',type=Path,default=None)
    p.add_argument('--tol',type=float,default=.012)
    p.add_argument('--max-angle',type=float,default=5.)
    p.add_argument('--flip',choices='x y z xy xz yz xyz'.split(),default='')
    p.add_argument('--office',action='store_true',help='僅限之前的 26 張辦公室，估算天花板傾角')
    p.add_argument('--no-ply',action='store_true',help='只輸出圖片、矩陣與 CSV')
    a=p.parse_args()
    if (a.ply is None) != (a.params is None):
        p.error('請同時指定 --ply 和 --params，避免混用場景')
    if a.ply is None:
        run=current_run()
        a.ply=run/'point_cloud.ply'
        a.params=run/'geocalib_params.npz'
        a.out=a.out or run/'alignment'
    else:
        a.out=a.out or OUTPUTS/'external'/'alignment'
    if not 0<a.tol<.1 or not 0<=a.max_angle<=90:p.error('請檢查 --tol 和 --max-angle')
    for path in (a.ply,a.params):
        if not path.is_file():p.error(f'找不到 {path}，請用 --ply 和 --params 指定檔案')
    with np.load(a.params,allow_pickle=False) as data:
        if 'gravity' not in data:p.error('NPZ 缺少 gravity')
        G=rotation(data['gravity'])
    ply=PlyData.read(str(a.ply),mmap=False)
    v=ply['vertex'].data
    fields=v.dtype.names
    signs=np.array([-1 if k in a.flip else 1 for k in 'xyz'])
    def xyz(keys):return np.column_stack([v[k] for k in keys])
    raw=xyz('xyz')*signs
    if len(raw)<60 or not np.isfinite(raw).all():p.error('有效點不足或含非有限值')
    normals=xyz(('nx','ny','nz'))*signs if all(k in fields for k in ('nx','ny','nz')) else None
    ids=np.random.default_rng(42).choice(len(v),min(len(v),100000),replace=False)
    sample=raw[ids]
    colors=np.array(['#24586f']*len(ids))
    if all(k in fields for k in ('red','green','blue')):
        colors=np.column_stack([v[k][ids] for k in ('red','green','blue')]).astype(float)
        colors=np.clip(colors/(255 if colors.max()>1 else 1),0,1)
    out=a.out/datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    out.mkdir(parents=True)
    ref=ceiling_normal(raw) if a.office else None
    if a.office and ref is None:print('無法估算天花板傾角')
    A=np.array([[1.,0,0],[0,0,1],[0,-1,0]])
    zero=np.zeros(3)
    def fit(R):
        try:
            B,t,_=bed(sample@R.T,a.tol)
        except (ValueError,np.linalg.LinAlgError) as e:
            return None,None,None,str(e)
        return B@R,t,float(np.degrees(np.arccos(B[2,2].clip(-1,1)))),'OK'
    C,D=fit(A),fit(G)
    if D[0] is None:
        E=(G,zero,None,'退回 B，D 偵測失敗，'+D[3])
    elif D[2]>a.max_angle:
        E=(G,zero,D[2],f'退回 B，額外旋轉 {D[2]:.2f}° 超過 {a.max_angle}°')
    else:E=(*D[:3],'採用 D')
    runs=[(A,zero,None,'固定換軸'),(G,zero,None,'GeoCalib'),C,D,E]
    fig,axes=plt.subplots(3,5,figsize=(19,11),constrained_layout=True)
    rows=[]
    for j,(R,t,angle,msg) in enumerate(runs):
        name='ABCDE'[j]
        title=['Camera','GeoCalib','RANSAC','GeoCalib + RANSAC','Adaptive'][j]
        if j==4:title+=' = '+('D' if msg=='採用 D' else 'B')
        print(name,msg)
        tilt='' if ref is None or R is None else round(float(np.degrees(np.arccos(abs(R[2]@ref).clip(0,1)))),3)
        rows.append([name,msg,a.tol,a.max_angle,'' if angle is None else round(angle,4),tilt])
        axes[0,j].set_title(name+'   '+title)
        if R is None:
            for ax in axes[:,j]:
                ax.axis('off')
                ax.text(.5,.5,'No accepted plane',ha='center',transform=ax.transAxes)
            continue
        H=np.eye(4)
        H[:3,:3],H[:3,3]=R*signs,t
        np.save(out/(name+'_matrix.npy'),H)
        if not a.no_ply:
            for k,col in zip('xyz',(raw@R.T+t).T):v[k]=col
            if normals is not None:
                for k,col in zip(('nx','ny','nz'),(normals@R.T).T):v[k]=col
            ply.text=False
            ply.write(str(out/(name+'.ply')))
        pts=sample@R.T+t
        for i,(u,w,desc) in enumerate([(0,2,'Front'),(1,2,'Side'),(0,1,'Top')]):
            ax=axes[i,j]
            mask=sample[:,2]>0 if i==0 else np.ones(len(sample),bool)
            ax.scatter(pts[mask,u],pts[mask,w],c=colors[mask],s=.55,linewidths=0)
            if i<2 and (j in (2,3) or j==4 and msg=='採用 D'):
                ax.axhline(0,color='#db6413',ls='--',lw=1)
            ax.set(xlabel='XYZ'[u],ylabel=desc+' / '+'XYZ'[w],aspect='equal')
            ax.tick_params(labelsize=8)
    with (out/'results.csv').open('w',encoding='utf-8-sig',newline='') as f:
        wr=csv.writer(f)
        wr.writerow(['組別','判斷結果','tol','角度門檻','RANSAC 建議旋轉角度','辦公室天花板傾角估計'])
        wr.writerows(rows)
    fig.suptitle('Front (camera forward half)   /   Side   /   Top      |      Orange = fitted plane Z = 0')
    fig.savefig(out/'comparison.png',dpi=160)
    plt.close(fig)
    print('結果資料夾',out)

if __name__=='__main__':
    main()
