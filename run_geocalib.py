import torch
import time
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path
from geocalib import GeoCalib

# ==========================
# 1. 基本設定
# ==========================
from run_paths import ROOT, current_run
OUTPUT_DIR = current_run()
if not (OUTPUT_DIR / "prediction.npz").is_file():
    raise FileNotFoundError("請先執行 python run_vggt.py")
with np.load(OUTPUT_DIR / "prediction.npz", allow_pickle=False) as data:
    first = str(data["image_names"][0])
IMAGE_PATH = str(ROOT / "my_images" / Path(first).name)
print("VGGT 首張影像", IMAGE_PATH)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# 先使用 CPU
device = "cpu"

# 若要測試 MPS，可以改用下面這行
# device = "mps" if torch.backends.mps.is_available() else "cpu"

print("PyTorch version:", torch.__version__)
print("MPS available:", torch.backends.mps.is_available())
print("Device:", device)

if not Path(IMAGE_PATH).is_file():
    raise FileNotFoundError(f"找不到圖片：{IMAGE_PATH}")


# ==========================
# 2. 載入 GeoCalib 模型
# ==========================
print("\n載入 GeoCalib 模型...")

model = GeoCalib().to(device)
model.eval()


# ==========================
# 3. 讀取圖片
# ==========================
image = model.load_image(IMAGE_PATH).to(device)

print("Image shape:", image.shape)


# ==========================
# 4. 執行相機校正
# ==========================
print("\n開始相機校正...")

start = time.perf_counter()

with torch.no_grad():
    result = model.calibrate(image)

elapsed = time.perf_counter() - start


# ==========================
# 5. 取得預測結果
# ==========================
camera = result["camera"]
gravity = result["gravity"]

print("\n可用的輸出項目：")
print(result.keys())

print("\n===== 原始輸出 =====")
print("Camera:", camera)
print("Gravity:", gravity)


# ==========================
# 6. 取得角度與重力向量
# ==========================
roll, pitch = gravity.rp[0]

roll_deg = torch.rad2deg(roll).item()
pitch_deg = torch.rad2deg(pitch).item()
vfov_deg = torch.rad2deg(camera.vfov).item()

gravity_vector = (
    gravity.vec3d[0]
    .detach()
    .cpu()
    .numpy()
)

print("\n===== GeoCalib Result =====")
print(f"Roll    : {roll_deg:.2f}°")
print(f"Pitch   : {pitch_deg:.2f}°")
print(f"vFoV    : {vfov_deg:.2f}°")
print(f"Gravity : {gravity_vector}")
print(f"Time    : {elapsed:.3f} sec")
print("==========================")


# ==========================
# 7. 儲存校正參數
# ==========================
np.savez(
    OUTPUT_DIR / "geocalib_params.npz",
    roll_deg=roll_deg,
    pitch_deg=pitch_deg,
    vfov_deg=vfov_deg,
    gravity=gravity_vector
)

print("\n校正參數已儲存")


# ==========================
# 8. 取得原始影像
# ==========================
img = (
    image.detach()
    .cpu()
    .permute(1, 2, 0)
    .numpy()
)

img = np.clip(img, 0, 1)

ih, iw = img.shape[:2]


# ==========================
# 9. 取得 Up Field
# ==========================
up = (
    result["up_field"][0]
    .detach()
    .cpu()
    .numpy()
)


# ==========================
# 10. 取得 Latitude Field
# ==========================
latitude = (
    result["latitude_field"][0]
    .detach()
    .cpu()
    .numpy()
    .squeeze()
)

latitude_deg = np.degrees(latitude)

h, w = latitude.shape


# ==========================
# 11. 建立視覺化圖片
# ==========================
fig, axes = plt.subplots(2, 2, figsize=(14, 10))


# --------------------------
# 圖一：原始圖片
# --------------------------
axes[0, 0].imshow(img)
axes[0, 0].set_title("Original Image", fontsize=14)
axes[0, 0].axis("off")


# --------------------------
# 圖二：地平線
# --------------------------
axes[0, 1].imshow(img)

if latitude_deg.min() <= 0 <= latitude_deg.max():

    axes[0, 1].contour(
        latitude_deg,
        levels=[0],
        colors="red",
        linewidths=3,
        extent=[0, iw, ih, 0]
    )

else:
    axes[0, 1].text(
        0.5, 0.95,
        "Horizon outside image",
        transform=axes[0, 1].transAxes,
        color="red",
        fontsize=13,
        ha="center",
        va="top",
        bbox=dict(
            facecolor="white",
            alpha=0.8
        )
    )

axes[0, 1].set_title(
    f"Horizon Line | Roll: {roll_deg:.2f}° "
    f"Pitch: {pitch_deg:.2f}°",
    fontsize=14
)

axes[0, 1].axis("off")


# --------------------------
# 圖三：Up Field
# --------------------------
axes[1, 0].imshow(img)

step = max(1, min(h, w) // 15)

y, x = np.mgrid[0:h:step, 0:w:step]

u = up[0, ::step, ::step]
v = up[1, ::step, ::step]

axes[1, 0].quiver(
    x * iw / w,
    y * ih / h,
    u * iw / w,
    v * ih / h,
    color="lime",
    angles="xy",
    scale_units="xy",
    scale=30 / min(h, w),
    width=0.004
)

axes[1, 0].set_title(
    "Up Field",
    fontsize=14
)

axes[1, 0].axis("off")


# --------------------------
# 圖四：Latitude Field
# --------------------------
im = axes[1, 1].imshow(
    latitude_deg,
    cmap="coolwarm"
)

axes[1, 1].set_title(
    "Latitude Field (Degrees)",
    fontsize=14
)

axes[1, 1].axis("off")

fig.colorbar(
    im,
    ax=axes[1, 1],
    fraction=0.046,
    pad=0.04
)


# ==========================
# 12. 設定總標題
# ==========================
fig.suptitle(
    f"GeoCalib Result\n"
    f"Roll: {roll_deg:.2f}° | "
    f"Pitch: {pitch_deg:.2f}° | "
    f"vFoV: {vfov_deg:.2f}°",
    fontsize=18,
    fontweight="bold"
)

plt.tight_layout()


# ==========================
# 13. 儲存圖片
# ==========================
save_path = OUTPUT_DIR / "geocalib_result.png"

plt.savefig(
    save_path,
    dpi=200,
    bbox_inches="tight"
)

print(f"\n圖片已儲存至：{save_path}")

plt.close("all")
