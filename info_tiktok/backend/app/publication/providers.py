import asyncio
from abc import ABC, abstractmethod
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlparse

from app.core.errors import EditorialError, ProviderUnavailable
from app.core.http import provider_request


class SocialPublisher(ABC):
    def __init__(self, credentials: dict):
        self.credentials = credentials

    @abstractmethod
    async def publish(
        self, video: Path, metadata: dict, checkpoint: Callable[[str], None]
    ) -> dict:
        pass

    @abstractmethod
    async def status(self, publication_id: str) -> dict:
        pass


class TikTokPublisher(SocialPublisher):
    async def api(self, path: str, payload: dict, retry_safe: bool = True) -> dict:
        response = await provider_request(
            "POST",
            "https://open.tiktokapis.com/v2/" + path,
            headers={"Authorization": "Bearer " + self.credentials["access_token"]},
            json=payload,
            retry_safe=retry_safe,
        )
        body = response.json()
        if body.get("error", {}).get("code") != "ok":
            raise ProviderUnavailable("TikTok rejected the request")
        return body["data"]

    async def creator(self) -> dict:
        return await self.api("post/publish/creator_info/query/", {})

    async def publish(
        self, video: Path, metadata: dict, checkpoint: Callable[[str], None]
    ) -> dict:
        creator = await self.creator()
        privacy = metadata["privacy_level"]
        if privacy not in creator["privacy_level_options"]:
            raise EditorialError("Select an available TikTok privacy level")
        if metadata.get("duration", 0) > creator["max_video_post_duration_sec"]:
            raise EditorialError("Video exceeds creator duration limit")
        if len(metadata["caption"]) > 2200:
            raise EditorialError(
                "Caption and credits exceed TikTok's 2200 character limit; "
                "edit and approve again"
            )
        size = video.stat().st_size
        if not 0 < size <= 4_000_000_000:
            raise EditorialError("Video exceeds TikTok's file size limit")
        chunk_size = size if size <= 64 * 1024 * 1024 else 16 * 1024 * 1024
        chunk_count = max(1, size // chunk_size)
        data = await self.api(
            "post/publish/video/init/",
            {
                "post_info": {
                    "title": metadata["caption"],
                    "privacy_level": privacy,
                    "disable_comment": metadata.get("disable_comment", False)
                    or creator.get("comment_disabled", False),
                    "disable_duet": metadata.get("disable_duet", True)
                    or creator.get("duet_disabled", False),
                    "disable_stitch": metadata.get("disable_stitch", True)
                    or creator.get("stitch_disabled", False),
                    "is_aigc": True,
                },
                "source_info": {
                    "source": "FILE_UPLOAD",
                    "video_size": size,
                    "chunk_size": chunk_size,
                    "total_chunk_count": chunk_count,
                },
            },
            retry_safe=False,
        )
        checkpoint(data["publish_id"])
        parsed = urlparse(data["upload_url"])
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or not (
                parsed.hostname == "tiktokapis.com"
                or parsed.hostname.endswith(".tiktokapis.com")
            )
        ):
            raise ProviderUnavailable("Unexpected TikTok upload host")
        with video.open("rb") as stream:
            offset = 0
            for index in range(chunk_count):
                length = size - offset if index == chunk_count - 1 else chunk_size
                chunk = stream.read(length)
                if len(chunk) != length:
                    raise EditorialError("Approved video changed during transfer")
                await provider_request(
                    "PUT",
                    data["upload_url"],
                    retry_safe=False,
                    content=chunk,
                    headers={
                        "Content-Type": "video/mp4",
                        "Content-Length": str(length),
                        "Content-Range": f"bytes {offset}-{offset+length-1}/{size}",
                    },
                )
                offset += length
        return {"status": "processing", "publication_id": data["publish_id"]}

    async def status(self, publication_id: str) -> dict:
        data = await self.api(
            "post/publish/status/fetch/", {"publish_id": publication_id}
        )
        return {
            "status": {"PUBLISH_COMPLETE": "published", "FAILED": "failed"}.get(
                data["status"], "processing"
            ),
            "post_ids": data.get("publicaly_available_post_id", []),
            "error_code": data.get("fail_reason"),
        }

    async def analytics(self, post_id: str) -> dict:
        data = await self.api(
            "video/query/?fields=id,view_count,like_count,comment_count,share_count,share_url",
            {"filters": {"video_ids": [post_id]}},
        )
        if not data.get("videos"):
            raise ProviderUnavailable("No available analytics for this post")
        row = data["videos"][0]
        return {
            "views": row.get("view_count"),
            "likes": row.get("like_count"),
            "comments": row.get("comment_count"),
            "shares": row.get("share_count"),
            "average_watch_seconds": None,
            "completion_rate": None,
            "url": row.get("share_url"),
        }


class YouTubePublisher(SocialPublisher):
    async def publish(
        self, video: Path, metadata: dict, checkpoint: Callable[[str], None]
    ) -> dict:
        if len(metadata["title"]) > 100 or len(metadata["caption"]) > 5000:
            raise EditorialError(
                "YouTube title or description exceeds the platform limit"
            )
        response = await provider_request(
            "POST",
            "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
            retry_safe=False,
            headers={
                "Authorization": "Bearer " + self.credentials["access_token"],
                "X-Upload-Content-Type": "video/mp4",
                "X-Upload-Content-Length": str(video.stat().st_size),
            },
            json={
                "snippet": {
                    "title": metadata["title"],
                    "description": metadata["caption"],
                    "tags": metadata.get("hashtags", []),
                },
                "status": {
                    "privacyStatus": metadata["privacy_level"],
                    "selfDeclaredMadeForKids": False,
                },
            },
        )
        upload_url = response.headers.get("location", "")
        if not upload_url.startswith("https://www.googleapis.com/"):
            raise ProviderUnavailable("Unexpected YouTube upload URL")
        checkpoint(upload_url)
        result = await provider_request(
            "PUT",
            upload_url,
            retry_safe=False,
            content=video.read_bytes(),
            headers={"Content-Type": "video/mp4"},
        )
        video_id = result.json()["id"]
        return {
            "status": "published",
            "publication_id": video_id,
            "url": f"https://www.youtube.com/watch?v={video_id}",
        }

    async def status(self, publication_id: str) -> dict:
        if publication_id.startswith("https://"):
            raise ProviderUnavailable(
                "Upload outcome unknown; reconcile the YouTube resumable session"
            )
        response = await provider_request(
            "GET",
            "https://www.googleapis.com/youtube/v3/videos",
            params={"part": "status", "id": publication_id},
            headers={"Authorization": "Bearer " + self.credentials["access_token"]},
        )
        items = response.json().get("items", [])
        return {
            "status": (
                "published"
                if items and items[0]["status"]["uploadStatus"] == "processed"
                else "processing"
            )
        }


class InstagramPublisher(SocialPublisher):
    async def publish(
        self, video: Path, metadata: dict, checkpoint: Callable[[str], None]
    ) -> dict:
        # Requires a professional account and a publicly accessible licensed video URL.
        public_url = metadata.get("public_video_url")
        if not public_url or not public_url.startswith("https://"):
            raise ProviderUnavailable("Instagram requires a public HTTPS video URL")
        account = self.credentials["account_id"]
        token = self.credentials["access_token"]
        version = self.credentials.get("api_version", "v24.0")
        response = await provider_request(
            "POST",
            f"https://graph.instagram.com/{version}/{account}/media",
            retry_safe=False,
            headers={"Authorization": "Bearer " + token},
            data={
                "media_type": "REELS",
                "video_url": public_url,
                "caption": metadata["caption"],
            },
        )
        container = response.json()["id"]
        checkpoint(container)
        return {"status": "processing", "publication_id": container}

    async def status(self, publication_id: str) -> dict:
        version = self.credentials.get("api_version", "v24.0")
        response = await provider_request(
            "GET",
            f"https://graph.instagram.com/{version}/{publication_id}",
            params={"fields": "status_code"},
            headers={"Authorization": "Bearer " + self.credentials["access_token"]},
        )
        code = response.json().get("status_code")
        return {
            "status": {"PUBLISHED": "published", "ERROR": "failed"}.get(
                code, "processing"
            ),
            "ready_to_publish": code == "FINISHED",
        }

    async def finish(self, container: str) -> dict:
        response = await provider_request(
            "POST",
            "https://graph.instagram.com/"
            f"{self.credentials.get('api_version', 'v24.0')}/"
            f"{self.credentials['account_id']}/media_publish",
            retry_safe=False,
            headers={"Authorization": "Bearer " + self.credentials["access_token"]},
            data={"creation_id": container},
        )
        return {"status": "published", "publication_id": response.json()["id"]}


class XPublisher(SocialPublisher):
    async def upload(self, video: Path, checkpoint: Callable[[str], None]) -> str:
        headers = {"Authorization": "Bearer " + self.credentials["access_token"]}
        response = await provider_request(
            "POST",
            "https://api.x.com/2/media/upload/initialize",
            headers=headers,
            retry_safe=False,
            json={
                "media_type": "video/mp4",
                "total_bytes": video.stat().st_size,
                "media_category": "tweet_video",
            },
        )
        media_id = str(response.json()["data"]["id"])
        checkpoint("media:" + media_id)
        with video.open("rb") as stream:
            index = 0
            while chunk := stream.read(4 * 1024 * 1024):
                await provider_request(
                    "POST",
                    f"https://api.x.com/2/media/upload/{media_id}/append",
                    headers=headers,
                    retry_safe=False,
                    data={"segment_index": str(index)},
                    files={"media": ("chunk.mp4", chunk, "video/mp4")},
                )
                index += 1
        response = await provider_request(
            "POST",
            f"https://api.x.com/2/media/upload/{media_id}/finalize",
            headers=headers,
            retry_safe=False,
        )
        info = response.json()["data"].get("processing_info", {})
        waited = 0
        while info and info.get("state") != "succeeded":
            if info.get("state") == "failed" or waited >= 60:
                raise ProviderUnavailable(
                    "X media processing failed or exceeded 60 seconds; "
                    "reconcile before retrying"
                )
            delay = min(10, max(1, int(info.get("check_after_secs", 1))))
            await asyncio.sleep(delay)
            waited += delay
            response = await provider_request(
                "GET",
                "https://api.x.com/2/media/upload",
                headers=headers,
                params={"command": "STATUS", "media_id": media_id},
            )
            info = response.json()["data"].get("processing_info", {})
        return media_id

    async def publish(
        self, video: Path, metadata: dict, checkpoint: Callable[[str], None]
    ) -> dict:
        if len(metadata["caption"]) > 280:
            raise EditorialError(
                "X caption exceeds 280 characters; edit and approve a shorter version"
            )
        media_id = metadata.get("x_media_id") or await self.upload(video, checkpoint)
        response = await provider_request(
            "POST",
            "https://api.x.com/2/tweets",
            retry_safe=False,
            headers={"Authorization": "Bearer " + self.credentials["access_token"]},
            json={
                "text": metadata["caption"],
                "media": {"media_ids": [media_id]},
            },
        )
        post_id = response.json()["data"]["id"]
        checkpoint(post_id)
        return {
            "status": "published",
            "publication_id": post_id,
            "url": f"https://x.com/i/status/{post_id}",
        }

    async def status(self, publication_id: str) -> dict:
        if publication_id.startswith("media:"):
            raise ProviderUnavailable(
                "Only a media upload was recorded; "
                "reconcile the X account before creating a post"
            )
        response = await provider_request(
            "GET",
            f"https://api.x.com/2/tweets/{publication_id}",
            headers={"Authorization": "Bearer " + self.credentials["access_token"]},
        )
        return {"status": "published" if response.json().get("data") else "processing"}


def publisher(platform: str, credentials: dict) -> SocialPublisher:
    providers: dict[str, type[SocialPublisher]] = {
        "tiktok": TikTokPublisher,
        "youtube": YouTubePublisher,
        "instagram": InstagramPublisher,
        "x": XPublisher,
    }
    if platform not in providers or not credentials.get("access_token"):
        raise ProviderUnavailable("Social account is not configured")
    return providers[platform](credentials)
