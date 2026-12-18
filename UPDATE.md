# 更新方式

這是原專案的更新包。請先備份本機修改，將壓縮檔內的檔案放在原本 room_ui.py 同一層。Mac Finder 可按 Command + Shift + . 顯示 .gitignore。保留原本 vggt/、LICENSE.txt、requirements.txt、my_images/ 和使用中的環境。啟動指令為 python room_ui.py。沒有新增套件需求。

確認新版可用後可移走下列舊檔，已刪除的不用補回。

| 舊檔 | 新入口 |
|---|---|
| run_vggt.py、export_frames.py | python reconstruction.py |
| rotation_demo.py | python rotation.py --roll 10 --pitch -5 |
| evaluate_gravity.py | python evaluate.py gravity |
| evaluate_stability.py | python evaluate.py stability |

run_paths.py 是共用模組，請與其他程式放在一起。每次新重建都會建立 outputs/時間戳/。既有輸出不會自動搬移，舊 A～E 資料夾可直接開啟。用舊影像校正時請自行確認來源。未提供的 test_room.py 沒有放回。若本機仍有舊測試，其 import 與 frames 資料夾參數需配合 reconstruction.py 更新。

CLI 預設選取最新有 point_cloud.ply 的一次重建。若要比較其他組，請成對指定 --ply 與 --params。手動指定檔案時輸出預設放在 outputs/external/。若上游模型尚未安裝，請依 README 設定原專案環境。

.gitignore 不會取消 Git 已追蹤的檔案。舊資料夾仍保留忽略規則。
