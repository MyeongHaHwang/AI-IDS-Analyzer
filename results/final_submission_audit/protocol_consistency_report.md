# Protocol consistency report
- §3.2 rewritten to the implemented open-loop architecture (producer process, pinning, thread counts, non-blocking tail-drop, no backpressure, event IDs/timestamps, schedule hashing, exact accounting, schedule-end measurement, bounded drain, dual-trigger batching incl. terminal-batch rule). No remaining claim of an in-process producer thread or size-only batching except explicitly labelled baselines.
- Mode terminology: 'end-to-end/full PCAP-to-alert' reserved for pcap_full_pipeline; window replay described as post-ingest/queue-to-alert; §5 renamed 'Streaming Pipeline Evaluation'; abstract/contributions/captions aligned.
- Revision-history language removed (grep clean); run counts state 1,626 canonical open-loop runs with other groups listed separately.
