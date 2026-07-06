from __future__ import annotations

import math
from pathlib import Path
import tempfile
import unittest

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src import spectral_pipeline as sp


def absorption_spectrum(rest: float, center: float, *, depth: float = 0.35, width: float = 55.0) -> tuple[np.ndarray, np.ndarray]:
    wave = np.linspace(rest - 420.0, rest + 420.0, 421)
    continuum = 1.0 + 0.00008 * (wave - rest)
    trough = 1.0 - depth * np.exp(-0.5 * ((wave - center) / width) ** 2)
    return wave, continuum * trough


class SpectralPipelineLiteraturePolicyTests(unittest.TestCase):
    def test_literature_policy_keeps_si5972_as_visual_check_for_ia(self) -> None:
        row = {
            "target": "SNTEST",
            "file": "spec.fits",
            "date_obs": "2026-01-01",
            "phase_days": 5.0,
            "type": "SN Ia",
            "z": 0.01,
            "line": "SiII5972",
            "status": "ok",
            "velocity_kms": 9500.0,
            "FWHM_A": 90.0,
            "depth": 0.35,
            "pEW_A": 40.0,
        }

        out = sp.quality_flag_lines(pd.DataFrame([row]))

        self.assertEqual(out.loc[0, "qc_flag"], "check")
        self.assertIn("secondary line", out.loc[0, "qc_note"])

    def test_literature_policy_keeps_type_ii_balmer_lines_as_visual_check(self) -> None:
        row = {
            "target": "SNTEST",
            "file": "spec.fits",
            "date_obs": "2026-01-01",
            "phase_days": 5.0,
            "type": "SN II",
            "z": 0.001,
            "line": "Halpha",
            "status": "ok",
            "velocity_kms": 8500.0,
            "FWHM_A": 120.0,
            "depth": 0.30,
            "pEW_A": 35.0,
        }

        out = sp.quality_flag_lines(pd.DataFrame([row]))

        self.assertEqual(out.loc[0, "qc_flag"], "check")
        self.assertIn("secondary line", out.loc[0, "qc_note"])

    def test_absorption_measurement_reports_blend_notes_and_systematics(self) -> None:
        wave, flux = absorption_spectrum(6355.0, 6120.0)

        result = sp.measure_absorption_line(wave, flux, "SiII6355", include_systematics=True)

        self.assertEqual(result["fit_method"], "minimum_absorption")
        self.assertEqual(result["rest_wave_choice"], "single_line")
        self.assertGreater(result["n_systematic_variants"], 0)
        self.assertTrue(math.isfinite(result["velocity_sys_kms"]))
        self.assertTrue(math.isfinite(result["pEW_sys_A"]))
        self.assertTrue(math.isfinite(result["FWHM_sys_A"]))

    def test_ca_blends_are_labeled_as_proxy_measurements(self) -> None:
        wave, flux = absorption_spectrum(8579.0, 8220.0, depth=0.25, width=85.0)

        result = sp.measure_absorption_line(wave, flux, "CaIINIR", include_systematics=True)

        self.assertEqual(result["rest_wave_choice"], "blend_proxy")
        self.assertIn("blend", result["line_blend_note"].lower())

    def test_blackbody_temperature_can_be_demoted_for_non_ia_or_missing_redshift(self) -> None:
        adopted = {"T_bb_K": 7000.0, "T_qc_flag": "adopt", "T_qc_note": "residual bootstrap uncertainty"}

        demoted = sp.apply_temperature_context_qc(adopted, sn_type="SN II", z=0.001)
        missing_z = sp.apply_temperature_context_qc(adopted, sn_type="SN Ia", z=np.nan)

        self.assertEqual(demoted["T_qc_flag"], "check")
        self.assertIn("continuum proxy", demoted["T_qc_note"])
        self.assertEqual(missing_z["T_qc_flag"], "check")
        self.assertIn("missing redshift", missing_z["T_qc_note"])

    def test_blackbody_plot_uses_phase_axis_and_skips_missing_phase_rows(self) -> None:
        bb_table = pd.DataFrame(
            [
                {
                    "target": "PHASED",
                    "date_obs": "2026-03-01 00:00:00",
                    "phase_days": 1.0,
                    "T_bb_K": 12000.0,
                    "T_err_K": 500.0,
                    "status": "ok",
                },
                {
                    "target": "PHASED",
                    "date_obs": "2026-03-05 00:00:00",
                    "phase_days": 5.0,
                    "T_bb_K": 9000.0,
                    "T_err_K": 300.0,
                    "status": "ok",
                },
                {
                    "target": "MISSING_PHASE",
                    "date_obs": "2026-03-05 00:00:00",
                    "phase_days": np.nan,
                    "T_bb_K": 20000.0,
                    "T_err_K": 400.0,
                    "status": "ok",
                },
            ]
        )
        captured: dict[str, object] = {}
        original_savefig = sp._savefig

        def capture_savefig(path: Path) -> Path:
            ax = plt.gca()
            captured["labels"] = ax.get_legend_handles_labels()[1]
            captured["xlabel"] = ax.get_xlabel()
            captured["xlim"] = ax.get_xlim()
            plt.close()
            return path

        with tempfile.TemporaryDirectory() as tmpdir:
            try:
                sp._savefig = capture_savefig
                sp.plot_blackbody(bb_table, Path(tmpdir))
            finally:
                sp._savefig = original_savefig

        self.assertEqual(captured["labels"], ["PHASED"])
        self.assertEqual(captured["xlabel"], "Days since discovery")
        self.assertLess(captured["xlim"][1], 10.0)

    def test_host_summary_counts_instances_and_unique_lines_separately(self) -> None:
        host_lines = pd.DataFrame(
            [
                {"target": "SNTEST", "line": "Halpha", "status": "detected", "file": "a.fits", "flux_index": 3.0},
                {"target": "SNTEST", "line": "Halpha", "status": "detected", "file": "b.fits", "flux_index": 4.0},
                {"target": "SNTEST", "line": "Hbeta", "status": "weak/non-detection", "file": "a.fits", "flux_index": 1.0},
            ]
        )

        summary = sp.summarize_host_line_indices(host_lines)

        self.assertEqual(int(summary.loc[0, "n_detected_host_line_instances"]), 2)
        self.assertEqual(int(summary.loc[0, "unique_detected_host_lines"]), 1)
        self.assertEqual(summary.loc[0, "detected_lines"], "Halpha")
        self.assertTrue(math.isnan(float(summary.loc[0, "balmer_decrement_Ha_Hb"])))

    def test_analysis_overrides_round_trip_and_convert_line_params(self) -> None:
        from src.analysis_overrides import (
            load_analysis_overrides,
            overrides_to_line_param_dict,
            save_analysis_overrides,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "analysis_overrides.yml"
            path.write_text(
                """
version: 1
target_metadata:
  SN2026KID:
    type: SN II
target_lines:
  SN2026KID:
    - Halpha
    - FeII5169
line_measurements:
  - target: SN2026KID
    file: SN2026kid_bfosc_20260508.fits
    line: Halpha
    half_width: 520
    smooth_window: 31
    edge_fraction: 0.20
    qc_flag: adopt
    note: visual minimum is stable
""",
                encoding="utf-8",
            )

            overrides = load_analysis_overrides(path)
            save_analysis_overrides(overrides, path)
            reloaded = load_analysis_overrides(path)

        self.assertEqual(reloaded["target_metadata"]["SN2026KID"]["type"], "SN II")
        self.assertEqual(reloaded["target_lines"]["SN2026KID"], ["Halpha", "FeII5169"])
        params = overrides_to_line_param_dict(reloaded)
        self.assertEqual(
            params[("SN2026KID", "SN2026kid_bfosc_20260508.fits", "Halpha")],
            {"half_width": 520.0, "smooth_window": 31, "edge_fraction": 0.20},
        )

    def test_qc_service_builds_preview_plot_and_decision_record(self) -> None:
        from src.spectral_qc_service import (
            build_line_preview,
            build_plotly_profile_figure,
            measurement_record_from_preview,
        )

        wave, flux = absorption_spectrum(6562.8, 6310.0, depth=0.25, width=70.0)
        spec = {
            "target": "SN2026KID",
            "file": "data/SN2026kid/SN2026kid_bfosc_20260508.fits",
            "date_obs": pd.Timestamp("2026-05-08"),
            "wave": wave,
            "flux": flux,
            "z": 0.0,
            "type": "SN II",
        }

        preview = build_line_preview(spec, "Halpha", half_width=520.0, smooth_window=21, edge_fraction=0.18)
        record = measurement_record_from_preview(preview, qc_flag="adopt", note="checked")
        figure = build_plotly_profile_figure(preview)
        dark_figure = build_plotly_profile_figure(preview, dark_mode=True)

        self.assertEqual(record["target"], "SN2026KID")
        self.assertEqual(record["file"], "SN2026kid_bfosc_20260508.fits")
        self.assertEqual(record["line"], "Halpha")
        self.assertEqual(record["qc_flag"], "adopt")
        self.assertEqual(record["note"], "checked")
        self.assertTrue(np.isfinite(record["velocity_kms"]))
        self.assertGreater(len(preview.profile["wave"]), 20)
        self.assertGreaterEqual(len(figure.data), 3)
        annotation_text = [annotation.text for annotation in figure.layout.annotations]
        self.assertIn("Local flux and continuum<br><br>", annotation_text)
        self.assertIn("Continuum-normalized absorption<br><br>", annotation_text)
        line_label_annotations = [
            annotation for annotation in figure.layout.annotations if annotation.text in {"rest", "minimum"}
        ]
        self.assertEqual(len(line_label_annotations), 4)
        for annotation in line_label_annotations:
            self.assertLess(float(annotation.y), 0.95)
            self.assertEqual(annotation.yanchor, "top")
            self.assertEqual(annotation.textangle, -90)
        light_fill = next(trace.fillcolor for trace in figure.data if trace.name == "pEW area")
        dark_fill = next(trace.fillcolor for trace in dark_figure.data if trace.name == "pEW area")
        self.assertEqual(light_fill, "rgba(92, 45, 145, 0.18)")
        self.assertNotEqual(dark_fill, light_fill)
        self.assertEqual(dark_fill, "rgba(255, 196, 87, 0.30)")

    def test_apply_manual_line_decisions_overrides_matching_rows(self) -> None:
        from src.spectral_pipeline import apply_manual_line_decisions

        line_qc = pd.DataFrame(
            [
                {
                    "target": "SN2026KID",
                    "file": "data/SN2026kid/SN2026kid_bfosc_20260508.fits",
                    "line": "Halpha",
                    "status": "ok",
                    "qc_flag": "check",
                    "qc_note": "secondary line",
                    "velocity_kms": 8500.0,
                    "pEW_A": 30.0,
                    "FWHM_A": 100.0,
                    "depth": 0.2,
                }
            ]
        )
        decisions = pd.DataFrame(
            [
                {
                    "target": "SN2026KID",
                    "file": "SN2026kid_bfosc_20260508.fits",
                    "line": "Halpha",
                    "qc_flag": "adopt",
                    "note": "checked in Streamlit",
                    "half_width": 520.0,
                    "smooth_window": 31,
                    "edge_fraction": 0.2,
                    "velocity_kms": 9100.0,
                }
            ]
        )

        out = apply_manual_line_decisions(line_qc, decisions)

        self.assertEqual(out.loc[0, "qc_flag"], "adopt")
        self.assertIn("manual override: checked in Streamlit", out.loc[0, "qc_note"])
        self.assertEqual(float(out.loc[0, "velocity_kms"]), 9100.0)
        self.assertEqual(float(out.loc[0, "half_width"]), 520.0)


if __name__ == "__main__":
    unittest.main()
