# 線圈磁場模擬專案交接

本專題以 Python 實作畢奧－沙伐定律，計算圓形線圈的三維磁場，再尋找雙線圈在指定區域中較均勻的間距。三人都參與程式與報告，10 天內完成可操作的展示、數值驗證與開發紀錄。

## 目前狀態

本專案已完成 A/B/C 串接與全系統整合驗收。核心求解、三維圖／截面圖、固定球域間距最佳化、瀏覽器 ZIP 下載與最佳間距套用均已驗證。A 組軸上解析驗證最大相對誤差約 0.00635%；目前共 61 項測試通過，並已在乾淨環境依 requirements.txt 重現。

規劃承接「普通物理報告規劃」對話中的三人方案。A、B、C 是三位成員的角色代號；原先建議由使用者擔任 A 兼整合，實際姓名與意願仍待確認。三組程式的公開介面與單位約定見 API_SPEC.md。

## 安裝與執行

使用 Python 3.12，在專案根目錄執行。requirements.txt 包含 NumPy、Plotly 與 Streamlit。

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

啟動操作介面：

```sh
.venv/Scripts/python.exe -m streamlit run app.py --server.address=127.0.0.1 --browser.gatherUsageStats=false
```

從左側設定單圈或雙圈、半徑、電流、匝數與間距，按「計算磁場」。四個分頁分別顯示三維圖與三張截面；半徑等長度以 cm 輸入、排除距離以 mm 輸入，內部統一轉為 SI。可下載離線互動 HTML 與計算參數 JSON。詳細操作與驗收見 [B 組視覺化紀錄](docs/B_VALIDATION.md)。

頁面下方的「磁場均勻度與線圈間距最佳化」可獨立設定球域、取樣密度與掃描範圍，按「掃描線圈間距」執行粗掃及細掃，並與 d/R=1 比較。下載 ZIP 包含粗掃／細掃／配置比較／固定球內點集 CSV，以及參數 JSON。按「套用最佳間距至磁場預覽」即可切換為最佳雙圈配置。

套用成功會出現一次性的浮動通知，按鈕旁也會保留完成提示；左側設定與上方圖表已同步重算。手動重算預覽或重新掃描會清除舊套用提示。完整步驟見 [操作說明](docs/USER_GUIDE.md)，驗收證據見 [全系統整合驗收](docs/INTEGRATION_ACCEPTANCE.md)。

重現 C 組預設研究與敏感度實驗：

```sh
.venv/Scripts/python.exe -B -m examples.validate_spacing
```

預設 a/R=0.2、球內 515 點、360 段與 0.002 細掃步長時，最佳候選為 d/R=1.000，RMS 不均勻度約 0.04150%，與本次亥姆霍茲基準相同。這是目前格點及掃描解析度下的結果；詳見 [C 組研究與驗證](docs/C_VALIDATION.md)。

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
7. [操作說明](docs/USER_GUIDE.md)及[全系統驗收](docs/INTEGRATION_ACCEPTANCE.md)：安裝、展示與重現核對。

## 預定工具與目錄

核心使用 Python、NumPy，視覺化使用 Plotly、Streamlit；最佳化採確定性網格掃描，不需要機器學習。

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

目前可執行 physics 核心、visualization 圖形、optimization 最佳化、app.py 介面，以及解析驗證與最佳化實驗範例。

## 提交前隱私檢查

只加入與專案相關的檔案；虛擬環境、憑證及本機暫存由 .gitignore 排除。加入暫存區後執行 `python -B tools/check_privacy.py`，檢查將提交的文字檔是否含絕對路徑、私人信箱或常見金鑰格式。此檢查不修改檔案，不列印匹配到的敏感內容；發現項目時拒絕通過。提交作者另使用公開帳號與 GitHub noreply 信箱，避免將私人信箱寫進提交紀錄。自動檢查仍需搭配人工審閱差異。
