import base64
import hashlib
import re
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy import func, select

from .config import get_settings
from .database import SessionLocal
from .models import (
    AnalyticsSnapshot,
    ContentMetric,
    ExperimentVariant,
    GenerationSnapshot,
    OAuthSession,
    Publication,
    PublicMediaGrant,
    PublishReceipt,
    QualityCheck,
    RenderArtifact,
    RenderJob,
    SocialAccount,
)
from .secrets import SecretStore

settings = get_settings()
secret_store = SecretStore()


class PublishingError(RuntimeError):
    pass


class UploadSessionExpired(PublishingError):
    pass


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def tiktok_chunk_plan(size: int) -> tuple[int, list[int]]:
    if size <= 0:
        raise PublishingError("TikTok media file is empty")
    maximum_chunk = 64 * 1024 * 1024
    if size <= maximum_chunk:
        return size, [size]
    chunk_size = maximum_chunk
    chunk_count = max(1, size // chunk_size)
    chunks = [chunk_size] * max(0, chunk_count - 1)
    chunks.append(size - sum(chunks))
    if len(chunks) > 1_000 or chunks[-1] > 128 * 1024 * 1024:
        raise PublishingError("TikTok media exceeds supported chunk limits")
    return chunk_size, chunks


def _secret_key(reference: str | None) -> str | None:
    if not reference:
        return None
    return reference.rsplit("/", 1)[-1]


def _get_secret(reference: str | None) -> str | None:
    key = _secret_key(reference)
    return secret_store.get(key) if key else None


def _artifact_path(publication: Publication, db: Any) -> tuple[RenderArtifact, Path]:
    artifact = db.get(RenderArtifact, publication.render_artifact_id) if publication.render_artifact_id else None
    if not artifact:
        job = db.scalar(
            select(RenderJob)
            .where(RenderJob.project_id == publication.project_id, RenderJob.status == "COMPLETED")
            .order_by(RenderJob.created_at.desc())
        )
        artifact = db.scalar(
            select(RenderArtifact).where(
                RenderArtifact.render_job_id == job.id,
                RenderArtifact.artifact_type == "VIDEO",
            )
        ) if job else None
        if artifact:
            publication.render_artifact_id = artifact.id
    if not artifact:
        raise PublishingError("A completed video artifact is required")
    path = settings.render_root / artifact.storage_key
    if not path.is_file():
        raise PublishingError("The approved render artifact is missing")
    return artifact, path


def _require_quality(publication: Publication, db: Any) -> None:
    quality = db.scalar(
        select(QualityCheck)
        .where(QualityCheck.project_id == publication.project_id)
        .order_by(QualityCheck.created_at.desc())
    )
    if not quality or quality.status != "PASS":
        raise PublishingError("The latest production quality gate must PASS before publishing")
    if publication.mode != "EXPORT_ONLY" and not publication.consent_snapshot.get("approved"):
        raise PublishingError("Explicit operator approval is required before publishing")


def _account_token(account: SocialAccount) -> str:
    token = _get_secret(account.token_reference)
    if not token:
        raise PublishingError(f"{account.platform} access token is unavailable")
    return token


def _refresh_account(account: SocialAccount, db: Any) -> str:
    if not account.token_expires_at or _as_utc(account.token_expires_at) > datetime.now(timezone.utc) + timedelta(minutes=5):
        return _account_token(account)
    refresh = _get_secret(account.refresh_token_reference)
    if not refresh:
        account.status = "REAUTH_REQUIRED"
        db.commit()
        raise PublishingError(f"{account.platform} account requires reconnection")
    if account.platform == "tiktok":
        response = httpx.post(
            "https://open.tiktokapis.com/v2/oauth/token/",
            data={
                "client_key": settings.tiktok_client_key,
                "client_secret": settings.tiktok_client_secret,
                "grant_type": "refresh_token",
                "refresh_token": refresh,
            },
            timeout=30,
        )
    elif account.platform == "youtube":
        response = httpx.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "grant_type": "refresh_token",
                "refresh_token": refresh,
            },
            timeout=30,
        )
    else:
        account.status = "REAUTH_REQUIRED"
        db.commit()
        raise PublishingError("Meta account refresh requires reconnection")
    response.raise_for_status()
    payload = response.json()
    key = _secret_key(account.token_reference) or f"social:{account.platform}:{account.id}:access"
    account.token_reference = secret_store.set(key, payload["access_token"])
    if payload.get("refresh_token"):
        refresh_key = _secret_key(account.refresh_token_reference) or f"social:{account.platform}:{account.id}:refresh"
        account.refresh_token_reference = secret_store.set(refresh_key, payload["refresh_token"])
    account.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(payload.get("expires_in", 3600)))
    account.status = "CONNECTED"
    db.commit()
    return payload["access_token"]


def _tiktok_publish(publication: Publication, account: SocialAccount, path: Path, db: Any) -> dict[str, Any]:
    token = _refresh_account(account, db)
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"}
    creator = httpx.post(
        "https://open.tiktokapis.com/v2/post/publish/creator_info/query/",
        headers=headers,
        json={},
        timeout=30,
    )
    creator.raise_for_status()
    creator_payload = creator.json()
    account.capabilities = {
        **(account.capabilities or {}),
        "creator_info": creator_payload.get("data") or {},
        "last_creator_info_at": datetime.now(timezone.utc).isoformat(),
    }
    day_ago = datetime.now(timezone.utc) - timedelta(days=1)
    recent_posts = db.scalar(
        select(func.count())
        .select_from(PublishReceipt)
        .join(Publication, PublishReceipt.publication_id == Publication.id)
        .where(PublishReceipt.status.in_(["ACCEPTED", "PUBLISHED"]), PublishReceipt.created_at >= day_ago)
        .where(Publication.social_account_id == account.id)
    ) or 0
    daily_limit = int(account.capabilities.get("max_daily_posts", 15))
    if recent_posts >= daily_limit:
        raise PublishingError(f"TikTok daily publishing limit reached ({daily_limit})")
    size = path.stat().st_size
    chunk_size, chunk_lengths = tiktok_chunk_plan(size)
    total_chunks = len(chunk_lengths)
    metadata = publication.metadata_json or {}
    audited = bool(account.capabilities.get("direct_post_audited"))
    privacy = metadata.get("privacy_level", "PUBLIC_TO_EVERYONE" if audited else "SELF_ONLY")
    allowed_privacy = (creator_payload.get("data") or {}).get("privacy_level_options") or []
    if allowed_privacy and privacy not in allowed_privacy:
        raise PublishingError(f"TikTok account does not allow privacy level {privacy}")
    source_info = {
        "source": "FILE_UPLOAD",
        "video_size": size,
        "chunk_size": chunk_size,
        "total_chunk_count": total_chunks,
    }
    if publication.mode == "DRAFT":
        endpoint = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
        body = {"source_info": source_info}
    else:
        endpoint = "https://open.tiktokapis.com/v2/post/publish/video/init/"
        body = {
            "post_info": {
                "title": str(metadata.get("caption", ""))[:2200],
                "privacy_level": privacy,
                "disable_duet": bool(metadata.get("disable_duet", False)),
                "disable_comment": bool(metadata.get("disable_comment", False)),
                "disable_stitch": bool(metadata.get("disable_stitch", False)),
                "video_cover_timestamp_ms": int(metadata.get("cover_timestamp_ms", 1000)),
                "brand_content_toggle": bool(metadata.get("brand_content", False)),
                "brand_organic_toggle": bool(metadata.get("brand_organic", False)),
            },
            "source_info": source_info,
        }
    init = httpx.post(endpoint, headers=headers, json=body, timeout=30)
    init.raise_for_status()
    init_payload = init.json()
    data = init_payload.get("data") or {}
    upload_url = data.get("upload_url")
    publish_id = data.get("publish_id")
    if not upload_url or not publish_id:
        raise PublishingError(f"TikTok did not return an upload URL: {init_payload}")
    with path.open("rb") as source:
        start = 0
        for expected_length in chunk_lengths:
            chunk = source.read(expected_length)
            if len(chunk) != expected_length:
                raise PublishingError("TikTok source file changed during chunked upload")
            end = start + len(chunk) - 1
            upload = httpx.put(
                upload_url,
                headers={
                    "Content-Type": "video/mp4",
                    "Content-Length": str(len(chunk)),
                    "Content-Range": f"bytes {start}-{end}/{size}",
                },
                content=chunk,
                timeout=180,
            )
            upload.raise_for_status()
            start = end + 1
    return {"publish_id": publish_id, "creator_info": creator_payload, "privacy_level": privacy}


def _youtube_publish(publication: Publication, account: SocialAccount, path: Path, db: Any) -> dict[str, Any]:
    token = _refresh_account(account, db)
    metadata = publication.metadata_json or {}
    requested_privacy = str(metadata.get("privacy_status", "private"))
    if not account.capabilities.get("api_project_verified", False):
        requested_privacy = "private"
    status: dict[str, Any] = {
        "privacyStatus": requested_privacy,
        "selfDeclaredMadeForKids": bool(metadata.get("made_for_kids", False)),
        "containsSyntheticMedia": bool(metadata.get("contains_synthetic_media", True)),
    }
    if publication.scheduled_for:
        status["privacyStatus"] = "private"
        status["publishAt"] = _as_utc(publication.scheduled_for).isoformat()
    body = {
        "snippet": {
            "title": str(metadata.get("title", "UGC Foundry Short"))[:100],
            "description": str(metadata.get("description", ""))[:5000],
            "tags": metadata.get("tags", []),
            "categoryId": str(metadata.get("category_id", "22")),
        },
        "status": status,
    }
    session_reference = metadata.get("youtube_upload_session_reference")
    upload_url = _get_secret(str(session_reference)) if session_reference else None
    session_key = f"social:youtube:upload:{publication.id}"
    if not upload_url:
        init = httpx.post(
            "https://www.googleapis.com/upload/youtube/v3/videos",
            params={"uploadType": "resumable", "part": "snippet,status"},
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Type": "video/mp4",
                "X-Upload-Content-Length": str(path.stat().st_size),
            },
            json=body,
            timeout=30,
        )
        init.raise_for_status()
        upload_url = init.headers.get("Location")
        if not upload_url:
            raise PublishingError("YouTube did not return a resumable upload URL")
        publication.metadata_json = {
            **metadata,
            "youtube_upload_session_reference": secret_store.set(session_key, upload_url),
        }
        db.commit()
    try:
        payload = _youtube_resumable_upload(upload_url, path, token)
    except UploadSessionExpired:
        secret_store.delete(session_key)
        publication.metadata_json = {
            key: value
            for key, value in (publication.metadata_json or {}).items()
            if key != "youtube_upload_session_reference"
        }
        db.commit()
        raise
    secret_store.delete(session_key)
    publication.metadata_json = {
        key: value
        for key, value in (publication.metadata_json or {}).items()
        if key != "youtube_upload_session_reference"
    }
    db.commit()
    video_id = payload.get("id")
    if video_id:
        thumbnail = db.scalar(
            select(RenderArtifact)
            .join(RenderJob, RenderArtifact.render_job_id == RenderJob.id)
            .where(
                RenderJob.project_id == publication.project_id,
                RenderArtifact.artifact_type == "THUMBNAIL",
            )
            .order_by(RenderArtifact.created_at.desc())
        )
        thumbnail_path = settings.render_root / thumbnail.storage_key if thumbnail else None
        if thumbnail_path and thumbnail_path.is_file():
            thumbnail_upload = httpx.post(
                "https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
                params={"videoId": video_id, "uploadType": "media"},
                headers={"Authorization": f"Bearer {token}", "Content-Type": thumbnail.content_type},
                content=thumbnail_path.read_bytes(),
                timeout=120,
            )
            if not thumbnail_upload.is_success:
                publication.metadata_json = {
                    **(publication.metadata_json or {}),
                    "thumbnail_warning": f"YouTube thumbnail upload returned {thumbnail_upload.status_code}",
                }
                db.commit()
    return payload


def _youtube_resumable_upload(
    upload_url: str,
    path: Path,
    token: str,
    *,
    chunk_size: int = 8 * 1024 * 1024,
) -> dict[str, Any]:
    total = path.stat().st_size
    if total <= 0:
        raise PublishingError("YouTube media file is empty")
    aligned_chunk = max(256 * 1024, chunk_size - (chunk_size % (256 * 1024)))
    offset = 0
    with path.open("rb") as media:
        while offset < total:
            media.seek(offset)
            chunk = media.read(min(aligned_chunk, total - offset))
            end = offset + len(chunk) - 1
            response = httpx.put(
                upload_url,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "video/mp4",
                    "Content-Length": str(len(chunk)),
                    "Content-Range": f"bytes {offset}-{end}/{total}",
                },
                content=chunk,
                timeout=300,
            )
            if response.status_code in {200, 201}:
                return response.json()
            if response.status_code == 404:
                raise UploadSessionExpired("YouTube resumable upload session expired")
            if response.status_code == 308:
                uploaded_range = response.headers.get("Range", "")
                match = re.search(r"bytes=0-(\d+)", uploaded_range)
                offset = int(match.group(1)) + 1 if match else end + 1
                continue
            if 500 <= response.status_code < 600:
                probe = httpx.put(
                    upload_url,
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Length": "0",
                        "Content-Range": f"bytes */{total}",
                    },
                    timeout=30,
                )
                if probe.status_code in {200, 201}:
                    return probe.json()
                if probe.status_code == 404:
                    raise UploadSessionExpired("YouTube resumable upload session expired")
                if probe.status_code == 308:
                    uploaded_range = probe.headers.get("Range", "")
                    match = re.search(r"bytes=0-(\d+)", uploaded_range)
                    offset = int(match.group(1)) + 1 if match else 0
                    continue
            response.raise_for_status()
    raise PublishingError("YouTube upload ended without a video resource")


def create_public_media_grant(db: Any, publication: Publication) -> tuple[PublicMediaGrant, str]:
    token = secrets.token_urlsafe(32)
    grant = PublicMediaGrant(
        publication_id=publication.id,
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
        status="ACTIVE",
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
    )
    db.add(grant)
    db.commit()
    return grant, token


def _wait_for_public_media(media_url: str, *, timeout_seconds: int = 45) -> None:
    deadline = time.monotonic() + timeout_seconds
    last_error = "temporary tunnel did not become reachable"
    while time.monotonic() < deadline:
        try:
            response = httpx.get(
                media_url,
                headers={"Range": "bytes=0-0", "User-Agent": "UGCFoundryTunnelProbe/1.0"},
                timeout=8,
            )
            if response.status_code in {200, 206}:
                return
            last_error = f"temporary media route returned HTTP {response.status_code}"
        except httpx.HTTPError as error:
            last_error = str(error)
        time.sleep(1)
    raise PublishingError(f"Instagram media tunnel unavailable: {last_error}")


def _instagram_publish(publication: Publication, account: SocialAccount, path: Path, db: Any) -> dict[str, Any]:
    if not settings.public_media_base_url:
        publication.mode = "EXPORT_ONLY"
        publication.status = "EXPORTED"
        publication.last_error = "Instagram requires PUBLIC_MEDIA_BASE_URL; fell back to export-only"
        db.commit()
        return {"fallback": "EXPORT_ONLY"}
    if not account.capabilities.get("professional_account", False):
        raise PublishingError("Instagram publishing requires a Professional account")
    token = _refresh_account(account, db)
    grant, raw_token = create_public_media_grant(db, publication)
    media_url = f"{settings.public_media_base_url.rstrip('/')}/api/public-media/{grant.id}?token={raw_token}"
    try:
        _wait_for_public_media(media_url)
    except PublishingError:
        grant.status = "CLOSED"
        publication.mode = "EXPORT_ONLY"
        publication.status = "EXPORTED"
        publication.last_error = "Instagram tunnel unavailable; fell back to export-only"
        db.commit()
        return {"fallback": "EXPORT_ONLY"}
    metadata = publication.metadata_json or {}
    init = httpx.post(
        f"https://graph.instagram.com/v23.0/{account.external_account_id}/media",
        data={
            "media_type": "REELS",
            "video_url": media_url,
            "caption": str(metadata.get("caption", ""))[:2200],
            "share_to_feed": str(bool(metadata.get("share_to_feed", True))).lower(),
            "access_token": token,
        },
        timeout=30,
    )
    init.raise_for_status()
    container_id = init.json().get("id")
    if not container_id:
        raise PublishingError("Instagram did not return a container id")
    return {"container_id": container_id, "media_url": media_url, "grant_id": str(grant.id)}


def execute_publication(publication_id: uuid.UUID) -> None:
    with SessionLocal() as db:
        publication = db.get(Publication, publication_id)
        if not publication or publication.status in {"PUBLISHED", "EXPORTED", "CANCELLED"}:
            return
        try:
            _require_quality(publication, db)
            if publication.mode == "EXPORT_ONLY":
                publication.status = "EXPORTED"
                db.commit()
                return
            account = db.get(SocialAccount, publication.social_account_id) if publication.social_account_id else None
            if not account or account.status not in {"CONNECTED", "TOKEN_REFRESH_REQUIRED"}:
                raise PublishingError("A connected social account is required")
            artifact, path = _artifact_path(publication, db)
            attempt_number = int(
                db.scalar(select(func.count()).select_from(PublishReceipt).where(PublishReceipt.publication_id == publication.id)) or 0
            ) + 1
            receipt = PublishReceipt(
                publication_id=publication.id,
                attempt_number=attempt_number,
                status="STARTED",
                request_snapshot={"platform": publication.platform, "mode": publication.mode, "artifact_id": str(artifact.id)},
                response_snapshot={},
            )
            db.add(receipt)
            publication.status = "UPLOADING"
            db.commit()
            if publication.platform == "tiktok":
                response = _tiktok_publish(publication, account, path, db)
                external_id = response.get("publish_id")
            elif publication.platform in {"youtube", "youtube_shorts"}:
                response = _youtube_publish(publication, account, path, db)
                external_id = response.get("id")
            elif publication.platform in {"instagram", "reels"}:
                response = _instagram_publish(publication, account, path, db)
                external_id = response.get("container_id")
            else:
                raise PublishingError(f"Unsupported publishing platform: {publication.platform}")
            db.refresh(publication)
            receipt.response_snapshot = response
            receipt.provider_reference = str(external_id) if external_id else None
            receipt.status = "ACCEPTED" if external_id else "EXPORTED"
            receipt.processed_at = datetime.now(timezone.utc)
            publication.external_post_id = str(external_id) if external_id else None
            publication.status = "PROCESSING" if external_id else publication.status
            db.commit()
        except Exception as error:
            db.rollback()
            publication = db.get(Publication, publication_id)
            if publication:
                publication.status = "FAILED"
                publication.last_error = str(error)[:4000]
                receipt = db.scalar(
                    select(PublishReceipt)
                    .where(PublishReceipt.publication_id == publication.id)
                    .order_by(PublishReceipt.attempt_number.desc())
                )
                if receipt and receipt.status == "STARTED":
                    receipt.status = "FAILED"
                    receipt.response_snapshot = {"error": str(error)[:4000]}
                    receipt.processed_at = datetime.now(timezone.utc)
                db.commit()
            raise


def sync_publication_analytics(publication_id: uuid.UUID) -> None:
    with SessionLocal() as db:
        publication = db.get(Publication, publication_id)
        if not publication or not publication.social_account_id or not publication.external_post_id:
            return
        account = db.get(SocialAccount, publication.social_account_id)
        if not account:
            return
        token = _refresh_account(account, db)
        raw: dict[str, Any]
        if publication.platform in {"instagram", "reels"}:
            response = httpx.get(
                f"https://graph.instagram.com/v23.0/{publication.external_post_id}/insights",
                params={"metric": "views,reach,likes,comments,shares,saved,total_interactions,ig_reels_video_view_total_time,ig_reels_avg_watch_time", "access_token": token},
                timeout=30,
            )
            response.raise_for_status()
            raw = response.json()
        elif publication.platform in {"youtube", "youtube_shorts"}:
            response = httpx.get(
                "https://www.googleapis.com/youtube/v3/videos",
                params={"part": "statistics", "id": publication.external_post_id},
                headers={"Authorization": f"Bearer {token}"},
                timeout=30,
            )
            response.raise_for_status()
            raw = response.json()
        else:
            # TikTok analytics access depends on the approved Research API/product scopes.
            raw = {"status": "METRICS_SCOPE_REQUIRED", "platform": "tiktok"}
        normalized = normalize_metrics(publication.platform, raw)
        generation = db.scalar(
            select(GenerationSnapshot)
            .where(GenerationSnapshot.project_id == publication.project_id)
            .order_by(GenerationSnapshot.created_at.desc())
        )
        snapshot = AnalyticsSnapshot(
            publication_id=publication.id,
            generation_snapshot_id=generation.id if generation else None,
            platform=publication.platform,
            raw_metrics=raw,
            normalized_metrics=normalized,
        )
        db.add(snapshot)
        db.add(ContentMetric(project_id=publication.project_id, platform=publication.platform, values=normalized))
        db.commit()
        variant = db.scalar(
            select(ExperimentVariant).where(ExperimentVariant.project_id == publication.project_id)
        )
        if variant:
            from .durable_jobs import dispatch_job, enqueue_job

            job = enqueue_job(
                db,
                job_type="ANALYZE_EXPERIMENT",
                payload={
                    "experiment_id": str(variant.experiment_id),
                    "min_views": 1000,
                    "min_observation_hours": 24,
                },
                idempotency_key=f"analyze:{variant.experiment_id}:{datetime.now(timezone.utc).date().isoformat()}",
                queue="analytics",
            )
            db.commit()
            dispatch_job(db, job)


def poll_publication_status(publication_id: uuid.UUID) -> dict[str, Any]:
    with SessionLocal() as db:
        publication = db.get(Publication, publication_id)
        if not publication or not publication.social_account_id or not publication.external_post_id:
            raise PublishingError("Publication has no platform processing reference")
        account = db.get(SocialAccount, publication.social_account_id)
        if not account:
            raise PublishingError("Publication social account is missing")
        token = _refresh_account(account, db)
        if publication.platform == "tiktok":
            response = httpx.post(
                "https://open.tiktokapis.com/v2/post/publish/status/fetch/",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
                json={"publish_id": publication.external_post_id},
                timeout=30,
            )
            response.raise_for_status()
            payload = response.json()
            data = payload.get("data") or {}
            state = str(data.get("status", "PROCESSING"))
            if state == "PUBLISH_COMPLETE":
                publication.status = "PUBLISHED"
                public_ids = data.get("publicaly_available_post_id") or data.get("publicly_available_post_id") or []
                if public_ids:
                    publication.external_post_id = str(public_ids[0])
                    publication.external_url = f"https://www.tiktok.com/@/video/{public_ids[0]}"
            elif state in {"FAILED", "PUBLISH_FAILED"}:
                publication.status = "FAILED"
                publication.last_error = str(data.get("fail_reason", "TikTok processing failed"))
        elif publication.platform in {"youtube", "youtube_shorts"}:
            response = httpx.get(
                "https://www.googleapis.com/youtube/v3/videos",
                params={"part": "status,processingDetails", "id": publication.external_post_id},
                headers={"Authorization": f"Bearer {token}"},
                timeout=30,
            )
            response.raise_for_status()
            payload = response.json()
            item = (payload.get("items") or [{}])[0]
            processing = (item.get("processingDetails") or {}).get("processingStatus")
            if processing == "succeeded":
                publication.status = "PUBLISHED"
                publication.external_url = f"https://www.youtube.com/shorts/{publication.external_post_id}"
            elif processing in {"failed", "terminated"}:
                publication.status = "FAILED"
                publication.last_error = f"YouTube processing {processing}"
        else:
            response = httpx.get(
                f"https://graph.instagram.com/v23.0/{publication.external_post_id}",
                params={"fields": "status_code", "access_token": token},
                timeout=30,
            )
            response.raise_for_status()
            payload = response.json()
            if payload.get("status_code") == "FINISHED":
                publish = httpx.post(
                    f"https://graph.instagram.com/v23.0/{account.external_account_id}/media_publish",
                    data={"creation_id": publication.external_post_id, "access_token": token},
                    timeout=30,
                )
                publish.raise_for_status()
                media_id = publish.json().get("id")
                publication.external_post_id = str(media_id)
                publication.status = "PUBLISHED"
            elif payload.get("status_code") in {"ERROR", "EXPIRED"}:
                publication.status = "FAILED"
                publication.last_error = f"Instagram container {payload.get('status_code')}"
        if publication.status == "PUBLISHED":
            grants = db.scalars(
                select(PublicMediaGrant).where(PublicMediaGrant.publication_id == publication.id)
            ).all()
            for grant in grants:
                grant.status = "CLOSED"
        db.commit()
        return {"id": str(publication.id), "status": publication.status, "external_url": publication.external_url}


def normalize_metrics(platform: str, payload: dict[str, Any]) -> dict[str, float]:
    if platform in {"youtube", "youtube_shorts"}:
        stats = ((payload.get("items") or [{}])[0].get("statistics") or {})
        return {
            "views": float(stats.get("viewCount", 0)),
            "likes": float(stats.get("likeCount", 0)),
            "comments": float(stats.get("commentCount", 0)),
        }
    if platform in {"instagram", "reels"}:
        values = {}
        for item in payload.get("data", []):
            raw_value = ((item.get("values") or [{}])[0]).get("value", 0)
            values[str(item.get("name"))] = float(raw_value) if isinstance(raw_value, (int, float)) else 0
        return {
            "views": values.get("views", 0),
            "reach": values.get("reach", 0),
            "likes": values.get("likes", 0),
            "comments": values.get("comments", 0),
            "shares": values.get("shares", 0),
            "saves": values.get("saved", 0),
            "watch_time": values.get("ig_reels_video_view_total_time", 0),
        }
    return {}


def begin_oauth(db: Any, platform: str) -> dict[str, str]:
    platform = platform.lower()
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    base = settings.oauth_redirect_base or f"http://127.0.0.1:{settings.api_port}"
    redirect_uri = f"{base.rstrip('/')}/api/social-accounts/{platform}/oauth/callback"
    session = OAuthSession(
        platform=platform,
        state=state,
        code_verifier=verifier,
        redirect_uri=redirect_uri,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        metadata_json={},
    )
    db.add(session)
    db.commit()
    if platform == "tiktok":
        params = {
            "client_key": settings.tiktok_client_key,
            "response_type": "code",
            "scope": "user.info.basic,video.publish,video.upload",
            "redirect_uri": redirect_uri,
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        url = f"https://www.tiktok.com/v2/auth/authorize/?{urlencode(params)}"
    elif platform in {"youtube", "youtube_shorts"}:
        params = {
            "client_id": settings.google_client_id,
            "response_type": "code",
            "scope": "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly https://www.googleapis.com/auth/yt-analytics.readonly",
            "redirect_uri": redirect_uri,
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "access_type": "offline",
            "prompt": "consent",
        }
        url = f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"
    elif platform in {"instagram", "reels"}:
        params = {
            "client_id": settings.meta_app_id,
            "response_type": "code",
            "scope": "instagram_business_basic,instagram_business_content_publish,instagram_business_manage_insights",
            "redirect_uri": redirect_uri,
            "state": state,
        }
        url = f"https://www.instagram.com/oauth/authorize?{urlencode(params)}"
    else:
        raise PublishingError(f"Unsupported OAuth platform: {platform}")
    return {"authorization_url": url, "state": state, "redirect_uri": redirect_uri}


def finish_oauth(db: Any, platform: str, state: str, code: str) -> SocialAccount:
    session = db.scalar(select(OAuthSession).where(OAuthSession.state == state, OAuthSession.platform == platform))
    if not session or session.status != "PENDING" or _as_utc(session.expires_at) < datetime.now(timezone.utc):
        raise PublishingError("OAuth session is invalid or expired")
    if platform == "tiktok":
        response = httpx.post(
            "https://open.tiktokapis.com/v2/oauth/token/",
            data={"client_key": settings.tiktok_client_key, "client_secret": settings.tiktok_client_secret, "code": code, "grant_type": "authorization_code", "redirect_uri": session.redirect_uri, "code_verifier": session.code_verifier},
            timeout=30,
        )
    elif platform in {"youtube", "youtube_shorts"}:
        response = httpx.post(
            "https://oauth2.googleapis.com/token",
            data={"client_id": settings.google_client_id, "client_secret": settings.google_client_secret, "code": code, "grant_type": "authorization_code", "redirect_uri": session.redirect_uri, "code_verifier": session.code_verifier},
            timeout=30,
        )
    else:
        response = httpx.post(
            "https://api.instagram.com/oauth/access_token",
            data={"client_id": settings.meta_app_id, "client_secret": settings.meta_app_secret, "grant_type": "authorization_code", "redirect_uri": session.redirect_uri, "code": code},
            timeout=30,
        )
    response.raise_for_status()
    payload = response.json()
    access_token = payload["access_token"]
    external_id = str(payload.get("open_id") or payload.get("user_id") or "")
    display_name = platform.title()
    if platform in {"youtube", "youtube_shorts"}:
        profile = httpx.get("https://www.googleapis.com/youtube/v3/channels", params={"part": "snippet", "mine": "true"}, headers={"Authorization": f"Bearer {access_token}"}, timeout=30)
        profile.raise_for_status()
        item = (profile.json().get("items") or [{}])[0]
        external_id = str(item.get("id") or external_id)
        display_name = str((item.get("snippet") or {}).get("title") or "YouTube")
        platform = "youtube"
    elif platform == "tiktok":
        profile = httpx.get(
            "https://open.tiktokapis.com/v2/user/info/",
            params={"fields": "open_id,union_id,avatar_url,display_name"},
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=30,
        )
        profile.raise_for_status()
        user = (profile.json().get("data") or {}).get("user") or {}
        external_id = str(user.get("open_id") or external_id)
        display_name = str(user.get("display_name") or "TikTok")
    elif platform in {"instagram", "reels"}:
        profile = httpx.get(
            "https://graph.instagram.com/v23.0/me",
            params={"fields": "user_id,username,account_type", "access_token": access_token},
            timeout=30,
        )
        profile.raise_for_status()
        instagram_user = profile.json()
        external_id = str(instagram_user.get("user_id") or instagram_user.get("id") or external_id)
        display_name = str(instagram_user.get("username") or "Instagram")
        platform = "instagram"
    account = db.scalar(select(SocialAccount).where(SocialAccount.platform == platform, SocialAccount.external_account_id == external_id))
    account = account or SocialAccount(platform=platform, external_account_id=external_id, display_name=display_name, token_reference="")
    db.add(account)
    db.flush()
    access_key = f"social:{platform}:{account.id}:access"
    account.token_reference = secret_store.set(access_key, access_token)
    if payload.get("refresh_token"):
        account.refresh_token_reference = secret_store.set(f"social:{platform}:{account.id}:refresh", payload["refresh_token"])
    account.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(payload.get("expires_in", 3600)))
    account.scopes = str(payload.get("scope", "")).split(",")
    if platform == "tiktok":
        account.capabilities = {
            **(account.capabilities or {}),
            "direct_post_audited": False,
            "max_daily_posts": 15,
            "unaudited_publication_privacy": "SELF_ONLY",
        }
    elif platform == "youtube":
        account.capabilities = {
            **(account.capabilities or {}),
            "api_project_verified": False,
            "unverified_publication_privacy": "private",
        }
    elif platform == "instagram":
        account.capabilities = {
            **(account.capabilities or {}),
            "professional_account": str(instagram_user.get("account_type", "")).upper()
            in {"BUSINESS", "MEDIA_CREATOR", "CREATOR"},
            "account_type": instagram_user.get("account_type"),
        }
    account.status = "CONNECTED"
    session.status = "COMPLETED"
    db.commit()
    db.refresh(account)
    return account
