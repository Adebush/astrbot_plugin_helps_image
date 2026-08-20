"""AstrBot 插件命令列表图片渲染插件。

输入 helps 指令或通过 LLM 工具调用，渲染所有已注册插件的命令列表为图片。
不同插件之间以卡片形式视觉分隔，每个命令下方附有描述说明，并标注权限符号。
支持分页显示、自定义背景图、背景透明度调节。
"""

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.message_components import Image
from astrbot.api.star import Context, Star, register
from astrbot.core.message.message_event_result import MessageChain

# 尝试导入内部注册表，用于收集所有已注册命令
try:
    from astrbot.core.star.star import star_map
    from astrbot.core.star.star_handler import EventType, star_handlers_registry

    _HAS_REGISTRY = True
except ImportError:
    _HAS_REGISTRY = False
    star_handlers_registry = None
    EventType = None
    star_map = None

# 尝试导入权限过滤器
try:
    from astrbot.core.star.filter.permission import (
        PermissionType,
        PermissionTypeFilter,
    )

    _HAS_PERMISSION = True
except ImportError:
    _HAS_PERMISSION = False
    PermissionTypeFilter = None
    PermissionType = None


# HTML 渲染模板：flex 多列紧凑布局
HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
html, body {
    font-family: 'Microsoft YaHei', 'Noto Sans CJK SC', 'PingFang SC', sans-serif;
    position: relative;
}
body::before {
    content: '';
    position: absolute;
    inset: 0;
    z-index: 0;
    {% if background_image %}
    background-image: url('{{ background_image }}');
    background-size: cover;
    background-position: center;
    background-repeat: no-repeat;
    {% else %}
    background: linear-gradient(135deg, #2196F3 0%, #009688 100%);
    {% endif %}
    opacity: {{ bg_opacity }};
}
.wrap {
    position: relative;
    z-index: 1;
    padding: 8px 10px 10px;
}
.header { text-align: center; margin-bottom: 5px; }
.header h1 {
    color: #ffffff;
    font-size: 15px;
    font-weight: 700;
    text-shadow: 0 1px 2px rgba(0,0,0,0.25);
    display: inline;
}
.header span {
    color: rgba(255,255,255,0.8);
    font-size: 8px;
    margin-left: 4px;
}
.page-info {
    color: rgba(255,255,255,0.6);
    font-size: 8px;
    text-align: center;
    margin-bottom: 4px;
}
.cols {
    display: flex;
    gap: 4px;
    justify-content: center;
    align-items: flex-start;
}
.col {
    display: flex;
    flex-direction: column;
    gap: 3px;
    width: 210px;
    min-width: 0;
}
.card {
    background: #ffffff;
    border-radius: 4px;
    box-shadow: 0 1px 2px rgba(0,0,0,0.06);
    padding: 4px 6px;
}
.card-title {
    font-weight: 700;
    color: #2c6fd1;
    border-bottom: 1px solid #f0f0f0;
    font-size: 11px;
    margin-bottom: 1px;
    padding-bottom: 1px;
    line-height: 1.3;
}
.card-desc {
    font-size: 7px;
    color: #bbb;
    margin-bottom: 2px;
    word-break: break-all;
    line-height: 1.25;
}
.cmd { display: flex; flex-wrap: wrap; align-items: center; }
.cmd + .cmd { margin-top: 1px; }
.perm { font-weight: 700; color: #e74c3c; font-size: 9px; margin-right: 1px; }
.cmd-name {
    font-weight: 600;
    color: #333;
    background: #eef4ff;
    padding: 0 2px;
    border-radius: 2px;
    font-size: 10px;
    word-break: break-all;
    overflow-wrap: break-word;
    line-height: 1.25;
}
.cmd-alias { color: #ccc; font-size: 7px; margin-left: 2px; }
.cmd-desc {
    font-size: 7px;
    color: #999;
    margin-left: 2px;
    width: 100%;
    word-break: break-all;
    overflow-wrap: break-word;
    line-height: 1.25;
}
.empty {
    text-align: center;
    color: #ffffff;
    padding: 20px;
    font-size: 13px;
    background: rgba(255,255,255,0.1);
    border-radius: 6px;
    max-width: 320px;
    margin: 0 auto;
}
</style>
</head>
<body>
<div class="wrap">
    <div class="header">
        <h1>AstrBot 插件命令列表</h1>
        <span>共 {{ plugin_count }} 个插件 / {{ cmd_count }} 条命令</span>
    </div>
    {% if page_info %}
    <div class="page-info">{{ page_info }}</div>
    {% endif %}
    <div class="cols">
        {% for col in columns %}
        <div class="col">
            {% for plugin in col %}
            <div class="card">
                <div class="card-title">{{ plugin.name }}</div>
                {% if show_plugin_desc and plugin.desc %}
                <div class="card-desc">{{ plugin.desc }}</div>
                {% endif %}
                {% for cmd in plugin.commands %}
                <div class="cmd">
                    {% if cmd.perm %}<span class="perm">{{ cmd.perm }}</span>{% endif %}
                    <span class="cmd-name">/{{ cmd.name }}</span>
                    {% if show_alias and cmd.alias %}<span class="cmd-alias">[{{ cmd.alias }}]</span>{% endif %}
                    <div class="cmd-desc">{{ cmd.desc }}</div>
                </div>
                {% endfor %}
            </div>
            {% endfor %}
        </div>
        {% endfor %}
    </div>
    {% if not columns %}
    <div class="empty">暂无已注册的插件命令</div>
    {% endif %}
</div>
</body>
</html>
"""


@register(
    "astrbot_plugin_helps_image",
    "bush",
    "输入 helps 渲染所有插件命令列表为图片，支持 LLM 工具调用",
    "1.6.0",
    "",
)
class HelpsImagePlugin(Star):
    """渲染所有插件命令列表为图片的插件。"""

    def __init__(self, context: Context, config: AstrBotConfig = None):
        super().__init__(context)
        self.config = config or {}
        self.show_alias = self.config.get("show_alias", True)
        self.show_plugin_desc = self.config.get("show_plugin_desc", True)
        self.fallback_text = self.config.get("fallback_text", True)
        self.exclude_plugins = set(
            self.config.get("exclude_plugins", ["builtin_commands"])
        )
        self.display_mode = self.config.get("display_mode", "paged")
        self.plugins_per_page = max(
            1, self.config.get("plugins_per_page", 12)
        )
        raw_bg = self.config.get("background_image", "")
        self.background_image = raw_bg if raw_bg else None
        self.bg_opacity = max(
            0.0, min(1.0, self.config.get("background_opacity", 0.3))
        )
        self._page_sessions = {}

    # ------------------------------------------------------------------
    # 权限解析
    # ------------------------------------------------------------------

    @staticmethod
    def _get_permission_symbol(event_filters):
        """从 event_filters 中提取权限符号。"""
        if (
            not _HAS_PERMISSION
            or PermissionTypeFilter is None
            or PermissionType is None
        ):
            return "❓"

        for f in event_filters:
            if isinstance(f, PermissionTypeFilter):
                pt = f.permission_type
                if pt == PermissionType.ADMIN:
                    return "⚡"
                elif pt == PermissionType.MEMBER:
                    return ""
                else:
                    return "❓"

        return ""

    # ------------------------------------------------------------------
    # 命令收集
    # ------------------------------------------------------------------

    def _collect_all_commands(self):
        """收集所有已注册插件的命令信息。"""
        if _HAS_REGISTRY:
            return self._collect_via_registry()
        return self._collect_via_stars()

    def _collect_via_registry(self):
        """通过 star_handlers_registry 收集命令（首选方案）。"""
        plugins_map = {}

        handlers_list = []
        if star_handlers_registry is not None:
            handlers_list = getattr(star_handlers_registry, "_handlers", [])

        for handler in handlers_list:
            if handler.event_type != EventType.AdapterMessageEvent:
                continue
            if not handler.enabled:
                continue

            cmd_filter = None
            for f in handler.event_filters:
                if hasattr(f, "command_name"):
                    cmd_filter = f
                    break

            if not cmd_filter:
                continue

            module_path = handler.handler_module_path
            if module_path not in plugins_map:
                star_meta = star_map.get(module_path) if star_map else None
                if star_meta:
                    if not star_meta.activated:
                        continue
                    plugin_name = (
                        star_meta.display_name or star_meta.name or "Unknown"
                    )
                    plugin_desc = star_meta.desc or ""
                else:
                    plugin_name = "Unknown"
                    plugin_desc = ""

                if plugin_name in self.exclude_plugins:
                    continue

                plugins_map[module_path] = {
                    "name": plugin_name,
                    "desc": plugin_desc,
                    "commands": [],
                }

            parents = [
                p for p in (cmd_filter.parent_command_names or []) if p
            ]
            full_cmd = " ".join(parents + [cmd_filter.command_name])

            aliases = list(cmd_filter.alias) if cmd_filter.alias else []
            if parents:
                alias_str = ", ".join(
                    " ".join(parents + [a]) for a in aliases
                )
            else:
                alias_str = ", ".join(aliases)

            desc = handler.desc or ""
            if not desc:
                fn = handler.handler
                if fn and hasattr(fn, "__doc__") and fn.__doc__:
                    desc = fn.__doc__.strip().split("\n")[0].strip()
            if not desc:
                desc = "暂无描述"

            perm = self._get_permission_symbol(handler.event_filters)

            plugins_map[module_path]["commands"].append(
                {
                    "name": full_cmd,
                    "alias": alias_str,
                    "desc": desc,
                    "perm": perm,
                }
            )

        return list(plugins_map.values())

    def _collect_via_stars(self):
        """降级方案：通过 get_all_stars() 收集命令。"""
        plugins_data = []

        try:
            stars = self.context.get_all_stars()
        except Exception as e:
            logger.error(f"获取插件列表失败: {e}")
            return plugins_data

        for star_meta in stars:
            try:
                if hasattr(star_meta, "activated") and not star_meta.activated:
                    continue

                plugin_name = getattr(
                    star_meta, "display_name", None
                ) or getattr(star_meta, "name", "Unknown")
                plugin_desc = getattr(star_meta, "desc", "") or ""

                if plugin_name in self.exclude_plugins:
                    continue

                handlers = []
                for obj in [
                    getattr(star_meta, "star_cls", None),
                    getattr(star_meta, "star_cls_type", None),
                ]:
                    if obj is not None:
                        handlers = (
                            getattr(obj, "_star_handlers", None) or []
                        )
                        if handlers:
                            break

                if not handlers:
                    continue

                commands = []
                for handler in handlers:
                    try:
                        event_filters = getattr(
                            handler, "event_filters", []
                        )
                        handler_fn = getattr(
                            handler, "handler", None
                        ) or getattr(handler, "event_handler", None)

                        for f in event_filters:
                            cmd_name = getattr(f, "command_name", None)
                            if not cmd_name:
                                continue

                            parents = [
                                p
                                for p in (
                                    getattr(
                                        f, "parent_command_names", []
                                    )
                                    or []
                                )
                                if p
                            ]
                            full_cmd = " ".join(parents + [cmd_name])

                            aliases = list(
                                getattr(f, "alias", set()) or set()
                            )
                            if parents:
                                alias_str = ", ".join(
                                    " ".join(parents + [a])
                                    for a in aliases
                                )
                            else:
                                alias_str = ", ".join(aliases)

                            desc = getattr(handler, "desc", "") or ""
                            if not desc and handler_fn:
                                doc = getattr(handler_fn, "__doc__", None)
                                if doc:
                                    desc = (
                                        doc.strip().split("\n")[0].strip()
                                    )
                            if not desc:
                                desc = "暂无描述"

                            perm = self._get_permission_symbol(
                                event_filters
                            )

                            commands.append(
                                {
                                    "name": full_cmd,
                                    "alias": alias_str,
                                    "desc": desc,
                                    "perm": perm,
                                }
                            )
                    except Exception:
                        continue

                if commands:
                    plugins_data.append(
                        {
                            "name": plugin_name,
                            "desc": plugin_desc,
                            "commands": commands,
                        }
                    )
            except Exception:
                continue

        return plugins_data

    # ------------------------------------------------------------------
    # 分页与分栏
    # ------------------------------------------------------------------

    @staticmethod
    def _estimate_plugin_height(plugin):
        """预估单个插件卡片的高度（px，近似值）。"""
        # 标题区 ~14px，分隔线 1px，padding ~8px
        base = 14 + 1 + 8
        if plugin.get("desc"):
            base += 9
        # 每个命令：名称行 ~10px + 描述行 ~8px + 间距 ~1px
        base += len(plugin.get("commands", [])) * 19
        return base

    @staticmethod
    def _distribute_to_columns(plugins, n_columns):
        """贪心算法：将插件分配到各列，使各列高度尽量均衡。"""
        if not plugins or n_columns <= 1:
            return [plugins]

        columns = [[] for _ in range(n_columns)]
        col_heights = [0] * n_columns

        items = sorted(
            plugins,
            key=lambda p: HelpsImagePlugin._estimate_plugin_height(p),
            reverse=True,
        )

        for p in items:
            min_idx = col_heights.index(min(col_heights))
            columns[min_idx].append(p)
            col_heights[min_idx] += HelpsImagePlugin._estimate_plugin_height(p)

        return columns

    @staticmethod
    def _decide_columns(plugin_count):
        """根据插件数量决定列数。"""
        if plugin_count <= 2:
            return 1
        if plugin_count <= 5:
            return 2
        if plugin_count <= 10:
            return 3
        if plugin_count <= 16:
            return 4
        return 5

    def _paginate(self, plugins_data):
        """将插件数据分页，返回 (pages, total_plugins, total_cmds)。"""
        total_cmds = sum(len(p["commands"]) for p in plugins_data)
        total_plugins = len(plugins_data)

        if total_plugins == 0:
            return [[[]], total_plugins, total_cmds]

        if self.display_mode == "paged":
            pages = [
                plugins_data[i:i + self.plugins_per_page]
                for i in range(0, total_plugins, self.plugins_per_page)
            ]
            return [pages, total_plugins, total_cmds]
        else:
            return [[plugins_data], total_plugins, total_cmds]

    # ------------------------------------------------------------------
    # 图片渲染
    # ------------------------------------------------------------------

    async def _render_page(self, columns, plugin_count, cmd_count, page_info):
        """渲染单页图片。"""
        data = {
            "columns": columns,
            "plugin_count": plugin_count,
            "cmd_count": cmd_count,
            "show_alias": self.show_alias,
            "show_plugin_desc": self.show_plugin_desc,
            "page_info": page_info,
            "background_image": self.background_image,
            "bg_opacity": self.bg_opacity,
        }

        try:
            img_url = await self.html_render(
                HTML_TEMPLATE,
                data,
                options={
                    "type": "png",
                    "full_page": True,
                },
            )
            return img_url
        except Exception as e:
            logger.warning(f"HTML 渲染失败: {e}")
            raise

    async def _send_page(self, event, page_idx, pages, total_plugins, total_cmds):
        """发送指定页码的图片。"""
        if not pages or page_idx < 0 or page_idx >= len(pages):
            yield event.plain_result("没有更多页面了。")
            return

        page_plugins = pages[page_idx]
        n_pages = len(pages)
        page_info = f"第 {page_idx + 1}/{n_pages} 页（发送 下一页 / 上一页 切换）"
        if n_pages == 1:
            page_info = ""

        n_columns = self._decide_columns(len(page_plugins))
        columns = self._distribute_to_columns(page_plugins, n_columns)
        img = await self._render_page(
            columns, total_plugins, total_cmds, page_info
        )
        yield event.image_result(img)

    # ------------------------------------------------------------------
    # 指令处理
    # ------------------------------------------------------------------

    @filter.command("helps", alias={"插件帮助", "命令列表"})
    async def helps_command(self, event: AstrMessageEvent):
        """渲染所有插件的命令列表为图片。分页模式下只发送第一页。"""
        try:
            plugins_data = self._collect_all_commands()
            pages, total_plugins, total_cmds = self._paginate(plugins_data)
            session_key = getattr(event, "unified_msg_origin", None)

            if not pages or (len(pages) == 1 and not pages[0]):
                yield event.plain_result("暂无已注册的插件命令。")
                return

            if session_key:
                self._page_sessions[session_key] = {
                    "pages": pages,
                    "total_plugins": total_plugins,
                    "total_cmds": total_cmds,
                    "current": 0,
                }

            async for msg in self._send_page(
                event, 0, pages, total_plugins, total_cmds
            ):
                yield msg
        except Exception as e:
            logger.error(f"helps 指令渲染失败: {e}")
            yield event.plain_result(f"渲染命令列表图片失败: {e}")

    @filter.command("helps_next", alias={"下一页"})
    async def helps_next(self, event: AstrMessageEvent):
        """分页模式下发送下一页。"""
        session_key = getattr(event, "unified_msg_origin", None)
        session = self._page_sessions.get(session_key)

        if not session:
            yield event.plain_result("请先发送 helps 查看插件命令列表。")
            return

        current = session["current"]
        pages = session["pages"]

        if current + 1 >= len(pages):
            yield event.plain_result("已经是最后一页了。")
            return

        session["current"] = current + 1
        async for msg in self._send_page(
            event, current + 1,
            pages, session["total_plugins"], session["total_cmds"]
        ):
            yield msg

    @filter.command("helps_prev", alias={"上一页"})
    async def helps_prev(self, event: AstrMessageEvent):
        """分页模式下发送上一页。"""
        session_key = getattr(event, "unified_msg_origin", None)
        session = self._page_sessions.get(session_key)

        if not session:
            yield event.plain_result("请先发送 helps 查看插件命令列表。")
            return

        current = session["current"]
        pages = session["pages"]

        if current <= 0:
            yield event.plain_result("已经是第一页了。")
            return

        session["current"] = current - 1
        async for msg in self._send_page(
            event, current - 1,
            pages, session["total_plugins"], session["total_cmds"]
        ):
            yield msg

    # ------------------------------------------------------------------
    # LLM 工具
    # ------------------------------------------------------------------

    @filter.llm_tool(name="list_all_plugins")
    async def list_all_plugins_tool(self, event: AstrMessageEvent):
        """列出所有已安装的插件及其可用命令，以图片展示。分页模式下只发送第一页。"""
        try:
            plugins_data = self._collect_all_commands()
            pages, total_plugins, total_cmds = self._paginate(plugins_data)
            session_key = getattr(event, "unified_msg_origin", None)

            if not pages or (len(pages) == 1 and not pages[0]):
                return "暂无已注册的插件命令。"

            if session_key:
                self._page_sessions[session_key] = {
                    "pages": pages,
                    "total_plugins": total_plugins,
                    "total_cmds": total_cmds,
                    "current": 0,
                }

            page_plugins = pages[0]
            n_pages = len(pages)
            page_info = f"第 1/{n_pages} 页（发送 下一页 / 上一页 切换）"
            if n_pages == 1:
                page_info = ""

            n_columns = self._decide_columns(len(page_plugins))
            columns = self._distribute_to_columns(page_plugins, n_columns)
            img = await self._render_page(
                columns, total_plugins, total_cmds, page_info
            )

            if isinstance(img, str) and img.startswith("http"):
                img_comp = Image.fromURL(img)
            else:
                img_comp = Image.fromFileSystem(img)

            try:
                await event.send(MessageChain([img_comp]))
            except Exception:
                await self.context.send_message(
                    event.unified_msg_origin,
                    MessageChain([img_comp]),
                )

            if n_pages > 1:
                return f"已发送插件命令列表第 1 页，共 {n_pages} 页。发送「下一页」查看后续内容。"
            return "已发送所有插件命令列表图片。"
        except Exception as e:
            logger.error(f"list_all_plugins 工具失败: {e}")
            return f"生成插件列表图片失败: {e}"

    @filter.llm_tool(name="list_plugins_next_page")
    async def list_plugins_next_page_tool(self, event: AstrMessageEvent):
        """LLM 工具：发送下一页插件命令列表。"""
        session_key = getattr(event, "unified_msg_origin", None)
        session = self._page_sessions.get(session_key)

        if not session:
            return "请先调用 list_all_plugins 查看插件命令列表。"

        current = session["current"]
        pages = session["pages"]

        if current + 1 >= len(pages):
            return "已经是最后一页了。"

        session["current"] = current + 1
        page_plugins = pages[current + 1]
        n_pages = len(pages)
        page_info = f"第 {current + 2}/{n_pages} 页（发送 下一页 / 上一页 切换）"
        if n_pages == 1:
            page_info = ""

        n_columns = self._decide_columns(len(page_plugins))
        columns = self._distribute_to_columns(page_plugins, n_columns)
        img = await self._render_page(
            columns,
            session["total_plugins"],
            session["total_cmds"],
            page_info,
        )

        if isinstance(img, str) and img.startswith("http"):
            img_comp = Image.fromURL(img)
        else:
            img_comp = Image.fromFileSystem(img)

        try:
            await event.send(MessageChain([img_comp]))
        except Exception:
            await self.context.send_message(
                event.unified_msg_origin,
                MessageChain([img_comp]),
            )

        return f"已发送插件命令列表第 {current + 2} 页。"

    @filter.llm_tool(name="list_plugins_prev_page")
    async def list_plugins_prev_page_tool(self, event: AstrMessageEvent):
        """LLM 工具：发送上一页插件命令列表。"""
        session_key = getattr(event, "unified_msg_origin", None)
        session = self._page_sessions.get(session_key)

        if not session:
            return "请先调用 list_all_plugins 查看插件命令列表。"

        current = session["current"]
        pages = session["pages"]

        if current <= 0:
            return "已经是第一页了。"

        session["current"] = current - 1
        page_plugins = pages[current - 1]
        n_pages = len(pages)
        page_info = f"第 {current}/{n_pages} 页（发送 下一页 / 上一页 切换）"
        if n_pages == 1:
            page_info = ""

        n_columns = self._decide_columns(len(page_plugins))
        columns = self._distribute_to_columns(page_plugins, n_columns)
        img = await self._render_page(
            columns,
            session["total_plugins"],
            session["total_cmds"],
            page_info,
        )

        if isinstance(img, str) and img.startswith("http"):
            img_comp = Image.fromURL(img)
        else:
            img_comp = Image.fromFileSystem(img)

        try:
            await event.send(MessageChain([img_comp]))
        except Exception:
            await self.context.send_message(
                event.unified_msg_origin,
                MessageChain([img_comp]),
            )

        return f"已发送插件命令列表第 {current} 页。"

    async def terminate(self):
        """插件卸载时调用。"""
        self._page_sessions.clear()
        return