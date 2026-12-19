"""單張 GeoCalib + VGGT。使用第一張照片的校正結果，輸出 Z 朝上的點雲。"""
from pathlib import Path
import argparse
from run_paths import current_run, OUTPUTS
import numpy as np
from plyfile import PlyData

ROOT = Path(__file__).resolve().parent

from alignment_geometry import compare
import csv
from datetime import datetime
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

def main():
    p=argparse.ArgumentParser(description="比較 A–E 組，需同一場景的 VGGT PLY 和首張影像的 GeoCalib NPZ")
    p.add_argument('--ply',type=Path,default=None)
    p.add_argument('--params',type=Path,default=None)
    p.add_argument('--out',type=Path,default=None)
    p.add_argument('--tol',type=float,default=.012)
    p.add_argument('--max-angle',type=float,default=5.)
    p.add_argument('--flip',choices='x y z xy xz yz xyz'.split(),default='')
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
        up=data['gravity']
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
    runs=compare(sample,up,a.tol,a.max_angle)
    selected='D' if runs['E'][2]=='D' else 'B'
    titles=dict(A='Camera',B='GeoCalib',C0='RANSAC',C='RANSAC + SVD',
                D0='B + RANSAC',D='B + RANSAC + SVD',E='Adaptive = '+selected)
    fig,axes=plt.subplots(3,len(runs),figsize=(26,11),constrained_layout=True)
    rows=[]
    for j,(name,(R,t,msg,angle)) in enumerate(runs.items()):
        title=titles[name]
        print(name,msg)
        rows.append([name,msg,a.tol,a.max_angle,'' if angle is None else round(angle,4)])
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
            if i<2 and (name in ('C0','C','D0','D') or name=='E' and selected=='D'):
                ax.axhline(0,color='#db6413',ls='--',lw=1)
            ax.set(xlabel='XYZ'[u],ylabel=desc+' / '+'XYZ'[w],aspect='equal')
            ax.tick_params(labelsize=8)
    with (out/'results.csv').open('w',encoding='utf-8-sig',newline='') as f:
        wr=csv.writer(f)
        wr.writerow(['組別','判斷結果','tol','角度門檻','RANSAC 建議旋轉角度'])
        wr.writerows(rows)
    with (out/'E_candidates.csv').open('w',encoding='utf-8-sig',newline='') as f:
        wr=csv.writer(f)
        wr.writerow(['method','status','selected','matrix','ply'])
        for name in ('B','C0','C','D0','D'):
            R,_,msg,_=runs[name]
            wr.writerow([name,msg,int(name==selected),name+'_matrix.npy' if R is not None else '',
                         name+'.ply' if R is not None and not a.no_ply else ''])
    fig.suptitle('Front (camera forward half)   /   Side   /   Top      |      Orange = fitted plane Z = 0')
    fig.savefig(out/'comparison.png',dpi=160)
    plt.close(fig)
    print('結果資料夾',out)

if __name__=='__main__':
    main()
