"""YAML-backed manual analysis overrides for spectral QC."""

from __future__ import annotations

from collections.abc import Mapping, MutableMapping
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from src import spectral_pipeline as sp


DEFAULT_OVERRIDE_PATH = Path("configs") / "analysis_overrides.yml"
_NUMERIC_FIELDS = {
    "half_width",
    "smooth_window",
    "edge_fraction",
    "velocity_kms",
    "velocity_err_kms",
    "pEW_A",
    "pEW_err_A",
    "FWHM_A",
    "FWHM_err_A",
    "depth",
    "fit_depth_err",
}


def empty_overrides() -> dict[str, object]:
    return {
        "version": 1,
        "target_metadata": {},
        "target_lines": {},
        "line_measurements": [],
    }


def _clean_mapping(value: object) -> dict[str, object]:
    return dict(value) if isinstance(value, Mapping) else {}


def _clean_target_metadata(value: object) -> dict[str, dict[str, object]]:
    out: dict[str, dict[str, object]] = {}
    for target, metadata in _clean_mapping(value).items():
        key = sp.normalize_target_name(target)
        if not key:
            continue
        out[key] = dict(metadata) if isinstance(metadata, Mapping) else {}
    return dict(sorted(out.items()))


def _clean_target_lines(value: object) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for target, lines in _clean_mapping(value).items():
        key = sp.normalize_target_name(target)
        if not key:
            continue
        if isinstance(lines, str):
            line_items = [item.strip() for item in lines.split(",") if item.strip()]
        else:
            line_items = [str(item).strip() for item in (lines or []) if str(item).strip()]
        out[key] = line_items
    return dict(sorted(out.items()))


def _clean_number(value: object) -> float | int | None:
    number = sp.parse_float(value)
    if not np.isfinite(number):
        return None
    if isinstance(value, (int, np.integer)) and not isinstance(value, bool):
        return int(value)
    return float(number)


def _clean_line_record(value: object) -> dict[str, object] | None:
    if not isinstance(value, Mapping):
        return None
    target = sp.normalize_target_name(value.get("target"))
    line = str(value.get("line", "")).strip()
    if not target or not line:
        return None
    record: dict[str, object] = {"target": target, "line": line}
    file_value = str(value.get("file", "")).strip()
    if file_value:
        record["file"] = Path(file_value).name
    qc_flag = str(value.get("qc_flag", "")).strip().lower()
    if qc_flag:
        record["qc_flag"] = qc_flag
    note = str(value.get("note", "")).strip()
    if note:
        record["note"] = note
    for field in _NUMERIC_FIELDS:
        if field not in value:
            continue
        number = _clean_number(value.get(field))
        if number is not None:
            record[field] = number
    for field in ("status", "fit_method", "rest_wave_choice", "line_blend_note"):
        if field in value and str(value.get(field, "")).strip():
            record[field] = str(value.get(field)).strip()
    return record


def _clean_line_measurements(value: object) -> list[dict[str, object]]:
    rows = []
    for item in value if isinstance(value, list) else []:
        record = _clean_line_record(item)
        if record is not None:
            rows.append(record)
    rows.sort(key=lambda row: (str(row.get("target", "")), str(row.get("file", "")), str(row.get("line", ""))))
    return rows


def normalize_overrides(overrides: Mapping[str, object] | None) -> dict[str, object]:
    data = empty_overrides()
    raw = dict(overrides or {})
    data["version"] = int(raw.get("version", 1) or 1)
    data["target_metadata"] = _clean_target_metadata(raw.get("target_metadata", {}))
    data["target_lines"] = _clean_target_lines(raw.get("target_lines", {}))
    data["line_measurements"] = _clean_line_measurements(raw.get("line_measurements", []))
    return data


def load_analysis_overrides(path: Path | str | None = None) -> dict[str, object]:
    override_path = Path(path) if path is not None else DEFAULT_OVERRIDE_PATH
    if not override_path.exists():
        return empty_overrides()
    data = yaml.safe_load(override_path.read_text(encoding="utf-8")) or {}
    return normalize_overrides(data)


def save_analysis_overrides(overrides: Mapping[str, object], path: Path | str | None = None) -> Path:
    override_path = Path(path) if path is not None else DEFAULT_OVERRIDE_PATH
    normalized = normalize_overrides(overrides)
    override_path.parent.mkdir(parents=True, exist_ok=True)
    override_path.write_text(
        yaml.safe_dump(normalized, sort_keys=False, allow_unicode=False),
        encoding="utf-8",
    )
    return override_path


def _record_key(record: Mapping[str, object]) -> tuple[str, str, str]:
    return (
        sp.normalize_target_name(record.get("target")),
        Path(str(record.get("file", ""))).name,
        str(record.get("line", "")).strip(),
    )


def upsert_line_measurement(overrides: MutableMapping[str, object], record: Mapping[str, object]) -> dict[str, object]:
    normalized = normalize_overrides(overrides)
    cleaned = _clean_line_record(record)
    if cleaned is None:
        raise ValueError("line measurement override requires target and line")
    key = _record_key(cleaned)
    rows = [row for row in normalized["line_measurements"] if _record_key(row) != key]
    rows.append(cleaned)
    normalized["line_measurements"] = _clean_line_measurements(rows)
    overrides.clear()
    overrides.update(normalized)
    return cleaned


def overrides_to_line_param_dict(overrides: Mapping[str, object]) -> dict[object, dict[str, float]]:
    normalized = normalize_overrides(overrides)
    params: dict[object, dict[str, float]] = {}
    for record in normalized["line_measurements"]:
        line_params = {
            key: record[key]
            for key in ("half_width", "smooth_window", "edge_fraction")
            if key in record
        }
        if not line_params:
            continue
        target = str(record.get("target", ""))
        line = str(record.get("line", ""))
        file_name = str(record.get("file", ""))
        if target and file_name and line:
            params[(target, file_name, line)] = line_params
        elif target and line:
            params[(target, line)] = line_params
        elif line:
            params[line] = line_params
    return params


def line_decision_table(overrides: Mapping[str, object]) -> pd.DataFrame:
    normalized = normalize_overrides(overrides)
    rows = list(normalized["line_measurements"])
    if not rows:
        return pd.DataFrame()
    table = pd.DataFrame(rows)
    return table.sort_values(["target", "file", "line"], na_position="last").reset_index(drop=True)
