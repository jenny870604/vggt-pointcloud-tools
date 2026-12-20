# VGGT 三維點雲水平校正方法比較與穩健性分析

[English](README.md) · **繁體中文** · [校正穩定性測試](#校正穩定性測試)

使用 VGGT 從多視角影像重建彩色點雲，結合 GeoCalib 估計的重力方向與 RANSAC 擬合的平面，比較七組水平校正方法在不同擾動下的穩定性。

已有點雲和 GeoCalib 參數時，可直接跳到[七組校正比較](#比較七組點雲校正方法)。

<!-- alignment-overview -->
## 七組方法如何決定「上方」

**A｜相機座標基準**　將影像上方轉成點雲的 +Z 軸。若拍攝時相機歪斜，房間仍會跟著傾斜，可用來觀察後續校正的效果。

**B｜GeoCalib 重力校正**　從第一張照片估計垂直方向，再把整片點雲轉正。即使看不見地板也能使用，但第一張的估計誤差會影響整個場景。

**C｜RANSAC 與 SVD 平面校正**　從 A 的點雲下方尋找支撐平面，再用平面內的點透過 SVD 精估法向量。若桌面比地板更明顯，演算法可能選到桌面。

**D｜先校正重力，再擬合平面**　從 B 的結果開始找平面。可靠的平面能修正重力估計的偏差，若找不到可信平面，D 就不會輸出點雲。

**E｜依可靠度選擇結果**　平面通過檢查且額外旋轉角度不超過預設的 5° 時採用 D，其餘情況保留 B。這能保留輸出，也可能捨棄有用的修正。

**C0 與 D0｜消融對照**　每對共用同一次 RANSAC 的最佳三點平面。C0、D0 直接使用該平面，C、D 再做四輪 SVD 精修與內點更新。各組都檢查最終內點分布，第二奇異值必須大於最小奇異值的兩倍。重力擾動時 C0、C 不使用重力，作為固定對照。

`run_all.py` 另存 `E_candidates.csv`，列出各候選結果、檔案與選擇狀態。E 只在 B 和 D 間選擇。

**五個場景 · 三種實驗 · 七組方法**

![各方法相對自身基準的方向穩定性](docs/alignment-summary.svg)

同步旋轉用來驗證座標轉換。另兩項實驗分別檢查重力偏差和點雲傾斜的影響。各方法都與自身基準比較，尚無獨立真值可判定哪一組最接近水平。

[VGGT 授權條款](LICENSE.txt)
<!-- /alignment-overview -->

## 專案結構

在 Apple Silicon Mac 上，使用 [VGGT](https://github.com/facebookresearch/vggt) 重建點雲，並以 [GeoCalib](https://github.com/cvg/GeoCalib) 估計第一張影像的垂直方向。以下列出本專題的主要程式與指令。執行時仍需保留上游 VGGT 套件、模型依賴與授權檔。

| 程式 | 用途 |
| --- | --- |
| `room_ui.py` | 互動檢視與兩點、四點校正 |
| `run_paths.py` | 管理每次重建的輸出位置 |
| `run_vggt.py` | 讀取照片，以 MPS 重建並保存點雲和照片順序 |
| `run_geocalib.py` | 從重建時的第一張影像估計重力方向 |
| `run_ransac.py` | 使用 RANSAC 在點雲中擬合平面 |
| `run_all.py` | 使用已有的 PLY 與重力參數比較 A～E 組 |
| `rotation.py` | 輸入旋轉角度，匯出校正點雲與比較圖 |
| `evaluate.py stability` | 同步旋轉，驗證旋轉等變性 |
| `evaluate.py gravity` | 固定點雲，測試重力方向偏差對 B、C0、C、D0、D、E 的影響 |
| `evaluate_cloud.py` | 固定重力，僅旋轉點雲，測試全部七組方法 |

## 安裝

完整重建流程需要支援 MPS 的 Mac。建議使用 Python 3.11。請先安裝 Git，首次執行需要網路下載模型權重。

```bash
git clone https://github.com/jenny870604/vggt-pointcloud-tools.git
cd vggt-pointcloud-tools
python -m pip install -r requirements.txt
python -m pip check
```

## 資料集

前三個場景來自 [ETH3D](https://www.eth3d.net/datasets)，第四個場景為作者自行拍攝的學校教室。

- Lounge (ETH3D · `lounge`)
- Lecture Room (ETH3D · `lecture_room`)
- Living Room (ETH3D · `living_room`)
- Classroom (自行拍攝，與 Lecture Room 分開統計)
- Stairs (額外測試場景)

## 快速開始

每次只處理一個場景。在專案根目錄建立 `my_images/`，放入至少兩張有重疊視野的 JPG、JPEG 或 PNG。建議以 `001.jpg`、`002.jpg` 等方式命名。程式按檔名排序，可在 `run_vggt.py` 調整 `MAX_IMAGES` 和 `LONG_SIDE`。建議先用 5 張、長邊 280 測試，再依記憶體容量調整。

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
python run_vggt.py
python run_geocalib.py
python run_all.py
```

若要單獨測試 RANSAC，可在重建後執行 `python run_ransac.py`。

## 比較七組點雲校正方法

`run_all.py` 讀取同一次重建的點雲與第一張影像的 GeoCalib 參數，一次比較七組方法。它只做後處理，不執行 VGGT 或 GeoCalib 推論。

| 組別 | 方法 | 如何決定垂直方向 |
| --- | --- | --- |
| A | VGGT | 固定轉換相機座標軸，將影像上方當成 +Z |
| B | GeoCalib | 依第一張影像估計的重力方向校正 |
| C0 | A + RANSAC | 保留最佳三點平面，不做 SVD 精修 |
| C | RANSAC + SVD | 從 A 尋找下方支撐平面，以 SVD 精修法向量 |
| D0 | B + RANSAC | 保留最佳三點平面，不做 SVD 精修 |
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

已有同一次比較的 `A.ply` 和 `B.ply` 就能測試。保留點的順序，將 `rotation.py`、`evaluate.py`、`evaluate_cloud.py`、`alignment_geometry.py` 與 `run_paths.py` 放在專案根目錄。若曾使用 `--no-ply`，請先重新執行比較並輸出點雲。

把下方的 `SCENE` 換成實際含有這兩個檔案的資料夾。省略 `--folder` 時，程式會在 `outputs/` 下選取 B.ply 修改時間最新的一組。切換場景時建議明確指定路徑。

```bash
python -m pip install numpy matplotlib plyfile
SCENE="outputs/RUN_ID/alignment/TIMESTAMP"
python rotation.py --folder "$SCENE" --roll 10 --pitch -5
python evaluate.py stability --folder "$SCENE"
python evaluate.py stability --folder "$SCENE" --angles="5,0;10,0;15,0;20,0;25,0;30,0;35,0;40,0;45,0;0,5;0,10;0,15;0,20;0,25;0,30;0,35;0,40;0,45"
python evaluate.py gravity --folder "$SCENE" --angles 1,3,5,10
python evaluate_cloud.py --folder "$SCENE" --angles 1,3,5,10,15,20,25,30,35,40,45
```

省略 Demo 的 `--roll` 和 `--pitch` 可互動輸入角度。每次執行會在 `outputs/RUN_ID/experiments/<時間戳記>/` 建立新資料夾，保存來源、圖表與 CSV。Demo 另存各組成功產生的 PLY。

### 五個場景的測試結果

測試使用 `--tol 0.012`、`--max-angle 5`。換回原座標後，方向與自身未擾動基準相差 ≤2° 記為穩定。表中為穩定次數／全部次數。平均偏差只計有效輸出。

五場景統計採用更換首張照片後的 Classroom 版本。前一次重建只作對照，不重複計入。兩次都重新執行重建，無法單獨歸因於首張照片。

小角度測試使用 10 組角度，大範圍測試分別繞兩軸從 5° 到 45°，間隔 5°。兩者同步旋轉點雲與重力方向，因此 B 的偏差預期接近零。重力測試固定點雲，沿四個方向分別加入 1°、3°、5°、10° 偏差。A 未測，C0 與 C 不使用重力，作為固定對照。

僅點雲旋轉測試固定重力，沿四個方向各測 11 個角度（1°、3°，以及 5° 至 45° 每隔 5°）。方向標籤表示固定重力轉回原點雲座標後的偏移方向。C0、C 會重新擬合平面。兩種單獨擾動只有 1°、3°、5°、10° 可直接對照。

#### 1a　旋轉等變性驗證（小角度）

| 場景 | A | B | C0 | C | D0 | D | E |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Lounge | 0/10 | 10/10 | 8/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| Lecture Room | 0/10 | 10/10 | 7/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| Living Room | 0/10 | 10/10 | 0/10 | 0/10 | 10/10 | 10/10 | 10/10 |
| Classroom | 0/10 | 10/10 | 0/10 | 0/10 | 10/10 | 10/10 | 10/10 |
| Stairs | 0/10 | 10/10 | 3/10 | 7/10 | 10/10 | 10/10 | 10/10 |
| 合計 | 0/50 | 50/50 | 18/50 | 27/50 | 50/50 | 50/50 | 50/50 |

#### 1b　旋轉等變性驗證（大範圍）

| 場景 | A | B | C0 | C | D0 | D | E |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Lounge | 0/18 | 18/18 | 5/18 | 7/18 | 18/18 | 18/18 | 18/18 |
| Lecture Room | 0/18 | 18/18 | 4/18 | 7/18 | 18/18 | 18/18 | 18/18 |
| Living Room | 0/18 | 18/18 | 0/18 | 0/18 | 18/18 | 18/18 | 18/18 |
| Classroom | 0/18 | 18/18 | 0/18 | 0/18 | 18/18 | 18/18 | 18/18 |
| Stairs | 0/18 | 18/18 | 0/18 | 3/18 | 18/18 | 18/18 | 18/18 |
| 合計 | 0/90 | 90/90 | 9/90 | 17/90 | 90/90 | 90/90 | 90/90 |

#### 2　重力偏差敏感度（C0、C 為 Fixed Control）

| 場景 | A | B | C0 (Fixed Control) | C (Fixed Control) | D0 | D | E |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Lounge | — | 4/16 | 16/16 | 16/16 | 6/16 | 13/16 | 8/16 |
| Lecture Room | — | 4/16 | 16/16 | 16/16 | 10/16 | 16/16 | 10/16 |
| Living Room | — | 4/16 | 16/16 | 16/16 | 1/16 | 1/16 | 1/16 |
| Classroom | — | 4/16 | 16/16 | 16/16 | 1/16 | 3/16 | 3/16 |
| Stairs | — | 4/16 | 16/16 | 16/16 | 4/16 | 11/16 | 4/16 |
| 合計 | — | 20/80 | 80/80 | 80/80 | 22/80 | 44/80 | 26/80 |

#### 3　點雲與重力方向不一致（僅旋轉點雲）

| 場景 | A | B | C0 | C | D0 | D | E |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Lounge | 4/44 | 4/44 | 23/44 | 25/44 | 10/44 | 20/44 | 8/44 |
| Lecture Room | 4/44 | 4/44 | 13/44 | 24/44 | 14/44 | 26/44 | 10/44 |
| Living Room | 4/44 | 4/44 | 0/44 | 0/44 | 3/44 | 1/44 | 1/44 |
| Classroom | 4/44 | 4/44 | 2/44 | 4/44 | 2/44 | 5/44 | 3/44 |
| Stairs | 4/44 | 4/44 | 7/44 | 18/44 | 6/44 | 19/44 | 4/44 |
| 合計 | 20/220 | 20/220 | 45/220 | 71/220 | 35/220 | 71/220 | 26/220 |

#### 未擾動時的平面修正角度（度）

| 場景 | C0 | C | D0 | D | E 選擇 |
| --- | --- | --- | --- | --- | --- |
| Lounge | 12.7014 | 10.5889 | 2.7758 | 1.6462 | D |
| Lecture Room | 14.3171 | 12.7064 | 4.7939 | 1.8235 | D |
| Living Room | 4.833 | 3.8077 | 3.7202 | 3.8792 | D |
| Classroom | 1.8881 | 1.6409 | 2.5293 | 1.3111 | D |
| Stairs | 12.5268 | 16.0926 | 9.7064 | 6.7027 | B |

C0、C 從 A 開始修正，D0、D 從 B 開始修正。表中角度是建議修正量，無法據此推算校正後的水平誤差。

#### 如何解讀結果

- **同步旋轉**保留點雲與重力的相對方向。B、D0、D、E 的一致結果符合預期，無法驗證原始重力是否準確。C0、C 的固定搜尋方向會限制可選平面。
- **重力偏差**實驗中，C0、C 為 Fixed Control。B 的 20/80 反映 2° 門檻只涵蓋 1° 擾動。D 有 44/80 次穩定，D0 為 22/80，但在 Living Room 兩者均為 1/16。E 的回退由平面可靠度與建議修正量決定。
- **僅旋轉點雲**時，C、D 同為 71/220。C 在 Lounge 為 25/44、D 為 20/44，在 Lecture Room 則分別為 24/44、26/44。整體次數相同仍可能掩蓋場景差異。

有效輸出率 = 有效／全部。條件穩定率 = 穩定／有效，無有效輸出時為 N/A。整體穩定率 = 穩定／全部。偏差大於 2° 只表示方向改變，無法據此判定平面選錯。

| 方法 | 無輸出 | 偏差 >2° | 穩定 | 有效輸出率 | 條件穩定率 | 整體穩定率 |
|---|---:|---:|---:|---:|---:|---:|
| C0 | 71 | 104 | 45 | 67.73% | 30.20% | 20.45% |
| C | 102 | 47 | 71 | 53.64% | 60.17% | 32.27% |
| D0 | 65 | 120 | 35 | 70.45% | 22.58% | 15.91% |
| D | 103 | 46 | 71 | 53.18% | 60.68% | 32.27% |

#### 結論與限制

本次僅旋轉點雲時，精修組的有效輸出率較低，條件穩定率較高。不同方法的有效樣本可能不同，不能只用平均偏差排名。五個場景各使用一次重建，同場景共用點雲及固定種子，重複測試不獨立。25° 搜尋限制、5° 回退門檻及 2° 評分門檻都會影響結果。現有證據不足以選出整體最佳方法。

#### 更新統計圖

將 `evaluation_metrics.py` 放在評估程式旁。於專案根目錄執行 `python generate_summary.py`，核對五場景封存資料並刷新兩份統計 CSV 與四張 SVG。保留舊欄位，`success_pct` 對應整體穩定率。新實驗另存於 outputs，不會自動併入封存統計。

[Equivariance](docs/rotation-equivariance.svg) · [Gravity](docs/gravity-sensitivity.svg) · [Cloud tilt](docs/cloud-stability.svg)

[統計結果](alignment-results.csv) · [逐筆紀錄](docs/alignment-trials.csv) · [基準修正角度](docs/alignment-baselines.csv) · [Cloud CSV](docs/cloud-by-angle.csv)

僅點雲旋轉的五個場景均有逐角度統計，只有 Stairs 提供逐方向明細。逐筆紀錄涵蓋其餘三項測試的全部場景及 Stairs 的點雲旋轉。完整合計請使用統計結果。

## 主要輸出

每次重建的 `outputs/RUN_ID/` 包含 `prediction.npz`、`point_cloud.ply` 與 `frames/`。GeoCalib 在同一層保存 `geocalib_params.npz` 和 `geocalib_result.png`。獨立平面測試存入 `ransac/`，旋轉與重力實驗存入 `experiments/`。

| 比較資料夾 `outputs/RUN_ID/alignment/<時間戳記>/` 內的檔案 | 用途 |
| --- | --- |
| `A.ply` 至 `E.ply` | 各組輸出。C 或 D 偵測失敗時略過該組 |
| `A_matrix.npy` 至 `E_matrix.npy` | 由原始點雲轉到各組座標的 4×4 矩陣 |
| `comparison.png`、`results.csv` | 三視圖、旋轉角度與採用或退回的原因 |

## 使用限制

若桌面與地板同時入鏡，請檢查擬合平面是否符合預期。E 組退回 B 時只校正垂直方向，不會將支撐面移到 Z = 0。PLY 保留模型單位。介面中的尺度校正僅換算畫面上的測量值，不會改寫原始 PLY。

## 來源與授權

- [VGGT 原始專案](https://github.com/facebookresearch/vggt) · [VGGT 授權條款](LICENSE.txt)
- [GeoCalib 原始專案與授權資訊](https://github.com/cvg/GeoCalib)
- 本專題載入 [facebook/VGGT-1B](https://huggingface.co/facebook/VGGT-1B)。使用或散布模型前，請另行確認該權重的授權條款。
