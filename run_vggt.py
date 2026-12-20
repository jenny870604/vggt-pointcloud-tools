from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image, ImageOps
import gc
import time

import numpy as np

from run_paths import current_run


ROOT = Path(__file__).resolve().parent
IMAGE_DIR = ROOT / "my_images"


# 首次先測試 2 張照片與較小尺寸。
MAX_IMAGES = 31
LONG_SIDE = 392  # 必須是 patch size 14 的倍數


def array(x):
    if hasattr(x,'detach'): x=x.detach().float().cpu().numpy()
    return np.asarray(x)

def export_frames(images,points,folder):
    """images: [N,3,H,W] float 0..1; points: [N,H,W,3] same world scale as PLY."""
    if images.ndim==5 and images.shape[0]==1:images=images[0]
    if points.ndim==5 and points.shape[0]==1:points=points[0]
    if images.ndim!=4 or images.shape[1]!=3 or tuple(points.shape)!=(len(images),images.shape[2],images.shape[3],3):
        raise ValueError(f'Expected aligned NCHW images and NHW3 points, received {images.shape}, {points.shape}')
    dest=Path(folder)
    dest.mkdir(parents=True)
    for i in range(len(images)):
        rgb=(array(images[i]).transpose(1,2,0).clip(0,1)*255).round().astype('u1')
        np.savez(dest/f'frame_{i:03}.npz',rgb=rgb,xyz=array(points[i]).astype('f4'))
    print('Frames:',dest)
    return dest


def read_inputs(paths, loader):
    sizes, tags, inputs = [], [], []
    with TemporaryDirectory() as tmp:
        for i, path in enumerate(paths):
            with Image.open(path) as src:
                tag = int(src.getexif().get(274, 1))
                tags.append(tag)
                if tag in range(2, 9):
                    upright = ImageOps.exif_transpose(src)
                    # Write only pixels so downstream loaders cannot apply EXIF twice.
                    path = Path(tmp) / f"{i:05d}.png"
                    Image.fromarray(np.asarray(upright.convert("RGB"))).save(path)
                else:
                    upright = src
                sizes.append([upright.height, upright.width])
                inputs.append(str(path))
        return loader(inputs), np.asarray(sizes), np.asarray(tags)


def main():
    import torch
    import torch.nn.functional as F
    from vggt.models.vggt import VGGT
    from vggt.utils.load_fn import load_and_preprocess_images
    OUTPUT_DIR = current_run(create=True)
    if not torch.backends.mps.is_available():
        raise RuntimeError("MPS 無法使用，請確認目前 Python 環境。")

    paths = sorted(
        p for p in IMAGE_DIR.glob("*")
        if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
    )

    if len(paths) < 2:
        raise RuntimeError("請在 my_images 放入至少 2 張 JPG／PNG／WebP。")

    paths = paths[:MAX_IMAGES]
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("使用照片：", [p.name for p in paths], flush=True)

    # 先使用官方讀圖流程，再縮小為 14 的倍數。
    images, sizes, tags = read_inputs(paths, load_and_preprocess_images)
    print("第一張", paths[0].name, "EXIF", tags[0], "校正後高寬", sizes[0])
    h, w = images.shape[-2:]
    scale = min(1.0, LONG_SIDE / max(h, w))
    new_h = max(14, int(h * scale) // 14 * 14)
    new_w = max(14, int(w * scale) // 14 * 14)

    images = F.interpolate(
        images,
        size=(new_h, new_w),
        mode="bilinear",
        align_corners=False,
    ).float()

    preview = (array(images[0]).transpose(1, 2, 0).clip(0, 1)*255).round().astype("u1")
    Image.fromarray(preview).save(OUTPUT_DIR / "first_input.png")
    print("輸入形狀：", tuple(images.shape), flush=True)
    print("載入模型；第一次需要下載較大的權重檔。", flush=True)

    model = VGGT.from_pretrained("facebook/VGGT-1B")

    # 這次只測試 point map 分支，減少不必要的運算。
    model.camera_head = None
    model.depth_head = None
    model.track_head = None
    gc.collect()

    model = model.eval().to(device="mps", dtype=torch.float32)
    images = images.to("mps")

    print("開始推論……", flush=True)
    torch.mps.synchronize()
    start = time.perf_counter()

    with torch.inference_mode():
        prediction = model(images)

    torch.mps.synchronize()
    elapsed = time.perf_counter() - start
    print(f"模型推論完成：{elapsed:.2f} 秒", flush=True)

    points = prediction["world_points"][0].float().cpu().numpy()
    confidence = (
        prediction["world_points_conf"][0].float().cpu().numpy()
    )
    colors = (
        images.cpu().permute(0, 2, 3, 1).numpy() * 255
    ).clip(0, 255).astype(np.uint8)

    # 保存未過濾結果，方便之後調整顯示方式。
    np.savez_compressed(
        OUTPUT_DIR / "prediction.npz",
        points=points,
        confidence=confidence,
        colors=colors,
        original_image_size_hw=sizes,
        source_exif_orientation=tags,
        image_names=np.array([p.name for p in paths]),
        inference_seconds=np.array(elapsed),
    )

    # 保存影像與三維座標的對應關係
    export_frames(images, points, OUTPUT_DIR / "frames")

    valid = (
        np.isfinite(points).all(axis=-1)
        & np.isfinite(confidence)
    )
    if not valid.any():
        raise RuntimeError("沒有有效的有限數值點，請貼上執行輸出。")

    # 保留信心分數不低於第 10 百分位數的有效點。
    # 這個分數不是機率，也不是準確率。
    threshold = np.quantile(confidence[valid], 0.1)
    keep = valid & (confidence >= threshold)

    xyz = points[keep]
    rgb = colors[keep]

    ply_path = OUTPUT_DIR / "point_cloud.ply"
    with ply_path.open("w", encoding="utf-8") as f:
        f.write(
            "ply\nformat ascii 1.0\n"
            f"element vertex {len(xyz)}\n"
            "property float x\nproperty float y\nproperty float z\n"
            "property uchar red\nproperty uchar green\n"
            "property uchar blue\nend_header\n"
        )
        for point, color in zip(xyz, rgb):
            f.write(
                f"{point[0]:.6f} {point[1]:.6f} {point[2]:.6f} "
                f"{color[0]} {color[1]} {color[2]}\n"
            )

    print(f"保留點數：{len(xyz):,}", flush=True)
    print(f"點雲：{ply_path}", flush=True)
    print(f"原始預測：{OUTPUT_DIR / 'prediction.npz'}", flush=True)


if __name__ == "__main__":
    main()
