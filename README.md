<!-- 请 AI 编辑此文件时尽可能适合人看；给 AI 看的项目细节主要在 `AGENTS.md` -->

# SN 观测与光谱分析流水线

本项目围绕一组新近超新星目标，完成从观测准备到稀疏光谱分析、人工质检、中文报告材料和英文汇报 slides 的可复现流程。当前版本的核心思路是：数据获取和观测准备自动化，批量光谱诊断集中到稳定 pipeline，人工谱线定标放到 Streamlit，TARDIS 只作为定性解释辅助。

## 环境

推荐用 Conda 一键创建主环境：

```bash
conda env create -f envs/environment_astro_env.yml
conda activate astro_env
python -m ipykernel install --user --name astro_env --display-name "Python (astro_env)"
```

| 环境 | Python | 用途 |
|---|---|---|
| `astro_env` | 3.10 | 主流水线、TNS/Lasair/WISeREP、找星图、光谱下载与绘图、astrodash、批量光谱分析、Streamlit 谱线 QC。 |
| `tardis` | 3.13 | 可选 TARDIS 蒙特卡洛辐射传输模拟。 |

`tardis` 环境下载地址：https://tardis-sn.github.io/tardis/installation.html

除可选 TARDIS 流程外，主流程脚本和 Streamlit app 都在 `astro_env` 中运行。TARDIS 相关脚本使用 `tardis` 环境：`scripts/download_tardis_atom_data.py`、`scripts/download_tardis_model_resources.py`、`scripts/run_tardis_tuning.py`。

`astro_env` 中 `numpy` 必须保持 `1.23.5`，因为 astrodash 与旧版 tensorflow 对新版 numpy 不兼容。环境文件已经在 conda 层和 pip 层同时锁定该版本；迁移到新电脑时不要手动混装。

`astro_env` 的 TensorFlow 依赖使用 `tensorflow[and-cuda]==2.15.1`，用于在 Linux/WSL 下给 DASH 推理安装 CUDA/cuDNN 运行库。更新现有环境时运行：

```bash
conda activate astro_env
python -m pip install --upgrade "tensorflow[and-cuda]==2.15.1" "numpy==1.23.5"
python -c "import tensorflow as tf; print(tf.config.list_physical_devices('GPU'))"
```

依赖入口以 `envs/environment_astro_env.yml` 为准；旧的 `requirements.txt` 已删除，避免同学用 pip 安装出缺少 Jupyter 组件或 numpy 版本不对的环境。

## 凭证与配置

`.env` 不提交 git，用于保存本地凭证：

```env
TNS_USER_ID=
TNS_USER_NAME=
LASAIR_API_TOKEN=
LASAIR_TOKEN=
WISEREP_API_KEY=
```

当前 TNS 使用 user 模式：下载 TNS 公共目录 CSV，并抓取目标网页补充最新测光和找星图。TNS bot API 不是当前流程的依赖。

观测参数集中在 `configs/sn_parameter.json`：

- `observing`: 目标名、日期、站址、最低高度角、太阳高度限制、时间分辨率。
- `tns`: 是否启用 TNS、是否下载 TNS 文件。
- `lasair`: 是否启用 Lasair 光变曲线。
- `wiserep`: 是否启用 WISeREP 光谱。
- `output`: 输出目录、找星图视场。

加速参数集中在 `configs/acceleration.json`：

- `runtime`: GPU 开关、`CUDA_VISIBLE_DEVICES`、Superfit 最大并行 worker、每个 worker 的 BLAS 线程数。
- `superfit`: NGSF/Superfit 批量重跑 worker、红移网格、分辨率、是否跳过已有 CSV。
- `dash`: AstroDash 是否使用 GPU、是否计算较慢的 rlap、输出 top-N。
- `tardis`: 只写入生成的 TARDIS YAML；控制 `montecarlo.nthreads`、packet 数、迭代数和 spectrum 网格。实际 `tardis` 环境的 CUDA/Numba-CUDA 安装仍需在该环境中单独完成。

## 数据

观测数据以 `data/<观测目标>/*` 的格式存放

当前 `data/tns_public_objects.csv` 只有发现日期 `discoverydate`，没有最大光或峰值日期字段。因此本项目的 `phase_days` 仍定义为“观测日期 - TNS 发现日期”，不是相对最大光相位。由于本批数据缺少可靠光变曲线约束，且 Superfit 相位结果不稳定，报告中不要把这里的 phase 当作 maximum-light phase。

## 当前主流程

```bash
conda activate astro_env

# 1. 目标元数据、观测窗口、找星图
python scripts/fetch_target_params.py

# 2. Lasair 光变曲线和 WISeREP 光谱
python scripts/fetch_aux_data.py

# 3. 批量光谱诊断表格与报告图
python scripts/build_analysis_products.py

# 4. 人工检查/保存谱线 QC 覆写
python scripts/run_streamlit_qc.py

# 5. 吸收 Streamlit 保存的 configs/analysis_overrides.yml 后重建产物
python scripts/build_analysis_products.py

# 6. 生成 slides 专用图
python scripts/build_presentation_figures.py

```

顶层 `notebooks/` 保留作课程报告、追溯和展示材料草稿；日常数据处理和手动谱线 QC 不再要求打开 notebook。Streamlit 保存的人工选择写到 `configs/analysis_overrides.yml`，`scripts/build_analysis_products.py` 会默认读取它；如需完全自动结果，可加 `--no-overrides`。

最终 slides 位于 `ppt/`：

```bash
cd ppt
latexmk -pdf main.tex
```

已生成的 PDF 通常保存在 `ppt/slides.pdf` 或 `ppt/build/main.pdf`。

## 目录结构

```text
sn-pipline/
├── apps/
│   └── spectral_qc_app.py         # Streamlit 谱线 QC 界面
├── configs/
│   ├── sn_parameter.json          # 观测参数、目标名、站址、输出目录
│   ├── analysis_overrides.example.yml
│   └── tardis/                    # TARDIS 基础配置与按目标配置
├── data/                          # 本地 FITS、TNS 缓存、TARDIS 原子数据；不提交 git
├── envs/
│   └── environment_astro_env.yml  # 主环境定义
├── notebooks/
│   ├── 01_data_collection_and_observing.ipynb
│   ├── 02_spectral_analysis_pipeline.ipynb
│   ├── 03_tardis_modeling_optional.ipynb
│   └── 04_project_report.ipynb
├── output/                        # 每个目标和 analysis_pipeline 的输出；不提交 git
├── paper/                         # 文献调研与阅读材料
├── ppt/                           # 英文最终汇报 LaTeX slides
├── scripts/                       # 命令行入口，见下表
└── src/                           # 可复用 Python 模块
```

## `scripts/` 命令说明

| 脚本 | 状态 | 用途 |
|---|---|---|
| `fetch_target_params.py` | 原有 | 读取 `configs/sn_parameter.json`，调用主观测流水线，获取 TNS 目标信息，计算观测窗口，生成观测报告和找星图。等价入口：`python -m src.pipeline`。 |
| `fetch_aux_data.py` | 原有 | 读取 `.env` 和配置，下载 Lasair/ZTF 光变曲线与 WISeREP 光谱，保存 CSV、图片和清洁 `.dat` 光谱。等价入口：`python -m src.fetch_aux_data`。 |
| `build_analysis_products.py` | 新增 | 调用 `src.spectral_pipeline.build_all()`，批量读取 `data/SN*/` 的一维 FITS 光谱，生成目标状态、最低点谱线速度、pEW/非参数 FWHM、黑体颜色温度 proxy、宿主线指标和质检标记；默认吸收 `configs/analysis_overrides.yml` 中的人工谱线 QC，可用 `--no-overrides` 只跑自动结果。 |
| `run_streamlit_qc.py` | 新增 | 启动 `apps/spectral_qc_app.py`，用浏览器检查单条谱线、调 `half_width/smooth_window/edge_fraction`，并把 adopt/check/reject 决策保存到 `configs/analysis_overrides.yml`。 |
| `build_presentation_figures.py` | 新增 | 从 `output/analysis_pipeline/figures/` 复制或重组 slides 需要的图，写到 `ppt/figures/`；读取目标状态时会兼容 `SN2026KID_target_status.csv` 这类逐目标调参产物。 |
| `download_tardis_atom_data.py` | 原有 | 首次运行 TARDIS 前把 TARDIS 内部数据目录配置到当前项目 `data/`，并下载或复用 `kurucz_cd23_chianti_H_He_latest.h5`。 |
| `download_tardis_model_resources.py` | 新增 | 把 `configs/tardis/model_resources.yml` 中声明的 TARDIS 包内置模型资源复制到 `data/tardis_models/`；当前主要是 Ia CSVY 分层密度/丰度示例和格式样例。 |
| `run_tardis_tuning.py` | 新增 | 批量运行有限 TARDIS 参数搜索，输出 `output/tardis_tuning/<target>/` 或带 `--run-label` 的独立探索目录；支持 `--seed-source adopted` 围绕已采用模型细调，支持 `--density-profiles` / `--abundance-presets` 锁定 analytic 候选，支持 `--include-model-resources` / `--model-resource-only` 测试 CSVY resources，并可用 `--physics-preset current|literature|both` 比较当前 LTE baseline 和更接近文献 photospheric 假设的 `nebular/dilute-lte/macroatom` 组合。 |

## `src/` 核心模块

| 模块 | 作用 |
|---|---|
| `src/pipeline.py` | 主观测流水线：配置加载、TNS 公共目录查询、页面抓取、观测窗口、报告和找星图。 |
| `src/fetch_aux_data.py` | 辅助数据流水线：协调 Lasair 光变曲线和 WISeREP 光谱下载。 |
| `src/spectral_pipeline.py` | 当前主分析模块：批量光谱读取、静止系修正、吸收线最低点测量、稀疏光谱诊断、质检表和报告图。 |
| `src/analysis_overrides.py` | YAML 覆写存储：读取/写入 `configs/analysis_overrides.yml`，转换目标元数据、目标线表、单线参数和人工 QC 决策。 |
| `src/spectral_qc_service.py` | Streamlit 无关的谱线 QC 服务层：加载上下文、生成单线 preview、Plotly 图和保存人工决策。 |
| `src/lasair.py` | Lasair API 访问、光变曲线 CSV 保存和绘图。 |
| `src/wiserep.py` | WISeREP 光谱搜索、下载、清洁 `.dat` 输出和绘图。 |
| `src/finder.py` | astroquery SkyView 找星图生成。 |
| `src/observability.py` | 夜间目标高度角和可观测窗口计算。 |
| `src/config.py`, `src/target.py`, `src/coordinates.py`, `src/time_utils.py`, `src/utils.py`, `src/tns.py` | 配置、数据模型、坐标/时间工具、HTTP/认证和 TNS 访问支持。 |

## Notebook 入口（可选）

顶层 `notebooks/` 只保留 4 个辅助入口，不再是主流程必需步骤：

| Notebook | 用途 |
|---|---|
| `01_data_collection_and_observing.ipynb` | 目标获取、观测准备、TNS/Lasair/WISeREP 输出盘点。 |
| `02_spectral_analysis_pipeline.ipynb` | 旧版交互分析和解释性材料；主流程已由 `scripts/build_analysis_products.py` + `scripts/run_streamlit_qc.py` 覆盖。 |
| `03_tardis_modeling_optional.ipynb` | 可选 TARDIS 配置与模拟草稿；批量和可复现调参优先用 `scripts/run_tardis_tuning.py`。 |
| `04_project_report.ipynb` | 中文报告 notebook，汇总科学问题、数据、分析、解释和结论。 |

旧版探索 notebook 已移到 `notebooks/legacy/`，用于追溯早期手动步骤，不再作为正式复现入口。

## 人工谱线 QC 覆写

Streamlit v1 的保存文件是 `configs/analysis_overrides.yml`。仓库提供 `configs/analysis_overrides.example.yml` 作为模板；真实覆写文件可以本地维护，不需要提交。当前支持：

- `target_metadata`: TNS 缺字段时的目标类型/红移等 fallback。
- `target_lines`: 目标级谱线列表覆写。
- `line_measurements`: 按 `target + file + line` 保存局部测量参数、preview 数值、`qc_flag` 和备注。

`scripts/build_analysis_products.py` 默认读取该文件，把手动 adopt/check/reject 合并进 `line_diagnostics_qc.csv` 和 `target_status.csv`。

## 主要输出

目标级输出保存在 `output/<target>/`：

```text
output/SN2026fov/
├── sn_report_2026-05-08_SN2026fov.txt
├── finder_TNS_*.jpg
├── finder_astroquery_DSS2_Red.png
├── lightcurve/
│   ├── lightcurve_lasair.csv
│   └── lightcurve_lasair.png
├── spectrum/
│   ├── spectra_wiserep.csv
│   ├── spectra_wiserep.png
│   ├── spectrum_*.ascii
│   └── spectrum_*.dat
└── tardis/
    ├── tardis_spectrum_<target>.dat
    └── tardis_config_<target>.yml
```

批量分析输出保存在 `output/analysis_pipeline/`：

- `spectra_summary.csv` 或 `<RUN_TAG>_spectra_summary.csv`
- `line_diagnostics_raw.csv` 或 `<RUN_TAG>_line_diagnostics_raw.csv`
- `line_diagnostics_qc.csv` 或 `<RUN_TAG>_line_diagnostics_qc.csv`
- `blackbody_temperature.csv` 或 `<RUN_TAG>_blackbody_temperature.csv`
- `host_environment_lines.csv` 或 `<RUN_TAG>_host_environment_lines.csv`
- `host_environment_summary.csv` 或 `<RUN_TAG>_host_environment_summary.csv`
- `target_status.csv` 或 `<RUN_TAG>_target_status.csv`
- `figures/*.png`

`scripts/build_analysis_products.py` 生成无前缀的全量批处理产物，并默认合并 `configs/analysis_overrides.yml`。`01/03/04` 和展示图脚本会优先读取目标化产物，再回退到无前缀批处理产物。

吸收线表中的 `phase_days` 只表示距发现日天数。`line_diagnostics_*` 中的 `rest_wave_choice` / `line_blend_note` 会标明 Ca II H&K、Ca II NIR 等混合线的代理静止波长；`velocity_sys_kms`、`pEW_sys_A`、`FWHM_sys_A` 是改变平滑窗口和连续谱边缘比例后的经验系统散布。`blackbody_temperature.csv` 的 `T_qc_flag` 会把非 Ia 或缺红移目标降为 `check`；`host_environment_summary.csv` 同时给出 detected row 数和 `unique_detected_host_lines`，后者更适合写报告。

## TARDIS 可选流程

TARDIS 不作为本项目主证据链，只用于定性比较谱线位置和整体谱形。首次运行前：

```bash
conda activate tardis
python scripts/download_tardis_atom_data.py
python scripts/download_tardis_model_resources.py
```

第一个脚本不依赖当前工作目录，会把 `~/.astropy/config/tardis_internal_config.yml` 中的 `data_dir` 写成当前 clone 的项目 `data/` 绝对路径，并在同一目录下载或复用 `kurucz_cd23_chianti_H_He_latest.h5`。如果只需要修复路径、不想联网下载，可运行 `python scripts/download_tardis_atom_data.py --configure-only`。

第二个脚本只准备模型资源，不运行 TARDIS。它会根据 `configs/tardis/model_resources.yml` 把当前 TARDIS package 自带的 Ia CSVY 分层模型和格式样例复制到 `data/tardis_models/`，并生成 `data/tardis_models/model_resources_index.csv`。

可选模拟优先使用 `scripts/run_tardis_tuning.py`。旧版 `notebooks/03_tardis_modeling_optional.ipynb` 只作草稿和追溯，不是复现依赖。当前安装的是 TARDIS v2 dev，API 与网上很多 v1 示例不同；关键差异见 `AGENTS.md`。

`configs/acceleration.json` 中的 `tardis` 段会自动叠加到新生成的 `configs/tardis/<target>.yml`，例如 `montecarlo.nthreads`、`no_of_packets`、`iterations`、`last_no_of_packets`、`no_of_virtual_packets`、`spectrum.num` 和 integrated spectrum 的 `compute/points`。这一步只改 YAML，不会安装或修改 `tardis` conda 环境。

当前批量调参入口为：

```bash
conda activate tardis
python scripts/run_tardis_tuning.py --target SN2026KID --run-label analytic_refine --max-candidates 16
```

常用选项：

- `--adopt-best`：把本轮最佳候选复制到 `configs/tardis/<TARGET>.yml` 和 `output/<TARGET>/tardis/`。
- `--run-label <name>`：把探索性结果写到 `output/tardis_tuning/<TARGET>__<name>/`，避免覆盖原 adopted 搜索目录。
- `--seed-source context|adopted`：默认从当前分析产物估计 seed；`adopted` 会读取 `report/assets/tardis/data/tardis_best_summary.csv`，围绕当前采用模型做局部细调。
- `--density-profiles <csv>` / `--abundance-presets <csv>`：手动限定 analytic 候选；留空时按类型默认，配合 `--seed-source adopted` 时默认锁定 adopted density/abundance。
- `--include-model-resources`：把 `data/tardis_models/ia/*.csvy` 追加为 Ia 候选。
- `--model-resource-only`：只跑 CSVY model-resource 候选。
- `--physics-preset current|literature|both`：analytic 候选默认使用当前 LTE baseline；`literature` 会生成 `nebular + dilute-lte + macroatom` 的光球近似配置；`both` 同时比较两者。CSVY model-resource 候选保留资源文件自身的 plasma 设置。

截至本次调参，Ia CSVY resources 可通过 `csvy_model` 写入合法的 TARDIS 候选配置并运行；CSVY 文件本身是模型资源，不是可单独执行的 run config。它们生成的 virtual/real packet 光谱噪声较大，SN2026FVX 与 SN2026JLM 的评分和目视效果均未优于原来的 W7-like analytic 模型。围绕 adopted seed 的细网格检查中，SN2026JLM 和 SN2026KID 的 quick score 曾改善，但 final packet profile 复跑没有保持优势；SN2026KIE 的 final score 从 1.351 改善到 1.287，且目视没有明显退化，因此当前 adopted TARDIS 结果以 `report/tardis_report.md` 中的 adopted 表为准。

## 注意事项

- 不要提交 `.env`、`data/`、`output/` 或真实凭证。
- 目前没有最大光日期约束；`phase_days` 只能写成 days since discovery，不要写成 phase relative to maximum light。
- 自动谱线测量只适合作为第一版结果；正式引用速度、pEW 或 FWHM 前，应使用 `python scripts/run_streamlit_qc.py` 检查 `qc_flag=check` 项，并保存人工 adopt/check/reject。
- `ppt/` 是英文最终展示；中文 README 和 notebook 是为了方便组内复现与写作。
- 如果修改主流程、脚本或 notebook 角色，请同步更新 README、`AGENTS.md` 和 `notebooks/README.md`。

## 未完成与后续建议

当前版本已经把观测准备、公开数据整理、批量光谱诊断、报告图和英文 slides 的骨架打通，但还不是最终科学结论。后续最该补的是人工确认和解释层面的工作。

| 优先级 | 状态 | 后续工作 | 说明 |
|---|---|---|---|
| 高 | 部分完成 | 人工检查 `qc_flag=check` 的谱线测量 | Streamlit v1 已可保存人工 QC 到 `configs/analysis_overrides.yml`；仍需逐目标完成实际科学检查。 |
| 高 | 未完成 | 为每个目标确定最终采用的类型、红移和可报告时间基准 | 当前 `target_status.csv` / `<RUN_TAG>_target_status.csv` 是第一版综合表。没有最大光日期时只报告距发现日天数；若后续获得可靠光变曲线，再单独新增 maximum-light phase，不要覆盖现有 `phase_days` 含义。 |
| 高 | 未完成 | 替换 slides/report 中的 `TBD by group` 分工占位 | 需要填入真实组员姓名和贡献。 |
| 中 | 部分完成 | 宿主星系/环境诊断 | 已有 `host_environment_lines.csv` 和 `host_environment_summary.csv`，但这些是窄线/指数级别的粗略指标。若要讨论消光或宿主环境，需要检查谱线拟合、通量定标和 Balmer decrement 的可靠性。 |
| 中 | 部分完成 | TARDIS 建模 | `03_tardis_modeling_optional.ipynb` 与 `scripts/run_tardis_tuning.py` 已能从当前项目产物生成配置并可选运行模拟；`data/tardis_models/` 已支持 Ia CSVY resources。但当前仍不是自动物理拟合器，只能辅助 line ID 和谱形解释，不应给出强的抛射物质量、丰度或爆炸能量约束。 |
| 中 | 部分完成 | 把人工确认后的最终科学表单独固化 | `configs/analysis_overrides.yml` 记录人工 QC；若报告需要冻结最终数值，可再导出 `final_adopted_measurements.csv`。 |
| 低 | 部分完成 | 生成逐条谱线局部检查图 | Streamlit v1 已提供单线交互图；后续可追加批量导出每条线的静态 QC 图。 |
| 低 | 待完善 | 让 README 和 `AGENTS.md` 持续同步 | README 给人看，`AGENTS.md` 给 AI/自动化看。后续如果新增脚本、改 notebook 结构或改变主流程，两边都要更新。 |

建议的最小收尾顺序：

1. 运行 `python scripts/build_analysis_products.py` 刷新 `output/analysis_pipeline/`。
2. 运行 `python scripts/run_streamlit_qc.py`，逐个检查 `qc_flag=check` 的谱线并保存人工决定。
3. 再运行 `python scripts/build_analysis_products.py`，让产物吸收人工 QC。
4. 填入真实小组分工，并重新编译英文 slides。
