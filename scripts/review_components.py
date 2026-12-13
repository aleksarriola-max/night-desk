"""Shared presentation components for the account-free review."""

from html import escape


def card(label, title, body):
    return f'<article class="nd-card"><div class="nd-label">{label}</div><h2>{title}</h2>{body}</article>'


def tile(label, value, details):
    return (f'<div class="nd-card"><div class="nd-label">{label}</div><strong class="nd-value">{value}</strong>'
            f'<small>{details}</small></div>')


def hero(label, title, following=""):
    return f'<header class="nd-hero"><div><div class="nd-label">{label}</div><h1>{title}</h1></div>{following}</header>'


def range_track(low, high, marker, label):
    start, end = min(low, marker), max(high, marker)
    span = end - start
    if span <= 0:
        return ""
    percent = lambda value: 6 + 88 * float((value - start) / span)
    left, right, dot = percent(low), percent(high), percent(marker)
    return (f'<span class="nd-range" role="img" aria-label="{escape(label)}"><i style="left:{left:.1f}%;'
            f'width:{right-left:.1f}%"></i><b style="left:{dot:.1f}%"></b></span>')
