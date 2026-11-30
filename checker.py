"""Validate and score URL text without contacting the destination."""

import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import SplitResult, unquote, urlsplit

import idna


MAX_URL_LENGTH = 2048
RISKY_TLDS = {"tk", "ml", "ga", "cf", "gq", "xyz", "top", "click", "zip", "work"}
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "cutt.ly"}
SCAM_WORDS = (
    "free", "recharge", "prize", "winner", "claim", "verify", "login",
    "update", "secure", "kyc", "otp", "internship", "offer",
)
BRANDS = {
    "paypal": ("paypal.com",),
    "google": ("google.com",),
    "amazon": ("amazon.com", "amazon.in"),
    "paytm": ("paytm.com",),
    "phonepe": ("phonepe.com",),
    "sbi": ("sbi.co.in",),
    "hdfc": ("hdfcbank.com",),
    "icici": ("icicibank.com",),
    "instagram": ("instagram.com",),
    "whatsapp": ("whatsapp.com",),
    "microsoft": ("microsoft.com",),
}

_SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*://", re.IGNORECASE | re.ASCII)
_IPV6_AUTHORITY = re.compile(r"\[[0-9a-fA-F:.]+\](?::[0-9]+)?")
_DOMAIN_AUTHORITY = re.compile(r"[^:\[\]]+(?::[0-9]+)?")
_NUMERIC_LABEL = re.compile(r"(?:[0-9]+|0x[0-9a-f]+)")


class InvalidURL(ValueError):
    """The input cannot be interpreted as an HTTP(S) URL."""


@dataclass(frozen=True)
class ScanResult:
    url: str
    score: int
    verdict: str
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class _ParsedURL:
    url: str
    parts: SplitResult
    host: str
    origin: str
    is_ip: bool
    is_international: bool
    explicit_scheme: bool


def _parse_url(raw_url: str) -> _ParsedURL:
    # Permit spaces around pasted text, but reject hidden control characters
    # before urlsplit can silently remove them.
    if any(ord(char) < 32 or ord(char) == 127 for char in raw_url):
        raise InvalidURL("Remove line breaks or control characters from the URL.")
    url = raw_url.strip()
    if not url:
        raise InvalidURL("Enter a URL to scan.")
    if len(url) > MAX_URL_LENGTH:
        raise InvalidURL(f"Enter a URL with at most {MAX_URL_LENGTH:,} characters.")
    if "\\" in url or any(char.isspace() for char in url):
        raise InvalidURL("Remove spaces and backslashes from the URL.")

    explicit_scheme = _SCHEME.match(url) is not None
    try:
        parts = urlsplit(url if explicit_scheme else f"https://{url}")
        if parts.scheme not in {"http", "https"}:
            raise InvalidURL("Enter an HTTP or HTTPS URL.")
        authority = parts.netloc.rsplit("@", 1)[-1]
        authority_pattern = _IPV6_AUTHORITY if authority.startswith("[") else _DOMAIN_AUTHORITY
        if not authority_pattern.fullmatch(authority) or not parts.hostname:
            raise InvalidURL("Enter a valid HTTP or HTTPS hostname.")
        port = parts.port
        if port == 0:
            raise InvalidURL("Enter a port between 1 and 65535.")
    except InvalidURL:
        raise
    except ValueError as error:
        raise InvalidURL("Enter a valid hostname and port.") from error

    raw_host = parts.hostname
    is_international = False
    try:
        address = ipaddress.ip_address(raw_host.removesuffix("."))
    except ValueError:
        try:
            host = idna.encode(raw_host, uts46=True).decode("ascii").removesuffix(".")
        except idna.IDNAError as error:
            raise InvalidURL("Enter a valid hostname.") from error
        labels = host.split(".")
        # Browsers may interpret decimal or hexadecimal host labels as IPs.
        # Highlight these forms without opening them or relying on DNS.
        is_ip = all(_NUMERIC_LABEL.fullmatch(label) for label in labels)
        is_international = not raw_host.isascii() or any(label.startswith("xn--") for label in labels)
        display_host = host
    else:
        host = address.compressed
        is_ip = True
        display_host = f"[{host}]" if address.version == 6 else host

    origin = f"{parts.scheme}://{display_host}"
    if port is not None:
        origin += f":{port}"
    return _ParsedURL(url, parts, host, origin, is_ip, is_international, explicit_scheme)


def redact_url(raw_url: str) -> str:
    """Return the origin alone for storage and display."""
    return _parse_url(raw_url).origin


def _brand_match(brand: str, host: str) -> bool:
    if len(brand) < 4:
        return brand in re.split(r"[.-]", host)
    return brand in host


def scan_url(raw_url: str) -> ScanResult:
    parsed = _parse_url(raw_url)
    parts = parsed.parts
    host = parsed.host
    indicators: list[tuple[int, str]] = []

    if parsed.is_ip:
        indicators.append((30, "Uses an IP address or numeric host instead of a domain name."))
    if parts.username is not None:
        indicators.append((30, "Contains user information before the hostname, which can obscure the destination."))
    if parsed.is_international:
        indicators.append((25, "Uses an internationalized hostname. Check for characters that resemble a familiar domain."))
    for brand, official_domains in BRANDS.items():
        if _brand_match(brand, host) and not any(
            host == domain or host.endswith(f".{domain}") for domain in official_domains
        ):
            indicators.append((35, f"The hostname contains “{brand}” outside its recognized domains."))
            break
    _, separator, suffix = host.rpartition(".")
    if separator and suffix in RISKY_TLDS:
        indicators.append((15, "Uses a domain ending associated with a higher risk of abuse."))
    if host in SHORTENERS:
        indicators.append((15, "Uses a link shortener that hides the final destination."))
    if not parsed.is_ip and host.count(".") >= 4:
        indicators.append((15, "Has an unusually long chain of subdomains."))
    if sum(label.removeprefix("xn--").count("-") for label in host.split(".")) >= 3:
        indicators.append((10, "The hostname contains several hyphens."))
    if len(parsed.url) > 75:
        indicators.append((10, "The URL is unusually long."))
    if parsed.explicit_scheme and parts.scheme == "http":
        indicators.append((10, "Uses HTTP, which sends traffic without HTTPS encryption."))

    text_to_check = " ".join((host, parts.path, parts.query, parts.fragment))
    tokens = set(re.findall(r"[a-z0-9]+", unquote(text_to_check).lower()))
    hits = [word for word in SCAM_WORDS if word in tokens]
    if hits:
        indicators.append((min(10 * len(hits), 30), f"Contains words often used in lures: {', '.join(hits)}."))

    score = min(sum(points for points, _ in indicators), 100)
    verdict = "dangerous" if score >= 60 else "suspicious" if score >= 30 else "safe"
    reasons = tuple(reason for _, reason in indicators) or ("No risk indicators matched the scanner rules.",)
    return ScanResult(parsed.origin, score, verdict, reasons)


def check_url(raw_url: str) -> tuple[int, str, list[str]]:
    """Return the original public score, verdict, and reasons tuple."""
    result = scan_url(raw_url)
    return result.score, result.verdict, list(result.reasons)
