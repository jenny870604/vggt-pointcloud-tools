from pathlib import Path
import gc
import time

import numpy as np
import torch
import torch.nn.functional as F

from vggt.models.vggt import VGGT
from vggt.utils.load_fn import load_and_preprocess_images


ROOT = Path(__file__).resolve().parent
IMAGE_DIR = ROOT / "my_images"
OUTPUT_DIR = ROOT / "output_vggt"

# 首次先測試 2 張照片與較小尺寸。
MAX_IMAGES = 26
LONG_SIDE = 392  # 必須是 patch size 14 的倍數


def main():
    if not torch.backends.mps.is_available():
        raise RuntimeError("MPS 無法使用，請確認目前 Python 環境。")

    paths = sorted(
        p for p in IMAGE_DIR.glob("*")
        if p.suffix.lower() in {".jpg", ".jpeg", ".png"}
    )

    if len(paths) < 2:
        raise RuntimeError("請在 my_images 放入至少 2 張 JPG／PNG。")

    paths = paths[:MAX_IMAGES]
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("使用照片：", [p.name for p in paths], flush=True)

    # 先使用官方讀圖流程，再縮小為 14 的倍數。
    images = load_and_preprocess_images([str(p) for p in paths])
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
        image_names=np.array([p.name for p in paths]),
        inference_seconds=np.array(elapsed),
    )

    valid = (
        np.isfinite(points).all(axis=-1)
        & np.isfinite(confidence)
    )
    if not valid.any():
        raise RuntimeError("沒有有效的有限數值點，請貼上執行輸出。")

    # 僅供首次展示：保留有效點中信心分數較高的一半。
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