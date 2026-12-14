# Add a remote voice isolation provider

[Documentation](index.md) · [Project overview](../README.md) · [Architecture](architecture-review.md) · [Verification](verification.md)

**Keep paid processing off by default.** A remote enhancer can send recordings
outside the machine. Before a live run, check permission to share the recordings,
[dataset licenses](../DATA_LICENSES.md), the provider’s data handling terms and
the expected charges.

[Implement the adapter](#implement-the-adapter) · [Prevent unintended requests](#prevent-unintended-requests) · [Verify without credentials](#verify-without-credentials)

## Implement the adapter

Use the [Krisp adapter](../src/vibench/enhancers/krisp_api.py) as a working
example of the [RemoteEnhancer protocol](../src/vibench/enhancers/base.py).
Give a live adapter a stable `name`, `general = True`, a positive integer
`concurrency` and an `enhance(clip: AudioClip) -> AudioClip` method.

- **Audio** must stay time-aligned, finite, mono and `float32`. Preserve the input rate and length. Check for truncated responses before padding or trimming.
- **Unavailable clips** raise `EnhancerUnavailableError`. Use a provider-specific exception for failed requests.
- **Network requests** need timeouts and cleanup. Inject the client, clock and sleep function. Retry only transient errors because retries can resend billable audio.
- **Credentials** come from the environment. Store the variable name in [typed configuration](../src/vibench/picker_config.py). Keep secrets out of logs, exceptions, object representations and run artifacts.

## Connect the benchmark and picker

### Register the benchmark plugin

1. Decorate the factory with `@ENHANCERS.register("vendor_api")`.
2. Add the module to `PLUGIN_MODULES` and its builder to `ENHANCER_BUILDERS` in the [benchmark factory](../src/vibench/factory.py).
3. Select it through `enhancers`. Resolve replay first, then skip live processing if the credential is missing.

### Build the picker option

Handle `picker.options` in [build_options](../src/vibench/picker/factory.py).
If a credential is missing, use [OptionSpec](../src/vibench/picker/models.py)
to explain why the option is unavailable.

```python
from vibench.picker.models import OptionSpec

option = OptionSpec(
    name="vendor",
    label="Vendor API",
    enhancer=None,
    latency_key="vendor_api",
    unavailable_reason="Set VENDOR_API_KEY to enable live processing.",
)
```

- Map `latency_key` to the documented algorithmic delay in `picker.algorithmic_latency_ms`.
- Use the option name (`vendor` here) in `picker.cost.api_prices_usd_per_hour`. The [cost estimator](../src/vibench/picker/cost.py) treats unpriced options as local. Supply a sourced rate or extend it to show unknown cost.

## Prevent unintended requests

### Identify billable inputs

- **Batch runs** can bill for main and near-silence inputs missing from cache. With `concurrency > 1`, [prefill](../src/vibench/pipeline.py) runs before the benchmark checks completed CSV rows.
- **Picker runs** share [enhanced audio](../src/vibench/picker/passes.py) across placements. The optional 8 kHz pass generates new inputs that can incur charges.
- **Warm-up** is skipped when [EnhancedAudioCache](../src/vibench/enhancers/cache.py) recognizes a `RemoteEnhancer`. Preserve `concurrency` on wrappers. `OptionSpec` has no `warm_up` field.

### Enforce cache replay

Give the provider an explicit replay mode that takes precedence over credentials
in both factories. Use [CacheOnlyEnhancer](../src/vibench/enhancers/replay.py).
A cache miss must leave the clip unavailable.

- Benchmark keys use recording IDs. Picker keys use file digests. Choose fresh [cache directories](benchmark-reference.md#cache-and-run-identity) when changing models or settings.
- Reject fallback audio before scoring or caching it under the primary provider’s name.
- Placement and streaming checks read remote output from cache only. Exclude batch-only providers from the streaming check, which assumes a native stream.
- For [enterprise narrowband checks](../src/vibench/enterprise_checks.py), list remote names in `enterprise_checks.narrowband.cache_only`.

## Expose the option in the workspace

**The existing controls apply only to Krisp.** Neither `VIBENCH_KRISP_OFFLINE` nor
[Include Krisp](../web/src/components/KrispSelection.tsx) disables another provider.
[Live calls](live-agent.md) use separate workers.

1. Expose availability through the [catalog](../src/vibench/app/web/catalog.py) without contacting the provider.
2. Explain what audio leaves the machine and when charges apply before the user opts in.
3. Validate the choice for [presets and uploads](../src/vibench/app/web/http.py). Enforce it in the [picker engine](../src/vibench/picker/engine.py) before either scoring pass.

## Verify without credentials

- Use [fake transports](../tests/test_krisp_api.py) to check retries, truncated responses and redaction.
- Extend [contract tests](../tests/test_enhancer_contract.py) for output shape, timing and silence.
- In [factory tests](../tests/test_factory_builders.py), check replay with and without a dummy credential. Verify a fallback leaves the primary cache empty.
- Assert zero provider requests on cache hits, replay misses, [placement and streaming checks](../tests/test_bench_placements_streaming.py) and [deselection](../tests/test_web_api.py).

Run `make check` from the repository root. For UI changes, run the [web checks](verification.md#web-workspace) too.

## Vendor research leads

- [ElevenLabs Voice Isolator](https://elevenlabs.io/docs/overview/capabilities/voice-isolator)
- [ai-coustics documentation](https://docs.ai-coustics.com/)
- NVIDIA Maxine Background Noise Removal · [API](https://build.nvidia.com/nvidia/bnr/api) · [Deployment](https://build.nvidia.com/nvidia/bnr/deploy) · [Example clients](https://github.com/NVIDIA-Maxine/nim-clients)
