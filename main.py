from __future__ import annotations

from typing import Any

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.provider import ProviderRequest
from astrbot.api.star import Context, Star, register
from astrbot.core import AstrBotConfig
from astrbot.core.provider.provider import EmbeddingProvider
from astrbot.core.star.star_tools import StarTools

from .announcement_service import AnnouncementService
from .announcement_store import AnnouncementStore
from .retrieval import format_notice_brief, notice_search_text, search_announcements

PLUGIN_NAME = "better_qqgroup_announcement"


@register(
    PLUGIN_NAME,
    "shee33",
    "用自然语言智能阅读、同步和发布 QQ 群公告。",
    "0.1.0",
)
class BetterQQGroupAnnouncementPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.context = context
        self.config = config
        self.store = AnnouncementStore(StarTools.get_data_dir(PLUGIN_NAME))
        self.service = AnnouncementService(self.store)

    async def initialize(self):
        logger.info("better_qqgroup_announcement initialized")

    def _cfg(self, key: str, default: Any = None) -> Any:
        return self.config.get(key, default)

    def _require_group(self, event: AstrMessageEvent) -> str:
        group_id = event.get_group_id()
        if not group_id:
            raise ValueError("群公告功能只能在群聊中使用")
        return group_id

    def _require_admin(self, event: AstrMessageEvent) -> None:
        if not event.is_admin():
            raise PermissionError("只有管理员可以管理群公告")

    def _embedding_provider(self) -> EmbeddingProvider | None:
        provider_id = str(self._cfg("embedding_provider_id", "") or "").strip()
        if provider_id:
            provider = self.context.get_provider_by_id(provider_id)
            if isinstance(provider, EmbeddingProvider):
                return provider
            logger.warning("配置的 Embedding Provider 不可用: %s", provider_id)
            return None
        providers = self.context.get_all_embedding_providers()
        return providers[0] if providers else None

    async def _sync_and_embed(
        self, event: AstrMessageEvent
    ) -> tuple[list[dict[str, Any]], str]:
        group_id = self._require_group(event)
        notices = await self.service.sync_group_notices(event)
        provider = self._embedding_provider()
        if not provider or not notices:
            self.store.save_vectors(group_id, {})
            mode = "未找到可用 embedding provider，已使用关键词索引"
            return notices, mode

        texts = [notice_search_text(notice) for notice in notices]
        try:
            vectors_list = await provider.get_embeddings_batch(
                texts,
                batch_size=int(self._cfg("embedding_batch_size", 16) or 16),
            )
        except Exception as exc:
            logger.warning("群公告向量化失败，回退关键词检索: %s", exc)
            self.store.save_vectors(group_id, {})
            return notices, "embedding 生成失败，已回退关键词索引"

        vectors = {
            str(notice["local_id"]): vector
            for notice, vector in zip(notices, vectors_list, strict=False)
        }
        self.store.save_vectors(group_id, vectors)
        provider_meta = provider.meta()
        return notices, f"已使用 embedding provider {provider_meta.id} 建立语义索引"

    async def _search(
        self,
        event: AstrMessageEvent,
        query: str,
        top_k: int,
    ) -> list[dict[str, Any]]:
        group_id = self._require_group(event)
        notices = self.store.load_notices(group_id)
        if not notices:
            return []
        vectors = self.store.load_vectors(group_id)
        query_vector = None
        provider = self._embedding_provider() if vectors else None
        if provider:
            try:
                query_vector = await provider.get_embedding(query)
            except Exception as exc:
                logger.warning("群公告查询向量化失败，使用关键词检索: %s", exc)
        return search_announcements(
            query,
            notices,
            vectors=vectors,
            query_vector=query_vector,
            top_k=top_k,
        )

    def _format_search_results(self, results: list[dict[str, Any]]) -> str:
        if not results:
            return "没有找到相关群公告。"
        return "\n\n---\n\n".join(
            format_notice_brief(notice, index=index)
            for index, notice in enumerate(results, start=1)
        )

    @filter.command("初始化群公告功能")
    @filter.platform_adapter_type(filter.PlatformAdapterType.AIOCQHTTP)
    @filter.event_message_type(filter.EventMessageType.GROUP_MESSAGE)
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def init_announcements(self, event: AstrMessageEvent):
        notices, mode = await self._sync_and_embed(event)
        yield event.plain_result(
            f"群公告功能初始化完成：已同步 {len(notices)} 条公告。\n{mode}"
        )

    @filter.command("同步群公告")
    @filter.platform_adapter_type(filter.PlatformAdapterType.AIOCQHTTP)
    @filter.event_message_type(filter.EventMessageType.GROUP_MESSAGE)
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def sync_announcements(self, event: AstrMessageEvent):
        notices, mode = await self._sync_and_embed(event)
        yield event.plain_result(f"已同步 {len(notices)} 条群公告。\n{mode}")

    @filter.command("查看本地群公告")
    @filter.platform_adapter_type(filter.PlatformAdapterType.AIOCQHTTP)
    @filter.event_message_type(filter.EventMessageType.GROUP_MESSAGE)
    async def list_local_announcements(self, event: AstrMessageEvent):
        group_id = self._require_group(event)
        notices = self.store.load_notices(group_id)
        if not notices:
            yield event.plain_result(
                "本地还没有群公告缓存，请先让管理员发送：初始化群公告功能"
            )
            return
        top = notices[: int(self._cfg("search_top_k", 5) or 5)]
        yield event.plain_result(self._format_search_results(top))

    @filter.llm_tool(name="shee33_sync_group_announcements")
    async def shee33_sync_group_announcements(self, event: AstrMessageEvent) -> str:
        """同步当前群的群公告到插件本地缓存，并重建可选的语义索引。"""
        try:
            self._require_admin(event)
            notices, mode = await self._sync_and_embed(event)
            return f"已同步 {len(notices)} 条群公告。{mode}"
        except Exception as exc:
            return f"同步群公告失败：{exc}"

    @filter.llm_tool(name="shee33_publish_group_announcement")
    async def shee33_publish_group_announcement(
        self,
        event: AstrMessageEvent,
        content: str,
        image_path: str = "",
    ) -> str:
        """发布一条 QQ 群公告。没有配图时 image_path 留空，不要传 None。

        Args:
            content(string): 要发布的群公告正文。
            image_path(string): 可选的本地图片路径；没有配图时传空字符串。
        """
        try:
            self._require_admin(event)
            image_path = image_path.strip() or None
            await self.service.publish_notice(
                event, content=content, image_path=image_path
            )
            try:
                notices, mode = await self._sync_and_embed(event)
                return f"群公告已发布，并已同步本地缓存。当前缓存 {len(notices)} 条公告。{mode}"
            except Exception as sync_exc:
                return f"群公告已发布，但同步本地缓存失败：{sync_exc}"
        except Exception as exc:
            return f"发布群公告失败：{exc}"

    @filter.llm_tool(name="shee33_search_group_announcements")
    async def shee33_search_group_announcements(
        self,
        event: AstrMessageEvent,
        query: str,
    ) -> str:
        """搜索当前群本地缓存中的群公告，用于回答群友关于公告的问题。

        Args:
            query(string): 用户问题或要搜索的公告关键词。
        """
        try:
            top_k = int(self._cfg("search_top_k", 5) or 5)
            results = await self._search(event, query, top_k=top_k)
            if not results:
                return "没有找到相关群公告。若还未初始化，请让管理员先同步群公告。"
            return self._format_search_results(results)
        except Exception as exc:
            return f"搜索群公告失败：{exc}"

    @filter.llm_tool(name="shee33_replace_group_announcement")
    async def shee33_replace_group_announcement(
        self,
        event: AstrMessageEvent,
        target_hint: str,
        new_content: str,
        image_path: str = "",
    ) -> str:
        """根据自然语言线索找到旧公告，并发布一条新版公告来表达替换意图。

        Args:
            target_hint(string): 用于定位旧公告的关键词、时间、主题或用户描述。
            new_content(string): 新版群公告正文。
            image_path(string): 可选的本地图片路径；没有配图时传空字符串。
        """
        try:
            self._require_admin(event)
            if bool(self._cfg("auto_sync_before_mutation", True)):
                await self._sync_and_embed(event)
            results = await self._search(event, target_hint, top_k=1)
            if not results:
                return "没有找到要替换的旧公告。请换一个更明确的描述，或先同步群公告。"
            old_notice = results[0]
            image_path = image_path.strip() or None
            await self.service.publish_notice(
                event, content=new_content, image_path=image_path
            )
            try:
                await self._sync_and_embed(event)
            except Exception as sync_exc:
                logger.warning("替换公告后同步失败: %s", sync_exc)
            return (
                "已发布新版公告。注意：当前 NapCat 可用接口中没有发现删除/编辑旧公告 action，"
                "所以旧公告未被自动删除。\n\n匹配到的旧公告：\n"
                f"{format_notice_brief(old_notice)}"
            )
        except Exception as exc:
            return f"替换群公告失败：{exc}"

    @filter.on_llm_request()
    async def inject_announcement_context(
        self,
        event: AstrMessageEvent,
        req: ProviderRequest,
    ) -> None:
        if not bool(self._cfg("qa_enabled", True)):
            return
        if not event.get_group_id() or not req.prompt:
            return
        try:
            results = await self._search(
                event,
                req.prompt,
                top_k=int(self._cfg("qa_top_k", 3) or 3),
            )
        except Exception as exc:
            logger.warning("检索群公告上下文失败: %s", exc)
            return
        if not results:
            return
        context = "\n\n".join(
            format_notice_brief(notice, index=i) for i, notice in enumerate(results, 1)
        )
        req.system_prompt = (
            f"{req.system_prompt or ''}\n"
            "[QQ Group Announcement Context]\n"
            "下面是从本群公告缓存中检索出的少量相关公告。"
            "如果用户问题与公告有关，请优先依据这些公告回答；"
            "如果公告中没有答案，请明确说明没有在公告中找到。\n"
            f"{context}\n"
        )

    async def terminate(self):
        logger.info("better_qqgroup_announcement terminated")
