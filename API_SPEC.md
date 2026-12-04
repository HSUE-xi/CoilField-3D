# 線圈磁場模擬共用 API

本文件定義 v0.1 介面。2026 年 12 月 4 日已實作 A、B、C 三個功能模組的核心、圖形、取樣與最佳化 API，並串接 Streamlit。全程 SI 單位：位置 m、電流 A、磁場 T。介面可顯示 cm、μT，但由介面在輸入輸出邊界換算，核心不接受混合單位。

## 資料模型與方向

已實作的公開匯入點為 src.physics、src.visualization、src.optimization，請從專案根目錄執行。核心另公開教學近似常數 MU0（H/m）。

```python
@dataclass(frozen=True)
class Coil:
    radius_m: float
    current_A: float
    turns: int
    center_m: tuple[float, float, float]

# 第一版均為平行 XY 平面的圓線圈。
# 從 +z 朝 -z 看，current_A > 0 為逆時針。
# current_A 可為負數或零；turns 為正整數。
```

radius_m 必須有限且 >0，turns 必須為正整數（拒絕 bool），center_m 必須恰有三個有限數。current_A 必須有限。任意旋轉留待擴充，第一版不加入未實作的 normal 欄位。

## A 模組核心求解

```python
def calculate_field(
    points, coils, *, segments=360, exclusion_m=1e-4, chunk_size=256
) -> np.ndarray: ...
```

| 項目 | 契約 |
| --- | --- |
| points | 可轉為 float64 的有限數陣列，形狀 (P,3)；單點仍須用 (1,3) |
| coils | Coil 序列，依序疊加 |
| 回傳 | float64 陣列 (P,3)，欄依序 Bx、By、Bz，單位 T；保留輸入點順序 |
| 空輸入 | 空 points 回傳 (0,3)；空 coils 對所有點回傳零向量 |
| segments | 每圈等角線段數，整數 ≥16，拒絕 bool |
| exclusion_m | 有限正數，是幾何排除距離，不是實體線徑 |
| chunk_size | 正整數，僅影響記憶體配置，不應改變物理結果 |
| 錯誤 | 不符形狀、非有限值、非法參數統一 ValueError，訊息指出欄位 |

空 points 接受 [] 或形狀 (0,3) 陣列。Coil 會將中心轉成不可變 tuple，並複製參數值，避免呼叫端改動原列表影響線圈。超出 float64 可運算範圍的極端參數，求解器以 ValueError 回報，不輸出未標示的 Inf。

求解使用閉合多邊形弦段的中點近似。每一觀察點到任一「非零電流線圈」任一閉合弦段的最短距離 ≤ exclusion_m 時，該點整列回傳 NaN；不可只檢查弦中點距離。其餘點正常求和。B 模組用 np.isfinite(B).all(axis=1) 遮罩；C 模組遇無效點必須報錯，不可自行刪點讓目標區域隨候選間距改變。零電流線圈不觸發排除。

```python
coil = Coil(radius_m=0.1, current_A=1.0, turns=100,
            center_m=(0.0, 0.0, 0.0))
B = calculate_field(np.array([[0., 0., 0.]]), [coil])
# shape (1,3)，Bx/By 接近零，Bz 接近 +6.2831853e-4 T。
# 解析基準為 +6.2831853e-4 T；360 段實測約 +6.2835841e-4 T。
```

## C 模組取樣與均勻度

```python
def sample_sphere(radius_m: float, grid_n: int = 11) -> np.ndarray: ...
def evaluate_uniformity(B: np.ndarray, *, min_mean_T=1e-12) -> dict: ...
```

sample_sphere 在以原點為中心的 [-a,a]³ 產生 grid_n³ 格點，依 x、y、z 順序以 indexing='ij' 展平，保留 x²+y²+z²≤a²（僅邊界比較可用明確記錄的浮點容差），包含中心、不重複。radius_m 有限且 >0，grid_n 為奇數且 ≥3。此為固定點集的等權指標，並非精確體積積分。

實作以整數格點 i,j,k∈[-h,h]、h=(grid_n−1)/2，判斷 i²+j²+k²≤h²，再乘 a/h 轉成 m，因此球面點的納入不依賴浮點容差。grid_n=11、21 分別保留 515、4169 點。半徑與格點尺度超出 float64 可表示範圍時回報 ValueError。

evaluate_uniformity 要求非空 (P,3) 有限陣列。令 b̄=mean(B,axis=0)、m=||b̄||、δ_i=||B_i-b̄||：

```text
u_rms = sqrt(mean(δ_i²))/m       主最佳化指標，無因次
u_max = max(δ_i)/m              輔助最壞點偏差，無因次
```

回傳 mean_B_T（三元素串列）、mean_norm_T（m）、u_rms、u_max、sample_count。min_mean_T 必須有限且 >0；若 m≤min_mean_T，或有 NaN/Inf，拋 ValueError。u_rms 同時反映方向與大小差異，不能換成 |B| 的變異係數卻沿用相同欄名。反向線圈中心場接近零，不適用此指標。

## C 模組間距掃描

```python
def optimize_spacing(
    *, radius_m: float, current_A: float, turns: int,
    points: np.ndarray, ratios: np.ndarray, segments=360,
    exclusion_m=1e-4
) -> dict: ...
```

每一 ratio=d/R，建立相同線圈於 (0,0,±d/2)，呼叫同一 calculate_field 與 evaluate_uniformity。要求 current_A>0，ratios 為非空一維、有限正數且嚴格遞增；points 必須固定且非空。其餘驗證沿用核心規格。任何候選出現無效點或無法定義指標時即拋 ValueError，訊息標示 ratio，不默默忽略。掃描可重現，若主指標完全相同，取最小 ratio。

回傳字典：best_ratio、best_spacing_m、best_u_rms、boundary_best（最佳點是否在此次 ratios 的端點）、rows（依 ratio 排序的紀錄串列）。rows 每列欄位如下：

```text
ratio,spacing_m,u_rms,u_max,mean_Bx_T,mean_By_T,mean_Bz_T,
mean_norm_T,sample_count,segments,runtime_s
```

ratio、u_rms、u_max 無因次；runtime_s 為該候選求解與指標計算的實測秒數。不得回傳預填的假時間。粗掃與細掃分別保留結果，最後合併比較並說明邊界解；兩次掃描共用相同 points。

### 完整研究流程

src.optimization 另公開不可變的 StudySettings、run_spacing_study、study_files 與 study_zip。StudySettings 預設 R=0.1 m、I=1 A、N=100、a/R=0.2、grid_n=11、d/R∈[0.5,1.5]、coarse_step=0.02、fine_step=0.002、fine_half_width=0.02、segments=360、exclusion_m=1e-4 m。

run_spacing_study(settings) 僅建立一次球內點集。粗掃包含上下界，若 1 位於範圍內也明確納入；細掃於粗掃最佳點附近 ±fine_half_width，裁切到原範圍，並保留粗掃最佳點。掃描比值以小數 12 位去重；完整研究流程限制最小細掃步長 1e-6、格點至 31、線段至 1440，及每階段約 200 個區間，以限制互動成本，低階 optimize_spacing 不套用這些預覽上限。

回傳 points、coarse、fine、rows（合併去重排序）、best（完整列）、helmholtz（d/R=1 完整列）、improvement_percent、boundary_best 與 baseline_in_range。即使基準在掃描範圍外仍獨立計算，且不將其混入候選最小值。改善百分比為 100×(u_ref−u_best)/u_ref，基準為零時回傳 None，最佳候選較差時可為負值。

study_files(study,settings) 回傳五個 UTF-8 文字檔的名稱與內容；study_zip 將它們包成可下載 ZIP。檔名為 spacing_coarse.csv、spacing_fine.csv、spacing_comparison.csv、spacing_points.csv、spacing_parameters.json。JSON 僅含允許的物理設定、取樣方法、結果、Python/NumPy 版本與 +08:00 產生時間，不匯出主機識別或本機位置。

## B 模組圖形與匯出

```python
def plot_field_3d(points, B, coils) -> plotly.graph_objects.Figure: ...
def plot_slice(points, B, *, plane: str, coordinate_m: float
               ) -> plotly.graph_objects.Figure: ...
```

points、B 均為對齊的 (P,3)。plot_slice 的 plane 限 xy/xz/yz；點須位於 coordinate_m 指定平面上的完整規則格點，容差 1e-10 m，以座標排序重建網格，不依賴呼叫端展平順序。不合格輸入拋 ValueError。熱力圖顯示 ||B||，無效值留白並標示；3D 圖濾除 NaN、零向量不做除零正規化，註明箭頭是否經正規化。圖軸標 m 或顯示換算後單位，色條標 T 或 μT。

第一版三維圖以等長正規化錐形箭頭表示方向，另以取樣點顏色表示 ||B||（μT）；箭頭色彩不編碼場強。零場保留強度點但不畫箭頭。截面要求每個自由軸至少兩個取樣位置，等距性以 rtol=1e-7、atol=1e-12 m 檢查，不接受缺格或重複格點。所有非有限磁場向量均作為無效點處理，位置必須有限。

B 模組另提供 SimulationSettings（不可變、所有物理量採 SI）、compute_simulation(settings) 與 export_html(figures, settings)。compute_simulation 一次將三維格點與三截面點集交給 A 模組的 calculate_field，回傳 volume=(points,B)、slices={xy:(points,B),xz:(points,B),yz:(points,B)}。slice_coordinates_m 依序為 XY 的 z、XZ 的 y、YZ 的 x；每張切面固定座標須位於觀察立方體內。

Streamlit 介面以表單提交觸發計算，快取鍵包含完整設定（線圈、觀察範圍、兩種取樣密度、三個截面位置、segments、exclusion_m）。改動未提交時，圖旁標示上次計算設定；新計算失敗時清除舊圖與下載。三張截面共用 [0, 全部截面最大有限場強] 色階，全零時使用 [0,1] μT 以維持有效顯示。

圖形函式只回傳 Figure，不寫檔、不重新求解。B 模組的介面處理 Figure HTML 匯出，C 模組處理掃描 CSV 匯出。CSV 使用 UTF-8、英文欄名與 SI 數值，另保存同名參數 JSON（線圈、取樣、排除距離、粗細掃範圍、版本與日期，不含本機識別資訊），points 另存 x_m,y_m,z_m CSV 以便精確重現。

B 模組的 HTML 將 Plotly 程式內嵌一次，包含四張互動圖與允許的物理設定，不依賴外部 script 下載。JSON 僅序列化 SimulationSettings，不包含環境變數、主機資料或絕對路徑。

## 首次串接樣例

A 模組的串接樣例包含「原點單圈、兩個軸上點」與「d/R=1 雙圈、固定球內點」兩組真實輸出。開發 B 模組時可先用固定示意向量檢查畫圖，但畫面需標示測試資料；開發 C 模組時可先用軸上解析解測試掃描，不能把軸上取樣結果標為三維球域最佳化。原 Day 3 規劃已完成 B/C 模組與正式求解器的串接。
