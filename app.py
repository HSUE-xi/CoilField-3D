"""Interactive B-group magnetic field preview; run with streamlit run app.py."""

from dataclasses import asdict
import json
from time import perf_counter

import numpy as np
import streamlit as st

from src.visualization import (
    SimulationSettings, compute_simulation, export_html, plot_field_3d, plot_slice,
)
from src.optimization.interface import render_optimization
from src.downloads import preview_filename


@st.cache_data(max_entries=6, ttl=600, show_spinner=False)
def cached_simulation(settings):
    # The frozen settings include coils, every grid definition, all slice
    # coordinates, segments and exclusion distance. No un-hashed arguments.
    return compute_simulation(settings)


def build_figures(result, settings):
    figures = {"三維向量圖": plot_field_3d(*result["volume"], settings.coils())}
    maxima = []
    for _, field in result["slices"].values():
        valid = np.isfinite(field).all(axis=1)
        if np.any(valid):
            maxima.append(float(np.linalg.norm(field[valid], axis=1).max()*1e6))
    maximum = max(maxima, default=0) or 1
    for (plane, (points, field)), coordinate in zip(
        result["slices"].items(), settings.slice_coordinates_m
    ):
        figure = plot_slice(points, field, plane=plane, coordinate_m=coordinate)
        figure.update_traces(zmin=0, zmax=maximum, selector=dict(type="heatmap"))
        figures[f"{plane.upper()} 截面"] = figure
    return figures


def main():
    st.set_page_config(page_title="CoilField-3D｜線圈磁場", page_icon="🧲", layout="wide")
    st.title("線圈磁場模擬")
    st.caption("從線圈配置到空間磁場｜畢奧－沙伐定律 · 三維方向 · 截面強度")
    notice = st.session_state.pop("spacing_apply_notice", None)
    if notice is not None:
        st.toast(notice, icon="✅", duration="long")
    with st.sidebar:
        st.header("線圈與觀察設定")
        st.caption("修改後按「計算磁場」套用；下方圖表標示上次已計算的設定。")
        with st.form("simulation_parameters"):
            mode = st.selectbox("線圈配置", ["單線圈", "同軸雙線圈"], key="mode")
            radius = st.number_input("線圈半徑 R（cm）", 1.0, 50.0, 10.0, 1.0, key="radius")
            current = st.number_input("電流 I（A）", -10.0, 10.0, 1.0, 0.5, key="current")
            turns = st.number_input("每圈匝數 N", 1, 1000, 100, 10, key="turns")
            spacing = st.number_input("雙圈間距 d（cm，單圈時忽略）", 0.0, 100.0,
                                      10.0, 1.0, key="spacing")
            st.markdown("**觀察空間**")
            extent = st.number_input("各軸觀察範圍 ±（cm）", 1.0, 100.0,
                                     15.0, 1.0, key="extent")
            vector_n = st.select_slider("三維每軸取樣點數", [3, 5, 7, 9], value=7, key="vector_n")
            slice_n = st.select_slider("截面每軸取樣點數", [21, 41, 61], value=41, key="slice_n")
            xy_z = st.number_input("XY 截面：固定 z（cm）", -100.0, 100.0, 0.0, 1.0, key="xy_z")
            xz_y = st.number_input("XZ 截面：固定 y（cm）", -100.0, 100.0, 0.0, 1.0, key="xz_y")
            yz_x = st.number_input("YZ 截面：固定 x（cm）", -100.0, 100.0, 0.0, 1.0, key="yz_x")
            segments = st.selectbox("每圈離散線段數", [90, 180, 360, 720], index=2, key="segments")
            exclusion = st.number_input("導線排除距離（mm）", 0.01, 5.0,
                                        0.1, 0.1, key="exclusion")
            submitted = st.form_submit_button("計算磁場", type="primary", key="preview_submit")
    if st.session_state.pop("preview_apply_error", False):
        st.error("套用最佳配置時預覽計算未完成，請降低預覽取樣密度後重試。")
    if submitted:
        # Invalidate previous results before validation/solve, including failures.
        st.session_state.pop("computed", None)
        st.session_state.pop("applied_spacing", None)
        try:
            settings = SimulationSettings(
                radius_m=radius/100, current_A=current, turns=turns,
                mode="single" if mode == "單線圈" else "pair", spacing_m=spacing/100,
                extent_m=extent/100, vector_n=vector_n, slice_n=slice_n,
                segments=segments, exclusion_m=exclusion/1000,
                slice_coordinates_m=(xy_z/100, xz_y/100, yz_x/100),
            )
            start = perf_counter()
            with st.spinner("正在計算三維磁場與三種截面…"):
                result = cached_simulation(settings)
            st.session_state["computed"] = (settings, result, perf_counter()-start)
        except (ValueError, MemoryError):
            st.error("計算未完成：請確認截面位置位於觀察範圍內，或降低解析度後重試。")
    if "computed" not in st.session_state:
        st.info("從左側設定線圈，按「計算磁場」開始。")
        st.markdown("### 可以觀察什麼？\n\n"
                    "- 旋轉三維圖，觀察磁場方向與線圈幾何。\n"
                    "- 比較 XY、XZ、YZ 截面中的磁場強度。\n"
                    "- 切換雙線圈並調整間距，觀察中心磁場分布。")
        render_optimization()
        return

    settings, result, elapsed = st.session_state["computed"]
    figures = build_figures(result, settings)
    points, field = result["volume"]
    valid = np.isfinite(field).all(axis=1)
    left, middle, right = st.columns(3)
    left.metric("已計算配置", "單線圈" if settings.mode == "single" else "同軸雙線圈")
    middle.metric("三維有效取樣點", f"{int(valid.sum())} / {len(points)}")
    right.metric("本次取得數據時間", f"{elapsed:.3f} 秒")
    st.caption(f"已套用：R={settings.radius_m*100:g} cm · I={settings.current_A:g} A · "
               f"N={settings.turns} · d={settings.spacing_m*100:g} cm（僅雙圈） · "
               f"範圍 ±{settings.extent_m*100:g} cm · {settings.segments} 段／圈。"
               "修改左側欄位後，請重新按計算。")
    if settings.current_A == 0:
        st.info("電流為零：磁場強度為零，不顯示方向箭頭。")
    st.caption("箭頭已正規化為等長，僅表示方向；取樣點顏色表示強度。"
               "三張截面使用同一色階；空白處為無效點，沒有當成零磁場。")
    st.caption("導線附近峰值會拉高線性色階；想觀察中心區域時，可縮小觀察範圍後重新計算。")
    tabs = st.tabs(list(figures))
    for tab, (name, figure) in zip(tabs, figures.items()):
        with tab:
            st.plotly_chart(figure, width="stretch", key=name,
                            config={"displaylogo": False})
    a, b = st.columns(2)
    a.download_button("下載完整互動圖（HTML）", export_html(figures, settings),
                      file_name=preview_filename(settings, "html"), mime="text/html", on_click="ignore")
    b.download_button("下載計算參數（JSON）", json.dumps(asdict(settings), indent=2),
                      file_name=preview_filename(settings, "json"), mime="application/json", on_click="ignore")
    with st.expander("模型與閱讀方式"):
        st.write("理想細導線、靜態電流、線圈平行 XY 平面；雙圈同向電流、中心位於 z=±d/2。"
                 "從 +z 朝原點看，正電流為逆時針。所有計算使用 m、A、T；介面以 cm、mm 輸入。"
                 "導線附近的空白是數值排除區，不代表真實零磁場。")
        st.caption("下方可進行固定球域的間距最佳化，並套用最佳候選至這個預覽。")
    render_optimization()


if __name__ == "__main__":
    main()
