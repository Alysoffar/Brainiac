import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARTIFACTS = ROOT / "shared_artifacts"
ARTIFACTS.mkdir(exist_ok=True)


def run_step(name: str, cmd: list[str], cwd: Path):
    print(f"\n=== [{name}] Running: {' '.join(cmd)} ===")
    result = subprocess.run(cmd, cwd=cwd)
    if result.returncode != 0:
        print(f"FAILED at step: {name}")
        sys.exit(result.returncode)


if __name__ == "__main__":
    # 1. Parser: UML + Ops JSON -> Unified IR
    run_step(
        "1. PARSER",
        [sys.executable, "main.py"],
        cwd=ROOT / "brainiac-parser",
    )

    # 2. Backend: Unified IR -> Agent Manifest (uses passthrough security seam)
    run_step(
        "2. BACKEND",
        [sys.executable, "-m", "src.cli.main"],
        cwd=ROOT / "brainiac-backend",
    )

    # 3. Agents: Agent Manifest -> Instantiated Agents / Snapshot
    run_step(
        "3. AGENTS",
        [sys.executable, "-m", "src.cli.main"],
        cwd=ROOT / "brainiac-agents",
    )

    print("\nALL CORE PIPELINE STEPS PASSED.")
