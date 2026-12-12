from datetime import datetime
from pathlib import Path

import pytest

from nightdesk.scenario_capture import encode, prepare


def test_capture_uses_only_sources_available_at_the_actual_cutoff():
    now = datetime.fromisoformat("2026-02-25T15:59:30-05:00")
    examples = Path(__file__).resolve().parents[1] / "examples"
    target = {
        "ticker": "NVDA", "quarter": "Q4 FY2026", "benchmark": "Nasdaq Composite",
        "scheduled_release": {"at": "2026-02-25T16:20:00-05:00", "url": "https://example.org/calendar"},
        "study_cohort": {
            "eps_basis": "issuer-adjusted-diluted",
            "eps_adjustment_policy": "excludes-stock-based-compensation",
            "estimate_method": "newsquawk-reported-consensus",
            "market_window": "regular-close-to-next-regular-close",
            "price_basis": "regular-close-split-adjusted",
        },
        "eps_reference": {"available": "2026-02-25T20:57:00Z", "value": "1.54",
                          "unit": "USD/share", "basis": "issuer-adjusted-diluted",
                          "url": "https://example.org/estimate", "locator": "Adjusted EPS consensus"},
        "adjusted_eps_result": "1.62",
    }
    history = [examples / "nvda-fy26q3.json", examples / "nvda-fy27q3.json"]
    packet = prepare(encode(target), history, now)
    scenario = packet["scenario"]
    assert scenario["cutoff"] == now.isoformat()
    assert scenario["scenarios"]["beat"]["n"] == 1
    assert b"adjusted_eps_result" not in encode(packet)
    with pytest.raises(ValueError, match="already started"):
        prepare(encode(target), [], datetime.fromisoformat("2026-02-25T16:20:00-05:00"))
    target["eps_reference"]["available"] = "2026-02-25T21:00:00Z"
    with pytest.raises(ValueError, match="not yet available"):
        prepare(encode(target), [], now)
