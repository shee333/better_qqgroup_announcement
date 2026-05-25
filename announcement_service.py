from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from aiohttp import ClientSession

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent

from .announcement_store import AnnouncementStore


class AnnouncementService:
    def __init__(self, store: AnnouncementStore) -> None:
        self.store = store

    async def fetch_remote_notices(
        self, event: AstrMessageEvent
    ) -> list[dict[str, Any]]:
        group_id = event.get_group_id()
        if not group_id:
            raise ValueError("群公告只能在群聊中读取")
        bot = getattr(event, "bot", None)
        if bot is None:
            raise ValueError("当前平台事件没有 aiocqhttp bot 客户端")
        notices = await bot._get_group_notice(group_id=int(group_id))
        if not isinstance(notices, list):
            return []
        return [notice for notice in notices if isinstance(notice, dict)]

    async def publish_notice(
        self,
        event: AstrMessageEvent,
        content: str,
        image_path: str | None = None,
    ) -> None:
        group_id = event.get_group_id()
        if not group_id:
            raise ValueError("群公告只能在群聊中发布")
        content = content.strip()
        if not content:
            raise ValueError("公告内容不能为空")
        bot = getattr(event, "bot", None)
        if bot is None:
            raise ValueError("当前平台事件没有 aiocqhttp bot 客户端")
        params: dict[str, Any] = {
            "group_id": int(group_id),
            "content": content,
            "confirm_required": 0,
        }
        if image_path:
            params["image"] = str(image_path)
        await bot._send_group_notice(**params)

    async def sync_group_notices(self, event: AstrMessageEvent) -> list[dict[str, Any]]:
        group_id = event.get_group_id()
        raw_notices = await self.fetch_remote_notices(event)
        normalized = []
        for raw_notice in raw_notices:
            normalized.append(await self.normalize_notice(group_id, raw_notice))
        normalized.sort(
            key=lambda item: int(item.get("publish_time") or 0), reverse=True
        )
        self.store.save_notices(group_id, normalized)
        return normalized

    async def normalize_notice(
        self,
        group_id: str,
        raw_notice: dict[str, Any],
    ) -> dict[str, Any]:
        content = self.extract_content(raw_notice)
        publish_time = self.extract_publish_time(raw_notice)
        sender_id = self.extract_sender_id(raw_notice)
        local_id = self.build_local_id(
            group_id, raw_notice, content, publish_time, sender_id
        )
        image_urls = self.extract_image_urls(raw_notice)
        image_paths = await self.download_notice_images(group_id, local_id, image_urls)
        return {
            "local_id": local_id,
            "group_id": group_id,
            "sender_id": sender_id,
            "publish_time": publish_time,
            "content": content,
            "content_hash": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            "image_urls": image_urls,
            "image_paths": image_paths,
            "raw": raw_notice,
        }

    @staticmethod
    def extract_content(raw_notice: dict[str, Any]) -> str:
        message = raw_notice.get("message")
        if isinstance(message, dict):
            text = message.get("text") or message.get("content") or ""
        else:
            text = raw_notice.get("text") or raw_notice.get("content") or ""
        return str(text).replace("&#10;", "\n").strip()

    @staticmethod
    def extract_publish_time(raw_notice: dict[str, Any]) -> int:
        for key in ("publish_time", "time", "create_time", "ctime"):
            value = raw_notice.get(key)
            if isinstance(value, int | float):
                return int(value)
            if isinstance(value, str) and value.isdigit():
                return int(value)
        return 0

    @staticmethod
    def extract_sender_id(raw_notice: dict[str, Any]) -> str:
        for key in ("sender_id", "user_id", "operator_id"):
            value = raw_notice.get(key)
            if value is not None:
                return str(value)
        return ""

    @staticmethod
    def build_local_id(
        group_id: str,
        raw_notice: dict[str, Any],
        content: str,
        publish_time: int,
        sender_id: str,
    ) -> str:
        for key in ("notice_id", "fid", "id"):
            value = raw_notice.get(key)
            if value:
                return hashlib.sha256(f"{group_id}:{key}:{value}".encode()).hexdigest()
        payload = json.dumps(raw_notice, ensure_ascii=False, sort_keys=True)
        raw = f"{group_id}:{sender_id}:{publish_time}:{content}:{payload}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def extract_image_urls(self, raw_notice: dict[str, Any]) -> list[str]:
        urls: list[str] = []

        def walk(value: Any, key_hint: str = "") -> None:
            if isinstance(value, dict):
                for key, child in value.items():
                    walk(child, str(key).lower())
                return
            if isinstance(value, list):
                for child in value:
                    walk(child, key_hint)
                return
            if not isinstance(value, str):
                return
            if not value.startswith(("http://", "https://")):
                return
            looks_like_image_key = any(
                part in key_hint for part in ("image", "pic", "url")
            )
            looks_like_image_url = bool(
                re.search(r"\.(png|jpg|jpeg|gif|webp)(\?|$)", value, re.I)
            )
            if looks_like_image_key or looks_like_image_url:
                urls.append(value)

        walk(raw_notice)
        deduped = []
        seen = set()
        for url in urls:
            if url not in seen:
                deduped.append(url)
                seen.add(url)
        return deduped

    async def download_notice_images(
        self,
        group_id: str,
        local_id: str,
        image_urls: list[str],
    ) -> list[str]:
        if not image_urls:
            return []
        image_dir = self.store.images_dir(group_id)
        paths: list[str] = []
        async with ClientSession() as client:
            for index, url in enumerate(image_urls, start=1):
                suffix = self.url_suffix(url)
                path = image_dir / f"{local_id[:16]}_{index}{suffix}"
                if path.exists():
                    paths.append(str(path))
                    continue
                try:
                    async with client.get(url) as response:
                        if response.status >= 400:
                            logger.warning(
                                "下载群公告图片失败 %s: HTTP %s", url, response.status
                            )
                            continue
                        path.write_bytes(await response.read())
                        paths.append(str(path))
                except Exception as exc:
                    logger.warning("下载群公告图片失败 %s: %s", url, exc)
        return paths

    @staticmethod
    def url_suffix(url: str) -> str:
        match = re.search(r"\.(png|jpg|jpeg|gif|webp)(\?|$)", url, re.I)
        if not match:
            return ".jpg"
        return "." + match.group(1).lower()
