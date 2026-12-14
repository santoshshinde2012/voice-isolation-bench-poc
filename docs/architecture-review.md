# Architecture and SOLID review

[Documentation](index.md) · [Project overview](../README.md) · [Benchmark reference](benchmark-reference.md) · [Verification](verification.md)

The picker owns rankings. The API turns saved results into a `RunDocument`.
React views compose widgets around that document.

[Trace a workflow](#trace-a-workflow) · [Review SOLID](#solid-assessment) · [Add a result widget](#add-a-result-widget) · [Operational limits](#operational-limits)

## Trace a workflow

### Batch benchmark

The [CLI](../src/vibench/cli.py) and [factory](../src/vibench/factory.py) assemble
plugins. [BenchmarkRunner](../src/vibench/pipeline.py) measures each recording
and checks placement, streaming and near-silence behavior.
[Resumable CSVs](../src/vibench/results.py) feed the [report builder](../src/vibench/report/build.py).

The split route below sends cleaned audio to turn detection and raw audio to
speech recognition. The [placement definitions](../src/vibench/placement.py)
specify the inputs for each alternative.

![Raw, open-source and Krisp audio paths feed turn detection and transcription. Their measurements inform readiness checks and saved results.](assets/offline-benchmark-architecture.png)

### Picker and ranking

The [picker CLI](../src/vibench/picker/cli.py) and [web adapter](../src/vibench/app/web/picker_adapter.py)
share [PickerService](../src/vibench/picker/service.py).
[FilePass](../src/vibench/picker/passes.py) measures each option and placement for
[PickerEngine](../src/vibench/picker/engine.py).

- [Scoring](../src/vibench/picker/scoring.py) uses metrics with positive weights and finite values across every eligible configuration.
- Word error rate (WER) against a machine-generated reference is excluded by default. **If no shared metric remains**, the picker saves the measurements without naming a winner.
- [Deployment recommendations](../src/vibench/picker/enterprise.py) require a passing or conditional quality verdict. Compliance or latency failures disqualify a deployment.

### Saved results

1. The [writer](../src/vibench/picker/report.py) saves artifacts, then atomically renames the completed metadata file to `run.json`.
2. The [repository](../src/vibench/app/web/repository.py) loads the run. The [presenter](../src/vibench/app/web/presenter.py) builds the API document.
3. The [data source](../web/src/data/createDataSource.ts) supplies the same views from the local API or a read-only JSON bundle.

### Browser and phone calls

[Live test](../web/src/components/LiveAgentLauncher.tsx) offers a
[scripted demo](../src/vibench/calls/demo.py) and discovers [local browser workers](../src/vibench/live_agent.py).
Refresh routes between calls. The [phone worker](../examples/live_agent/phone.py)
uses the isolated route.

![Browser audio takes a raw, split or isolated route. Phone audio takes the isolated route. The workers save final text turns in SQLite for call notes.](assets/live-test-bench-architecture.png)

All three workflows share [SQLite call storage](../src/vibench/calls/repository.py)
and [note finalization](../src/vibench/calls/notes.py).

## SOLID assessment

### Single responsibility

[Upload handling](../src/vibench/app/web/uploads.py) validates and stages files.
Separate [hooks](../web/src/hooks/) manage navigation, fetching and submission.

The batch runner still selects metric inputs. On real recordings it extracts
target speech for DNSMOS while other metrics receive the full enhanced recording.

### Open/closed principle

Register a plugin in its [registry](../src/vibench/registry.py) and add its module
to [`PLUGIN_MODULES`](../src/vibench/factory.py). A new metric can also affect
thresholds, report columns and presenter fields. [Test reduced configurations](../tests/test_report_sections.py)
to catch missing columns.

### Liskov substitution

Every [enhancer](../src/vibench/enhancers/base.py) must preserve sample rate and
length and return finite mono audio. Replays signal missing clips with
`EnhancerUnavailableError`. [Contract tests](../tests/test_enhancer_contract.py)
exercise these guarantees.

### Interface segregation

Separate [reader and runner interfaces](../web/src/data/BenchmarkDataSource.ts)
let the static source expose reads alone. Call readers, recorders and note writers
have distinct protocols. Each run document still bundles every analysis panel
and transcript comparison.

### Dependency inversion

The [HTTP app](../src/vibench/app/web/http.py) accepts injected implementations.
[Import tests](../tests/test_import_layers.py) guard against cycles and picker
dependencies on the app and report packages. Voice components still import
browser and HTTP adapters directly.

## Add a result widget

[OverviewView](../web/src/views/OverviewView.tsx) combines a recommendation,
metric grid and ranking. [RunLibrary](../web/src/components/RunLibrary.tsx) reuses
the last two widgets for the single demo run. Each parent supplies its own
navigation callback.

```tsx
<>
  <MetricGrid run={run} onNavigate={onNavigate} />
  <Ranking run={run} onNavigate={onNavigate} />
</>
```

### Compose the view

1. Check the [TypeScript contract](../web/src/domain/types.ts). For new fields, update the [API model](../src/vibench/app/web/models.py), presenter and [demo fixture](../web/public/demo/runs/enterprise-demo.json) together. Handle older runs with missing fields.
2. Keep calculations in [domain](../web/src/domain/), requests in [data](../web/src/data/) and shared lifecycle logic in hooks. Pass the [widget](../web/src/widgets/) only the values and callbacks it needs.
3. Use [RunLink](../web/src/widgets/RunLink.tsx) for keyboard and new-tab navigation. Register a [view](../web/src/views/registry.tsx) when it needs a URL. For `inDetails` views, also link from [DetailsView](../web/src/views/DetailsView.tsx).

### Check the result

- [Widget tests](../web/src/widgets/outcomes.test.ts) distinguish a measured zero, missing data, pseudo-WER and no winner.
- [Navigation tests](../web/src/views/registry.test.ts) render each registered view with the bundled demo.
- Reuse [design variables](../web/src/index.css). Check focus, table overflow and both sidebar states at the [desktop and phone widths](../web/e2e/workspace.spec.ts).

## Operational limits

- **Offline replay** applies to the benchmark and picker through [`VIBENCH_KRISP_OFFLINE=1`](benchmark-reference.md#krisp-access-and-replay). Live calls use separate workers.
- **Older caches** may contain unidentified fallback audio. The [picker factory](../src/vibench/picker/factory.py) now rejects fallback audio as primary output. Existing reports remain unchanged. A fresh `picker.cache_dir` avoids old entries but can incur charges online.
- **Large histories** require loading full documents to list runs. The repository skips unreadable entries. A per-run summary index would reduce reads.
- **Worker crashes** can leave calls in progress. Recovery needs to distinguish abandoned sessions from active workers sharing the database.
- **Browser tests** use Chromium with fixtures. Real microphone permissions, Twilio routing and paid providers require separate [browser](live-agent.md) and [phone](phone-agent.md) checks.
