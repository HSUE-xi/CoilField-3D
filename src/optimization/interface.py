"""Streamlit section for an independently specified fixed-ball spacing study."""

from time import perf_counter

import streamlit as st

from src.visualization import SimulationSettings, compute_simulation
from src.downloads import study_filename
from .plots import comparison_slices, plot_spacing_scan
from .study import StudySettings, run_spacing_study, study_zip


@st.cache_data(max_entries=3, ttl=600, show_spinner=False)
def cached_study(settings):
    return run_spacing_study(settings)


def _apply_best():
    settings, study, _ = st.session_state["spacing_study"]
    st.session_state.pop("applied_spacing", None)
    st.session_state.pop("spacing_apply_notice", None)
    preview = SimulationSettings(
        radius_m=settings.radius_m, current_A=settings.current_A, turns=settings.turns,
        mode="pair", spacing_m=study["best"]["spacing_m"], extent_m=1.5*settings.radius_m,
        vector_n=st.session_state.get("vector_n", 7), slice_n=st.session_state.get("slice_n", 41),
        segments=settings.segments, exclusion_m=settings.exclusion_m,
    )
    st.session_state.pop("computed", None)
    try:
        start = perf_counter()
        result = compute_simulation(preview)
        st.session_state["computed"] = (preview, result, perf_counter()-start)
    except (ValueError, MemoryError):
        st.session_state["preview_apply_error"] = True
        return
    # Callbacks run before widgets are re-created, so these updates are legal.
    for name, value in {
        "mode": "同軸雙線圈", "radius": settings.radius_m*100,
        "current": settings.current_A, "turns": settings.turns,
        "spacing": study["best"]["spacing_m"]*100, "extent": preview.extent_m*100,
        "segments": settings.segments, "exclusion": settings.exclusion_m*1000,
        "xy_z": 0.0, "xz_y": 0.0, "yz_x": 0.0,
    }.items():
        st.session_state[name] = value
    st.session_state["applied_spacing"] = (settings, preview.spacing_m)
    st.session_state["spacing_apply_notice"] = (
        f"已套用最佳間距 {preview.spacing_m*100:g} cm；上方磁場預覽與左側參數已更新。"
    )


def render_optimization():
    st.divider()
    st.header("磁場均勻度與線圈間距最佳化")
    st.caption("在固定三維球域內比較同向雙線圈，只改變間距。這裡的研究設定獨立於左側預覽；"
               "完成後可將最佳配置套用至預覽。")
    with st.form("spacing_parameters"):
        a, b, c = st.columns(3)
        radius = a.number_input("研究線圈半徑 R（cm）", 1.0, 50.0, 10.0, 1.0, key="opt_radius")
        current = a.number_input("研究電流 I（A，須大於零）", 0.01, 10.0, 1.0, 0.1, key="opt_current")
        turns = a.number_input("研究每圈匝數 N", 1, 1000, 100, 10, key="opt_turns")
        sphere_ratio = b.number_input("目標球域半徑 a/R", 0.05, 0.8, 0.2, 0.05, key="opt_sphere")
        grid_n = b.selectbox("球域立方格點每軸數", [5, 7, 11, 21], index=2, key="opt_grid")
        segments = b.selectbox("研究每圈線段數", [90, 180, 360, 720], index=2, key="opt_segments")
        lower = c.number_input("掃描下限 d/R", 0.2, 1.5, 0.5, 0.1, key="opt_lower")
        upper = c.number_input("掃描上限 d/R", 0.5, 2.0, 1.5, 0.1, key="opt_upper")
        coarse_step = c.selectbox("粗掃步長 d/R", [0.02, 0.05, 0.1], key="opt_coarse")
        fine_step = a.selectbox("細掃步長 d/R", [0.002, 0.005, 0.01], key="opt_fine")
        exclusion = b.number_input("研究導線排除距離（mm）", 0.01, 5.0, 0.1, 0.1, key="opt_exclusion")
        st.caption("細掃範圍為粗掃最佳點附近 ±一個粗掃步長，並限制在原搜尋範圍內。"
                   "同一球內點集用於所有候選及 d/R=1 基準；點集不會隨候選改變。")
        st.caption("較密格點與較多線段可能需要數十秒，建議先用預設設定確認結果。")
        submitted = st.form_submit_button("掃描線圈間距", key="opt_submit", type="primary")
    if submitted:
        st.session_state.pop("spacing_study", None)
        st.session_state.pop("applied_spacing", None)
        try:
            settings = StudySettings(
                radius_m=radius/100, current_A=current, turns=turns,
                sphere_radius_ratio=sphere_ratio, grid_n=grid_n,
                ratio_min=lower, ratio_max=upper, coarse_step=coarse_step,
                fine_step=fine_step, fine_half_width=coarse_step,
                segments=segments, exclusion_m=exclusion/1000,
            )
            start = perf_counter()
            with st.spinner("正在固定球域中進行粗掃、細掃與基準比較…"):
                study = cached_study(settings)
            st.session_state["spacing_study"] = (settings, study, perf_counter()-start)
        except (ValueError, MemoryError):
            st.error("最佳化未完成：請確認掃描上限大於下限、球域未碰到導線排除區，"
                     "或降低取樣密度後重試。先前的最佳化結果已清除。")
    if "spacing_study" not in st.session_state:
        return
    settings, study, elapsed = st.session_state["spacing_study"]
    best, reference = study["best"], study["helmholtz"]
    a, b, c, d = st.columns(4)
    a.metric("掃描最佳 d/R", f"{best['ratio']:.6g}")
    b.metric("最佳 RMS 不均勻度", f"{100*best['u_rms']:.6g}%")
    c.metric("亥姆霍茲 RMS 不均勻度", f"{100*reference['u_rms']:.6g}%")
    improvement = study["improvement_percent"]
    d.metric("相對基準改善", "無法定義" if improvement is None else f"{improvement:.4g}%")
    st.caption(f"已套用研究：R={settings.radius_m*100:g} cm，I={settings.current_A:g} A，"
               f"N={settings.turns}，a/R={settings.sphere_radius_ratio:g}，"
               f"球內 {len(study['points'])} 點，{settings.segments} 段／圈；"
               f"d/R={settings.ratio_min:g}–{settings.ratio_max:g}，"
               f"粗／細步長={settings.coarse_step:g}/{settings.fine_step:g}。"
               f"本次取得數據時間 {elapsed:.3f} 秒；修改研究欄位後需重新掃描。")
    st.caption("不均勻度越小越好：RMS 指標以每點磁場向量相對平均向量的偏差計算，"
               "同時考慮方向與大小。這是指定球域、格點和掃描解析度內的最佳候選。")
    if study["boundary_best"]:
        st.warning("最佳候選位於搜尋邊界；目前範圍可能不足，請擴大範圍後確認。")
    if not study["baseline_in_range"]:
        st.warning("d/R=1 位於搜尋範圍外，已獨立計算為比較基準；改善值可能為負。")
    st.plotly_chart(plot_spacing_scan(study), width="stretch", key="spacing_scan")
    table = []
    for label, row in (("亥姆霍茲 d/R=1", reference), ("掃描最佳候選", best)):
        table.append({"配置": label, "d/R": row["ratio"], "間距（cm）": row["spacing_m"]*100,
                      "RMS 不均勻度（%）": row["u_rms"]*100,
                      "最大不均勻度（%）": row["u_max"]*100,
                      "平均場向量長度（μT）": row["mean_norm_T"]*1e6})
    st.dataframe(table, hide_index=True, width="stretch")
    figures = comparison_slices(study, settings)
    for column, (label, figure) in zip(st.columns(2), figures.items()):
        with column:
            st.plotly_chart(figure, width="stretch", key="comparison_"+label)
    st.caption("兩張比較圖使用相同 XZ 格點、線段數與色階；橙色虛線圓內是目標球域的中央截面，"
               "圓外未納入球域均勻度。亥姆霍茲配置是中心局部理論基準，有限球域的最佳間距可能略有偏移。")
    st.caption("比較色階放大至兩圖共同的最小與最大強度，沒有從零開始，以呈現細微變化；請依色條讀取實際 μT 值。")
    st.download_button("下載最佳化數據（ZIP）", study_zip(study, settings),
                       file_name=study_filename(settings, best["ratio"]), mime="application/zip",
                       on_click="ignore", key="study_download")
    st.button("套用最佳間距至磁場預覽", key="apply_optimization", on_click=_apply_best)
    applied = st.session_state.get("applied_spacing")
    if applied is not None and applied[0] == settings and "computed" in st.session_state:
        st.success(f"已套用最佳雙線圈配置：d/R={best['ratio']:g}，間距 {applied[1]*100:g} cm。"
                   "頁面上方的磁場預覽已重新計算，左側參數已同步更新。")
    st.caption("套用會切換成雙線圈，將預覽範圍設為 ±1.5R，並把三個截面移回中心。")
