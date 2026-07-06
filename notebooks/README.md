# Notebook 入口（可选）

当前主流程不再要求打开 notebook。常规处理请使用项目根目录的 CLI 和 Streamlit：

```bash
conda activate astro_env
python scripts/build_analysis_products.py
python scripts/run_streamlit_qc.py
python scripts/build_analysis_products.py
```

顶层 notebook 仅保留作课程报告、解释性材料和早期流程追溯：

| Notebook | 用途 |
|---|---|
| `01_data_collection_and_observing.ipynb` | 观测准备和已有产物盘点的可选展示视图；远程刷新仍应优先用脚本。 |
| `02_spectral_analysis_pipeline.ipynb` | 旧版交互式光谱诊断材料；新的手动谱线 QC 用 `scripts/run_streamlit_qc.py`，批量结果用 `scripts/build_analysis_products.py`。 |
| `03_tardis_modeling_optional.ipynb` | 可选 TARDIS 草稿；可复现批量调参优先用 `scripts/run_tardis_tuning.py` 并在 `tardis` 环境运行。 |
| `04_project_report.ipynb` | P2Rp2 风格中文报告 notebook，汇总图表、解释和结论。 |

旧版探索 notebook 保留在 `legacy/`，用于追溯早期尝试，不再作为正式流程入口。

主环境以 `../envs/environment_astro_env.yml` 为准，其中包含 Streamlit/Plotly。Superfit、DASH 和 TARDIS YAML 的加速参数集中在 `../configs/acceleration.json`。

当前 TNS 缓存没有 maximum-light/peak-date 字段，项目也没有足够可靠的光变曲线相位约束；后续 notebook 或报告不要把 `phase_days` 改写为最大光相位。主谱线表会保留 Ca II blend-proxy 注释、经验 systematics 列、黑体温度 proxy QC 和宿主窄线 instance/unique 计数字段。
