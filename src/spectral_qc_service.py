"""Service helpers for the Streamlit spectral-QC app.

This module intentionally has no Streamlit dependency so the data flow can be
tested and reused by scripts.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
from plotly.subplots import make_subplots
import plotly.graph_objects as go

from src.analysis_overrides import (
    DEFAULT_OVERRIDE_PATH,
    line_decision_table,
    load_analysis_overrides,
    overrides_to_line_param_dict,
    save_analysis_overrides,
    upsert_line_measurement,
)
from src import spectral_notebook_tools as snt
from src import spectral_pipeline as sp


@dataclass
class LinePreview:
    target: str
    file: str
    line: str
    result: dict[str, object]
    profile: dict[str, object]
    params: dict[str, float]


def _resolve_override_path(project_root: Path, override_path: Path | str | None) -> Path:
    if override_path is None:
        return project_root / DEFAULT_OVERRIDE_PATH
    path = Path(override_path)
    return path if path.is_absolute() else project_root / path


def load_qc_context(project_root: Path | str, override_path: Path | str | None = None) -> dict[str, object]:
    root = Path(project_root).resolve()
    resolved_override_path = _resolve_override_path(root, override_path)
    overrides = load_analysis_overrides(resolved_override_path)
    target_metadata = dict(overrides.get("target_metadata", {}))
    target_lines = dict(overrides.get("target_lines", {}))
    spectra, skipped = snt.load_observed_spectra(root, target_metadata)
    analysis_dir = root / "output" / "analysis_pipeline"
    line_qc = snt.read_combined_analysis_products(analysis_dir, "line_diagnostics_qc.csv")
    decisions = line_decision_table(overrides)
    if not decisions.empty and hasattr(sp, "apply_manual_line_decisions"):
        line_qc = sp.apply_manual_line_decisions(line_qc, decisions)
    return {
        "project_root": root,
        "override_path": resolved_override_path,
        "overrides": overrides,
        "target_metadata": target_metadata,
        "target_lines": target_lines,
        "line_param_overrides": overrides_to_line_param_dict(overrides),
        "line_decisions": decisions,
        "spectra": spectra,
        "skipped_fits": skipped,
        "line_qc": line_qc,
    }


def available_targets(spectra: Iterable[dict]) -> list[str]:
    return sorted({str(spec.get("target", "")) for spec in spectra if str(spec.get("target", "")).strip()})


def spectra_for_target(spectra: Iterable[dict], target: str) -> list[dict]:
    key = snt.target_key(target)
    return sorted(
        [spec for spec in spectra if spec.get("target") == key],
        key=lambda spec: pd.Timestamp.max if pd.isna(spec.get("date_obs")) else spec.get("date_obs"),
    )


def line_options_for_selection(
    spectra: list[dict],
    line_qc: pd.DataFrame,
    target: str,
    spectrum_index: int,
    target_lines: dict[str, list[str]],
) -> pd.DataFrame:
    return snt.line_check_options(spectra, line_qc, target, spectrum_index, target_lines)


def build_line_preview(
    spec: dict,
    line_key: str,
    *,
    half_width: float,
    smooth_window: int,
    edge_fraction: float,
) -> LinePreview:
    result, profile = snt.measure_absorption_line_tuned(
        spec,
        line_key,
        line_half_width=float(half_width),
        line_smooth_window=int(smooth_window),
        line_edge_fraction=float(edge_fraction),
    )
    params = dict(profile.get("params", {}))
    if not params:
        params = {
            "half_width": float(half_width),
            "smooth_window": int(smooth_window),
            "edge_fraction": float(edge_fraction),
        }
    return LinePreview(
        target=str(spec.get("target", "")),
        file=str(spec.get("file", "")),
        line=str(line_key),
        result=result,
        profile=profile,
        params=params,
    )


def _finite_value(value: object) -> float | None:
    number = sp.parse_float(value)
    return float(number) if np.isfinite(number) else None


def measurement_record_from_preview(preview: LinePreview, *, qc_flag: str, note: str = "") -> dict[str, object]:
    record: dict[str, object] = {
        "target": snt.target_key(preview.target),
        "file": Path(preview.file).name,
        "line": preview.line,
        "qc_flag": str(qc_flag).strip().lower(),
    }
    clean_note = str(note or "").strip()
    if clean_note:
        record["note"] = clean_note
    for key, value in preview.params.items():
        number = _finite_value(value)
        if number is not None:
            record[key] = int(number) if key == "smooth_window" else number
    for key in (
        "status",
        "fit_method",
        "rest_wave_choice",
        "line_blend_note",
        "velocity_kms",
        "velocity_err_kms",
        "pEW_A",
        "pEW_err_A",
        "FWHM_A",
        "FWHM_err_A",
        "depth",
        "fit_depth_err",
    ):
        value = preview.result.get(key)
        if key in {"status", "fit_method", "rest_wave_choice", "line_blend_note"}:
            if str(value or "").strip():
                record[key] = str(value).strip()
        else:
            number = _finite_value(value)
            if number is not None:
                record[key] = number
    return record


def build_plotly_profile_figure(preview: LinePreview, *, dark_mode: bool = False):
    profile = preview.profile
    result = preview.result
    wave = np.asarray(profile.get("wave", []), dtype=float)
    pew_fill = "rgba(255, 196, 87, 0.30)" if dark_mode else "rgba(92, 45, 145, 0.18)"
    label_bg = "rgba(0, 0, 0, 0.55)" if dark_mode else "rgba(255, 255, 255, 0.75)"
    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.08,
        row_heights=[0.52, 0.48],
        subplot_titles=("Local flux and continuum<br><br>", "Continuum-normalized absorption<br><br>"),
    )
    fig.add_trace(go.Scatter(x=wave, y=profile.get("raw_flux", []), mode="lines", name="raw flux", line={"color": "#9aa0a6", "width": 1}), row=1, col=1)
    fig.add_trace(go.Scatter(x=wave, y=profile.get("smooth", []), mode="lines", name="smoothed flux", line={"color": "#111111", "width": 1.4}), row=1, col=1)
    fig.add_trace(go.Scatter(x=wave, y=profile.get("continuum", []), mode="lines", name="continuum", line={"color": "#c47b22", "width": 1.4}), row=1, col=1)
    fig.add_trace(go.Scatter(x=wave, y=profile.get("norm", []), mode="lines", name="normalized flux", line={"color": "#111111", "width": 1.4}), row=2, col=1)
    if len(wave):
        fig.add_trace(
            go.Scatter(
                x=np.concatenate([wave, wave[::-1]]),
                y=np.concatenate([np.asarray(profile.get("norm", []), dtype=float), np.ones_like(wave)]),
                fill="toself",
                mode="lines",
                name="pEW area",
                line={"color": "rgba(92, 45, 145, 0)"},
                fillcolor=pew_fill,
                showlegend=True,
            ),
            row=2,
            col=1,
        )
    for x_value, label, color, dash in (
        (result.get("rest_wave"), "rest", "#d62728", "dash"),
        (result.get("abs_wave"), "minimum", "#2ca02c", "dot"),
    ):
        x_number = _finite_value(x_value)
        if x_number is None:
            continue
        for row, xref, yref in ((1, "x", "y domain"), (2, "x2", "y2 domain")):
            fig.add_vline(x=x_number, line_color=color, line_dash=dash, row=row, col=1)
            fig.add_annotation(
                x=x_number,
                y=0.90,
                xref=xref,
                yref=yref,
                text=label,
                showarrow=False,
                xanchor="left",
                yanchor="top",
                textangle=-90,
                font={"color": color, "size": 11},
                bgcolor=label_bg,
                borderpad=2,
            )
    fig.update_layout(
        title=f"{preview.target} {preview.line} - {Path(preview.file).name}",
        hovermode="x unified",
        margin={"l": 60, "r": 20, "t": 70, "b": 45},
        legend={"orientation": "h", "y": -0.18},
        height=640,
    )
    fig.update_xaxes(title_text="Rest wavelength (Angstrom)", row=2, col=1)
    fig.update_yaxes(title_text="Flux", row=1, col=1)
    fig.update_yaxes(title_text="Normalized flux", row=2, col=1)
    return fig


def apply_line_decision(
    overrides: dict[str, object],
    preview: LinePreview,
    *,
    qc_flag: str,
    note: str,
    override_path: Path | str,
) -> Path:
    record = measurement_record_from_preview(preview, qc_flag=qc_flag, note=note)
    upsert_line_measurement(overrides, record)
    return save_analysis_overrides(overrides, override_path)
