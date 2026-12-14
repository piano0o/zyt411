# MFE411TC EBM leakage study

This project tests whether EBM-guided interaction features retain their
apparent predictive benefit when feature discovery is isolated from the test
data and whole experimental sources are held out.

## Code map

- `src/data_audit.py` checks the workbook structure, variable ranges,
  missingness, duplicates and high-quality coverage.
- `src/run_analysis.py` performs the main experiment for one random seed. It
  creates source-held-out folds, discovers EBM interactions, trains XGBoost and
  saves out-of-fold predictions and metrics.
- `src/aggregate_results.py` combines three completed runs, calculates means
  and standard deviations, and creates the report figures.
- `src/build_report.py` formats the written report from the coursework template;
  it does not calculate experimental results.
- `src/build_references_apa.py` creates the standalone APA reference document.

## Analysis logic

The no-interaction model is the reference. The full-data workflow reproduces a
potentially optimistic feature-selection process because it sees every record
before validation. The training-fold workflow is leakage-safe because EBM
interaction discovery is repeated using only the current training partition.
All test evaluation keeps complete `source_sheet` groups outside training.

## Deliverables

- `MFE411TC_EBM_Leakage_Paper_Yutong_Zhu.docx`
- `MFE411TC_EBM_Leakage_Paper_Yutong_Zhu.pdf`
- `references_APA.md`
- `results_combined/` with the repeated-run summaries and figures

## Data governance

The supplied workbook is restricted to the module assessment. Do not upload it
to GitHub. Place a local copy at:

```text
data/boiling_data.xlsx
```

Only code, configuration, documentation and aggregated result tables should be
published unless the scenario licence explicitly permits data redistribution.

## Anaconda setup

Create an environment and add the EBM package:

```powershell
conda env create -f environment.yml
conda activate mfe411tc-ebm
```

Alternatively, use an existing Python 3.7 Anaconda environment and install the
packages listed in `requirements.txt`.

## Reproduce the analysis

Run the first repeated experiment and two additional source partitions:

```powershell
reproduce.cmd
```

This writes a fresh, isolated reproduction under `verification/` and does not
overwrite the submitted results. The equivalent individual commands are listed
in `reproduce.cmd`. A PowerShell version is also provided as
`reproduce.ps1` when script execution is permitted.

Build the Word report:

```powershell
python src/build_report.py
```

The main results are written to `results_combined/combined_summary.json`.
All random seeds, fold assignments, selected interactions, metrics and
out-of-fold predictions are retained.

## Main result

Across three repeated five-fold source-held-out experiments, the mean MAPE was
39.72% without interactions, 39.25% with full-data discovery and 39.82% with
training-fold discovery. The apparent full-data advantage changed direction
across repeats and did not establish a reliable cross-source gain.
