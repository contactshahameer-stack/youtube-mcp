from __future__ import annotations

import os
from datetime import datetime

from mcp.server import MCPServer
from starlette.responses import JSONResponse

from youtube_mcp.services import (
    get_channel_info as get_channel_info_service,
    get_latest_videos as get_latest_videos_service,
    get_video_analytics as get_video_analytics_service,
    get_video_stats as get_video_stats_service,
    set_thumbnail as set_thumbnail_service,
    update_video as update_video_service,
    upload_video as upload_video_service,
)

server = MCPServer("youtube-mcp")


@server.custom_route("/health", methods=["GET"])
async def health_check(request):
    """Simple health endpoint for remote MCP deployment checks."""
    return JSONResponse({"status": "ok", "service": "youtube-mcp", "transport": "http"})


@server.tool()
def hello_youtube() -> str:
    """Simple tool to verify the server is running."""
    return "YouTube MCP is working"


@server.tool()
def upload_video(
    title: str,
    description: str,
    file_path: str,
    tags: list[str] | None = None,
    hashtags: list[str] | None = None,
    privacy_status: str = "private",
    scheduled_publish_at: str | datetime | None = None,
    category_id: str | None = None,
    made_for_kids: bool = False,
) -> dict:
    """Upload a new video to YouTube using the YouTube Data API v3 with OAuth 2.0."""
    return upload_video_service(
        title=title,
        description=description,
        file_path=file_path,
        tags=tags,
        hashtags=hashtags,
        privacy_status=privacy_status,
        scheduled_publish_at=scheduled_publish_at,
        category_id=category_id,
        made_for_kids=made_for_kids,
    )


@server.tool()
def update_video(
    video_id: str,
    title: str | None = None,
    description: str | None = None,
    tags: list[str] | None = None,
    hashtags: list[str] | None = None,
    privacy_status: str | None = None,
    scheduled_publish_at: str | datetime | None = None,
    category_id: str | None = None,
    made_for_kids: bool | None = None,
) -> dict:
    """Update YouTube video metadata using OAuth 2.0 and the YouTube Data API v3."""
    return update_video_service(
        video_id=video_id,
        title=title,
        description=description,
        tags=tags,
        hashtags=hashtags,
        privacy_status=privacy_status,
        scheduled_publish_at=scheduled_publish_at,
        category_id=category_id,
        made_for_kids=made_for_kids,
    )


@server.tool()
def set_thumbnail(video_id: str, thumbnail_path: str) -> dict:
    """Set the thumbnail for an existing YouTube video using the thumbnails.set upload endpoint."""
    return set_thumbnail_service(video_id=video_id, thumbnail_path=thumbnail_path)


@server.tool()
def get_video_stats(video_id: str) -> dict:
    """Fetch the public metadata and statistics for a YouTube video."""
    return get_video_stats_service(video_id=video_id)


@server.tool()
def get_channel_info(channel_id: str | None = None, for_username: str | None = None, mine: bool = False) -> dict:
    """Fetch YouTube channel metadata and public statistics using OAuth."""
    return get_channel_info_service(channel_id=channel_id, for_username=for_username, mine=mine)


@server.tool()
def get_latest_videos(channel_id: str, limit: int = 5) -> list[dict]:
    """Return recent video items for a channel."""
    return get_latest_videos_service(channel_id=channel_id, limit=limit)


@server.tool()
def get_video_analytics(
    video_id: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    metrics: list[str] | None = None,
    dimensions: list[str] | None = None,
    filters: str | None = None,
) -> dict:
    """Fetch available authorized YouTube Analytics reports for a channel or video."""
    return get_video_analytics_service(
        video_id=video_id,
        start_date=start_date,
        end_date=end_date,
        metrics=metrics,
        dimensions=dimensions,
        filters=filters,
    )


async def main() -> None:
    transport = os.getenv("YOUTUBE_MCP_TRANSPORT", "stdio").strip().lower()
    host = os.getenv("YOUTUBE_MCP_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.getenv("YOUTUBE_MCP_PORT", "8000"))
    streamable_http_path = os.getenv("YOUTUBE_MCP_HTTP_PATH", "/mcp").strip() or "/mcp"

    if transport == "http":
        await server.run_streamable_http_async(
            host=host,
            port=port,
            streamable_http_path=streamable_http_path,
        )
        return

    await server.run_stdio_async()


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
