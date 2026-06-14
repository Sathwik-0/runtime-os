# Orchestration Example

Demonstrates RuntimeOS multi-step workflow orchestration with state machine visibility.

## What it shows
- Full 11-step state machine execution
- Per-state timing in `orchestration_state_log`
- Escalation routing
- Session telemetry aggregation
- Reconciliation notes after validation

## Run it

```bash
cd examples/orchestration-example
python dispatch.py
# Then watch:
python watch.py
```
