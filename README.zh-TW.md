# VGGT Point Cloud Tools｜多視角 3D 重建、水平校正比較

[English](README.md) · **繁體中文** · [校正穩定性測試](#校正穩定性測試)

使用 VGGT 從多視角影像重建彩色點雲，結合 GeoCalib 估計的重力方向與 RANSAC 擬合的平面，比較五種水平校正方法在不同擾動下的穩定性。

已有點雲和 GeoCalib 參數時，可直接跳到[五組校正比較](#比較五種點雲校正方法)。

## 專案結構

在 Apple Silicon Mac 上，使用 [VGGT](https://github.com/facebookresearch/vggt) 重建點雲，並以 [GeoCalib](https://github.com/cvg/GeoCalib) 估計第一張影像的垂直方向。以下列出本專題的主要程式與指令。執行時仍需保留上游 VGGT 套件、模型依賴與授權檔。

| 程式 | 用途 |
| --- | --- |
| `room_ui.py` | 互動檢視與兩點、四點校正 |
| `run_paths.py` | 管理每次重建的輸出位置 |
| `reconstruction.py` | 讀取照片，以 MPS 重建並保存點雲和照片順序 |
| `run_geocalib.py` | 從重建時的第一張影像估計重力方向 |
| `run_ransac.py` | 使用 RANSAC 在點雲中擬合平面 |
| `run_all.py` | 使用已有的 PLY 與重力參數比較 A～E 組 |
| `rotation.py` | 輸入旋轉角度，匯出校正點雲與比較圖 |
| `evaluate.py stability` | 批次測試不同旋轉角度下的方向穩定性 |
| `evaluate.py gravity` | 固定點雲，測試重力方向偏差對 B、D、E 的影響 |

## 安裝

完整重建流程需要支援 MPS 的 Mac。建議使用 Python 3.11。請先安裝 Git，首次執行需要網路下載模型權重。

```bash
git clone https://github.com/jenny870604/vggt-pointcloud-tools.git
cd vggt-pointcloud-tools
python -m pip install -r requirements.txt
python -m pip check
```

## 資料集

本專題使用 [ETH3D](https://www.eth3d.net/datasets) 的三個室內場景。

- Lecture Room (`lecture_room`)
- Living Room (`living_room`)
- Lounge (`lounge`)

## 快速開始

每次只處理一個場景。在專案根目錄建立 `my_images/`，放入至少兩張有重疊視野的 JPG、JPEG 或 PNG。建議以 `001.jpg`、`002.jpg` 等方式命名。程式按檔名排序，可在 VGGT 推論腳本調整 `MAX_IMAGES` 和 `LONG_SIDE`。建議先用 5 張、長邊 280 測試，再依記憶體容量調整。

### 使用互動介面

```bash
python room_ui.py
```

1. 啟動時顯示合成場景。選擇從 `my_images/` 重建，或開啟既有的 `outputs/RUN_ID/`。每次重建的 `RUN_ID` 都是獨立的時間戳記。
2. 開啟整次重建會載入最新的 A～E 比較。也可以直接選擇某次比較的資料夾。選定要測量的點雲後，再設定比例尺。
3. 按下表輸入實測公分數。在點雲選點後按「套用點雲選點」，或按「從影像選點（NPZ）」並開啟同次重建的 `frames/frame_*.npz`。

| 校正方式 | 輸入範例 | 點選順序 |
| --- | --- | --- |
| 兩點 | 桌寬 120 cm | 選取實測桌邊的兩端 |
| 四點 | 桌面 120 × 60 cm | 沿矩形依序點四角，1→2 為長、2→3 為寬 |

確認比例後，點選其他物件的兩點，讀取直線距離、水平距離及高差。更換點雲後要重新校正。建議用另一段已知長度檢查測量誤差。

### 使用命令列

依序執行下列指令。GeoCalib 會從 `prediction.npz` 讀取首張影像的檔名，請保留 `my_images/` 的原始內容直到校正完成。

```bash
python reconstruction.py
python run_geocalib.py
python run_all.py
```

若要單獨測試 RANSAC，可在重建後執行 `python run_ransac.py`。

## 比較五種點雲校正方法

`run_all.py` 讀取同一次重建的點雲與第一張影像的 GeoCalib 參數，一次比較五組方法。它只做後處理，不執行 VGGT 或 GeoCalib 推論。

| 組別 | 方法 | 如何決定垂直方向 |
| --- | --- | --- |
| A | VGGT | 固定轉換相機座標軸，將影像上方當成 +Z |
| B | GeoCalib | 依第一張影像估計的重力方向校正 |
| C | RANSAC + SVD | 從 A 尋找下方支撐平面，以 SVD 精修法向量 |
| D | GeoCalib + RANSAC + SVD | 從 B 再做一次支撐平面校正 |
| E | 依角度選擇 B 或 D | D 通過平面檢查且額外旋轉不超過 5° 時採用 D，否則保留 B |

### 指定其他重建結果

若兩個檔案都在同一個 `outputs/` 子資料夾，將下方的 `RUN_ID` 換成實際資料夾名稱。若分開存放，直接指定各自的路徑。

```bash
python run_all.py --ply outputs/RUN_ID/point_cloud.ply \
  --params outputs/RUN_ID/geocalib_params.npz \
  --tol 0.025 --max-angle 5
```

直接執行 `python run_all.py` 會讀取最近一次重建的 PLY 和同一資料夾的 GeoCalib 參數。手動指定兩個檔案時預設輸出到 `outputs/external/alignment/`。

- `--tol` 控制點到平面的容許距離，預設為場景尺度的 1.2%（0.012），上方範例改用 2.5%（0.025）。
- `--max-angle` 限制 E 組接受的額外旋轉角度，預設 5°。這是實驗設定，尚未以獨立水平真值驗證。
- `--no-ply` 略過輸出點雲，保留比較圖、轉換矩陣與 CSV。

單獨執行 `run_all.py` 時預設建立 `outputs/RUN_ID/alignment/<時間戳記>/`。查看 `comparison.png` 可比較正面、側面與俯視投影。正面只顯示原始相機前方的點。橘色虛線標示擬合平面的高度，未必對應地板。

`results.csv` 記錄各組狀態、建議旋轉角度及 E 組選擇原因。**建議旋轉角度和校正後的水平誤差是兩個不同的量。** 成功的組別另存 PLY 和 4×4 轉換矩陣。若 C 或 D 找不到可信平面，程式會記錄原因並繼續其他組別。

## 校正穩定性測試

已有同一次比較的 `A.ply` 和 `B.ply` 就能測試。保留點的順序，將 `rotation.py`、`evaluate.py` 與 `run_paths.py` 放在專案根目錄。若曾使用 `--no-ply`，請先重新執行比較並輸出點雲。

把下方的 `SCENE` 換成實際含有這兩個檔案的資料夾。省略 `--folder` 時，程式會在 `outputs/` 下選取 B.ply 修改時間最新的一組。切換場景時建議明確指定路徑。

```bash
python -m pip install numpy matplotlib plyfile
SCENE="outputs/RUN_ID/alignment/TIMESTAMP"
python rotation.py --folder "$SCENE" --roll 10 --pitch -5
python evaluate.py stability --folder "$SCENE"
python evaluate.py stability --folder "$SCENE" --angles="5,0;10,0;15,0;20,0;25,0;30,0;35,0;40,0;45,0;0,5;0,10;0,15;0,20;0,25;0,30;0,35;0,40;0,45"
python evaluate.py gravity --folder "$SCENE" --angles 1,3,5,10
```

省略 Demo 的 `--roll` 和 `--pitch` 可互動輸入角度。每次執行會在 `outputs/RUN_ID/experiments/<時間戳記>/` 建立新資料夾，保存來源、圖表與 CSV。Demo 另存各組成功產生的 PLY。

### 三個場景的測試結果

測試使用 `--tol 0.012`（`run_all.py` 預設為 0.012）和 `--max-angle 5`。每組以自身未受擾動的垂直方向為基準，換回原座標系後偏差不超過 2° 算成功。偵測失敗計入成功率分母，平均角度只計有效輸出。表內為成功次數／測試次數。

| 場景 | 測試 | A | B | C | D | E |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Lounge | 小角度 | 0/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| Lounge | 大範圍 | 0/18 | 18/18 | 7/18 | 18/18 | 18/18 |
| Lounge | 重力偏差 | — | 4/16 | — | 16/16 | 9/16 |
| Lecture Room | 小角度 | 0/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| Lecture Room | 大範圍 | 0/18 | 18/18 | 7/18 | 18/18 | 18/18 |
| Lecture Room | 重力偏差 | — | 4/16 | — | 16/16 | 10/16 |
| Living Room | 小角度 | 0/10 | 10/10 | 0/10 | 10/10 | 10/10 |
| Living Room | 大範圍 | 0/18 | 18/18 | 0/18 | 18/18 | 18/18 |
| Living Room | 重力偏差 | — | 4/16 | — | 9/16 | 8/16 |

各組統計結果請見 `alignment-results.csv`。Living Room 的場景名稱依基準擬合角度推定。破折號表示未測試。

旋轉測試同步旋轉點雲及重力方向，因此 B 的偏差預期接近零。重力測試則固定點雲，分別沿四個方向加入 1°、3°、5°、10° 偏差。客廳重力測試中，D 有 10 次輸出、9 次通過，E 有 16 次輸出、8 次通過。退回機制增加了輸出次數，也可能放棄有效的修正。

**評估範圍**　這些測試衡量人工擾動下的方向穩定性。由於缺少獨立的重力方向真值，無法據此判斷校正後的點雲是否真正水平。

## 主要輸出

每次重建的 `outputs/RUN_ID/` 包含 `prediction.npz`、`point_cloud.ply` 與 `frames/`。GeoCalib 在同一層保存 `geocalib_params.npz` 和 `geocalib_result.png`。獨立平面測試存入 `ransac/`，旋轉與重力實驗存入 `experiments/`。

| 比較資料夾 `outputs/RUN_ID/alignment/<時間戳記>/` 內的檔案 | 用途 |
| --- | --- |
| `A.ply` 至 `E.ply` | 各組輸出。C 或 D 偵測失敗時略過該組 |
| `A_matrix.npy` 至 `E_matrix.npy` | 由原始點雲轉到各組座標的 4×4 矩陣 |
| `comparison.png`、`results.csv` | 三視圖、旋轉角度與採用或退回的原因 |

## 從舊版升級

先備份本機修改。若使用更新包，將檔案放到原本的 `room_ui.py` 同一層，保留 `vggt/`、`LICENSE.txt`、`requirements.txt`、`my_images/` 與既有環境。`run_paths.py` 需和其他腳本放在一起。新版運作正常後，可移除下列舊腳本。

| 舊檔案 | 新指令 |
| --- | --- |
| `run_vggt.py` + `export_frames.py` | `python reconstruction.py` |
| `rotation_demo.py` | `python rotation.py --roll 10 --pitch -5` |
| `evaluate_gravity.py` | `python evaluate.py gravity` |
| `evaluate_stability.py` | `python evaluate.py stability` |

- 舊結果不會自動搬移。仍可直接開啟舊 A～E 資料夾。若從舊影像校正，請自行確認影像與點雲來自同一次推論。
- 若仍保留舊版 `test_room.py`，請改用 `from reconstruction import export_frames`，並在 `export_frames(images, points, folder)` 指定新的影格輸出資料夾。
- `.gitignore` 已涵蓋新舊輸出目錄。Git 仍會追蹤已納入版本控制的檔案。macOS Finder 可按 Command + Shift + . 顯示隱藏檔案。

## 使用限制

若桌面與地板同時入鏡，請檢查擬合平面是否符合預期。E 組退回 B 時只校正垂直方向，不會將支撐面移到 Z = 0。PLY 保留模型單位。介面中的尺度校正僅換算畫面上的測量值，不會改寫原始 PLY。

## 來源與授權

- [VGGT 原始專案](https://github.com/facebookresearch/vggt) · [VGGT 授權條款](LICENSE.txt)
- [GeoCalib 原始專案與授權資訊](https://github.com/cvg/GeoCalib)
- 本專題載入 [facebook/VGGT-1B](https://huggingface.co/facebook/VGGT-1B)。使用或散布模型前，請另行確認該權重的授權條款。
