"""Write the account-free public entry point shared by both Pages workflows."""
import argparse
from pathlib import Path

from nightdesk.review_theme import FAVICON


def write_entry(root):
    review = root / "review"
    if not (review / "review.html").is_file():
        raise ValueError("Pages root has no Tonight review")
    entry = "review/hero.html" if (review / "hero.html").is_file() else "review/review.html"
    (root / "index.html").write_text(
        f'<!doctype html><html lang="en"><meta charset="utf-8"><title>Night Desk</title>{FAVICON}'
        f'<meta http-equiv="refresh" content="0; url={entry}"><a href="{entry}">Open Night Desk</a></html>\n',
        encoding="utf-8", newline="\n",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    write_entry(parser.parse_args().root)
