"""Run the packaged Micron market-capture workflow from a source checkout."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nightdesk.market_capture import main


if __name__ == "__main__":
    main()
