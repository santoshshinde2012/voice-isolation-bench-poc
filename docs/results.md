# Results summary

[Documentation](index.md) · [Benchmark methods](benchmark-reference.md) · [Picker](picker.md) · [Verification](verification.md)

Across 60 real recordings, the lowest word error rate (WER) was 12.2% for the Krisp API,
compared with 24.8% for raw audio. On the 20 phone recordings, raw audio had the lowest
WER at 7.9%. The [placement test](#placement-test) used a smaller set and gated the
audio before transcription.

- [Controlled mixes](#controlled-mixes) · [Real recordings](#real-recordings)
- [Placement test](#placement-test) · [Streaming and speed](#streaming-and-speed)
- [Near-silence, narrowband and failover](#near-silence-narrowband-and-failover)
- [Historical API timing and cost](#historical-api-timing-and-cost) · [Limits](#limits)

## Study conditions

These are the [recorded study results](../outputs/report.md). The original run used an
Apple M1 Pro on macOS 27.2.1, Python 3.11.8 and faster-whisper `base.en` with CPU int8
and beam size 1. The API recordings came from one location in India using VIVA-tel at
100% suppression. “API” in the tables identifies this historical output. Opening a saved
result performs no live measurement.

See the [two audio sets](benchmark-reference.md#two-audio-sets), [metric definitions](benchmark-reference.md#what-it-measures),
[CSV summaries](../outputs/summary/) and [charts](../outputs/charts/). Event rates use
minutes of eligible non-target audio. Some recordings have little or no eligible time.

## Controlled mixes

Corpus WER in percent, with 24 utterances and 451 reference words per condition.
The [WER rows](../outputs/summary/controlled_wer.csv) and [quality rows](../outputs/summary/controlled_quality.csv)
use the same input conditions.

### Background noise

The columns give the signal-to-noise ratio in decibels.

| Method | 20 dB | 10 dB | 5 dB | 0 dB |
| --- | ---: | ---: | ---: | ---: |
| Raw | 4.9 | 5.3 | 6.7 | 16.6 |
| RNNoise | 6.0 | 7.8 | 12.9 | 25.1 |
| DeepFilterNet3 | 5.8 | 6.7 | 8.4 | 20.6 |
| noisereduce | 7.5 | 11.1 | 14.0 | 27.9 |
| Krisp API | 5.3 | 6.0 | 7.8 | 15.7 |

At 0 dB noise, raw had 75 word errors and Krisp API had 71. DeepFilterNet3 raised
[STOI](benchmark-reference.md#audio-quality-and-streaming) from 0.775 to 0.869 and
DNSMOS OVRL from 1.55 to 3.04, while WER rose to 20.6%.
Krisp API reached 0.837 STOI and 2.54 OVRL.

### Second speaker

The columns give the target-to-interferer ratio in decibels.

| Method | 10 dB | 5 dB | 0 dB |
| --- | ---: | ---: | ---: |
| Raw | 10.0 | 24.8 | 82.9 |
| RNNoise | 35.0 | 69.8 | 92.2 |
| DeepFilterNet3 | 14.2 | 58.5 | 91.8 |
| noisereduce | 20.0 | 38.1 | 84.9 |
| Krisp API | 22.0 | 55.7 | 85.1 |

Every isolator tested on the second-speaker mixes had higher WER than raw at all three levels.

## Real recordings

[Corpus WER](../outputs/summary/krisp_wer.csv) in percent across 20 recordings per
scenario. The **All** column pools 6,777 reference words. VI 2.5 refers to the published
Krisp output.

| Method | Work | Call center | Phone calls | All |
| --- | ---: | ---: | ---: | ---: |
| Raw | 40.8 | 23.9 | 7.9 | 24.8 |
| RNNoise | 29.4 | 20.2 | 27.6 | 24.8 |
| DeepFilterNet3 | 27.0 | 22.0 | 17.8 | 22.4 |
| noisereduce | 56.3 | 23.6 | 12.3 | 30.3 |
| VI 2.5 | 12.4 | 15.4 | 11.7 | 13.6 |
| Krisp API | 13.1 | 12.6 | 10.4 | 12.2 |

The two Krisp outputs had the lowest WER on Work and Call center. Raw had the lowest
WER on Phone calls. Across all 60 recordings, raw had 1,682 errors and RNNoise had
1,681. Their displayed rates round to the same value.

For Work, the [bystander](../outputs/summary/krisp_bystander_words.csv) and
[turn](../outputs/summary/krisp_turns.csv) rates use about 543 seconds of non-target time.

| Method | Bystander words/min | False barge-ins/min |
| --- | ---: | ---: |
| Raw | 54.3 | 3.43 |
| RNNoise | 19.6 | 1.99 |
| DeepFilterNet3 | 24.6 | 2.10 |
| noisereduce | 49.0 | 3.09 |
| VI 2.5 | 0.3 | 0.66 |
| Krisp API | 1.9 | 0.55 |

## Placement test

The [placement table](../outputs/summary/order_test.csv) pools 18 gated recordings,
six per scenario. The voice activity detector (VAD) determines which audio reaches
speech to text (STT).

The [gated raw baseline](benchmark-reference.md#placement-and-speech-gating) had **28.6% WER**, 3.58 false barge-ins/min, 54.3 bystander
words/min, 5.9% missed target speech and an 85 ms turn-start delay.

### Word error rate by placement

| Method | Isolate then VAD % | VAD then isolate % | Split % |
| --- | ---: | ---: | ---: |
| RNNoise | 25.6 | 25.0 | 24.7 |
| DeepFilterNet3 | 24.0 | 25.5 | 23.3 |
| noisereduce | 34.5 | 33.9 | 27.1 |
| Krisp API | 12.4 | 12.0 | 11.8 |

### Bystander words per minute

| Method | Isolate then VAD | VAD then isolate | Split path |
| --- | ---: | ---: | ---: |
| RNNoise | 20.5 | 19.5 | 30.7 |
| DeepFilterNet3 | 33.7 | 38.0 | 34.8 |
| noisereduce | 40.2 | 54.8 | 49.1 |
| Krisp API | 0.7 | 0.5 | 0.2 |

### Interruptions and missed speech

Isolate then VAD and split path both send isolated audio to VAD. They share the
following turn metrics. VAD then isolate sends raw audio to VAD and matches the
raw baseline for all three metrics.

| VAD input | False barge-ins/min | Missed target % | Delay ms |
| --- | ---: | ---: | ---: |
| Raw | 3.58 | 5.9 | 85 |
| RNNoise | 1.46 | 12.4 | 144 |
| DeepFilterNet3 | 1.79 | 7.9 | 134 |
| noisereduce | 3.09 | 10.1 | 129 |
| Krisp API | 0.16 | 7.5 | 113 |

The split path had the lowest pooled WER for each of the four isolators. Routing
isolated audio to VAD reduced interruptions and increased missed target time for all four.
With RNNoise, sending raw audio to STT raised bystander words from 20.5 to 30.7/min
compared with sending isolated audio to both stages.

### Phone subset

In the [scenario breakdown](../outputs/summary/order_test_by_scenario.csv),
the six phone recordings had 6.7% raw WER. The raw interruption rate of 12.13/min
came from **two events in 9.894 seconds** of eligible non-target time, all in one
recording. A zero in this subset offers limited evidence about longer calls.

**Word error rate by placement**

| Method | Isolate then VAD % | VAD then isolate % | Split % |
| --- | ---: | ---: | ---: |
| RNNoise | 31.4 | 31.8 | 21.2 |
| DeepFilterNet3 | 12.7 | 13.1 | 7.1 |
| noisereduce | 13.9 | 12.3 | 9.6 |
| Krisp API | 9.4 | 8.9 | 6.0 |

**Split path turn metrics**

| Method | False barge-ins/min | Missed target % |
| --- | ---: | ---: |
| RNNoise | 0.00 | 24.5 |
| DeepFilterNet3 | 6.06 | 11.1 |
| noisereduce | 12.13 | 12.8 |
| Krisp API | 0.00 | 10.2 |

## Streaming and speed

The [streaming check](../outputs/summary/streaming.csv) used the same 18 recordings,
with full-stream transcription. Each cell shows **WER % / edge-jump ratio**.

| Method | Whole file | 200 ms chunks | With 1 s warm-up |
| --- | ---: | ---: | ---: |
| RNNoise | 24.0 / 0.98 | 31.4 / 2.47 | 31.2 / 1.12 |
| DeepFilterNet3 | 30.1 / 0.96 | 21.2 / 2.87 | 21.5 / 1.06 |
| noisereduce | 31.4 / 0.97 | 27.9 / 0.98 | 27.0 / 1.27 |

The native Krisp API stream used 30 ms frames. Its WER was 13.5% and its edge-jump
ratio was 1.00. See the [streaming method](benchmark-reference.md#streaming-and-speed)
for the lookahead settings and how the ratio is calculated.

Warm-up reduced the large edge jumps for RNNoise and DeepFilterNet3. WER moved in
different directions across models. The [median local real-time factors](../outputs/summary/speed.csv)
were 0.0066 for noisereduce, 0.0638 for DeepFilterNet3 and 0.0733 for RNNoise. The
API median wall time was 1.95 times clip duration, including pacing and session setup.

## Near-silence, narrowband and failover

- **Near-silence.** With its VAD filter disabled, Whisper produced text on at least one
  [speech-free clip](../outputs/summary/near_silence.csv) for every method except
  noisereduce. Examples include “you” on digital silence and “Okay. Okay.” on ambient
  noise. Enabling the filter left one nonempty result, “Okay. Okay.” on the third
  10-second ambient clip processed by DeepFilterNet3.
- **Narrowband.** On [12 wideband recordings](../outputs/summary/narrowband.csv) from
  Work and Call center, raw WER rose from 36.7% to 48.6% through the simulated codec.
  DeepFilterNet3 gave 30.2% when applied before the codec and 62.8% after it. The cached
  Krisp output gave 21.2% before the codec. Its post-codec path remains unmeasured.
- **Failover.** The [three-recording drill](../outputs/summary/resilience.csv) returned
  all 1,378 frames, including 376 handled by a fallback. WER was 14.1% on intact
  primary output, 34.8% with injected faults and failover, and 42.0% on raw audio.
  Preserving frame count alone gives little information about recognition quality.

## Historical API timing and cost

The client obtained a session token through `POST /v2/sdk/tokens/session` and sent
30 ms PCM frames to `wss://streaming.krisp.ai/voice-isolation`. In a separate check
of about 23 seconds of audio from India, the original run notes recorded 0.3–0.9 seconds
for token exchange, 1.1 seconds to open the socket, 0.25 seconds to receive `ready`
and 1.3 seconds to close. All frames returned with matching byte counts. The aligner
removed about 15 ms of lag. Frame round trips were about 250 ms at the median and
340 ms at p95. The [TCP probe and planning estimates](../outputs/summary/enterprise_latency.csv)
measure a different part of the connection.

The main pass streamed 90.6 minutes over 228 files, plus about one minute for near-silence.
At the configured rate of USD 0.18 per audio hour, that is approximately USD 0.27 before any
retries. Placement and streaming reused recorded output with no extra API time.
Actual charges depend on current terms, retries and cache coverage.

## Limits

- The study uses a small, fixed English subset and one recognizer. No confidence intervals
  were computed. Differences of one or two WER points can represent a few words.
- The second-speaker mixes and real recordings have different acoustics. Test the target
  languages, speakers, microphones and noise conditions before choosing a configuration.
- VAD events come from a simulation. The aligned split path omits live buffering and
  transport delay. Test the actual frame size, echo, double-talk, packet loss and jitter.
- Quality predictions and edge jumps are proxies. Listen to difficult examples and
  check held-out calls after adjusting a threshold or adding a filter.
- A saved API response reflects the model, network and service conditions on the day of
  collection. Measure current latency and capacity from the deployment location.
  The [verification guide](verification.md) separates local checks from live integrations.
