# AIKillsWhat open data

[![Refresh status](https://github.com/Aboodseada1/ai-exposure-dataset/actions/workflows/refresh.yml/badge.svg)](https://github.com/Aboodseada1/ai-exposure-dataset/actions/workflows/refresh.yml)

Download the public [AIKillsWhat](https://aikillswhat.com/data) occupation scores and model registry without an API key.

| File | What it contains |
| --- | --- |
| [Occupations](data/aikillswhat-occupations.csv) | US occupations, task coverage, AI exposure, evidence counts, employment and annual median wages |
| [Models](data/aikillswhat-models.csv) | Model names, providers, modalities, release dates where known, provenance and source links |

## Reading the scores

The [AI Exposure Score](https://aikillswhat.com/methodology) is a composite index from 0 to 100. It combines task ratings, model capabilities, adoption and labor evidence. A score of 70 does not mean a 70% chance of losing a job.

A blank score means the occupation has no published assessment yet. Zero is a valid score. Task coverage ranges from 0 to 1. Employment and wages are blank when no matching national BLS OEWS value is available. Model detection time records when the registry observed the model. The release date can be unknown.

## Format

The files use UTF-8 CSV. Skip the leading comment lines beginning with `#`. The last comment gives the UTC export time and number of records. Timestamps use ISO 8601 UTC.

**Occupations**

`slug, title, soc_code, category, industry, ai_exposure_score, score_delta, evidence_count, core_task_count, task_coverage, employment_bls, median_wage_usd_bls, bls_oews_year, score_calculated_at_utc, detail_url`

**Models**

`slug, name, provider, provider_slug, release_date, modality, source_url, provenance, detected_at_utc, detail_url`

## Example with pandas

```python
import pandas as pd

base = "https://raw.githubusercontent.com/Aboodseada1/ai-exposure-dataset/main/data/"
jobs = pd.read_csv(base + "aikillswhat-occupations.csv", comment="#", dtype={"soc_code": str})
models = pd.read_csv(base + "aikillswhat-models.csv", comment="#")
print(jobs.nlargest(10, "ai_exposure_score")[["title", "soc_code", "ai_exposure_score"]])
print(models.groupby("provider").size().sort_values(ascending=False).head(10))
```

## Updates and checks

The [scheduled workflow](.github/workflows/refresh.yml) checks hourly. The first successful run of each UTC day publishes a snapshot. Later runs publish changes to the rows. Git history retains previous snapshots. If a download or validation fails, the updater retries and keeps the previous snapshot until both files pass.

The updater checks file structure, freshness, unique identifiers, score coverage, model sources and totals against the [live index](https://aikillswhat.com/api/stats). To reproduce the checks locally, use Python 3.11 or newer with its standard library.

```bash
python3 -B -m unittest -v test_refresh
python3 -B refresh.py
```

## Sources and attribution

- Task data from [O*NET OnLine](https://www.onetcenter.org/database.html), U.S. Department of Labor, under CC BY 4.0.
- National employment and wage estimates from [BLS OEWS](https://www.bls.gov/oes/).
- For scores and derived fields, credit [AIKillsWhat.com](https://aikillswhat.com/) and link to the [methodology](https://aikillswhat.com/methodology).

See the [public API](https://aikillswhat.com/api-docs), [job profiles](https://aikillswhat.com/jobs), [model registry](https://aikillswhat.com/models) and [research](https://aikillswhat.com/research).
