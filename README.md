# VGGT Point Cloud Tools｜多視角 3D 重建、平面校正與物件編輯

從不同角度拍攝同一個靜態場景，重建彩色點雲，再於同一個視窗框選、命名、移動及旋轉物件。以桌上的玩偶為例，校正後可沿 XY 平面移動玩偶，保持高度不變，並匯出編輯後的完整場景。

## 專題實作

本專題使用 [VGGT](https://github.com/facebookresearch/vggt) 預訓練模型重建點雲，使用 [GeoCalib](https://github.com/cvg/GeoCalib) 估計相機的垂直方向。我在 MacBook Air M3（16 GB）上調整推論設定，並實作以下流程。

1. **重建**　以 PyTorch MPS 執行 VGGT，保存點雲與實際輸入的照片順序。
2. **方向校正**　從 `prediction.npz` 取得第一張照片的檔名，用 GeoCalib 在 CPU 推論，將場景上方對齊 +Z。
3. **平面校正**　用 RANSAC 尋找場景下方接近水平的支撐平面，旋轉點雲並將擬合平面移至 Z = 0。
4. **互動編輯**　在 XY、XZ、YZ 投影間切換，手動分割物件，再對選取的物件平移或繞 Z 軸旋轉。

## 安裝

完整重建流程需要支援 MPS 的 Mac。建議使用 Python 3.11 和獨立虛擬環境。請先安裝 Git，首次執行需要網路下載模型權重。

```bash
git clone https://github.com/jenny870604/vggt-pointcloud-tools.git
cd vggt-pointcloud-tools
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
```

## 快速開始

在專案根目錄建立 `my_images/`，放入至少兩張有重疊視野的 JPG、JPEG 或 PNG。建議以 `001.jpg`、`002.jpg` 等方式命名。程式按檔名排序，預設最多讀取前 5 張。`run_vggt.py` 的 `MAX_IMAGES` 和 `LONG_SIDE` 預設分別為 5 和 280，可依記憶體容量調整。

```bash
python main.py
```

每次重建或重新校正都會在 `runs/` 建立時間戳記資料夾。以下指令可分別使用，請將路徑換成自己的檔案位置。

| 需求 | 指令 |
| --- | --- |
| 指定照片資料夾 | `python main.py --images ./photos` |
| 校正後先檢查比較圖 | `python main.py --no-editor` |
| 沿用已有的重建結果 | `python main.py --reuse runs/RUN_ID --images my_images` |
| 直接編輯已校正的點雲 | `python main.py --edit runs/RUN_ID/point_cloud_plane_aligned.ply` |

使用 `--reuse` 時，資料夾需包含同一次重建的 `prediction.npz` 和 `point_cloud.ply`。請保留原始照片與檔名，讓 GeoCalib 能讀取相同的第一張照片。

## 分割與編輯

1. 用 **Rectangle** 或 **Polygon** 選取物件。切換視角後用 **Intersect** 排除背景，再用 **Subtract** 移除誤選的點。
2. 輸入名稱，按 **Add object**。已加入的物件會暫時隱藏，方便繼續分割。
3. 按 **Move** 顯示完整場景，以 **Next object** 切換物件。橘色表示目前操作的物件。
4. 用 X、Y、Z 按鈕平移，或用 **Turn** 每次旋轉 5°。按 **Undo move** 復原，按 **Select** 返回分割模式。
5. 按 **Export all** 匯出物件、剩餘點雲及完整場景。

## 主要輸出

| 檔案 | 用途 |
| --- | --- |
| `point_cloud.ply`、`prediction.npz` | 原始點雲及重建資料 |
| `geocalib_params.npz` | 第一張照片的校正參數 |
| `point_cloud_plane_aligned_compare.png` | 比較原始、重力校正及平面校正結果 |
| `point_cloud_plane_aligned.ply` | 編輯器載入的校正點雲 |
| `point_cloud_plane_aligned_matrix.npy` | 從原始點雲到校正點雲的 4×4 轉換矩陣 |
| `manual_split_results/<匯出批次>/scene_edited.ply` | 編輯後的完整場景，位於輸入 PLY 所在資料夾下 |

## 使用限制

校正前請確認場景中有足夠的水平支撐面。若桌面與地板同時入鏡，請檢查比較圖中青色點是否落在預期平面。Z = 0 代表擬合平面的高度。點雲座標採用模型單位，未換算成公尺。移動物件後，原先被遮擋的區域可能留下空洞。

## 來源與授權

- [VGGT 原始專案](https://github.com/facebookresearch/vggt) · [VGGT 授權條款](LICENSE.txt)
- [GeoCalib 原始專案與授權資訊](https://github.com/cvg/GeoCalib)
- 本專題載入 [facebook/VGGT-1B](https://huggingface.co/facebook/VGGT-1B)。使用或散布模型前，請另行確認該權重的授權條款。
