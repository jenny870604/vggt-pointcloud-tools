"""Experiment C: VGGT camera coordinates -> RANSAC + SVD. No gravity input."""
from pathlib import Path
import argparse
import numpy as np
from plyfile import PlyData

from run_paths import current_run, OUTPUTS


from alignment_geometry import fit_support_plane, CAMERA

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ply", type=Path, default=None)
    p.add_argument("--out", type=Path)
    p.add_argument("--flip", choices=["x","y","z","xy","xz","yz","xyz"],
                   default=None, help="還原匯出 PLY 時曾乘以 -1 的軸，例如 --flip yz")
    p.add_argument("--no-preview", action="store_true")
    p.add_argument("--tol",type=float,default=.012,help="平面距離容差相對於場景尺寸，預設 0.012")
    a = p.parse_args()
    src = a.ply or current_run()/"point_cloud.ply"
    base = src.parent if a.ply is None else OUTPUTS/"external"
    from datetime import datetime
    out = a.out or base/"ransac"/datetime.now().strftime("%Y%m%d_%H%M%S_%f")/(src.stem+"_ransac.ply")
    if out.suffix.lower() != ".ply" or out.resolve() == src.resolve() or (out.exists() and out.samefile(src)):
        p.error("請指定與原檔不同的 .ply 路徑")
    if not src.is_file():
        p.error(f"找不到 {src}，請用 --ply 指定點雲")
    # 固定換軸，假設相機的影像上方大致朝上。無需估測重力。
    R = CAMERA
    signs = np.array([-1. if k in (a.flip or "") else 1. for k in "xyz"])
    transform = R * signs
    ply = PlyData.read(str(src), mmap=False)
    v = ply["vertex"].data
    fields = v.dtype.names
    if not len(v) or not all(k in fields and v[k].dtype.kind=="f" for k in "xyz"):
        p.error("需要含浮點 x,y,z 的非空點雲")
    ids = np.random.default_rng(42).choice(len(v), min(len(v),100000), replace=False)
    sample = np.column_stack([v[k][ids] for k in "xyz"]) * signs
    if not np.isfinite(sample).all() or len(sample)<30:
        p.error("需要至少 30 個有效點，請先清除非有限值")
    initial = sample @ R.T
    try:
        B, shift, mask = fit_support_plane(initial, a.tol)
    except ValueError as exc:
        p.error(str(exc))
    M = B @ transform
    out.parent.mkdir(parents=True, exist_ok=True)
    for start in range(0,len(v),200000):
        block = v[start:start+200000]
        for keys in [('x','y','z'),('nx','ny','nz')]:
            if not all(k in fields for k in keys):
                continue
            data = np.column_stack([block[k] for k in keys]) @ M.T
            if keys[0]=='x':
                data += shift
            if not np.isfinite(data).all():
                p.error("點雲或法向量包含非有限值")
            for k,col in zip(keys,data.T):
                block[k] = col
    ply.write(str(out))
    print(out)
    if not a.no_preview:
        import matplotlib.pyplot as plt
        fig, axes = plt.subplots(1,2,figsize=(11,5), constrained_layout=True)
        for ax, pts, title in zip(axes,[initial,initial@B.T+shift],
                                  ['Camera axes remapped','C | RANSAC + SVD']):
            ax.scatter(*pts[:,1:].T,s=.4,color='#46677d')
            ax.scatter(*pts[mask,1:].T,s=.6,color='#eb7828')
            ax.set(aspect='equal',title=title,xlabel='Forward',ylabel='Up')
        axes[1].axhline(0,color='black',lw=.7,ls='--')
        fig.savefig(out.with_suffix('.png'),dpi=170)
        plt.close(fig)

if __name__ == '__main__':
    main()
