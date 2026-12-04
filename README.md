# 線圈磁場模擬專案交接

本專題以 Python 實作畢奧－沙伐定律，計算圓形線圈的三維磁場，再尋找雙線圈在指定區域中較均勻的間距。三人都參與程式與報告，10 天內完成可操作的展示、數值驗證與開發紀錄。

## 目前狀態

本專案已完成 A 組的圓形線圈核心求解器與單圈軸上解析驗證。360 段、41 點的最大相對誤差約 0.00635%，14 項核心測試通過。視覺化介面與最佳化模組尚待 B、C 組實作。

規劃承接「普通物理報告規劃」對話中的三人方案。A、B、C 是三位成員的角色代號；原先建議由使用者擔任 A 兼整合，實際姓名與意願仍待確認。A 的 Coil 與 calculate_field 已實作，其餘模組仍依 API_SPEC.md 規劃開發。

## 安裝與執行

使用 Python 3.12，在專案根目錄執行。requirements.txt 目前只列 A 組核心所需 NumPy，不預先安裝尚未使用的介面套件。

```sh
python -m venv .venv
```

Windows PowerShell 以 `.venv/Scripts/python.exe` 執行以下指令；macOS 或 Linux 改用 `.venv/bin/python`。

```sh
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe -B -m unittest discover -s tests -v
.venv/Scripts/python.exe -B -m examples.validate_single_coil
```

驗證會在 results/ 產生軸上 41 點 CSV、線段數收斂 CSV 與參數 JSON；超出誤差門檻時以非零狀態結束。[A 組實作與驗證紀錄](docs/A_VALIDATION.md) 說明模型、結果及限制。

```python
from src.physics import Coil, calculate_field

coil = Coil(radius_m=0.1, current_A=1.0, turns=100,
            center_m=(0.0, 0.0, 0.0))
B = calculate_field([[0.0, 0.0, 0.0], [0.0, 0.0, 0.1]], [coil])
# B.shape == (2, 3)，欄位為 Bx、By、Bz，單位 T。
```

## 隊友閱讀順序

1. [專案計畫](PROJECT_PLAN.md)：研究問題、範圍、報告架構與風險。
2. [三人分工](TEAM_ASSIGNMENT.md)：負責範圍及驗收方式。
3. [共用 API](API_SPEC.md)：單位、陣列格式、錯誤處理與介面。
4. 各自閱讀 [A 開發指南](A_GROUP_GUIDE.md)、[B 開發指南](B_GROUP_GUIDE.md)、[C 開發指南](C_GROUP_GUIDE.md)。
5. [10 天時程與進度](PROGRESS.md)：每日成果及整合關卡。
6. [隊友交接](TEAM_HANDOFF.md)：啟動清單與可轉貼訊息草稿。

## 預定工具與目錄

核心使用 Python、NumPy。B 組預定使用 Plotly、Streamlit；C 組預定採確定性網格掃描，不需要機器學習。

```text
專案根目錄/
  README.md 與其他協作文件
  src/physics/          A：模型、幾何、磁場求解
  src/visualization/    B：圖形
  src/optimization/     C：取樣、均勻度、掃描
  app.py               B：操作介面，A 協助整合
  tests/               各自負責模組的檢查
  results/             實測 CSV、圖形與執行條件
```

上表同時列出後續預定結構；visualization、optimization 與 app.py 尚未建立。目前可執行的是 physics 核心、測試及解析驗證範例。

## 提交前隱私檢查

只加入與專案相關的檔案；虛擬環境、憑證及本機暫存由 .gitignore 排除。加入暫存區後執行 `python -B tools/check_privacy.py`，檢查將提交的文字檔是否含絕對路徑、私人信箱或常見金鑰格式。此檢查不修改檔案，不列印匹配到的敏感內容；發現項目時拒絕通過。提交作者另使用公開帳號與 GitHub noreply 信箱，避免將私人信箱寫進提交紀錄。自動檢查仍需搭配人工審閱差異。
