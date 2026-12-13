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

def preview(before, after, colors, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(12, 6), constrained_layout=True)
    for ax, points, title, label in zip(axes, [before, after],
            ["Before | camera frame", "After | Z up"], ["-Y", "Z"]):
        ax.scatter(*points.T, c=colors, s=0.6, linewidths=0)
        ax.set_aspect("equal", adjustable="datalim")
        ax.set(title=title, xlabel="Forward", ylabel=label)
        ax.grid(alpha=.2)
    fig.savefig(path, dpi=170)
    plt.close(fig)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ply", type=Path, default=ROOT/"output_vggt/point_cloud.ply")
    p.add_argument("--params", type=Path, default=ROOT/"output_geocalib/geocalib_params.npz")
    p.add_argument("--out", type=Path, help="預設在輸入檔旁加上 _aligned.ply")
    p.add_argument("--flip", choices=["x","y","z","xy","xz","yz","xyz"],
                   default=None, help="還原匯出 PLY 時曾乘以 -1 的軸，例如 --flip yz")
    p.add_argument("--no-preview", action="store_true")
    a = p.parse_args()
    src = a.ply
    out = a.out or src.with_name(src.stem+"_aligned.ply")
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
    groups = [tuple("xyz")]
    if all(k in fields for k in ("nx","ny","nz")):
        groups.append(("nx","ny","nz"))
    for keys in groups:
        for start in range(0,len(v),250000):
            block = v[start:start+250000]
            values = np.column_stack([block[k] for k in keys]) @ transform.T
            if keys == groups[0] and not np.isfinite(values).all():
                p.error("點雲含 NaN 或無限值，請先清理")
            for k, col in zip(keys,values.T):
                block[k] = col
    out.parent.mkdir(exist_ok=True, parents=True)
    ply.write(str(out))
    matrix = out.with_name(out.stem+"_matrix.npy")
    np.save(matrix,transform)
    print(f"點數 {len(v):,}，已儲存 {out}\n轉換矩陣 {matrix}")
    print("校正後單位上方向", np.round(R @ (up/np.linalg.norm(up)),6))
    if not a.no_preview:
        path = out.with_name(out.stem+"_compare.png")
        preview(np.column_stack((sample[:,2],-sample[:,1])),
                (sample @ R.T)[:,1:], colors, path)
        print("側視對照圖",path)

if __name__ == "__main__":
    main()
