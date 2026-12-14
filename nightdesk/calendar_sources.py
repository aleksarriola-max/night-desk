"""Issuer indexes shared by calendar discovery and public rendering."""
from urllib.parse import urlsplit


DISCOVERY_INDEXES = {
    "ACN": "https://newsroom.accenture.com/news",
    "MU": "https://investors.micron.com/news/default.aspx",
    "NKE": "https://investors.nikeinc.com/Investors/default.aspx",
    "ORCL": "https://investor.oracle.com/investor-news/",
}
ISSUER_HOSTS = {ticker: urlsplit(index).netloc for ticker, index in DISCOVERY_INDEXES.items()}
