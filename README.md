# better_qqgroup_announcement

让 AstrBot 在 NapCat / aiocqhttp 平台上用自然语言管理 QQ 群公告，并把公告内容作为群聊问答上下文。

## 功能

- 初始化、同步当前 QQ 群公告到插件本地数据目录。
- 通过 LLM Tools 发布、搜索、同步、替换群公告，工具名均以 `shee33_` 开头。
- 使用关键词检索和可选 Embedding 检索公告内容。
- 在群友提问时自动检索相关公告，并注入少量公告上下文供 LLM 回答。
- 发布纯文字公告时不会传空图片字段，避免 NapCat `Expected string` 类型错误。
- 发布公告时默认关闭“需群成员确认收到”。

## 使用前准备

1. 在 AstrBot 中启用 aiocqhttp / NapCat 平台适配器。
2. 推荐在 AstrBot 系统页面配置 Embedding Provider，例如 `text-embedding-v4`。
3. 安装并启用本插件后，在目标群中由管理员发送初始化命令。

## 固定命令

以下命令需要通过 AstrBot 的唤醒方式触发，例如 `@机器人 初始化群公告功能`。

- `初始化群公告功能`：拉取当前群全部公告，保存本地缓存，并建立可选语义索引。
- `同步群公告`：重新拉取当前群公告，适合其他管理员手动修改公告后刷新缓存。
- `查看本地群公告`：查看当前群本地缓存中的公告摘要。

## 自然语言能力

插件注册了以下 LLM Tools：

- `shee33_sync_group_announcements`
- `shee33_publish_group_announcement`
- `shee33_search_group_announcements`
- `shee33_replace_group_announcement`

示例：

- `@机器人 帮我发布一条群公告，内容是“明天上午十点开会”，不需要配图。`
- `@机器人 群公告里有没有说报名截止时间？`
- `@机器人 同步一下群公告。`

## 数据存储

插件运行数据会保存到 AstrBot 的插件数据目录，不会写入插件源码目录。每个群会维护独立缓存：

```text
groups/<群号>/notices.json
groups/<群号>/vectors.json
groups/<群号>/images/
```

## 注意事项

- 本插件面向 NapCat / aiocqhttp 平台开发，依赖 OneBot 扩展 action `_get_group_notice` 和 `_send_group_notice`。
- 当前未发现稳定可用的 NapCat 群公告删除/编辑 action，因此“替换公告”会发布新版公告，但不会自动删除旧公告。
- 如果没有可用 Embedding Provider，插件会自动回退到关键词检索。
- 插件仓库不包含大体积静态资源，发布到插件市场时的源码 zip 应远小于 16MB 限制。
