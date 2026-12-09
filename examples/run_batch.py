"""CLI wrapper around fluent-mcp's batch engine (same code path as mcp__fluent__batch).

Usage: python run_batch.py <journal> [processors] [timeout_s]
Prints the result JSON; full transcript lives under fluent-mcp/.fluent-mcp/logs/.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # repo root (fluent_mcp package lives here)
sys.path.insert(0, str(ROOT))

from fluent_mcp.batch import run_batch  # noqa: E402

if __name__ == "__main__":
    journal = sys.argv[1]
    processors = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    timeout_s = int(sys.argv[3]) if len(sys.argv) > 3 else 3600
    result = run_batch(journal=journal, processors=processors, timeout_s=timeout_s)
    print(json.dumps(result, indent=2, ensure_ascii=False))
