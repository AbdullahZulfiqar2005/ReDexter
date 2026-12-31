"""Package or check the registered Phase 5 Colab follow-up."""
from scripts.phase3 import main

REVISION = "0110369b4ff57c0201f46e657e17514d648f16f6"
PROTOCOL = "benchmarks/phase5/protocol.json"


if __name__ == "__main__":
    main(REVISION, PROTOCOL, "phase5")
