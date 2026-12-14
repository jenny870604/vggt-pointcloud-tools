# VGGT Point Cloud Tools｜多視角 3D 重建、水平校正比較與物件編輯

[English](README.md) · **繁體中文**

從不同角度拍攝同一個靜態場景，重建彩色點雲，再於同一個視窗框選、命名、移動及旋轉物件。以桌上的玩偶為例，校正後可沿 XY 平面移動玩偶，保持高度不變，並匯出編輯後的完整場景。

已有點雲和 GeoCalib 參數時，可直接跳到[五組校正比較](#比較五種點雲校正方法)。

## 專案結構

在 Apple Silicon Mac 上，使用 [VGGT](https://github.com/facebookresearch/vggt) 重建點雲，並以 [GeoCalib](https://github.com/cvg/GeoCalib) 估計第一張影像的垂直方向。以下列出本專題的四支程式。執行時仍需保留上游 VGGT 套件、模型依賴與授權檔。

| 程式 | 用途 |
| --- | --- |
| `main.py` | 串接重建、GeoCalib 推論、五組校正比較與編輯器 |
| `run_vggt.py` | 讀取照片，以 MPS 重建並保存點雲和照片順序 |
| `run_all.py` | 使用已有的 PLY 與重力參數比較 A～E 組 |
| `manual_split_move.py` | 互動分割、平移、旋轉及匯出點雲 |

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

在專案根目錄建立 `my_images/`，放入至少兩張有重疊視野的 JPG、JPEG 或 PNG。建議以 `001.jpg`、`002.jpg` 等方式命名。程式按檔名排序，可在 VGGT 推論腳本調整 `MAX_IMAGES` 和 `LONG_SIDE`。建議先用 5 張、長邊 280 測試，再依記憶體容量調整。

```bash
python main.py
```

預設會比較五組方法並開啟 E 組編輯器。第一次使用建議先執行 `python main.py --no-editor`，再檢查比較圖。每次執行使用新的 `runs/<批次>/`，終端機會顯示比較結果的完整路徑。

| 需求 | 指令 |
| --- | --- |
| 指定照片資料夾 | `python main.py --images ./photos` |
| 執行比較後編輯 B 組 | `python main.py --group B` |
| 沿用重建，重新估計重力 | `python main.py --reuse runs/RUN_ID --images my_images` |
| 沿用點雲及重力參數 | `python main.py --reuse output_vggt --params output_geocalib/geocalib_params.npz --no-editor` |
| 直接編輯任一點雲 | `python main.py --edit path/to/E.ply` |

將範例路徑換成實際位置。單用 `--reuse` 時需保留原始照片、含 `image_names` 的 `prediction.npz` 和 `point_cloud.ply`。如果另給 `--params`，只需要點雲和相符的重力參數。切換第一張照片時請重新執行完整流程。

## 比較五種點雲校正方法

`run_all.py` 讀取同一次重建的點雲與第一張影像的 GeoCalib 參數，一次比較五組方法。它只做後處理，不執行 VGGT 或 GeoCalib 推論。

| 組別 | 方法 | 如何決定垂直方向 |
| --- | --- | --- |
| A | VGGT | 固定轉換相機座標軸，將影像上方當成 +Z |
| B | GeoCalib | 依第一張影像估計的重力方向校正 |
| C | RANSAC + SVD | 從 A 尋找下方支撐平面，以 SVD 精修法向量 |
| D | GeoCalib + RANSAC + SVD | 從 B 再做一次支撐平面校正 |
| E | 依角度選擇 B 或 D | D 通過平面檢查且額外旋轉不超過 5° 時採用 D，否則保留 B |

### 執行比較

若兩個檔案都在同一個 `runs/` 子資料夾，將下方的 `RUN_ID` 換成實際資料夾名稱。若分開存放，直接指定各自的路徑。

```bash
python run_all.py --ply runs/RUN_ID/point_cloud.ply \
  --params runs/RUN_ID/geocalib_params.npz \
  --tol 0.025 --max-angle 5
```

若檔案分別位於 `output_vggt/point_cloud.ply` 和 `output_geocalib/geocalib_params.npz`，直接執行 `python run_all.py`。更換第一張影像後，需重新執行 VGGT 和 GeoCalib。只調整比較參數時可沿用原本的 PLY 和 NPZ。

- `--tol` 控制點到平面的容許距離，預設為場景尺度的 2.5%。
- `--max-angle` 限制 E 組接受的額外旋轉角度，預設 5°。這是實驗設定，尚未跨場景驗證。
- `--no-ply` 略過輸出點雲，保留比較圖、轉換矩陣與 CSV。
- `--office` 僅適用於下方辦公室原始視角及相近尺度。它以相機座標 `-Y > 0.90` 篩選天花板候選點，換視角後這個條件可能選錯表面。

單獨執行 `run_all.py` 時預設建立 `output_compare/<時間戳記>/`。查看 `comparison.png` 可比較正面、側面與俯視投影。正面只顯示原始相機前方的點。橘色虛線標示擬合平面的高度，未必對應地板。

`results.csv` 記錄各組狀態、建議旋轉角度及 E 組選擇原因。**建議旋轉角度和校正後的水平誤差是兩個不同的量。** 成功的組別另存 PLY 和 4×4 轉換矩陣。若 C 或 D 找不到可信平面，程式會記錄原因並繼續其他組別。

### 辦公室案例

同一間辦公室的 26 張影像以五種順序輸入 VGGT，輸入尺寸為 392 × 252。下表以天花板近似水平為前提，列出擬合平面法向量與垂直軸的夾角，單位為度，越小越接近水平。

| 第一張影像 | A | B | C | D | E |
| --- | ---: | ---: | ---: | ---: | ---: |
| 正常拍攝 | 1.09 | 1.36 | 15.86 | 12.17 | 1.36 |
| 大角度仰拍 | 54.83 | 2.70 | 55.28 | 15.03 | 2.70 |
| 側拍牆壁 | 1.12 | 1.01 | 2.72 | 6.62 | 1.01 |
| 小角度仰拍 | 19.95 | 1.07 | 13.56 | 12.29 | 1.07 |
| 俯拍桌面 | 29.59 | 0.98 | 偵測失敗 | 11.65 | 0.98 |

大角度仰拍時，GeoCalib 將估計傾角從 54.83° 降至 2.70°，再套用平面校正後反而增加到 15.03°。五次測試中，D 組建議的額外旋轉角度都超過 5°，因此 E 組全部保留 B 組結果。這個案例尚未證明 E 優於單獨使用 GeoCalib。

**評估限制**　不同順序的實驗另以影像及像素位置匹配原始視角選出的天花板區域，再擬合平面。這項跨視角匹配未整合進 `run_all.py`。部分實驗也改變了其餘影像的順序。結果只描述單一場景的水平程度，缺少獨立重力真值，無法據此判斷整體重建精度。

## 分割與編輯

1. 用 **Rectangle** 或 **Polygon** 選取物件。切換視角後用 **Intersect** 排除背景，再用 **Subtract** 移除誤選的點。
2. 輸入名稱，按 **Add object**。已加入的物件會暫時隱藏，方便繼續分割。
3. 按 **Move** 顯示完整場景，以 **Next object** 切換物件。橘色表示目前操作的物件。
4. 用 X、Y、Z 按鈕平移，或用 **Turn** 每次旋轉 5°。按 **Undo move** 復原，按 **Select** 返回分割模式。
5. 按 **Export all** 匯出物件、剩餘點雲及完整場景。

## 主要輸出

以 `main.py` 完整重建時，`runs/<批次>/` 包含原始 `point_cloud.ply`、`prediction.npz` 和 `geocalib_params.npz`。沿用重建時，原始檔留在來源目錄。

| 比較資料夾 `compare/<時間戳記>/` 內的檔案 | 用途 |
| --- | --- |
| `A.ply` 至 `E.ply` | 各組輸出。C 或 D 偵測失敗時略過該組 |
| `A_matrix.npy` 至 `E_matrix.npy` | 由原始點雲轉到各組座標的 4×4 矩陣 |
| `comparison.png`、`results.csv` | 三視圖、旋轉角度與採用或退回的原因 |

編輯後的完整場景位於所選 PLY 旁的 `manual_split_results/<匯出批次>/scene_edited.ply`。

## 使用限制

若桌面與地板同時入鏡，請檢查擬合平面是否符合預期。E 組退回 B 時只校正垂直方向，不會將支撐面移到 Z = 0。點雲使用模型單位，尚未換算成公尺。移動物件後，原先被遮擋的區域可能留下空洞。

## 來源與授權

- [VGGT 原始專案](https://github.com/facebookresearch/vggt) · [VGGT 授權條款](LICENSE.txt)
- [GeoCalib 原始專案與授權資訊](https://github.com/cvg/GeoCalib)
- 本專題載入 [facebook/VGGT-1B](https://huggingface.co/facebook/VGGT-1B)。使用或散布模型前，請另行確認該權重的授權條款。
