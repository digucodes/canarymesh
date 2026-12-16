# CanaryMesh

**Distributed deception telemetry, from sensor event to incident.**

A lightweight incident workbench for OpenCanary-compatible logs. It receives events from multiple sensors, removes raw credential fields, deduplicates replayed events, and prioritizes source activity across event-time windows.

![CanaryMesh operations workstation](docs/workstation.png)

[Incident investigation](docs/incident.png)

## Run the workstation

Requires Python 3.11+; the core uses SQLite and the standard library.

```bash
python app.py
# http://127.0.0.1:8082
```

The first empty workstation loads a labelled synthetic lab dataset. Inspect an incident, review its score contributions and case evidence, and acknowledge or resolve it. Import your own JSON or JSON Lines file via **Ingestion**.

Use a separate data directory when collecting non-demo events:

```bash
CANARYMESH_DATA=.data/lab CANARYMESH_INGEST_TOKEN=replace-with-a-long-random-token python app.py
```

## Live loopback demonstration

This deliberately harmless test creates two high-port HTTP decoys on loopback. It sends ten benign requests and writes OpenCanary-compatible JSON Lines; it does not capture credentials or expose listeners to the network.

With the workstation running and the same token exported in your collector shell:

```bash
export CANARYMESH_INGEST_TOKEN=replace-with-a-long-random-token
python scripts/live_lab.py
python collector.py .data/live.jsonl --checkpoint .data/live-checkpoint.json
```

The API requires the ingest token for collector requests. Repeat the collector or replay the same records to demonstrate idempotence. View observed sensor identities, the correlated incident and event provenance.

### Connect OpenCanary

[OpenCanary](https://github.com/thinkst/opencanary) by Thinkst provides the actual multi-protocol deception services. Use its documented JSON file logger in an isolated network you own; our independent collector consumes that format without vendoring the sensor. See [configuration and logging](docs/opencanary.md).

## Architecture

```mermaid
flowchart LR
    S1[Decoy 01] --> J[JSON Lines]
    S2[Decoy 02] --> J
    J --> C[Checkpointed collector]
    C --> A[Authenticated ingest]
    A --> N[Normalize and redact]
    N --> W[(SQLite WAL)]
    W --> D[Five-minute correlation]
    D --> Q[Incident queue]
    Q --> T[Persistent triage state]
```

**Event identity** is a SHA-256 fingerprint of normalized timestamp, sensor, source/destination, ports and event type. The primary key suppresses duplicate deliveries; an atomic ingestion transaction persists events and observed sensor metadata. Collector offsets are checkpointed after API acceptance, so a retry after interruption does not double-count events.

**Correlation** groups source IP and fixed five-minute UTC event-time windows. The deterministic window identity is stable even when events arrive late or out of order. Scores combine volume (0–35), sensor spread (0–35), and service spread (0–30); operators can see each contribution. It is prioritization, not a claim of malicious identity.

## Reproducible results

```bash
python -m unittest discover -s tests -v
python scripts/benchmark.py
```

The benchmark generates 10,000 synthetic events across four sensors and 100 separated source/window groups.

| Measurement | Recorded run |
| --- | ---: |
| Accepted unique events | 10,000 |
| Replayed duplicates suppressed | 10,000 |
| Incident windows | 100 |
| Durable batch ingestion | 20,417 events/s |
| Dashboard query p95 | 20.12 ms |

Throughput measures a local SQLite batch ingest, not network throughput. The dashboard queries recent event rows and the recent 200 incident windows. Timings vary by machine and concurrent workload. See [raw benchmark](docs/benchmark.json) and [HTTP smoke test](docs/http-smoke.json): **10 actual loopback events, two decoy nodes, one correlated window, ten replay duplicates, persistent acknowledgement**.

12 automated tests; browser smoke: incident selection, acknowledgement, resolution and event explorer.

## Source layout

- `engine.py` — normalization, deduplication, persistence, scoring and triage
- `collector.py` — checkpointed OpenCanary JSONL ingestion
- `scripts/live_lab.py` — controlled local decoy simulation
- `app.py`, `web.py`, `static/` — operator workstation
- `examples/`, `tests/`, `scripts/benchmark.py` — lab data and validation

**Boundaries:** local-only research workstation. Scores are heuristic; sensor timestamps do not establish sensor health. Fixed windows are not adaptive sessions and source IP addresses are not attacker identities. Raw OpenCanary logs may contain credentials; do not publish them. Use isolated, authorized networks only.

## License

Original code is released under the [MIT License](LICENSE). Upstream tools are separate projects under their own licenses.
