"""YouTube service layer for authenticated Data API and Analytics API access."""

from .youtube_service import (
    get_channel_info,
    get_latest_videos,
    get_video_analytics,
    get_video_stats,
    set_thumbnail,
    update_video,
    upload_video,
)

__all__ = [
    "get_channel_info",
    "get_latest_videos",
    "get_video_stats",
    "get_video_analytics",
    "upload_video",
    "update_video",
    "set_thumbnail",
]
