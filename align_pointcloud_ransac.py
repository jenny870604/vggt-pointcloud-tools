"""單張 GeoCalib + VGGT。使用第一張照片的校正結果，輸出 Z 朝上的點雲。"""
from pathlib import Path
import argparse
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

def preview(raw,geo,final,mask,colors,path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(1,3,figsize=(16,5),constrained_layout=True)
    for ax,p,title in zip(axes,[raw,geo[:, [0, 2]],final[:, [0, 2]]],
                          ["1   Camera","2   GeoCalib | cyan = plane candidates","3   Bed aligned | Z = 0"]):
        ax.scatter(*p.T,c=colors,s=.6,linewidths=0)
        ax.set_aspect("equal",adjustable="datalim")
        ax.set(title=title,xlabel="X",ylabel="-Y" if ax==axes[0] else "Z")
        ax.grid(alpha=.2)
    axes[1].scatter(*geo[mask][:, [0, 2]].T,c="#00ced1",s=.5,linewidths=0)
    axes[2].axhline(0,color="#e67e22",ls="--",lw=1)
    fig.savefig(path,dpi=170)
    plt.close(fig)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ply", type=Path, default=ROOT/"output_vggt/point_cloud.ply")
    p.add_argument("--params", type=Path, default=ROOT/"output_geocalib/geocalib_params.npz")
    p.add_argument("--out", type=Path, help="預設在輸入檔旁加上 _adaptive.ply")
    p.add_argument("--flip", choices=["x","y","z","xy","xz","yz","xyz"],
                   default=None, help="還原匯出 PLY 時曾乘以 -1 的軸，例如 --flip yz")
    p.add_argument("--no-preview", action="store_true")
    p.add_argument("--tol",type=float,default=.012,help="床面距離容差相對於場景尺寸，預設 0.012")
    a = p.parse_args()
    src = a.ply
    out = a.out or src.with_name(src.stem + "_adaptive.ply")
    if out.suffix.lower() != ".ply" or out.resolve() == src.resolve() or (out.exists() and out.samefile(src)):
        p.error("請指定與原檔不同的 .ply 路徑")
    for f in (src, a.params):
        if not f.is_file():
            p.error(f"找不到 {f}，請用 --ply 或 --params 指定實際檔案")
    with np.load(a.params, allow_pickle=False) as data:
        if "gravity" not in data or data["gravity"].size != 3:
            p.error("需要第一張影像的單一 gravity 三維向量")
        up = data["gravity"].astype(float).reshape(3)
    # GeoCalib vec3d 在水平相機約為 (0,-1,0)，即影像向上。
    R = rotation(up)
    signs = np.array([-1. if k in (a.flip or "") else 1. for k in "xyz"])
    transform = R * signs
    ply = PlyData.read(str(src), mmap=False)
    v = ply["vertex"].data
    fields = v.dtype.names
    if not len(v) or not all(k in fields and v[k].dtype.kind=="f" for k in "xyz"):
        p.error("需要含浮點 x,y,z 的非空點雲")
    ids = np.random.default_rng(42).choice(len(v), min(len(v),100000), replace=False)
    sample = np.column_stack([v[k][ids] for k in "xyz"]) * signs
    colors = "#176e81"
    if all(k in fields for k in ("red","green","blue")):
        colors = np.column_stack([v[k][ids] for k in ("red","green","blue")]).astype(float)
        colors = np.clip(colors / (255 if colors.max()>1 else 1),0,1)
    if len(sample)<60 or not np.isfinite(sample).all():
        p.error("有效點不足或存在非有限值")
    geo = sample @ R.T
    # B,t,mask = bed(geo,a.tol)
    # transform = B @ transform
  
    # 自適應 RANSAC
    MAX_ANGLE = 5.0

    try:
        B, t, mask = bed(geo, a.tol)

        # 計算 RANSAC 額外校正的角度
        angle = np.degrees(
            np.arccos(np.clip(B[2, 2], -1, 1))
        )

        print(f"RANSAC 校正角度：{angle:.2f}°")

        if angle <= MAX_ANGLE:
            print("採用 GeoCalib + RANSAC")

        else:
            print("校正角度過大，僅採用 GeoCalib")
            B = np.eye(3)
            t = np.zeros(3)
            mask = np.zeros(len(geo), dtype=bool)

    except ValueError as e:
        print(f"RANSAC 偵測失敗：{e}")
        print("僅採用 GeoCalib")

        B = np.eye(3)
        t = np.zeros(3)
        mask = np.zeros(len(geo), dtype=bool)

    transform = B @ transform
    groups = [tuple("xyz")]
    if all(k in fields for k in ("nx","ny","nz")):
        groups.append(("nx","ny","nz"))
    for keys in groups:
        for start in range(0,len(v),250000):
            block = v[start:start+250000]
            values = np.column_stack([block[k] for k in keys]) @ transform.T
            if keys == groups[0]: values += t
            if keys == groups[0] and not np.isfinite(values).all():
                p.error("點雲含 NaN 或無限值，請先清理")
            for k, col in zip(keys,values.T):
                block[k] = col
    out.parent.mkdir(exist_ok=True, parents=True)
    ply.write(str(out))
    matrix = out.with_name(out.stem+"_matrix.npy")
    H = np.eye(4)
    H[:3,:3], H[:3,3] = transform,t
    np.save(matrix,H)
    print(f"點數 {len(v):,}，已儲存 {out}\n轉換矩陣 {matrix}")
    print("第一階段單位上方向", np.round(R @ (up/np.linalg.norm(up)),6))
    if not a.no_preview:
        path = out.with_name(out.stem+"_compare.png")
        preview(np.column_stack((sample[:,0],-sample[:,1])),
                geo,geo @ B.T+t,mask,colors,path)
        print("側視對照圖",path)

if __name__ == "__main__":
    main()
