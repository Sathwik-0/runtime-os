# RuntimeOS CLI

Command-line interface for dispatching tasks and checking status.

## Install

```bash
pip install -e .
# or
python cli/rtos.py --help
```

## Commands

```bash
# Dispatch a task
rtos dispatch --project my-project --task "Build a FastAPI auth service" --tier T2

# Check session status
rtos status --project my-project --limit 5

# View cost summary
rtos costs --project my-project --days 7

# Check tool reliability
rtos tools --project my-project

# Run smoke test
rtos smoke-test
```
