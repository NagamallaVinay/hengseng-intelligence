# Offline demonstration

The app starts with the tracked stock configuration and no provider keys. All seven pages can be opened on a clean checkout. Price history, article detail, and individual forecast outcomes show missing-data states until approved local artifacts are supplied. [Setup and tests](../README.md)

## Included evidence

- [Coverage and forecast counts](coverage.json)
- [Historical holdout metrics](evaluation_metrics.csv), [chronological windows](validation_windows.csv), and [validation scores](validation_scores.csv)
- [Model selection and eligibility metadata](prediction_manifest.json)
- [Matched outcome metrics by timing category](frozen_outcome_metrics.csv)
- [Research report](../reports/final_research_report.md) and [assignment compliance matrix](../reports/assignment_compliance.md)

The metrics can also be viewed in the Model Performance page. From a **clean checkout** only, run these commands before launching. They preserve files that already exist.

```powershell
foreach ($name in 'evaluation_metrics.csv', 'validation_scores.csv') {
    $destination = Join-Path 'data/processed' $name
    if (!(Test-Path -LiteralPath $destination)) {
        Copy-Item -LiteralPath (Join-Path 'demo' $name) -Destination $destination
    }
}
if (!(Test-Path -LiteralPath 'models/prediction_manifest.json')) {
    Copy-Item -LiteralPath 'demo/prediction_manifest.json' -Destination 'models/prediction_manifest.json'
}
```

The Price Forecasts page requires individual ledger and outcome rows. The public bundle contains the verified aggregates by forecast timing. It omits the row-level frozen snapshots, comparisons, market closes and underlying Yahoo Finance history pending redistribution clearance. Article texts and links, score explanations, the sentiment cache, private allowlists, model binaries, and credentials also stay out of the bundle.

## Exact research reproduction

The aggregate demo supports inspection of the recorded results. Exact replay requires an authorized copy of the completed price history, timestamped source evidence and scores, original frozen JSON, and verified closing snapshots. Use a separate checkout and keep the inputs in the corresponding ignored paths. Check the feature-file SHA-256 against the bundled manifest. Fresh provider retrieval can differ from the original snapshots.

To recompute the frozen outcomes from authorized local inputs without generating predictions:

```powershell
.\.venv\Scripts\python.exe -m src.prediction.prospective compare --summary data/processed/frozen_outcome_metrics.csv
```

Exact model reproduction requires the original approved inputs and a separately authorized offline training run. The historical source evidence was Yahoo Finance daily Close with auto-adjustment disabled, the Exa pilot, and Gemini scores with retained availability timestamps. No Apify run contributed data. [Provenance and limitations](../reports/final_research_report.md)


If raw inputs cannot be transferred, regenerate an authorized dataset in a separate checkout. The Yahoo collector is `python -m src.ingestion.price_ingestion`, and the bounded Exa collector is `python -m src.ingestion.news_ingestion --ticker <ticker>`. Run these only under applicable collection approval. Record the real retrieval times, score permitted excerpts with the existing analyzer, and run `python -m src.features.build_features` to create cutoff-aligned features. Newly retrieved or scored records cannot recreate the original availability times or historical study exactly.

For a separately approved exact model replay, use the original feature file and write outputs outside the research directories:

```powershell
$replay = Join-Path $env:TEMP ("hengseng-model-replay-" + [guid]::NewGuid())
.\.venv\Scripts\python.exe -m src.prediction.train --features data/processed/daily_features.csv --models-dir (Join-Path $replay 'models') --output-dir (Join-Path $replay 'processed')
```

This reproduces the historical model evaluation inputs and does not regenerate frozen forecasts.
