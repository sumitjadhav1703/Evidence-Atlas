"""Choose bounded, relevant links within the origins approved by the seeds."""

import re
import warnings
from collections import Counter
from functools import lru_cache
from pathlib import PurePosixPath
from typing import Literal
from urllib.parse import unquote, unquote_plus

from tld import get_fld
from tld.exceptions import TldIOError
from tld.utils import MozillaTLDSourceParser
from yarl import URL

from .models import CapturedLink
from .netguard import guard_url

Scope = Literal["seeds-only", "same-origin", "same-domain"]
_TRACKING = frozenset({"dclid", "fbclid", "gclid", "msclkid", "mc_cid", "mc_eid"})
_UNSUITABLE_PATH = frozenset(
    {
        "account",
        "accounts",
        "cart",
        "checkout",
        "download",
        "downloads",
        "login",
        "logout",
        "oauth",
        "register",
        "sign-in",
        "sign-up",
        "signin",
        "signup",
    }
)
_UNSUITABLE_SUFFIX = frozenset(
    {
        ".7z",
        ".avi",
        ".bin",
        ".bz2",
        ".dmg",
        ".doc",
        ".docx",
        ".exe",
        ".gif",
        ".gz",
        ".iso",
        ".jpeg",
        ".jpg",
        ".mov",
        ".mp3",
        ".mp4",
        ".png",
        ".ppt",
        ".pptx",
        ".rar",
        ".svg",
        ".tar",
        ".webm",
        ".webp",
        ".xls",
        ".xlsx",
        ".xz",
        ".zip",
    }
)
_WORD = re.compile(r"[^\W_]+")
_STOP_WORDS = frozenset(
    {"a", "an", "and", "by", "for", "in", "of", "on", "or", "the", "to"}
)
MIN_RELEVANCE = 0.65


def canonical(url: URL) -> URL:
    url = url.with_fragment(None)
    if url.raw_path == "/":
        url = url.with_path("/", encoded=True, keep_query=True)
    host = url.raw_host
    if host and host.rstrip(".") and host.endswith("."):
        url = url.with_host(host.rstrip("."))
    query = url.raw_query_string
    if not query:
        return url.with_query(None)
    kept = []
    for field in query.split("&"):
        key = unquote_plus(field.partition("=")[0]).casefold()
        if not key.startswith("utm_") and key not in _TRACKING:
            kept.append(field)
    return (
        URL(f"{url.with_query(None)}?{'&'.join(kept)}", encoded=True)
        if kept
        else url.with_query(None)
    )


def target_url(value: str, *, allow_http: bool) -> URL:
    return canonical(guard_url(value, allow_http=allow_http))


class _OfflineSuffixParser(MozillaTLDSourceParser):
    uid = "evidence_atlas_offline"

    @classmethod
    def update_tld_names(cls, fail_silently: bool = False) -> bool:
        raise TldIOError("The bundled public suffix list is unavailable")

    @classmethod
    def get_tld_names(cls, *args, **kwargs):
        # tld 0.13.2 reads its bundled list with codecs.open, deprecated in Python 3.14.
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                message=r"codecs\.open\(\) is deprecated",
                category=DeprecationWarning,
            )
            return super().get_tld_names(*args, **kwargs)


@lru_cache(maxsize=4096)
def _registrable(host: str) -> str:
    # Only the bundled snapshot is eligible, including its private suffixes.
    if ":" in host:
        return host
    try:
        return get_fld(f"https://{host}", parser_class=_OfflineSuffixParser) or host
    except (OSError, ValueError):
        return host


def _domain(url: URL) -> str:
    host = url.raw_host or ""
    return _registrable(host.rstrip(".").lower())


class SeedScope:
    def __init__(self, urls: list[URL], mode: Scope) -> None:
        self.mode = mode
        self.origins = {origin_key(url) for url in urls}
        self.domains = {_domain(url) for url in urls}
        # An http seed on port 80 may upgrade to https on port 443 of its host.
        self.upgrades = {
            ("https", host, 443)
            for scheme, host, port in self.origins
            if scheme == "http" and port == 80
        }

    def admits(self, url: URL) -> bool:
        if self.mode == "same-domain":
            return _domain(url) in self.domains
        # Seeds-only and same-origin never widen to other hosts, even through
        # a redirect; both admit an http seed's own https upgrade.
        key = origin_key(url)
        return key in self.origins or key in self.upgrades

    def admits_followed(self, url: URL) -> bool:
        return self.admits(url) and not unsuitable_page(url)


def origin_key(url: URL) -> tuple[str, str, int | None]:
    return url.scheme, (url.raw_host or "").rstrip(".").lower(), url.port


def unsuitable_page(url: URL) -> bool:
    path = unquote(url.raw_path).casefold()
    segments = path.split("/")
    # A path without "." has no suffix, so PurePosixPath is built only when
    # the path could end in one.
    return bool(
        _UNSUITABLE_PATH.intersection(segments)
        or ("." in path and PurePosixPath(path).suffix in _UNSUITABLE_SUFFIX)
    )


def topic_terms(topic: str) -> frozenset[str]:
    return frozenset(_WORD.findall(topic.casefold())) - _STOP_WORDS


@lru_cache(maxsize=64)
def _title_words(title: str) -> frozenset[str]:
    # Every link on a page shares the referring title; split it once.
    return frozenset(_WORD.findall(title.casefold()))


def relevance(link: CapturedLink, url: URL, title: str, terms: frozenset[str]) -> float:
    if not terms:
        return 0.0  # no term can match, so the score below would stay 0.0
    anchor = Counter(_WORD.findall(link.text.casefold()))
    url_words = Counter(_WORD.findall(unquote(url.raw_path_qs).casefold()))
    title_words = _title_words(title)
    score = 0.0
    # Saturate term frequency so repetition does not dominate the frontier.
    # The referring title can reinforce evidence from the link itself.
    for term in sorted(terms.intersection(anchor.keys() | url_words.keys())):
        weight = 2 * anchor[term] + url_words[term]
        score += weight / (weight + 1.2) + 0.15 * (term in title_words)
    if score and link.in_main_content:
        score += 0.2
    return round(score, 6)
