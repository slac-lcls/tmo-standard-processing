# TMO Unified Analysis Library — Design Plan

## Problem Statement

TMO analysis currently has tight coupling to psana throughout:
- **tmo-preproc** directly uses psana's event loop, detectors, and SmallData (SRV/callback nodes) for both event extraction and I/O
- **tmo-utils** analysis methods (OutProdStreamer) use MPI communicators inherited from psana's SmallData
- This coupling prevents independent scaling of compute vs I/O, blocks GPU utilization, and makes the code hard to test or reuse outside SLAC infrastructure

## Key Insight: lclstreamer's Architecture

lclstreamer bypasses psana's callback/SRV node layer entirely. It creates a bare `DataSource()` (no `PS_SRV_NODES`, no `smalldata()`), uses psana only for event building and detector extraction, then immediately streams data out over ZMQ.

The consumer side currently exists only as example scripts (`pull_script_*.py`) — simple ZMQ PULL loops that deserialize and inspect data. There is no formal consumer framework.

**This is the opportunity**: build a proper producer/consumer architecture where:
- **Producers** (psana MPI ranks) handle event extraction + per-event preprocessing
- **Consumers** (separate processes, potentially GPU-enabled) handle all accumulation and I/O

This replaces psana's SRV/callback nodes with a ZMQ-connected consumer layer that we fully control.

## Architecture

```
                    PRODUCER SIDE                          CONSUMER SIDE
              (psana MPI, CPU nodes)                  (separate process(es), GPU optional)

 ┌─────────────────────────────────┐    ZMQ      ┌──────────────────────────────────────┐
 │                                 │   PUSH/     │                                      │
 │  psana DataSource               │   PULL      │   ZMQ Pull                           │
 │    (event building only,        │ ─────────►  │     │                                │
 │     no SRV nodes)               │             │     ▼                                │
 │    │                            │             │   Deserialize (HDF5 binary → dict)   │
 │    ▼                            │             │     │                                │
 │  Psana2EventSource (lclstreamer)│             │     ▼                                │
 │    │  extract detector data     │             │   Accumulator Router                 │
 │    │  as dict[str, ndarray]     │             │     │                                │
 │    ▼                            │             │     ├─► OutProdStreamer (GPU)         │
 │  TMOPreprocessingPipeline       │             │     │     covariances, outer products │
 │    │  hit-finding               │             │     │     PyTorch tensors on CUDA     │
 │    │  ATM edge detection        │             │     │                                │
 │    │  FZP pattern removal       │             │     ├─► Tabulator                    │
 │    │  baseline correction       │             │     │     per-shot HDF5 datasets      │
 │    │  event classification      │             │     │                                │
 │    ▼                            │             │     ├─► Histogrammer                 │
 │  HDF5BinarySerializer           │             │     │     binned accumulations        │
 │    │  batch + serialize         │             │     │                                │
 │    ▼                            │             │     └─► Summary Stats                │
 │  BinaryDataStreamingDataHandler │             │           Nfound, Nbad, means, etc.  │
 │    (ZMQ PUSH)                   │             │                                      │
 │                                 │             │   HDF5 Writer                        │
 └─────────────────────────────────┘             │     single writer, no MPI-IO needed  │
                                                 └──────────────────────────────────────┘
```

## Why This Is Better

### vs psana SmallData (current approach)
| Concern | SmallData | Producer/Consumer |
|---|---|---|
| GPU accumulation | Awkward — SRV nodes receive reduced scalars, raw arrays are gone | Consumer receives full arrays, batches onto GPU |
| Scaling | Tied to psana MPI topology — SRV nodes fixed at launch | Producers and consumers scale independently |
| I/O | MPI-coordinated HDF5 via SRV nodes | Single consumer writes — no MPI-IO complexity |
| Testing | Need psana + MPI to test anything | Consumer testable with synthetic ZMQ data |
| Latency | SmallData batches + MPI sends | ZMQ push/pull with configurable batching |

### vs MPI-only OutProdStreamer (current approach)
| Concern | MPI OutProdStreamer | Consumer-side OutProdStreamer |
|---|---|---|
| GPU usage | Each MPI rank needs GPU access, GPUs idle during I/O | Dedicated GPU consumer, full utilization |
| Memory | Each rank accumulates partial outer products | Single consumer accumulates full outer products |
| Reduction | MPI.Reduce across all ranks at end | No reduction needed — one consumer sees all data |
| Flexibility | Fixed at MPI launch time | Can add/remove consumers at runtime |

## Components to Build

### 1. Producer Side (extends lclstreamer)

#### 1a. Custom DataSources

lclstreamer's `Psana2DetectorInterface` handles simple fields (`raw.image`, `raw.milliJoulesPerPulse`) but can't handle:
- **HSD waveforms**: `hsd.raw.waveforms(event)` returns `{chan: {"times": array, 0: waveform}}` — nested dict
- **Timing**: needs both eventcodes array and destination scalar

**New classes** (implement `DataSourceProtocol`):

```python
class Psana2HSDWaveformSource:
    """Extracts HSD waveform data, flattening channels into separate dict keys"""
    # Config: psana_name, channels: list[int]
    # get_data(event) → dict with keys like hsd_0_wf, hsd_0_times, hsd_1_wf, ...

class Psana2TimingSource:
    """Extracts eventcodes + destination as separate entries"""
    # get_data(event) → dict with keys evr, dest
```

These return multiple keys per data source. This requires either:
- Extending `Psana2EventSource.get_events()` to unpack multi-key returns (preferred)
- Or registering them as multiple data sources pointing to the same detector

#### 1b. TMOPreprocessingPipeline

Implements `ProcessingPipelineProtocol`. Wraps existing tmo-utils classes.

```python
class TMOPreprocessingPipeline:
    def __init__(self, parameters):
        self.evt_processor = EventProcessor(
            atm_analyzer=ATMAnalyzer(**params.atm_config),
            hsd_hf_analyzers=partial(FEXpad_peaks2hits, **params.hf_config),
            # ... from tmo_utils, no duplication
        )

    def __call__(self, stream):
        for event_data in stream:
            # Reconstruct HSD dict structure from flat keys
            # Feed to EventProcessor.process_smd_dict()
            # Flatten output back to dict[str, ndarray]
            yield processed
```

**Stateful processing** (ATM background) stays on producer side — it needs per-event feedback. Each MPI rank maintains its own ATM state (same as today).

**What moves to consumer**: all cross-shot accumulation (outer products, histograms, tabulation).

#### 1c. Serialization + Streaming

Use lclstreamer's existing `HDF5BinarySerializer` → `BinaryDataStreamingDataHandler` (ZMQ PUSH). No new code needed here — just configuration.

The serializer batches events and the handler pushes them over ZMQ. Multiple producer ranks push to the same consumer endpoint(s).

### 2. Consumer Side (new framework)

This is the main new piece. lclstreamer has no consumer framework — just example scripts.

#### 2a. Consumer Core

```python
class TMOConsumer:
    """
    ZMQ PULL consumer that deserializes event batches and routes
    them to registered accumulators.
    """
    def __init__(self, config):
        self.socket = zmq.Context().socket(zmq.PULL)
        self.socket.bind(config.endpoint)
        self.accumulators: list[Accumulator] = []
        self.writer = HDF5Writer(config.output)

    def register(self, accumulator: Accumulator):
        self.accumulators.append(accumulator)

    def run(self):
        while True:
            msg = self.socket.recv()
            batch = deserialize_hdf5(msg)  # bytes → dict[str, ndarray]
            for acc in self.accumulators:
                acc.consume(batch)
        # on shutdown:
        self.finalize()

    def finalize(self):
        results = {}
        for acc in self.accumulators:
            results.update(acc.result())
        self.writer.write(results)
```

#### 2b. Accumulator Protocol

```python
class Accumulator(Protocol):
    def consume(self, batch: dict[str, ndarray]) -> None:
        """Process a batch of events"""
        ...
    def result(self) -> dict[str, Any]:
        """Return accumulated results"""
        ...
```

#### 2c. Concrete Accumulators

**OutProdAccumulator** — wraps OutProdStreamer, runs on GPU:
```python
class OutProdAccumulator:
    def __init__(self, config):
        # OutProdStreamer with NoMPIWorld (no MPI on consumer side)
        # Force GPU device if available
        self.ops = OutProdStreamer(config, smd=None)  # uses NoMPIWorld

    def consume(self, batch):
        # OutProdStreamer already has run_chunk() for batched input
        self.ops.run_chunk(batch)

    def result(self):
        return self.ops.conclude()
```

Key: OutProdStreamer already supports `NoMPIWorld` (line 383-394 of outprod.py) and `run_chunk()` (line 230-239) for batched input. It just needs `smd=None` to skip MPI. GPU support is already built in via PyTorch.

**TabulatorAccumulator** — per-shot HDF5:
```python
class TabulatorAccumulator:
    """Appends per-shot data to growing HDF5 datasets"""
    def consume(self, batch):
        # Append each field to resizable dataset
        for key, arr in batch.items():
            self._append_dataset(key, arr)

    def result(self):
        return {"Nfound": self.n_events, "Nbad": self.n_bad}
```

**HistogramAccumulator** — binned sums:
```python
class HistogramAccumulator:
    """Bins events by a scan variable or gas detector value"""
    def consume(self, batch):
        bin_indices = np.digitize(batch[self.bin_key], self.bin_edges)
        for i, idx in enumerate(bin_indices):
            self.bins[idx].add(batch, i)
```

**SummaryAccumulator** — running statistics:
```python
class SummaryAccumulator:
    """Tracks counts, means, min/max across all events"""
    def consume(self, batch):
        self.n_events += batch_size
        # update running means, etc.
```

#### 2d. HDF5Writer

Single-process writer. No MPI-IO needed since one consumer owns the file.

```python
class HDF5Writer:
    def __init__(self, config):
        self.filename = config.filename

    def write(self, results: dict):
        with h5py.File(self.filename, 'w') as f:
            for key, val in results.items():
                f.create_dataset(key, data=val)
```

Supports variable-length arrays via `h5py.vlen_dtype` for hit times.

### 3. Configuration (YAML)

Two config files per workflow — one for producers, one for consumer:

**Producer config** (`producer.yaml`):
```yaml
source_identifier: "exp=tmo101204825,run=42"
skip_incomplete_events: true

event_source:
  type: Psana2EventSource

data_sources:
  hsd:
    type: Psana2HSDWaveformSource
    psana_name: mbes_hsd
    channels: [0, 1]
  timing:
    type: Psana2TimingSource
    psana_name: timing
  fzp:
    type: Psana2DetectorInterface
    psana_name: fzp_piranha
    psana_fields: raw.raw
  xgmd_energy:
    type: Psana2DetectorInterface
    psana_name: xgmd
    psana_fields: raw.milliJoulesPerPulse
  gmd_energy:
    type: Psana2DetectorInterface
    psana_name: gmd
    psana_fields: raw.milliJoulesPerPulse
  imtt:
    type: Psana2DetectorInterface
    psana_name: atm_piranha_ip1
    psana_fields: raw.raw

processing_pipeline:
  type: TMOPreprocessingPipeline
  perform_atm: true
  atm_config:
    gauss_sgm: 25
    dark_baseline: 10
    roll_rate: 0.1
  perform_hitfinding: true
  hf_config: {height: 50, prominence: 20, distance: 10}
  hsd_channels: [0, 1]
  perform_fzp_correction: true
  fzp_config: {margin: 200, pattern_period: 8, midpoint: 1024, roi: [0, 2043]}
  tmo_destination: 4
  duck_sequence: [["evr", 280], ["evr", 282], ["dest", 4]]
  goose_sequence: [["evr", 281], ["evr", 282], ["dest", 4]]

data_serializer:
  type: HDF5BinarySerializer
  compression: bitshuffle_with_lz4
  fields:
    fzp: /data/fzp
    hsd_0_wf: /data/hsd_0_wf
    hsd_1_wf: /data/hsd_1_wf
    hsd_hf_times_0: /data/hsd_hf_times_0
    hsd_hf_times_1: /data/hsd_hf_times_1
    atm_epos: /data/atm_epos
    duck_q: /data/duck_q
    goose_q: /data/goose_q
    gmd_energy: /data/gmd_energy
    xgmd_energy: /data/xgmd_energy

data_handlers:
  - type: BinaryDataStreamingDataHandler
    urls: ["tcp://gpu-node:12321"]
    role: client
```

**Consumer config** (`consumer.yaml`):
```yaml
endpoint: "tcp://*:12321"
device: "cuda:0"  # or "cpu"

output:
  filename: "/sdf/data/lcls/ds/tmo/{exp}/scratch/preproc/v_streamer/run{run}.h5"

accumulators:
  - type: TabulatorAccumulator
    fields: [fzp, hsd_hf_times_0, hsd_hf_times_1, atm_epos, duck_q, goose_q, gmd_energy]

  - type: OutProdAccumulator
    keymap: {A: fzp, B: hsd_0_wf}
    regnames: [A, B, AtA, AtB, cAB]
    chunk_size: 100
    dtype: float64

  - type: HistogramAccumulator
    bin_key: gmd_energy
    bin_edges: [0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0]
    accumulate: [fzp, hsd_0_wf]

  - type: SummaryAccumulator
    count_keys: [duck_q, goose_q]
```

### 4. Launch Pattern

```bash
# Start consumer (GPU node, separate process, no psana needed)
python -m tmo.consumer --config consumer.yaml &

# Start producers (psana MPI ranks, CPU nodes)
mpirun -n 32 lclstreamer --config producer.yaml
```

Or via SLAC batch:
```bash
# consumer.sh — submit to GPU partition
sbatch --partition=gpu --gres=gpu:1 consumer.sh

# producer.sh — submit to psana partition
sbatch --partition=psana --ntasks=32 producer.sh
```

## Package Structure

```
tmo-standard-processing/
├── pyproject.toml
├── PLANNING.md
├── src/
│   └── tmo/
│       ├── __init__.py
│       │
│       ├── producer/                    # Producer-side (extends lclstreamer)
│       │   ├── __init__.py
│       │   ├── data_sources/
│       │   │   ├── __init__.py
│       │   │   ├── hsd.py              # Psana2HSDWaveformSource
│       │   │   └── timing.py           # Psana2TimingSource
│       │   └── pipelines/
│       │       ├── __init__.py
│       │       └── preprocessing.py    # TMOPreprocessingPipeline
│       │
│       ├── consumer/                    # Consumer-side (new framework)
│       │   ├── __init__.py
│       │   ├── core.py                 # TMOConsumer, Accumulator protocol
│       │   ├── accumulators/
│       │   │   ├── __init__.py
│       │   │   ├── outprod.py          # OutProdAccumulator (GPU)
│       │   │   ├── tabulator.py        # TabulatorAccumulator
│       │   │   ├── histogram.py        # HistogramAccumulator
│       │   │   └── summary.py          # SummaryAccumulator
│       │   └── writers/
│       │       ├── __init__.py
│       │       └── hdf5.py             # HDF5Writer
│       │
│       ├── analysis/                    # Re-exported tmo-utils (unchanged)
│       │   └── __init__.py             # from tmo_utils import ATMAnalyzer, ...
│       │
│       └── models/
│           ├── __init__.py
│           └── parameters.py           # Pydantic models for all config
│
├── configs/                             # Example YAML configs
│   ├── producer_mbes.yaml
│   ├── producer_mrco.yaml
│   ├── consumer_preproc.yaml
│   └── consumer_op.yaml
│
├── tmo-utils/                           # Existing (unchanged)
├── tmo-preproc/                         # Existing (deprecated over time)
├── tmo-shmem/                           # Existing
└── tests/
    ├── test_preprocessing_pipeline.py
    ├── test_accumulators.py
    ├── test_consumer.py
    └── test_integration.py
```

## Implementation Order

### Phase 1: Producer DataSources
1. `Psana2HSDWaveformSource` — handle HSD nested dict → flat keys
2. `Psana2TimingSource` — eventcodes + destination extraction
3. Extend `Psana2EventSource.get_events()` to unpack multi-key data sources
4. Test with lclstreamer's existing pipeline (no TMO processing, just extraction + ZMQ)

### Phase 2: TMOPreprocessingPipeline
5. Implement `TMOPreprocessingPipeline` wrapping tmo-utils `EventProcessor`
6. Handle flat dict ↔ nested HSD dict conversion at pipeline boundaries
7. Test: producer extracts + preprocesses + streams over ZMQ, verify with pull script

### Phase 3: Consumer Framework
8. `TMOConsumer` core — ZMQ PULL, deserialize, route to accumulators
9. `Accumulator` protocol
10. `TabulatorAccumulator` — per-shot HDF5 append
11. `SummaryAccumulator` — running counts/means
12. `HDF5Writer`
13. Test: synthetic ZMQ data → consumer → HDF5, verify output

### Phase 4: GPU Accumulation
14. `OutProdAccumulator` wrapping `OutProdStreamer` with `NoMPIWorld` + GPU
15. Adapt `OutProdStreamer.run_chunk()` to accept deserialized batch format
16. `HistogramAccumulator`
17. Test: GPU outer product accumulation matches CPU reference

### Phase 5: Integration + Validation
18. End-to-end: producer (psana) → ZMQ → consumer → HDF5
19. Compare output against existing `preproc.py` output (numerical equivalence)
20. Compare outer products against existing `op.py` output
21. Performance benchmark: throughput, GPU utilization, latency

### Phase 6: Configuration + Polish
22. Pydantic models for all config
23. YAML config examples for each experiment (MBES, MRCO, DREAM)
24. CLI entry points (`tmo-producer`, `tmo-consumer`)
25. Documentation

## Open Questions

1. **Backpressure**: What happens when consumers can't keep up with producers? ZMQ PUSH/PULL has limited built-in backpressure. Options: HWM settings, explicit flow control, or accept data loss with monitoring.

2. **Multi-consumer**: Can we fan out to multiple consumers (e.g., one for tabulation, one for outer products)? ZMQ PUSH round-robins by default — we'd need PUB/SUB or a broker for fan-out.

3. **Graceful shutdown**: How does the consumer know the producers are done? Options: sentinel message, timeout, or external coordination.

4. **ATM background across ranks**: Currently each MPI rank builds its own ATM background from the shots it sees. Is this acceptable, or does the background need to be shared across ranks?

5. **Fault tolerance**: If the consumer crashes, buffered data in ZMQ is lost. Do we need a persistent queue (e.g., write to disk first, then stream)?
