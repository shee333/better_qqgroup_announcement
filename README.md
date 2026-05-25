# better_qqgroup_announcement

AstrBot plugin for smarter QQ group announcements on NapCat/aiocqhttp.

## Features

- Initialize and sync QQ group announcements into local plugin data.
- Publish announcements through LLM tools whose names start with `shee33_`.
- Search local announcements with keyword matching and optional embedding retrieval.
- Inject relevant announcements into LLM requests so the bot can answer group questions with announcement context.

## Commands

- `初始化群公告功能`
- `同步群公告`
- `查看本地群公告`

## LLM tools

- `shee33_sync_group_announcements`
- `shee33_publish_group_announcement`
- `shee33_search_group_announcements`
- `shee33_replace_group_announcement`

Persistent data is stored under AstrBot's plugin data directory, not in this source directory.
