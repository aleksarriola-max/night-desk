"""Compose the public comparison overview using the shared replay renderer."""

from decimal import Decimal
from statistics import median

from nightdesk.replay_site import write_replay_comparison
from scripts.review_components import hero, tile


def write_comparison_review(root, cases, study, *, festive):
    folds = study.get("folds", [])
    beats = [fold for fold in folds if fold["realized_scenario"] == "beat" and fold["observed_stock_return_pct"] is not None]
    fell = [Decimal(fold["observed_stock_return_pct"]) for fold in beats if Decimal(fold["observed_stock_return_pct"]) < 0]
    rose = [Decimal(fold["observed_stock_return_pct"]) for fold in beats if Decimal(fold["observed_stock_return_pct"]) > 0]
    other = [fold for fold in folds if fold["realized_scenario"] == "meet_or_miss"]
    other_fell = sum(Decimal(fold["observed_stock_return_pct"]) < 0 for fold in other
                     if fold["observed_stock_return_pct"] is not None)
    issuers = ", ".join(sorted({fold["ticker"] for fold in folds}))
    down_label = f"Median decline among them {median(fell):+.2f}%" if fell else "No declines"
    up_label = f"Largest next-close gain {max(rose):+.2f}%" if rose else "No gains"
    overview = (hero(f"{study['eligible_cases']} earnings events · {issuers}", "A beat is not <em>a rally.</em>",
                     "<p>Each dot shows the EPS surprise against a pre-release reference and the return by the next regular close.</p>")
                + '<div class="nd-grid nd-event-stats" data-filtered-summary>'
                + tile("Beat, then fell", f'{len(fell)} <small>of {len(beats)} beats</small>', down_label)
                + tile("Beat, then rose", f'{len(rose)} <small>of {len(beats)}</small>', up_label)
                + tile("Met or missed", f'{len(other)} <small>· {other_fell} fell</small>', "Eligible events")
                + '</div><p class="nd-muted" data-summary-scope>Full archived study</p>')
    write_replay_comparison([root / case["replay"] for case in cases], root / "compare.html",
                            review_overview=overview, festive=festive)
