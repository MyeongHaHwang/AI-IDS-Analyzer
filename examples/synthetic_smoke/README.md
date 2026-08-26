# Synthetic smoke example

Dataset-free, end-to-end exercise of the whole pipeline in under a
minute. From the repository root:

```bash
make smoke
# equivalently:
python3 scripts/reproduce_smoke.py
```

What runs (all on a generated RFC5737 synthetic trace — no third-party
data, nothing written outside `outputs/smoke/`):

1. synthetic PCAP generation (`scripts/make_synth_trace.py`);
2. packet decoding → causal windows (half-open `[S, S+L)` membership
   asserted, no future information, no empty windows);
3. flow-feature extraction from the registry;
4. small model + fitted preprocessor, serialized and reloaded as a
   `ModelBundle` (round trip asserted);
5. open-loop window replay through the bounded tail-drop queue with
   timeout-aware micro-batching (accounting identities asserted);
6. a forced-pressure cell that must produce tail drops;
7. `pcap_full_pipeline` mode (live decode → windows → features →
   queue → inference → alerts);
8. table-generation sanity.

Expected final line:

```
[smoke] RESULT: PASS (all stages)
```

To generate just a synthetic trace for your own experiments:

```bash
python3 scripts/make_synth_trace.py outputs/smoke/my_trace.pcap
```

The deeper invariant suites live in `tests/` (`make test`).
