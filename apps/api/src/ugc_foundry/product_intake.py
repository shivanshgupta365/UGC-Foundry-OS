import io
import ipaddress
import json
import mimetypes
import re
import socket
import uuid
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx

from .database import SessionLocal
from .models import Asset, ProductIntake
from .storage import LocalFileStorage

MAX_HTML_BYTES = 5 * 1024 * 1024
MAX_ASSET_BYTES = 20 * 1024 * 1024


class ProductPageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self.meta: dict[str, str] = {}
        self.images: list[str] = []
        self.styles: list[str] = []
        self.json_ld: list[dict[str, object]] = []
        self.text: list[str] = []
        self._in_title = False
        self._in_script_ld = False
        self._script_buffer: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            key = values.get("property") or values.get("name")
            content = values.get("content")
            if key and content:
                self.meta[key.lower()] = content.strip()
        elif tag == "img":
            source = values.get("src") or values.get("data-src")
            if source:
                self.images.append(source)
        elif tag == "style":
            self.styles.append("")
        elif tag == "script" and values.get("type", "").lower() == "application/ld+json":
            self._in_script_ld = True
            self._script_buffer = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "script" and self._in_script_ld:
            self._in_script_ld = False
            try:
                parsed = json.loads("".join(self._script_buffer))
                candidates = parsed if isinstance(parsed, list) else [parsed]
                self.json_ld.extend(item for item in candidates if isinstance(item, dict))
            except json.JSONDecodeError:
                pass

    def handle_data(self, data: str) -> None:
        value = " ".join(data.split())
        if not value:
            return
        if self._in_title:
            self.title += value
        elif self._in_script_ld:
            self._script_buffer.append(data)
        elif self.styles:
            self.styles[-1] += data
        elif len(value) >= 24:
            self.text.append(value)


def _assert_public_url(value: str) -> None:
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise RuntimeError("Product intake requires a public HTTP or HTTPS URL")
    addresses = socket.getaddrinfo(parsed.hostname, parsed.port or 443, type=socket.SOCK_STREAM)
    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        if not ip.is_global:
            raise RuntimeError("Product intake cannot access private or loopback addresses")


def _fetch(url: str, *, max_bytes: int, accept: str) -> httpx.Response:
    current_url = url
    with httpx.Client(
        timeout=25,
        follow_redirects=False,
        headers={"User-Agent": "UGCFoundryDesktop/1.0"},
    ) as client:
        for _hop in range(6):
            _assert_public_url(current_url)
            with client.stream("GET", current_url, headers={"Accept": accept}) as streamed:
                if streamed.is_redirect:
                    location = streamed.headers.get("location")
                    if not location:
                        raise RuntimeError("Remote redirect did not include a target URL")
                    current_url = urljoin(str(streamed.url), location)
                    _assert_public_url(current_url)
                    continue
                streamed.raise_for_status()
                declared_size = int(streamed.headers.get("content-length") or 0)
                if declared_size > max_bytes:
                    raise RuntimeError(
                        f"Remote response exceeds the {max_bytes // (1024 * 1024)} MB limit"
                    )
                body = bytearray()
                for chunk in streamed.iter_bytes():
                    body.extend(chunk)
                    if len(body) > max_bytes:
                        raise RuntimeError(
                            f"Remote response exceeds the {max_bytes // (1024 * 1024)} MB limit"
                        )
                return httpx.Response(
                    streamed.status_code,
                    headers=streamed.headers,
                    content=bytes(body),
                    request=httpx.Request("GET", str(streamed.url)),
                )
    raise RuntimeError("Remote URL exceeded the five-redirect safety limit")


def _product_json_ld(parser: ProductPageParser) -> dict[str, object]:
    queue = list(parser.json_ld)
    while queue:
        item = queue.pop(0)
        graph = item.get("@graph")
        if isinstance(graph, list):
            queue.extend(value for value in graph if isinstance(value, dict))
        kind = item.get("@type")
        kinds = kind if isinstance(kind, list) else [kind]
        if "Product" in kinds:
            return item
    return {}


def _extract_claims(text: list[str]) -> tuple[list[str], list[str]]:
    candidates = []
    risky = []
    risky_pattern = re.compile(
        r"\b(guarantee(?:d)?|cure[sd]?|clinically proven|best in the world|instant(?:ly)?|100%)\b",
        re.IGNORECASE,
    )
    for paragraph in text:
        if len(paragraph) > 280:
            continue
        if risky_pattern.search(paragraph):
            risky.append(paragraph)
        elif any(token in paragraph.lower() for token in ("helps", "designed", "made with", "includes", "supports")):
            candidates.append(paragraph)
    return list(dict.fromkeys(candidates))[:12], list(dict.fromkeys(risky))[:12]


def _download_assets(source_url: str, image_urls: list[str], intake: ProductIntake) -> list[str]:
    storage = LocalFileStorage()
    asset_ids: list[str] = []
    for raw in list(dict.fromkeys(image_urls))[:8]:
        image_url = urljoin(source_url, raw)
        try:
            response = _fetch(image_url, max_bytes=MAX_ASSET_BYTES, accept="image/*")
        except (RuntimeError, httpx.HTTPError, OSError):
            continue
        content_type = response.headers.get("content-type", "").split(";", 1)[0]
        if not content_type.startswith("image/"):
            continue
        suffix = Path(urlparse(str(response.url)).path).suffix.lower()
        if not suffix:
            suffix = mimetypes.guess_extension(content_type) or ".img"
        key, digest = storage.save(io.BytesIO(response.content), suffix=suffix[:8])
        with SessionLocal() as db:
            duplicate = db.query(Asset).filter(Asset.file_hash == digest).first()
            if duplicate:
                (storage.root / key).unlink(missing_ok=True)
                duplicate.reuse_count += 1
                asset = duplicate
            else:
                asset = Asset(
                    asset_type="IMAGE",
                    display_name=Path(urlparse(str(response.url)).path).name or f"product-{digest[:8]}{suffix}",
                    storage_key=key,
                    content_type=content_type,
                    file_hash=digest,
                    source="PRODUCT_URL",
                    license="Discovered from product URL; operator rights confirmation required",
                    provider="product-intake",
                    rights_status="REVIEW_REQUIRED",
                    rights_reference=str(response.url),
                    synthetic=False,
                    metadata_json={"product_intake_id": str(intake.id), "source_url": str(response.url)},
                    cost=0,
                )
                db.add(asset)
                db.flush()
            asset_ids.append(str(asset.id))
            db.commit()
    return asset_ids


def execute_product_intake(intake_id: uuid.UUID) -> None:
    with SessionLocal() as db:
        intake = db.get(ProductIntake, intake_id)
        if not intake or intake.status == "COMPLETED":
            return
        intake.status = "RUNNING"
        db.commit()
        try:
            response = _fetch(intake.source_url, max_bytes=MAX_HTML_BYTES, accept="text/html")
            parser = ProductPageParser()
            parser.feed(response.text)
            product = _product_json_ld(parser)
            product_images = product.get("image", [])
            if isinstance(product_images, str):
                product_images = [product_images]
            image_urls = [str(value) for value in product_images if isinstance(value, str)]
            image_urls.extend(parser.images)
            approved_claims, disallowed_claims = _extract_claims(parser.text)
            styles = "\n".join(parser.styles)
            colors = list(
                dict.fromkeys(match.upper() for match in re.findall(r"#[0-9a-fA-F]{6}\b", styles))
            )[:12]
            fonts = list(
                dict.fromkeys(
                    family.strip(" '\"")
                    for family in re.findall(r"font-family\s*:\s*([^;}]+)", styles, re.IGNORECASE)
                )
            )[:10]
            intake.extracted = {
                "canonical_url": str(response.url),
                "name": str(product.get("name") or parser.meta.get("og:title") or parser.title).strip(),
                "description": str(
                    product.get("description")
                    or parser.meta.get("og:description")
                    or parser.meta.get("description")
                    or ""
                ).strip(),
                "brand": product.get("brand"),
                "offers": product.get("offers"),
                "colors": colors,
                "fonts": fonts,
                "review_required": True,
            }
            intake.approved_claims = approved_claims
            intake.disallowed_claims = disallowed_claims
            db.commit()
            intake.discovered_asset_ids = _download_assets(str(response.url), image_urls, intake)
            intake.status = "AWAITING_CONFIRMATION"
            intake.last_error = None
            db.commit()
        except Exception as error:
            db.rollback()
            intake = db.get(ProductIntake, intake_id)
            if intake:
                intake.status = "FAILED"
                intake.last_error = str(error)[:4000]
                db.commit()
            raise
