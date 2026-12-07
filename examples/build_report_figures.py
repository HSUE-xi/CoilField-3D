"""Build report charts from saved CSV evidence without rerunning simulations."""

import csv
from html import escape
from pathlib import Path

import plotly.graph_objects as go
import plotly.io as pio
from plotly.subplots import make_subplots

ROOT = Path(__file__).resolve().parents[1]


def rows(name):
    with (ROOT / "results" / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def values(data, key, scale=1):
    return [float(row[key])*scale for row in data]


def chart_entries():
    axis = rows("single_coil_axis.csv")
    z = values(axis, "z_m", 10)
    figure = make_subplots(rows=2, cols=1, shared_xaxes=True,
                          subplot_titles=("軸上磁場", "逐點相對誤差"))
    figure.add_trace(go.Scatter(x=z, y=values(axis, "analytic_Bz_T", 1e6),
                               name="解析解", mode="lines", line=dict(color="#0f766e")), 1, 1)
    figure.add_trace(go.Scatter(x=z, y=values(axis, "Bz_T", 1e6),
                               name="數值解（360 段）", mode="markers",
                               marker=dict(size=5, color="#ea580c")), 1, 1)
    figure.add_trace(go.Scatter(x=z, y=values(axis, "relative_error_Bz", 100),
                               name="相對誤差", mode="lines+markers"), 2, 1)
    figure.update_yaxes(title_text="Bz（μT）", row=1, col=1)
    figure.update_yaxes(title_text="相對誤差（%）", row=2, col=1)
    figure.update_xaxes(title_text="z/R", row=2, col=1)
    yield (2, "單線圈軸上解析解與數值解", figure,
           "R=0.10 m、I=1 A、N=100、360 段；z/R=-2～2，共 41 點。曲線近乎重疊，需搭配誤差圖判讀。",
           ["single_coil_axis.csv"])

    convergence = rows("single_coil_convergence.csv")
    segments = values(convergence, "segments")
    errors = values(convergence, "max_relative_error_Bz", 100)
    figure = go.Figure()
    figure.add_trace(go.Scatter(x=segments, y=errors, mode="lines+markers", name="軸上最大誤差"))
    figure.add_trace(go.Scatter(x=segments, y=[errors[0]*(segments[0]/s)**2 for s in segments],
                               mode="lines", line=dict(dash="dash"), name="S⁻² 參考線（非擬合）"))
    figure.update_xaxes(type="log", title="每圈線段數 S", tickvals=segments)
    figure.update_yaxes(type="log", title="最大相對誤差（%）")
    yield (3, "線段數收斂", figure,
           "同一組軸上 41 點，線段數 90、180、360、720。S 加倍時最大誤差約降為四分之一；此結論限於本軸上案例。",
           ["single_coil_convergence.csv"])

    coarse, fine = rows("spacing_coarse.csv"), rows("spacing_fine.csv")
    figure = make_subplots(rows=1, cols=2, subplot_titles=("粗掃：全範圍", "細掃：最低點附近"))
    for col, (label, data) in enumerate((("粗掃", coarse), ("細掃", fine)), 1):
        figure.add_trace(go.Scatter(x=values(data, "ratio"), y=values(data, "u_rms", 100),
                                   mode="lines+markers", name=label), 1, col)
        figure.add_vline(x=1, line_dash="dash", line_color="#ea580c", row=1, col=col)
        figure.update_xaxes(title_text="d/R", row=1, col=col)
        figure.update_yaxes(title_text="RMS 不均勻度（%）", row=1, col=col)
    yield (6, "預設球域的粗掃與細掃", figure,
           "a/R=0.2、515 點、360 段。粗掃步長 0.02、細掃 0.002。虛線為 d/R=1；本次最佳已掃描候選與基準重合。兩面板縱軸範圍不同。",
           ["spacing_coarse.csv", "spacing_fine.csv"])

    sensitivity = rows("spacing_sensitivity.csv")
    selected = [next(row for row in sensitivity if row["experiment"] == name)
                for name in ("sphere_0.1R", "default", "sphere_0.3R")]
    figure = go.Figure(go.Bar(
        x=[f"a/R={row['sphere_radius_ratio']}" for row in selected],
        y=values(selected, "best_u_rms", 100),
        text=[f"d/R={float(row['best_ratio']):.3f}" for row in selected], textposition="outside",
        marker_color=["#0f766e", "#2563eb", "#ea580c"]))
    figure.update_xaxes(title="球域半徑／線圈半徑")
    figure.update_yaxes(title="各案例最佳 RMS 不均勻度（%）", rangemode="tozero")
    yield (7, "球域大小對均勻度的影響", figure,
           "各案例固定 grid_n=11、515 點、360 段；a/R 改變時實際點位也隨球域縮放。比較各自最佳已掃描候選，沒有使用不同精度混合比較。",
           ["spacing_sensitivity.csv"])

    confirmation = rows("spacing_confirmation.csv")
    figure = make_subplots(rows=2, cols=2, subplot_titles=(
        "a/R=0.2：RMS", "a/R=0.3：RMS", "a/R=0.2：最大偏差", "a/R=0.3：最大偏差"))
    for col, sphere in enumerate((0.2, 0.3), 1):
        data = [row for row in confirmation if float(row["sphere_radius_ratio"]) == sphere]
        for row_index, (key, name) in enumerate((("u_rms", "RMS"), ("u_max", "最大")), 1):
            figure.add_trace(go.Scatter(x=values(data, "ratio"), y=values(data, key, 100),
                                       mode="lines+markers", name=f"a/R={sphere} {name}",
                                       line=dict(color="#2563eb" if row_index == 1 else "#ea580c")), row_index, col)
            figure.add_vline(x=1, line_dash="dash", line_color="#94a3b8", row=row_index, col=col)
            figure.update_xaxes(title_text="d/R", tickvals=values(data, "ratio"), row=row_index, col=col)
            figure.update_yaxes(title_text="不均勻度（%）", row=row_index, col=col)
    yield (8, "高解析度候選確認：RMS 與最差點的取捨", figure,
           "grid_n=21、4169 點、720 段，只計算四個間距候選。各面板縱軸為局部範圍；連線僅輔助閱讀。a/R=0.3 時，0.998 的 RMS 較低，但最大不均勻度高於 1.000；不能宣稱兩種指標皆改善。",
           ["spacing_confirmation.csv"])


def main():
    parts = ["<!doctype html><html lang='zh-Hant'><head><meta charset='utf-8'>",
             "<meta name='viewport' content='width=device-width,initial-scale=1'>",
             "<title>線圈磁場專題報告圖表</title><link rel='icon' href='data:,'>",
             "<style>body{font-family:system-ui,sans-serif;max-width:1200px;margin:32px auto;padding:0 20px;color:#172033}section{margin:48px 0}p{line-height:1.8}nav a{margin-right:20px}a{color:#1d4ed8}</style></head><body>",
             "<h1>線圈磁場專題報告圖表</h1>",
             "<p>依既有 results/ CSV 建立，不重新計算磁場。可懸停、縮放，使用各圖相機按鈕輸出 PNG；開啟時需連網載入 Plotly 繪圖程式；圖 4、5 的介面截圖條件見報告正文。</p>",
             "<nav>"+"".join(f"<a href='#fig-{n}'>圖 {n}</a>" for n in (2, 3, 6, 7, 8))+"</nav>"]
    for index, (number, title, figure, caption, sources) in enumerate(chart_entries()):
        figure.update_layout(template="plotly_white", height=760 if number in (2, 8) else 480,
                             margin=dict(t=110, b=70), legend=dict(orientation="h", y=1.12, x=0))
        parts.append(f"<section id='fig-{number}'><h2>圖 {number}：{escape(title)}</h2><p>{escape(caption)}</p>")
        parts.append(pio.to_html(figure, full_html=False, include_plotlyjs="cdn" if index == 0 else False,
                                 div_id=f"report-fig-{number}", config={"displaylogo": False,
                                 "toImageButtonOptions": {"format": "png", "filename": f"coil_report_fig_{number}", "scale": 2}}))
        parts.append("<p>數據來源："+"、".join(f"<a href='../results/{name}'>{name}</a>" for name in sources)+"</p></section>")
    parts.append("</body></html>")
    (ROOT / "docs" / "report_figures.html").write_text("\n".join(parts), encoding="utf-8")
    print("Built five report charts (online Plotly loader) from existing CSV data.")


if __name__ == "__main__":
    main()
