from __future__ import annotations

import os

from dotenv import load_dotenv
from google.auth.exceptions import RefreshError
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from pipeline.config import load_pipeline_config, load_youtube_config
from pipeline.logger import logger
from pipeline.script import youtube_description, youtube_title

REFRESH_TOKEN_HELP = (
    "Your YouTube refresh token is invalid or expired. "
    "Regenerate it with the same OAuth flow used by reddit-tts-video, "
    "then update YT_REFRESH_TOKEN in .env."
)


def _missing_youtube_env_vars() -> list[str]:
    return [
        name
        for name, value in (
            ("YT_CLIENT_ID", os.getenv("YT_CLIENT_ID")),
            ("YT_CLIENT_SECRET", os.getenv("YT_CLIENT_SECRET")),
            ("YT_REFRESH_TOKEN", os.getenv("YT_REFRESH_TOKEN")),
        )
        if not value
    ]


def get_credentials(scopes: list[str]) -> Credentials:
    missing = _missing_youtube_env_vars()
    if missing:
        raise ValueError(f"Missing YouTube credentials in .env: {', '.join(missing)}")
    return Credentials(
        None,
        refresh_token=os.getenv("YT_REFRESH_TOKEN"),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.getenv("YT_CLIENT_ID"),
        client_secret=os.getenv("YT_CLIENT_SECRET"),
        scopes=scopes,
    )


def upload_video(recipe: dict, video_file: str) -> str | None:
    pipeline = load_pipeline_config()
    if not pipeline.get("upload", {}).get("enabled", False):
        logger.info("Upload is disabled in configs/pipeline.yaml. Skipping YouTube publish.")
        return None

    load_dotenv(override=True)
    config = load_youtube_config()
    scopes = config.get("scopes", ["https://www.googleapis.com/auth/youtube.upload"])
    creds = get_credentials(scopes)
    youtube = build("youtube", "v3", credentials=creds)

    tags = config.get("tags", {}).get("broad", [])
    title = youtube_title(recipe)
    description = youtube_description(recipe)
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "categoryId": config.get("category_id", "26"),
            "tags": tags,
        },
        "status": {
            "privacyStatus": config.get("privacy_status", "private"),
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(video_file, chunksize=-1, resumable=True)
    request = youtube.videos().insert(part=",".join(body.keys()), body=body, media_body=media)
    logger.info(f"Uploading video: {title}")
    try:
        response = None
        while response is None:
            status, response = request.next_chunk()
            if status:
                logger.info(f"Uploaded {int(status.progress() * 100)}%...")
        video_id = response["id"]
        logger.info(f"Upload complete. Video ID: {video_id}")
        return video_id
    except RefreshError as exc:
        logger.error(REFRESH_TOKEN_HELP)
        raise RefreshError(f"{exc}. {REFRESH_TOKEN_HELP}") from exc
