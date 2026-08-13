from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

import requests

from youtube_mcp.config import (
    GOOGLE_CLIENT_ID,
    GOOGLE_CLIENT_SECRET,
    YOUTUBE_ACCESS_TOKEN,
    YOUTUBE_REFRESH_TOKEN,
    require_oauth_env_vars,
)

YOUTUBE_DATA_API_BASE = "https://www.googleapis.com/youtube/v3"
YOUTUBE_ANALYTICS_API_BASE = "https://youtubeanalytics.googleapis.com/v2"


def _require_oauth_token() -> str:
    """Return a bearer token using the configured refresh token when needed."""
    require_oauth_env_vars()

    if YOUTUBE_ACCESS_TOKEN:
        return YOUTUBE_ACCESS_TOKEN

    token_response = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "refresh_token": YOUTUBE_REFRESH_TOKEN,
            "grant_type": "refresh_token",
        },
        timeout=60,
    )
    if not token_response.ok:
        details = token_response.text
        raise RuntimeError(
            "Failed to refresh YouTube OAuth access token. "
            f"Google API responded with {token_response.status_code}: {details}"
        )

    payload = token_response.json()
    access_token = payload.get("access_token")
    if not access_token:
        raise RuntimeError(f"OAuth token refresh succeeded but no access_token was returned: {payload}")
    return access_token


def _auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {_require_oauth_token()}", "Accept": "application/json"}


def _raise_api_error(operation: str, response: requests.Response) -> None:
    try:
        payload = response.json()
    except ValueError:
        payload = {"raw": response.text}

    error_text = payload.get("error", payload)
    raise RuntimeError(
        f"YouTube API call failed for {operation}: HTTP {response.status_code}. "
        f"Details: {error_text}"
    )


def _validate_privacy_status(privacy_status: str) -> str:
    normalized = (privacy_status or "").strip().lower()
    valid = {"public", "private", "unlisted"}
    if normalized not in valid:
        raise ValueError(
            "privacy_status must be one of: public, private, unlisted. "
            f"Received: {privacy_status!r}"
        )
    return normalized


def _normalize_hashtags(hashtags: Optional[Iterable[str]]) -> list[str]:
    if not hashtags:
        return []
    cleaned = []
    for item in hashtags:
        clean = str(item).strip().lstrip('#')
        if clean:
            cleaned.append(clean)
    return cleaned


def _append_hashtags_to_text(text: str, hashtags: Optional[Iterable[str]]) -> str:
    normalized = _normalize_hashtags(hashtags)
    if not normalized:
        return text.strip()
    hashtag_line = " " + " ".join(f"#{value}" for value in normalized)
    return (text.strip() + "\n\n" + hashtag_line).strip()


def _normalize_tags(tags: Optional[Iterable[str]]) -> list[str]:
    if tags is None:
        return []
    normalized: list[str] = []
    seen: set[str] = set()
    for tag in tags:
        clean = str(tag).strip()
        if not clean:
            continue
        cleaned = clean.lstrip('#')
        if cleaned.lower() not in seen:
            normalized.append(cleaned)
            seen.add(cleaned.lower())
    return normalized


def _normalize_publish_at(scheduled_publish_at: str | datetime | None) -> str | None:
    if scheduled_publish_at is None:
        return None

    if isinstance(scheduled_publish_at, datetime):
        dt_value = scheduled_publish_at
    else:
        value = str(scheduled_publish_at).strip()
        if value.endswith("Z"):
            value = value[:-1] + "+00:00"
        try:
            dt_value = datetime.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(
                "scheduled_publish_at must be an ISO 8601 datetime string such as "
                "2026-10-01T15:00:00Z or 2026-10-01T15:00:00+00:00."
            ) from exc

    if dt_value.tzinfo is None:
        dt_value = dt_value.replace(tzinfo=timezone.utc)

    utc_now = datetime.now(timezone.utc)
    if dt_value <= utc_now:
        raise ValueError("scheduled_publish_at must be a future timestamp for YouTube scheduling.")

    return dt_value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _publish_validation(privacy_status: Optional[str], scheduled_publish_at: str | datetime | None) -> str:
    normalized_status = _validate_privacy_status(privacy_status) if privacy_status is not None else "private"
    if scheduled_publish_at is not None:
        if normalized_status != "private":
            raise ValueError(
                "For scheduled publishing, YouTube requires privacy_status='private' and a valid publishAt timestamp. "
                f"Received privacy_status={privacy_status!r}."
            )
        _normalize_publish_at(scheduled_publish_at)
    return normalized_status


def _json_request(method: str, url: str, *, headers: Optional[dict[str, str]] = None, json_body: Optional[dict[str, Any]] = None, params: Optional[dict[str, Any]] = None, files: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    response = requests.request(
        method=method,
        url=url,
        headers=headers,
        json=json_body,
        params=params,
        files=files,
        timeout=120,
    )
    if not response.ok:
        _raise_api_error(url, response)
    try:
        return response.json()
    except ValueError:
        return {"status": "ok", "response_text": response.text}


def get_channel_info(channel_id: Optional[str] = None, *, for_username: Optional[str] = None, mine: bool = False) -> dict[str, Any]:
    """Fetch channel metadata using OAuth-authorized YouTube Data API calls."""
    require_oauth_env_vars()

    params: dict[str, Any] = {"part": "snippet,statistics,status,brandingSettings"}
    if channel_id:
        params["id"] = channel_id
    elif for_username:
        params["forUsername"] = for_username
    elif mine:
        params["mine"] = True
    else:
        raise ValueError("Provide channel_id, for_username, or set mine=True to fetch YouTube channel info.")

    response = requests.get(
        f"{YOUTUBE_DATA_API_BASE}/channels",
        params=params,
        headers=_auth_headers(),
        timeout=60,
    )
    if not response.ok:
        _raise_api_error("get_channel_info", response)
    payload = response.json()
    items = payload.get("items", [])
    if not items:
        raise RuntimeError("YouTube API returned no channel info for the provided channel request.")
    return items[0]


def get_latest_videos(channel_id: str, limit: int = 5) -> list[dict[str, Any]]:
    """Fetch recent video items for a channel using the YouTube Data API."""
    require_oauth_env_vars()
    if limit <= 0:
        raise ValueError("limit must be a positive integer.")

    response = requests.get(
        f"{YOUTUBE_DATA_API_BASE}/search",
        params={
            "part": "snippet",
            "channelId": channel_id,
            "type": "video",
            "order": "date",
            "maxResults": min(limit, 50),
            "safeSearch": "none",
        },
        headers=_auth_headers(),
        timeout=60,
    )
    if not response.ok:
        _raise_api_error("get_latest_videos", response)
    return response.json().get("items", [])


def get_video_stats(video_id: str) -> dict[str, Any]:
    """Retrieve public video metadata and statistics for a YouTube video."""
    require_oauth_env_vars()
    response = requests.get(
        f"{YOUTUBE_DATA_API_BASE}/videos",
        params={
            "part": "snippet,statistics,status,contentDetails",
            "id": video_id,
        },
        headers=_auth_headers(),
        timeout=60,
    )
    if not response.ok:
        _raise_api_error("get_video_stats", response)
    payload = response.json()
    items = payload.get("items", [])
    if not items:
        raise RuntimeError(f"No video data returned for video_id={video_id!r}.")
    return items[0]


def get_video_analytics(
    *,
    video_id: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    metrics: Optional[list[str]] = None,
    dimensions: Optional[list[str]] = None,
    filters: Optional[str] = None,
) -> dict[str, Any]:
    """Fetch analytics report data via the YouTube Analytics API for authorized metrics."""
    require_oauth_env_vars()

    analytics_metrics = metrics or ["views", "estimatedMinutesWatched", "averageViewDuration", "likes", "comments"]
    analytics_dimensions = dimensions or ["day"]
    report_start = start_date or "30daysAgo"
    report_end = end_date or "today"
    report_ids = "channel==MINE"
    if video_id:
        report_filters = filters or f"video=={video_id}"
    else:
        report_filters = filters

    params: dict[str, Any] = {
        "ids": report_ids,
        "startDate": report_start,
        "endDate": report_end,
        "metrics": ",".join(analytics_metrics),
        "dimensions": ",".join(analytics_dimensions),
    }
    if report_filters:
        params["filters"] = report_filters

    response = requests.get(
        f"{YOUTUBE_ANALYTICS_API_BASE}/reports",
        params=params,
        headers=_auth_headers(),
        timeout=60,
    )
    if not response.ok:
        _raise_api_error("get_video_analytics", response)
    return response.json()


def upload_video(
    *,
    title: str,
    description: str,
    file_path: str,
    tags: Optional[Iterable[str]] = None,
    hashtags: Optional[Iterable[str]] = None,
    privacy_status: str = "private",
    scheduled_publish_at: str | datetime | None = None,
    category_id: Optional[str] = None,
    made_for_kids: bool = False,
) -> dict[str, Any]:
    """Upload a new video to YouTube using OAuth 2.0 and the YouTube Data API v3 upload endpoint."""
    require_oauth_env_vars()
    if not title or not title.strip():
        raise ValueError("title is required for upload_video.")

    file_ref = Path(file_path)
    if not file_ref.exists():
        raise FileNotFoundError(f"Video file not found: {file_path}")

    normalized_privacy = _publish_validation(privacy_status, scheduled_publish_at)
    normalized_description = _append_hashtags_to_text(description or "", hashtags)
    normalized_tags = _normalize_tags(tags)

    snippet = {
        "title": title.strip(),
        "description": normalized_description,
        "categoryId": str(category_id) if category_id is not None else "22",
    }
    if normalized_tags:
        snippet["tags"] = normalized_tags

    status_payload = {
        "privacyStatus": normalized_privacy,
        "selfDeclaredMadeForKids": bool(made_for_kids),
    }
    if scheduled_publish_at is not None:
        status_payload["publishAt"] = _normalize_publish_at(scheduled_publish_at)

    auth_headers = _auth_headers()
    params = {"part": "snippet,status"}
    files = {
        "video": (file_ref.name, file_ref.open("rb"), "video/*"),
        "snippet": (None, json.dumps(snippet), "application/json"),
        "status": (None, json.dumps(status_payload), "application/json"),
    }

    try:
        response = requests.post(
            f"{YOUTUBE_DATA_API_BASE}/videos",
            params=params,
            headers={"Authorization": auth_headers["Authorization"], "Accept": "application/json"},
            files=files,
            timeout=600,
        )
    finally:
        files["video"][1].close()

    if not response.ok:
        _raise_api_error("upload_video", response)

    body = response.json()
    video_id = body.get("id")
    if not video_id:
        raise RuntimeError(f"Upload request succeeded but no video ID was returned: {body}")

    return {
        "video_id": video_id,
        "status": body.get("status"),
        "snippet": body.get("snippet"),
        "message": "YouTube video upload request was accepted by the API and returned a video ID.",
    }


def update_video(
    video_id: str,
    *,
    title: Optional[str] = None,
    description: Optional[str] = None,
    tags: Optional[Iterable[str]] = None,
    hashtags: Optional[Iterable[str]] = None,
    privacy_status: Optional[str] = None,
    scheduled_publish_at: str | datetime | None = None,
    category_id: Optional[str] = None,
    made_for_kids: Optional[bool] = None,
) -> dict[str, Any]:
    """Update metadata for an existing video using the YouTube Data API v3 videos.update endpoint."""
    require_oauth_env_vars()
    if not video_id or not video_id.strip():
        raise ValueError("video_id is required for update_video.")

    if title is None and description is None and tags is None and hashtags is None and privacy_status is None and scheduled_publish_at is None and category_id is None and made_for_kids is None:
        raise ValueError("At least one field must be supplied to update_video.")

    snippet: dict[str, Any] = {}
    status_payload: dict[str, Any] = {}

    if title is not None:
        snippet["title"] = title.strip()
    if description is not None:
        snippet["description"] = _append_hashtags_to_text(description, hashtags)
    if tags is not None:
        snippet["tags"] = _normalize_tags(tags)
    if category_id is not None:
        snippet["categoryId"] = str(category_id)

    if privacy_status is not None:
        status_payload["privacyStatus"] = _publish_validation(privacy_status, scheduled_publish_at)
    elif scheduled_publish_at is not None:
        status_payload["privacyStatus"] = _publish_validation("private", scheduled_publish_at)

    if scheduled_publish_at is not None:
        status_payload["publishAt"] = _normalize_publish_at(scheduled_publish_at)

    if made_for_kids is not None:
        status_payload["selfDeclaredMadeForKids"] = bool(made_for_kids)

    payload: dict[str, Any] = {"id": video_id, "snippet": snippet, "status": status_payload}
    response = requests.put(
        f"{YOUTUBE_DATA_API_BASE}/videos",
        params={"part": "snippet,status"},
        headers={**_auth_headers(), "Content-Type": "application/json"},
        data=json.dumps(payload),
        timeout=120,
    )
    if not response.ok:
        _raise_api_error("update_video", response)

    result = response.json()
    return {
        "video_id": video_id,
        "updated": True,
        "status": result.get("status"),
        "snippet": result.get("snippet"),
        "message": "YouTube video metadata update request was accepted by the API.",
    }


def set_thumbnail(video_id: str, thumbnail_path: str) -> dict[str, Any]:
    """Set a thumbnail for an existing YouTube video using the thumbnails.set upload endpoint."""
    require_oauth_env_vars()
    if not video_id or not video_id.strip():
        raise ValueError("video_id is required for set_thumbnail.")

    thumb_path = Path(thumbnail_path)
    if not thumb_path.exists():
        raise FileNotFoundError(f"Thumbnail file not found: {thumbnail_path}")

    with thumb_path.open("rb") as handle:
        response = requests.post(
            f"{YOUTUBE_DATA_API_BASE}/thumbnails/set",
            params={"videoId": video_id},
            headers={"Authorization": _auth_headers()["Authorization"]},
            files={"file": (thumb_path.name, handle, "image/jpeg")},
            timeout=120,
        )

    if not response.ok:
        _raise_api_error("set_thumbnail", response)

    result = response.json()
    return {
        "video_id": video_id,
        "success": True,
        "details": result,
        "message": "YouTube thumbnail upload request was accepted by the API.",
    }
