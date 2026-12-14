"""Write the account-free public entry point shared by both Pages workflows."""
import argparse
from pathlib import Path

from nightdesk.review_theme import FAVICON


ENTRY_SCRIPT = """
<script>
(() => {
  const ticker = /^[A-Z][A-Z0-9.-]{0,11}$/;
  function read(scope, key) {
    try { return JSON.parse(window[scope].getItem(key) || 'null'); }
    catch { return null; }
  }
  const temporary = read('sessionStorage', 'night-desk.watchlist.v2');
  const saved = read('localStorage', 'night-desk.watchlist.v2');
  const watchlist = [temporary, saved].find(item => item?.version === 2 && Array.isArray(item.tickers));
  const tickers = watchlist?.tickers ?? read('localStorage', 'night-desk.watchlist.v1');
  const returning = Array.isArray(tickers) && tickers.some(value => typeof value === 'string' && ticker.test(value));
  const fallback = document.querySelector('[data-landing]').getAttribute('href');
  location.replace(returning ? 'review/review.html#your-desk' : fallback);
})();
</script>
"""


def write_entry(root):
    review = root / "review"
    if not (review / "review.html").is_file():
        raise ValueError("Pages root has no Tonight review")
    entry = "review/hero.html" if (review / "hero.html").is_file() else "review/review.html"
    (root / "index.html").write_text(
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Night Desk</title>{FAVICON}'
        f'<noscript><meta http-equiv="refresh" content="0; url={entry}"></noscript></head>'
        f'<body><a data-landing href="{entry}">Open Night Desk</a>{ENTRY_SCRIPT}</body></html>\n',
        encoding="utf-8", newline="\n",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    write_entry(parser.parse_args().root)
