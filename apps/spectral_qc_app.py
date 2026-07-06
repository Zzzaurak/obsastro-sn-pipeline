"""Streamlit v1 app for manual spectral-line QC."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from src import spectral_pipeline as sp
from src.spectral_qc_service import (
    apply_line_decision,
    available_targets,
    build_line_preview,
    build_plotly_profile_figure,
    line_options_for_selection,
    load_qc_context,
    spectra_for_target,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OVERRIDE = "configs/analysis_overrides.yml"


def _format_number(value: object, fmt: str = ".2f") -> str:
    number = sp.parse_float(value)
    return f"{number:{fmt}}" if np.isfinite(number) else "n/a"


def _spectrum_label(spec: dict, index: int) -> str:
    date_obs = spec.get("date_obs")
    date_text = "" if pd.isna(date_obs) else pd.Timestamp(date_obs).strftime("%Y-%m-%d")
    phase = sp.parse_float(spec.get("phase_days"))
    phase_text = "" if not np.isfinite(phase) else f" +{phase:.1f}d"
    return f"{index}: {date_text}{phase_text} - {Path(str(spec.get('file', ''))).name}"


def _params_from_context(context: dict[str, object], spec: dict, line_key: str) -> dict[str, float]:
    params: dict[str, float] = {"half_width": 420.0, "smooth_window": 21, "edge_fraction": 0.18}
    overrides = context.get("line_param_overrides", {})
    if not isinstance(overrides, dict):
        return params
    target = str(spec.get("target", ""))
    file_name = Path(str(spec.get("file", ""))).name
    for key in [line_key, (target, line_key), (target, file_name, line_key)]:
        params.update(overrides.get(key, {}))
    params["half_width"] = float(params.get("half_width", 420.0))
    params["smooth_window"] = int(params.get("smooth_window", 21))
    params["edge_fraction"] = float(params.get("edge_fraction", 0.18))
    return params


@st.cache_data(show_spinner=False)
def _load_context_cached(project_root: str, override_path: str, override_mtime_ns: int) -> dict[str, object]:
    return load_qc_context(Path(project_root), override_path)


def _override_mtime(project_root: Path, override_path: str) -> int:
    path = Path(override_path)
    resolved = path if path.is_absolute() else project_root / path
    return resolved.stat().st_mtime_ns if resolved.exists() else 0


def _is_dark_theme() -> bool:
    try:
        theme = getattr(st.context, "theme", None)
        theme_type = getattr(theme, "type", None)
        if theme_type is None and isinstance(theme, dict):
            theme_type = theme.get("type")
        return str(theme_type or "").lower() == "dark"
    except Exception:
        return False


def main() -> None:
    st.set_page_config(page_title="Spectral QC", layout="wide")
    st.title("Spectral QC")

    with st.sidebar:
        project_root_text = st.text_input("Project root", value=str(PROJECT_ROOT))
        override_path_text = st.text_input("Override YAML", value=DEFAULT_OVERRIDE)
        if st.button("Refresh", width="stretch"):
            st.cache_data.clear()
            st.rerun()

    project_root = Path(project_root_text).expanduser().resolve()
    override_mtime = _override_mtime(project_root, override_path_text)
    try:
        context = _load_context_cached(str(project_root), override_path_text, override_mtime)
    except Exception as exc:
        st.error(f"Failed to load QC context: {type(exc).__name__}: {exc}")
        st.stop()

    spectra = list(context["spectra"])
    targets = available_targets(spectra)
    if not targets:
        st.warning("No local one-dimensional FITS spectra found.")
        st.stop()

    left, right = st.columns([0.33, 0.67], gap="large")
    with left:
        target = st.selectbox("Target", targets)
        target_spectra = spectra_for_target(spectra, target)
        spectrum_index = st.selectbox(
            "Spectrum",
            list(range(len(target_spectra))),
            format_func=lambda index: _spectrum_label(target_spectra[index], index),
        )
        selected_spec = target_spectra[int(spectrum_index)]
        line_options = line_options_for_selection(
            spectra,
            context["line_qc"],
            target,
            int(spectrum_index),
            context["target_lines"],
        )
        if line_options.empty:
            st.warning("No candidate lines for this target.")
            st.stop()
        line_key = st.selectbox("Line", list(line_options["line"]))
        default_params = _params_from_context(context, selected_spec, line_key)
        half_width = st.number_input(
            "Half width (A)",
            min_value=80.0,
            max_value=1200.0,
            value=float(default_params["half_width"]),
            step=20.0,
        )
        smooth_window = st.number_input(
            "Smooth window",
            min_value=5,
            max_value=101,
            value=int(default_params["smooth_window"]),
            step=2,
        )
        edge_fraction = st.slider(
            "Edge fraction",
            min_value=0.05,
            max_value=0.40,
            value=float(default_params["edge_fraction"]),
            step=0.01,
        )

    preview = build_line_preview(
        selected_spec,
        line_key,
        half_width=half_width,
        smooth_window=smooth_window,
        edge_fraction=edge_fraction,
    )

    with right:
        metrics = st.columns(5)
        metrics[0].metric("Velocity", _format_number(preview.result.get("velocity_kms"), ".0f"), "km/s")
        metrics[1].metric("pEW", _format_number(preview.result.get("pEW_A"), ".1f"), "A")
        metrics[2].metric("FWHM", _format_number(preview.result.get("FWHM_A"), ".1f"), "A")
        metrics[3].metric("Depth", _format_number(preview.result.get("depth"), ".2f"))
        metrics[4].metric("Status", str(preview.result.get("status", "n/a")))
        st.plotly_chart(build_plotly_profile_figure(preview, dark_mode=_is_dark_theme()), width="stretch")

    bottom_left, bottom_right = st.columns([0.55, 0.45], gap="large")
    with bottom_left:
        st.subheader("Candidate Lines")
        st.dataframe(line_options, width="stretch", hide_index=True)
        decisions = context.get("line_decisions")
        if isinstance(decisions, pd.DataFrame) and not decisions.empty:
            st.subheader("Manual Decisions")
            st.dataframe(decisions, width="stretch", hide_index=True)
    with bottom_right:
        st.subheader("Decision")
        qc_flag = st.segmented_control("QC flag", ["adopt", "check", "reject"], default="check")
        note = st.text_area("Note", value="", height=120)
        if st.button("Save Decision", type="primary", width="stretch"):
            path = apply_line_decision(
                context["overrides"],
                preview,
                qc_flag=qc_flag,
                note=note,
                override_path=context["override_path"],
            )
            st.cache_data.clear()
            st.success(f"Saved {path}")
            st.rerun()


if __name__ == "__main__":
    main()
