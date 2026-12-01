import re
from collections import Counter
from enum import Enum
from typing import Literal

import discord
from discord import app_commands, ui
from discord.ext import commands
from discord.ext.commands import BucketType
from emoji import demojize, emoji_list

from .. import (
    BotU,
    ButtonPaginatorV2,
    CogU,
    ContextU,
    Cooldown,
    CustomBaseViewV2,
    activity_line,
    command,
    create_paginator_v2,
    dchyperlink,
    dctimestamp,
    display_roles,
    emojidict,
    format_discord_date,
    guild_features,
    hybrid_command,
    misc_flag_descriptions,
    role_icon_markup,
    unmapped_public_flag_bits,
    user_flag_descriptions,
    user_nameplate,
    user_profile_url,
    utcnow,
)

# Flags the public badge lookup shows as emoji. Mirrors the badge map used by the bots.
badges_to_emoji: dict[str, str | None] = {
    "partner": emojidict.get("partner"),
    "verified_bot_developer": emojidict.get("verified_bot_developer"),
    "hypesquad_balance": emojidict.get("hypesquad_balance"),
    "hypesquad_bravery": emojidict.get("hypesquad_bravery"),
    "hypesquad_brilliance": emojidict.get("hypesquad_brilliance"),
    "bug_hunter": emojidict.get("bug_hunter"),
    "hypesquad": emojidict.get("hypesquad"),
    "early_supporter": emojidict.get("early_supporter"),
    "bug_hunter_level_2": emojidict.get("bug_hunter_level_2"),
    "staff": emojidict.get("staff"),
    "discord_certified_moderator": emojidict.get("discord_certified_moderator"),
    "active_developer": emojidict.get("active_developer"),
}


def _com(n: int) -> str:
    """Thousands-separated integer, e.g. 1234 -> '1,234'."""
    return f"{n:,}"


def format_percentage(n: float) -> str:
    """Whole-number percentage, e.g. 0.123 -> '12%'."""
    return f"{n:.0%}"


NSFW_LEVEL_COLORS: dict[discord.NSFWLevel, str] = {
    discord.NSFWLevel.default: emojidict.get("white_circle", "\U000026aa"),
    discord.NSFWLevel.safe: emojidict.get("green_circle", "\U0001f7e2"),
    discord.NSFWLevel.age_restricted: emojidict.get("orange_circle", "\U0001f7e0"),
    discord.NSFWLevel.explicit: emojidict.get("red_circle", "\U0001f534"),
}

# matches client
CONTENT_FILTER_COLORS: dict[discord.ContentFilter, str] = {
    discord.ContentFilter.disabled: emojidict.get("white_circle", "\U000026aa"),
    discord.ContentFilter.no_role: emojidict.get("yellow_circle", "\U0001f7e1"),
    discord.ContentFilter.all_members: emojidict.get(
        "red_circle", "\U0001f534"
    ),  # filter is off = red?
}

# matches client
VERIFICATION_LEVEL_COLORS: dict[discord.VerificationLevel, str] = {
    # discord.VerificationLevel.u there is an unknwon one somehwere
    discord.VerificationLevel.none: emojidict.get("white_circle", "\U000026aa"),
    discord.VerificationLevel.low: emojidict.get("green_circle", "\U0001f7e2"),
    discord.VerificationLevel.medium: emojidict.get("yellow_circle", "\U0001f7e1"),
    discord.VerificationLevel.high: emojidict.get("orange_circle", "\U0001f7e0"),
    discord.VerificationLevel.highest: emojidict.get("red_circle", "\U0001f534"),
}

# matches client (checkbox )
MFA_LEVEL_COLORS: dict[discord.MFALevel, str] = {
    discord.MFALevel.disabled: emojidict.get("green_circle", "\U0001f7e2"),
    discord.MFALevel.require_2fa: emojidict.get("red_circle", "\U0001f534"),
}


def format_enum_with_color(value: Enum, color_map: dict[discord.Enum, str]) -> str:
    color = color_map.get(value, emojidict.get("white_circle", "\u26aa"))
    return f"`{value.name.replace('_', ' ').title()}` {color}"


# base unicode emoji for the clan tag; a per-clan badge would need a custom app emoji
CLAN_TAG_EMOJI = "\U0001f3f7️"


def guess_nitro_status(user: discord.Member | discord.User) -> bool | None:
    """Guesses whether a user has nitro or not.
    Server boosting or an animated avatar/banner means they have nitro. Nitro users can
    also have neither, so the absence of those signals is not proof of anything: returns None.

    Parameters
    ----------
    user : discord.Member | discord.User
        The user to check for nitro status.

    Returns
    -------
    bool | None
        True if the user has nitro, None if unsure. Never False.
    """
    if isinstance(user, discord.Member) and user.premium_since is not None:
        return True

    animated = [
        asset
        for asset in (user.avatar, user.banner)
        if asset is not None and asset.is_animated()
    ]
    if animated:
        return True
    return None


def nitro_status(user: discord.Member | discord.User) -> str:
    """
    Guess whether a user has Discord Nitro based on their profile features.
    Returns "Yes", "No", "Unsure", or "Unknown".
    """
    status = guess_nitro_status(user)
    if status is True:
        return "Yes"
    elif status is False:
        return "No"
    elif status is None:
        return "Unsure"
    else:
        return "Unknown"


def _user_obj(user: discord.Member | discord.User) -> discord.User:
    """Returns the underlying User object from a Member or User.
    Member does not expose accent colour or collectibles; the wrapped User does
    """
    return user._user if isinstance(user, discord.Member) else user


def _section(children: list[discord.ui.Item], title: str, body: str | None) -> None:
    """Adds a separator and a titled text block to a container's children. Skips empty bodies."""
    if not body:
        return
    children.append(ui.Separator())
    children.append(ui.TextDisplay(f"### {title}\n{body}"))


# Guild-level permissions worth surfacing in userinfo. Administrator overrides the rest.
KEY_PERMISSIONS = (
    "manage_guild",
    "manage_roles",
    "manage_channels",
    "manage_webhooks",
    "manage_messages",
    "manage_nicknames",
    "kick_members",
    "ban_members",
    "moderate_members",
    "mention_everyone",
    "view_audit_log",
)


def _key_permission_names(perms: discord.Permissions) -> str | None:
    """Returns the key permissions as a comma-separated string, or None if there are none."""
    if perms.administrator:
        return "Administrator"
    names = [p.replace("_", " ").title() for p in KEY_PERMISSIONS if getattr(perms, p)]
    return ", ".join(names) or None


ROLE_MENTION_RE = re.compile(r"<@&(\d+)>")
CHANNEL_MENTION_RE = re.compile(r"<#(\d+)>")
CUSTOM_EMOJI_RE = re.compile(r"<(a?):(\w{1,32}):(\d+)>")
# three entries fit well under Discord's 4000 characters of text per message, plus the page buttons
EMOJI_INFO_PER_PAGE = 3
EMOJI_INFO_MAX = 10


def _parse_mention_id(text: str, mention_re: re.Pattern[str]) -> int | None:
    """Returns the ID from a mention matching mention_re or a raw ID, or None if neither."""
    text = text.strip()
    match = mention_re.fullmatch(text)
    if match:
        return int(match.group(1))
    return int(text) if text.isdecimal() else None


def _parse_role_id(text: str) -> int | None:
    """Returns the role ID from a role mention or a raw ID, or None if neither."""
    return _parse_mention_id(text, ROLE_MENTION_RE)


EVENT_URL_RE = re.compile(r"(?:https?://)?(?:www\.)?discord(?:app)?\.com/events/(\d+)/(\d+)")


def _parse_event_ref(text: str) -> tuple[int | None, int | None]:
    """Returns (guild_id, event_id) from an event link, (None, event_id) from a raw ID, or (None, None)."""
    text = text.strip()
    match = EVENT_URL_RE.fullmatch(text)
    if match:
        return int(match.group(1)), int(match.group(2))
    return None, int(text) if text.isdecimal() else None


async def _is_member(guild: discord.Guild, user_id: int) -> bool:
    """Checks membership from the cache first, then the API, since the member cache can be incomplete."""
    if guild.get_member(user_id) is not None:
        return True
    try:
        await guild.fetch_member(user_id)
    except discord.NotFound:
        return False
    return True


def _yes_no(value: bool) -> str:
    return "Yes" if value else "No"


def _unicode_emoji_parts(text: str) -> list[str] | None:
    """Splits text into its emoji if it is made of emoji only, otherwise returns None."""
    parts = [match["emoji"] for match in emoji_list(text)]
    return parts if parts and "".join(parts) == text else None


def _unicode_emoji_display(char: str) -> ui.TextDisplay:
    codepoints = " ".join(f"U+{ord(c):04X}" for c in char)
    return ui.TextDisplay(
        f"# {char}\n**Name:** `{demojize(char)}`\n**Codepoints:** `{codepoints}`"
    )


def _info_view(
    children: list[discord.ui.Item], requester: discord.abc.User
) -> CustomBaseViewV2:
    """Wraps children in a container with a 'requested by' footer."""
    children.append(ui.Separator())
    children.append(ui.TextDisplay(f"-# Requested by {requester} (`{requester.id}`)"))
    view = CustomBaseViewV2()
    view.add_item(ui.Container(*children, accent_colour=discord.Color.blurple()))
    return view


def _emoji_children(obj: discord.Emoji | discord.PartialEmoji) -> list[discord.ui.Item]:
    """Builds the display items for a custom emoji. A PartialEmoji is one the bot can't see in any server."""
    children: list[discord.ui.Item] = [
        ui.Section(
            ui.TextDisplay(f"# {obj.name}"), accessory=ui.Thumbnail(media=obj.url)
        )
    ]
    info_lines = [
        f"**Preview:** {obj}",
        f"**ID:** `{obj.id}`",
        f"**Animated:** {_yes_no(obj.animated)}",
        f"**Created:** {format_discord_date(obj.created_at)}",
    ]
    if isinstance(obj, discord.Emoji):
        guild = obj.guild
        server = (
            f"{discord.utils.escape_markdown(guild.name)} (`{guild.id}`)"
            if guild
            else f"`{obj.guild_id}`"
        )
        info_lines += [
            f"**Server:** {server}",
            f"**Available:** {_yes_no(obj.available)}",
            f"**Managed:** {_yes_no(obj.managed)}",
            f"**Requires Colons:** {_yes_no(obj.require_colons)}",
        ]
        if obj.roles:
            info_lines.append(
                f"**Restricted To Roles:** {', '.join(role.mention for role in obj.roles)}"
            )
        if obj.user is not None:
            info_lines.append(f"**Uploaded By:** {obj.user} (`{obj.user.id}`)")
    else:
        info_lines.append("**Server:** Not in a server I can see")
    _section(children, "Emoji Info", "\n".join(info_lines))
    return children


def _sticker_children(sticker: discord.Sticker) -> list[discord.ui.Item]:
    """Builds the display items for a sticker, either a server sticker or a standard (pack) sticker."""
    children: list[discord.ui.Item] = [
        ui.Section(
            ui.TextDisplay(f"# {discord.utils.escape_markdown(sticker.name)}"),
            accessory=ui.Thumbnail(media=sticker.url),
        )
    ]
    info_lines = [
        f"**ID:** `{sticker.id}`",
        f"**Format:** {sticker.format.name.upper()}",
        f"**Created:** {format_discord_date(sticker.created_at)}",
    ]
    if isinstance(sticker, discord.GuildSticker):
        guild = sticker.guild
        server = (
            f"{discord.utils.escape_markdown(guild.name)} (`{guild.id}`)"
            if guild
            else f"`{sticker.guild_id}`"
        )
        info_lines += [
            "**Type:** Server",
            f"**Server:** {server}",
            f"**Tag:** {sticker.emoji}",
            f"**Available:** {_yes_no(sticker.available)}",
        ]
        if sticker.user is not None:
            info_lines.append(f"**Uploaded By:** {sticker.user} (`{sticker.user.id}`)")
    elif isinstance(sticker, discord.StandardSticker):
        info_lines += ["**Type:** Standard", f"**Pack ID:** `{sticker.pack_id}`"]
    _section(children, "Sticker Info", "\n".join(info_lines))
    _section(children, "Description", sticker.description)
    return children


class PublicInfoCommands(CogU, name="Info Commands"):
    """Public info commands: userinfo, guildinfo, roleinfo, channelinfo, emojiinfo, badges and the User Info context menu.

    Options, chosen by the bot that loads the cog:

    - ``slash``: register the commands as slash commands. ``False`` keeps them prefix-only.
      The User Info context menu is app-only, so it is only registered when ``slash`` is ``True``.
    - ``owner_only``: only the bot owner can run the commands, as prefix or slash.
    """

    def __init__(self, bot: BotU, *, slash: bool = True, owner_only: bool = False):
        self.bot = bot
        self.slash = slash
        self.owner_only = owner_only

        for cmd in self.__cog_commands__:
            # a hybrid command only reaches the slash tree through app_command, so clearing it keeps it prefix-only
            if not slash and hasattr(cmd, "app_command"):
                cmd.app_command = None
            if owner_only:
                cmd.add_check(self._check_owner_prefix)
                if getattr(cmd, "app_command", None) is not None:
                    cmd.app_command.add_check(self._check_owner_slash)

        self.userinfo_context_menu: app_commands.ContextMenu | None = None
        if slash:
            self.userinfo_context_menu = app_commands.ContextMenu(
                name="User Info",
                callback=self.userinfo_context_menu_callback,
                allowed_contexts=app_commands.AppCommandContext(
                    guild=True, dm_channel=True, private_channel=True
                ),
                allowed_installs=app_commands.AppInstallationType(guild=True, user=True),
            )
            if owner_only:
                self.userinfo_context_menu.add_check(self._check_owner_slash)

            try:
                self.bot.tree.add_command(self.userinfo_context_menu)
            except app_commands.CommandAlreadyRegistered:
                pass

    def cog_unload(self):
        if self.userinfo_context_menu is not None:
            self.bot.tree.remove_command(
                self.userinfo_context_menu.name,
                type=self.userinfo_context_menu.type,
            )
        return super().cog_unload()

    async def _check_owner_prefix(self, ctx: ContextU) -> bool:
        if not await self.bot.is_owner(ctx.author):
            raise commands.NotOwner("Only the bot owner can use this command.")
        return True

    async def _check_owner_slash(self, interaction: discord.Interaction) -> bool:
        if not await self.bot.is_owner(interaction.user):
            raise app_commands.CheckFailure("Only the bot owner can use this command.")
        return True

    async def _find_invite_registry(self, *, guild_id: int | None = None, invite_code: str | None = None):
        """Looks up a stored invite through the Invites cog. Returns None when that cog or its lookup isn't there."""
        finder = getattr(self.bot.get_cog("Invites"), "find_invite_registry", None)
        if finder is None:
            return None
        return await finder(guild_id=guild_id, invite_code=invite_code)

    async def _sync_expression_registry_from_guild(
        self, guild_like: object, *, source: str
    ) -> None:
        cog = self.bot.get_cog("Guild Expressions")
        if cog is None:
            return

        sync_method = getattr(cog, "sync_registry_from_guild_data", None)
        if sync_method is None:
            return

        try:
            await sync_method(guild_like, source=source)
        except Exception:
            return

    async def _resolve_guild_guess_from_id(self, guild_id: int):
        invite_registry = None
        resolved_invite = None
        partial_invite_guild = None

        guild = None
        try:
            guild = await self.bot.get_or_fetch_guild(guild_id)
        except Exception:
            guild = None

        invite_registry = await self._find_invite_registry(guild_id=guild_id)

        if invite_registry is not None:
            try:
                resolved_invite = await self.bot.fetch_invite(
                    invite_registry.invite_code,
                    with_counts=True,
                    with_expiration=True,
                )
            except discord.DiscordException:
                resolved_invite = None

            if resolved_invite and getattr(resolved_invite, "guild", None):
                partial_invite_guild = resolved_invite.guild

        if guild is None:
            preview_target_id = getattr(partial_invite_guild, "id", guild_id)
            guild_preview = None

            try:
                if preview_target_id is not None:
                    guild_preview = await self.bot.fetch_guild_preview(
                        preview_target_id
                    )
            except Exception:
                guild_preview = None

            if guild_preview:
                guild = guild_preview
            elif partial_invite_guild is not None:
                guild = partial_invite_guild

        return guild, invite_registry, resolved_invite

    @command(
        name="badges",
        description="Get the badges (public flags) of a user.",
        aliases=["flags"],
    )
    # @commands.is_owner()
    @Cooldown(1, 5, BucketType.user)
    # @app_commands.describe(user="The user to get badges for.", public_flags="The public flags integer value to decode. Dev only.", show_all="Show all possible badges, including those not set on the user.")
    async def flags(
        self,
        ctx: ContextU,
        user: discord.User | None = None,
        public_flags: int | None = None,
        show_all: Literal["all", "showall"] | None = None,
    ):
        await ctx.defer()

        if user:
            flags: int = user.public_flags.value
        elif public_flags:
            flags: int = public_flags
        elif show_all:
            flags: int = -1
        else:
            return await ctx.reply("No user or flags provided.")

        e = discord.Embed()

        if show_all:
            flag_kwargs = {
                k: True for k, _ in discord.PublicUserFlags.VALID_FLAGS.items()
            }
            flags_obj = discord.PublicUserFlags(**flag_kwargs)
        else:
            flags_obj = discord.PublicUserFlags._from_value(
                flags
            )  # can't use it like a normal enum

        set_flags = {flag for flag, value in flags_obj if value}
        subset_flags = set_flags & badges_to_emoji.keys()
        badges: list[str] = [badges_to_emoji[flag] for flag in subset_flags]

        if user:
            if ctx.guild is not None and ctx.guild.owner_id == user.id:
                badges.append(emojidict.get("owner"))

            if (
                ctx.guild is not None
                and isinstance(user, discord.Member)
                and user.premium_since is not None
            ):
                badges.append(emojidict.get("booster"))

        if badges:
            desc = "".join([x for x in badges if x])
            desc += "\n\n" + "\n".join(
                f"{badges_to_emoji[flag]} `{user_flag_descriptions[flag]}`"
                for flag in subset_flags
            )
            e.description = desc

        remaining_flags = (set_flags - subset_flags) & misc_flag_descriptions.keys()
        if remaining_flags:
            e.add_field(
                name="Public Flags",
                value="\n".join(
                    f"{misc_flag_descriptions[flag]}" for flag in remaining_flags
                ),
                inline=False,
            )

        if public_flags:
            value_description = f"Value: `{flags_obj.value}`"
        elif user:
            value_description = f"@{user}"
        elif show_all:
            value_description = "All Possible Flags"
        else:
            value_description = "No user or flags provided."

        e.title = f"Flags for {value_description}"

        await ctx.reply(embed=e)

    async def _build_userinfo_view(
        self,
        *,
        requester: discord.Member | discord.User,
        guild: discord.Guild | None,
        user: discord.Member | discord.User,
    ) -> CustomBaseViewV2:
        roles = (
            display_roles(user.roles)
            if guild is not None and isinstance(user, discord.Member)
            else []
        )

        clan_str = "`None`"
        clan_icon_url = None
        clan_description = None
        primary_guild = getattr(_user_obj(user), "primary_guild", None)

        if primary_guild is not None:
            guild_id = getattr(primary_guild, "id", None)
            guild_tag = getattr(primary_guild, "tag", None) or "Unknown"
            guild_name = getattr(primary_guild, "name", None)

            invite_url = None
            if getattr(primary_guild, "identity_enabled", False) and guild_id:
                (
                    clan_guild,
                    invite_registry,
                    _,
                ) = await self._resolve_guild_guess_from_id(guild_id)

                if clan_guild is not None:
                    guild_name = getattr(clan_guild, "name", None) or guild_name
                    guild_id = getattr(clan_guild, "id", guild_id)

                    vanity_url = getattr(clan_guild, "vanity_url", None)
                    if vanity_url:
                        invite_url = vanity_url

                    clan_icon = getattr(clan_guild, "icon", None)
                    clan_icon_url = clan_icon.url if clan_icon is not None else None
                    clan_description = getattr(clan_guild, "description", None)

                if not invite_url and invite_registry is not None:
                    invite_url = (
                        invite_registry.invite_url
                        or f"https://discord.gg/{invite_registry.invite_code}"
                    )

            display_guild_name = guild_name or "Unknown"
            if invite_url:
                clan_name_value = dchyperlink(
                    invite_url,
                    discord.utils.escape_markdown(display_guild_name),
                    hovertext="Click me to join this server",
                )
            else:
                clan_name_value = f"`{display_guild_name}`"

            clan_str = f"{CLAN_TAG_EMOJI} `{guild_tag}` - {clan_name_value}"
            if guild_id:
                clan_str += f" `{guild_id}`"
            if clan_description:
                clan_str += f"\n{discord.utils.escape_markdown(clan_description[:300])}"

        joined_value = None
        if hasattr(user, "joined_at"):  # provided if guild is not none
            joined_value = f"{dctimestamp(user.joined_at, 'f')} ({dctimestamp(user.joined_at, 'R')})"

        created_value = format_discord_date(user.created_at)

        set_flags = {flag for flag, value in user.public_flags if value}
        unmapped_bits = unmapped_public_flag_bits(user.public_flags.value)
        if unmapped_bits:
            self.logger.info(
                "Unmapped public flag bits %s on user %s (value %s)",
                unmapped_bits,
                user.id,
                user.public_flags.value,
            )
        subset_flags = set_flags & badges_to_emoji.keys()
        badges: list[str] = [
            badges_to_emoji[flag] if badges_to_emoji[flag] else "\U00002753"
            for flag in subset_flags
        ] or []

        if guild is not None and guild.owner_id == user.id:
            badges.append(emojidict.get("owner", "\U00002753"))

        if (
            guild is not None
            and isinstance(user, discord.Member)
            and user.premium_since is not None
        ):
            badges.append(emojidict.get("booster", "\U0001f4b2"))

        boosted_value = None
        if (
            guild is not None
            and isinstance(user, discord.Member)
            and user.premium_since is not None
        ):
            boosted_value = format_discord_date(user.premium_since)

        badges_value = "".join(badges) if badges else None

        voice_value = None
        if (
            guild is not None
            and isinstance(user, discord.Member)
            and user.voice is not None
            and user.voice.channel is not None
        ):
            vc = user.voice.channel
            other_people = len(vc.members) - 1
            voice_value = (
                f"{vc.name} with {other_people} others"
                if other_people
                else f"{vc.name} by themselves"
            )

        roles_value = None
        if roles:
            roles_value = (
                ", ".join(f"{role_icon_markup(role)}{role.mention}" for role in roles)
                if len(roles) < 10
                else f"{_com(len(roles))} roles"
            )

        remaining_flags = (set_flags - subset_flags) & misc_flag_descriptions.keys()
        public_flags_value = None
        if remaining_flags:
            public_flags_value = "\n".join(
                misc_flag_descriptions[flag] for flag in remaining_flags
            )

        user_obj = _user_obj(user)
        accent_color = user_obj.accent_colour
        if (
            accent_color is None
            and isinstance(user, discord.Member)
            and user.colour.value
        ):
            accent_color = user.colour
        if accent_color is None:
            accent_color = discord.Color.blurple()

        mutual_guilds_value = None
        if user.mutual_guilds:
            all_guilds = sorted(
                user.mutual_guilds, key=lambda g: g.me.joined_at or g.created_at
            )
            mutual_guilds = [
                f"`{guild.name}` (`{guild.id}`)" for guild in all_guilds[:10]
            ]
            if len(all_guilds) > 10:
                mutual_guilds.append(f"And {len(all_guilds) - 10} more...")
            mutual_guilds_value = "\n".join(mutual_guilds)

        title_text = f"# {discord.utils.escape_markdown(str(user))}"
        requested_by_text = f"-# Requested by {requester} (`{requester.id}`)"

        info_lines = [
            f"**ID:** `{user.id}`",
            f"**Account Created:** {created_value}",
        ]
        account_types = [
            label
            for label, is_set in (("Bot", user_obj.bot), ("System", user_obj.system))
            if is_set
        ]
        if account_types:
            info_lines.append(f"**Account Type:** {', '.join(account_types)}")
        if joined_value:
            info_lines.append(f"**Joined Server:** {joined_value}")
        if boosted_value:
            info_lines.append(f"**Boosted:** {boosted_value}")
        if voice_value:
            info_lines.append(f"**Voice:** {voice_value}")
        if user_obj.global_name:
            info_lines.append(
                f"**Display Name:** {discord.utils.escape_markdown(user_obj.global_name)}"
            )
        if isinstance(user, discord.Member) and user.nick:
            info_lines.append(
                f"**Nickname:** {discord.utils.escape_markdown(user.nick)}"
            )
        if (
            isinstance(user, discord.Member)
            and user.timed_out_until
            and user.timed_out_until > utcnow()
        ):
            info_lines.append(
                f"**Timed Out Until:** {format_discord_date(user.timed_out_until)}"
            )
        info_lines.append(f"**Nitro:** {nitro_status(user)}")

        children: list[discord.ui.Item] = []
        children.append(
            ui.Section(
                ui.TextDisplay(title_text),
                accessory=ui.Thumbnail(media=user_obj.display_avatar.url),
            )
        )

        _section(children, "User Info", "\n".join(info_lines))

        clan_text = ui.TextDisplay("### Primary Guild/Clan\n" + clan_str)
        children.append(ui.Separator())
        if clan_icon_url is not None:
            children.append(
                ui.Section(clan_text, accessory=ui.Thumbnail(media=clan_icon_url))
            )
        else:
            children.append(clan_text)

        if isinstance(user, discord.Member) and self.bot.intents.presences:
            presence_lines = [f"**Status:** {user.status.name.title()}"]
            platforms = [
                f"{label} {status.name}"
                for label, status in (
                    ("Desktop", user.desktop_status),
                    ("Mobile", user.mobile_status),
                    ("Web", user.web_status),
                )
                if status != discord.Status.offline
            ]
            if platforms:
                presence_lines.append(f"**Platforms:** {', '.join(platforms)}")
            presence_lines.extend(
                f"- {activity_line(activity)}" for activity in user.activities
            )
            _section(children, "Presence", "\n".join(presence_lines))

        _section(children, "Badges", badges_value)
        _section(children, "Public Flags", public_flags_value)
        _section(children, "Roles", roles_value)

        if isinstance(user, discord.Member):
            _section(
                children,
                "Key Permissions",
                _key_permission_names(user.guild_permissions),
            )

        appearance_lines = []
        if user_obj.accent_colour is not None:
            appearance_lines.append(
                f"**Accent:** `#{user_obj.accent_colour.value:06x}`"
            )

        gallery_items: list[discord.MediaGalleryItem] = []
        if user.banner is not None:
            gallery_items.append(
                discord.MediaGalleryItem(media=user.banner.url, description="Banner")
            )
        if user.avatar_decoration is not None:
            gallery_items.append(
                discord.MediaGalleryItem(
                    media=user.avatar_decoration.url, description="Avatar Decoration"
                )
            )
        nameplate = user_nameplate(user_obj)
        if nameplate is not None:
            gallery_items.append(
                discord.MediaGalleryItem(
                    media=nameplate.static.url, description="Nameplate"
                )
            )

        if appearance_lines or gallery_items:
            children.append(ui.Separator())
            # heading only when there are no lines: the gallery below it is labelled by the heading
            children.append(
                ui.TextDisplay("\n".join(["### Appearance", *appearance_lines]))
            )
            if gallery_items:
                children.append(ui.MediaGallery(*gallery_items[:10]))

        if await self.bot.is_owner(requester) and mutual_guilds_value:
            _section(children, "Mutual Guilds", mutual_guilds_value)

        if isinstance(user, discord.Member) and user.guild_avatar is not None:
            children.append(ui.Separator())
            children.append(
                ui.Section(
                    ui.TextDisplay("### Server Avatar"),
                    accessory=ui.Thumbnail(media=user.guild_avatar.url),
                )
            )

        if guild is not None and isinstance(user, discord.User):
            _section(children, "Note", "This member is not in this server.")

        action_row = ui.ActionRow()
        action_row.add_item(
            ui.Button(
                label="Open Profile",
                style=discord.ButtonStyle.link,
                url=user_profile_url(user),
            )
        )
        children.append(ui.Separator())
        children.append(action_row)

        children.append(ui.Separator())
        children.append(ui.TextDisplay(requested_by_text))

        container = ui.Container(*children, accent_colour=accent_color)
        view = CustomBaseViewV2()
        view.add_item(container)
        return view

    async def userinfo_context_menu_callback(
        self, interaction: discord.Interaction, user: discord.Member | discord.User
    ):
        await interaction.response.defer(ephemeral=True)

        # if interaction.guild is None:
        #     await interaction.response.send_message('This command can only be used in a server.', ephemeral=True)
        #     return

        view = await self._build_userinfo_view(
            requester=interaction.user,
            guild=interaction.guild,
            user=user,
        )
        await interaction.followup.send(view=view, ephemeral=True)

    @hybrid_command(
        name="userinfo",
        description="Get information about a user.",
        aliases=["info", "uinfo"],
    )
    @commands.guild_only()
    @Cooldown(1, 5, BucketType.user)
    @app_commands.describe(user="The user to get information about. Defaults to you.")
    async def userinfo(
        self, ctx: ContextU, *, user: discord.Member | discord.User = commands.Author
    ):
        """Shows info about a user."""
        await ctx.defer(ephemeral=True)
        view = await self._build_userinfo_view(
            requester=ctx.author, guild=ctx.guild, user=user
        )
        await ctx.reply(view=view)

    @hybrid_command(
        name="guildinfo",
        description="Get information about the server/guild.",
        aliases=["serverinfo", "ginfo"],
    )
    # @commands.is_owner()
    @Cooldown(1, 5, BucketType.user)
    @app_commands.describe(guild_str="Guild ID or Vanity URL.")
    @app_commands.allowed_installs(guilds=True, users=True)
    @app_commands.allowed_contexts(guilds=True, dms=True, private_channels=True)
    # async def serverinfo(self, ctx: ContextU, *, guild_id: Optional[int] = None):
    async def guildinfo(self, ctx: ContextU, *, guild_str: str | None = None):
        """Shows info about the current server."""
        await ctx.defer(ephemeral=True)

        guild_id: int | None = None

        if guild_str is not None:
            if guild_str.isnumeric():
                guild_id = int(guild_str)
            else:
                # vanity URL/invite code
                guild_id = None

        partial_invite_guild = None
        resolved_invite = None
        invite_registry = None

        is_user_app_usage = (
            ctx.interaction is not None and ctx.interaction.is_user_integration()
        )

        if (
            guild_id is not None
            and await self.bot.is_owner(ctx.author)
            or (guild_str and not guild_str.isnumeric())
        ):
            if guild_id is not None:
                invite_registry = await self._find_invite_registry(guild_id=guild_id)
            elif guild_str:
                invite_registry = await self._find_invite_registry(invite_code=guild_str.strip())

            if invite_registry is not None:
                invite_code = invite_registry.invite_code
            elif guild_str and not guild_str.isnumeric():
                invite_code = guild_str.strip()
            else:
                invite_code = None

            if invite_code:
                try:
                    resolved_invite = await self.bot.fetch_invite(
                        invite_code,
                        with_counts=True,
                        with_expiration=True,
                    )
                except discord.DiscordException:
                    resolved_invite = None

                if resolved_invite and getattr(resolved_invite, "guild", None):
                    partial_invite_guild = resolved_invite.guild
                else:
                    partial_invite_guild = None

                # add resolved invite to registry for future lookups, sourced from serverinfo command
                if resolved_invite:
                    invites_cog = self.bot.get_cog("Invites")
                    if invites_cog:
                        await invites_cog._upsert_invite_registry(
                            resolved_invite, source="serverinfo_invite_lookup"
                        )

            guild = None

            if guild_id is not None:
                try:
                    guild = await self.bot.get_or_fetch_guild(guild_id)
                except discord.DiscordException:
                    guild = None

            if guild is None:
                # If we found the guild through an invite, try to enrich it with preview data.
                preview_target_id = getattr(partial_invite_guild, "id", guild_id)
                guild_preview = None

                try:
                    if preview_target_id is not None:
                        guild_preview = await self.bot.fetch_guild_preview(
                            preview_target_id
                        )
                except discord.DiscordException:
                    guild_preview = None

                if guild_preview:
                    guild = guild_preview
                elif partial_invite_guild is not None:
                    guild = partial_invite_guild
                else:
                    return await ctx.reply("Could not find the Guild ID provided.")
        else:
            if guild_id is not None:
                # non-owners can only look up servers they are in, same as roleinfo
                guild = self.bot.get_guild(guild_id)
                if guild is None:
                    return await ctx.reply("I'm not in that server.")
                if not await _is_member(guild, ctx.author.id):
                    return await ctx.reply(
                        "You need to be a member of that server to look up its info."
                    )
            else:
                if not ctx.guild:
                    return await ctx.reply(
                        "This command can only be used in a server."
                    )
                guild = ctx.guild

        # If the guild has a vanity URL, fetch and upsert it to the invite registry
        # also fetch again if this invite code doesn't match the guild's current vanity code, which can happen if the vanity URL was changed since the last time it was fetched
        if not resolved_invite or (
            resolved_invite
            and resolved_invite.code != getattr(guild, "vanity_url_code", None)
        ):
            vanity_url_code = getattr(guild, "vanity_url_code", None)
            if vanity_url_code:
                try:
                    vanity_invite = await self.bot.fetch_invite(
                        vanity_url_code,
                        with_counts=True,
                        with_expiration=True,
                    )

                    if vanity_invite and getattr(vanity_invite, "guild", None):
                        invites_cog = self.bot.get_cog("Invites")
                        if invites_cog:
                            await invites_cog._upsert_invite_registry(
                                vanity_invite, source="serverinfo_vanity_url"
                            )

                except discord.DiscordException:
                    pass

        await self._sync_expression_registry_from_guild(guild, source="info_guildinfo")

        is_full_guild = isinstance(guild, discord.Guild)
        is_guild_preview = isinstance(guild, discord.GuildPreview)
        is_invite_guild_preview = isinstance(
            guild, discord.PartialInviteGuild
        ) or isinstance(partial_invite_guild, discord.PartialInviteGuild)

        if is_full_guild:
            roles = display_roles(guild.roles)

            if self.bot.intents.members and not guild.chunked:
                async with ctx.typing():
                    await guild.chunk(cache=True)

            # figure out what channels are 'secret'
            everyone = guild.default_role
            if everyone:
                everyone_perms = everyone.permissions.value
                secret = Counter()
                totals = Counter()
                for channel in guild.channels:
                    allow, deny = channel.overwrites_for(everyone).pair()
                    perms = discord.Permissions(
                        (everyone_perms & ~deny.value) | allow.value
                    )
                    channel_type = type(channel)
                    totals[channel_type] += 1
                    if (
                        not perms.read_messages
                        or isinstance(channel, (discord.VoiceChannel, discord.StageChannel))
                        and (not perms.connect or not perms.speak)
                    ):
                        secret[channel_type] += 1
            else:
                # user app usage, we don't get any channel info
                is_user_app_usage = True

            # description = f'**ID**: {guild.id}\n**Owner**: {guild.owner}'

        owner_value = None
        if is_full_guild and not is_user_app_usage:
            owner = guild.owner
            if not owner and guild.owner_id:
                try:
                    owner = await self.bot.get_or_fetch_member(guild.owner_id, guild)
                except discord.DiscordException:
                    owner = None
            else:
                # user app usage, we don't get owner info
                owner = None

            if owner:
                owner_value = f"`{owner}` (<@{guild.owner_id}>)"

        special_value = None
        if is_full_guild and not is_user_app_usage:
            channel_labels = {
                discord.TextChannel: "Text",
                discord.VoiceChannel: "Voice",
                discord.StageChannel: "Stage",
                discord.ForumChannel: "Forum",
                discord.CategoryChannel: "Categories",
            }
            channel_info = []
            for channel_type, label in channel_labels.items():
                if totals[channel_type]:
                    locked = (
                        f" ({secret[channel_type]} locked)" if secret[channel_type] else ""
                    )
                    channel_info.append(
                        f"**{label}:** `{_com(totals[channel_type])}`{locked}"
                    )
            if guild.threads:
                channel_info.append(f"**Active Threads:** `{_com(len(guild.threads))}`")
            if guild.scheduled_events:
                channel_info.append(
                    f"**Scheduled Events:** `{_com(len(guild.scheduled_events))}`"
                )

            special_lines = [
                f"**{label}:** {channel.mention}"
                for label, channel in (
                    ("AFK Channel", guild.afk_channel),
                    ("System Channel", guild.system_channel),
                    ("Rules Channel", guild.rules_channel),
                    ("Community Updates", guild.public_updates_channel),
                    ("Safety Alerts", guild.safety_alerts_channel),
                )
                if channel is not None
            ]
            if guild.afk_channel is not None:
                special_lines.append(f"**AFK Timeout:** `{guild.afk_timeout // 60}` min")
            special_value = "\n".join(special_lines) or None

        info = []
        features = set(getattr(guild, "features", []) or [])

        # avalable guild features moved to utils since they get updated somewhat frequently
        for feature, label in guild_features.items():
            if feature in features:
                info.append(f"{emojidict.get(True)} {label}")

        for feature in features - set(guild_features):
            # present on the guild but not in the dict: add it to guild_features so it shows up here
            self.logger.warning(
                f"Guild {guild.id} has feature {feature} which is not in the guild_features dict. Add it to the dict for it to show up in the info command."
            )

        features_value = "\n".join(info) if info else None

        if invite_registry is not None:
            guild_vanity_code = getattr(guild, "vanity_url_code", None)
            is_vanity = bool(invite_registry.is_vanity_url)
            if not is_vanity:
                # Compatibility fallback for older rows created before is_vanity_url existed.
                is_vanity = bool(
                    guild_vanity_code
                    and guild_vanity_code == invite_registry.invite_code
                )
            invite_url = (
                invite_registry.invite_url
                or f"https://discord.gg/{invite_registry.invite_code}"
            )

            invite_lines = [
                # f"Code: `{invite_registry.invite_code}`",
                f"**Link:** {dchyperlink(url=invite_url, texttoclick=f'.gg/{invite_registry.invite_code}', hovertext='Open invite')}",
                f"**Type:** `{'Vanity' if is_vanity else 'Standard'}`",
            ]

            # if is_vanity:
            #     invite_lines.append("Inviter: `Vanity`")
            if invite_registry.inviter_id:
                invite_lines.append(f"**Inviter:** <@{invite_registry.inviter_id}>")
            elif not is_vanity:
                invite_lines.append("**Inviter:** `Unknown`")

            if not is_vanity:
                uses = invite_registry.uses if invite_registry.uses is not None else "?"
                max_uses = (
                    "\N{INFINITY}"
                    if invite_registry.max_uses == 0
                    else (
                        invite_registry.max_uses
                        if invite_registry.max_uses is not None
                        else "?"
                    )
                )
                invite_lines.append(f"**Uses:** `{uses}/{max_uses}`")

                # expiry information not relevant for vanity urls since they don't expire
                expires = (
                    dctimestamp(invite_registry.expires_at, "R")
                    if invite_registry.expires_at
                    else "Never"
                )
                invite_lines.append(f"**Expires:** {expires}")

            invite_value = "\n".join(invite_lines)
        else:
            invite_value = None

        if is_full_guild and not is_user_app_usage:
            channels_value = "\n".join(channel_info)

            boosts_value = None
            if guild.premium_tier != 0:
                boosts = f"**Level:** `{guild.premium_tier}`\n**Count:** `{guild.premium_subscription_count}`"
                # default=None: the member cache can be empty, and max() would raise
                last_boost = max(
                    guild.members,
                    key=lambda m: m.premium_since or guild.created_at,
                    default=None,
                )
                if last_boost is not None and last_boost.premium_since is not None:
                    boosts = f"{boosts}\n**Last Boost:** {last_boost} ({dctimestamp(last_boost.premium_since, 'R')})"
                boosts_value = boosts
        elif is_invite_guild_preview:
            channels_value = None

            if (
                hasattr(guild, "premium_subscription_count")
                or getattr(partial_invite_guild, "premium_subscription_count", None)
                is not None
            ):
                boosts = f"**Count:** `{getattr(guild, 'premium_subscription_count', None) or getattr(partial_invite_guild, 'premium_subscription_count', None) or '?'}`"
                boosts_value = boosts
            else:
                boosts_value = None
        else:
            channels_value = None
            boosts_value = None

        if is_full_guild or is_guild_preview:
            # doesn't work for invite previews
            total = (
                getattr(guild, "member_count", 0)
                or getattr(guild, "approximate_member_count", 0)
                or len(getattr(guild, "members", []))
                or -1
            )
        elif is_invite_guild_preview:
            total = (
                getattr(resolved_invite, "approximate_member_count", None)
                or getattr(resolved_invite, "member_count", None)
                or len(getattr(resolved_invite, "members", []))
                or -1
            )
        else:
            total = -1

        bots = sum(m.bot for m in guild.members) if is_full_guild else 0
        members = total - bots
        # members = sum(not m.bot for m in guild.members)
        fmt = f"**Total:** `{_com(total)}`\n"

        if is_full_guild and not is_user_app_usage:
            fmt += f"**Humans:** `{_com(members)}` (`{format_percentage(members / total)}`)\n"
            fmt += f"**Bots:** `{bots}` (`{format_percentage(bots / total)}`)\n"
            # without the presences intent every member reads as offline, so skip the count
            if self.bot.intents.presences:
                online = sum(m.status != discord.Status.offline for m in guild.members)
                fmt += f"**Online:** `{_com(online)}`\n"
            if guild.max_members:
                fmt += f"**Member Limit:** `{_com(guild.max_members)}`\n"
            if guild.large:
                fmt += "**Large Server:** Yes\n"
        if is_invite_guild_preview:
            fmt += f"**Online:** `{_com(getattr(resolved_invite, 'approximate_presence_count', None) or getattr(resolved_invite, 'presence_count', None) or -1)}`\n"
        elif is_user_app_usage:
            fmt = ""
        members_value = fmt.rstrip()

        roles_value = None
        if is_full_guild and not is_user_app_usage and roles:
            roles_value = (
                ", ".join(f"{role_icon_markup(role)}{role.mention}" for role in roles)
                if len(roles) < 10
                else f"`{_com(len(roles))}` roles"
            )

        # emojis available in a preview i guess
        guild_emojis = getattr(guild, "emojis", []) or []
        emoji_stats = Counter()
        for emoji in guild_emojis:
            if emoji.animated:
                emoji_stats["animated"] += 1
                emoji_stats["animated_disabled"] += not emoji.available
            else:
                emoji_stats["regular"] += 1
                emoji_stats["disabled"] += not emoji.available

        if is_full_guild and not is_user_app_usage:
            emoji_fmt = (
                f"**Regular:** `{_com(emoji_stats['regular'])}`/`{_com(guild.emoji_limit)}` (`{format_percentage(emoji_stats['regular'] / guild.emoji_limit)}`)\n"
                f"**Animated:** `{_com(emoji_stats['animated'])}`/`{_com(guild.emoji_limit)}` (`{format_percentage(emoji_stats['animated'] / guild.emoji_limit)}`)\n"
            )
        elif is_guild_preview:
            emoji_fmt = (
                f"**Regular:** `{_com(emoji_stats['regular'])}`/`?`\n"
                f"**Animated:** `{_com(emoji_stats['animated'])}`/`?`\n"
            )
        else:
            emoji_fmt = ""

        if emoji_stats["disabled"] or emoji_stats["animated_disabled"]:
            emoji_fmt += f"**Disabled:** `{_com(emoji_stats['disabled'])}` regular, `{_com(emoji_stats['animated_disabled'])}` animated\n"

        if is_full_guild and not is_user_app_usage:
            emoji_fmt += f"**Total:** `{_com(len(guild_emojis))}/{_com(guild.emoji_limit * 2)}` (`{format_percentage(len(guild_emojis) / (guild.emoji_limit * 2))}`)"
        elif is_guild_preview:
            emoji_fmt += f"**Total:** `{_com(len(guild_emojis))}/?` (`?`)"
        # invite preview doesn't give emoji info

        emoji_value = emoji_fmt

        # stickers available in full guilds, and sometimes in previews/partial guild objects
        guild_stickers = getattr(guild, "stickers", []) or []
        sticker_stats = Counter()
        for sticker in guild_stickers:
            if getattr(sticker, "available", True):
                sticker_stats["available"] += 1
            else:
                sticker_stats["disabled"] += 1

        if is_full_guild and not is_user_app_usage:
            sticker_fmt = f"**Available:** `{_com(sticker_stats['available'])}`/`{_com(guild.sticker_limit)}`"
        elif is_guild_preview:
            sticker_fmt = f"**Available:** `{_com(sticker_stats['available'])}`/`?`"
        else:
            sticker_fmt = ""

        if sticker_stats["disabled"]:
            sticker_fmt += f"\n**Disabled:** `{_com(sticker_stats['disabled'])}`"

        if is_full_guild and not is_user_app_usage:
            sticker_fmt += f"\n**Total:** `{_com(len(guild_stickers))}/{_com(guild.sticker_limit)}` (`{format_percentage(len(guild_stickers) / guild.sticker_limit)}`)"
        elif is_guild_preview:
            sticker_fmt += f"\n**Total:** `{_com(len(guild_stickers))}/?` (`?`)"

        sticker_value = sticker_fmt

        # soundboard sounds are available in full guilds, dont seem to be available in previews
        soundboard_value = None
        if is_full_guild and not is_user_app_usage:
            guild_sounds = getattr(guild, "soundboard_sounds", []) or []
            soundboard_stats = Counter()
            for sound in guild_sounds:
                if getattr(sound, "available", True):
                    soundboard_stats["available"] += 1
                else:
                    soundboard_stats["disabled"] += 1

            soundboard_limit = getattr(guild, "soundboard_limit", None)
            has_limit = isinstance(soundboard_limit, int) and soundboard_limit > 0

            if has_limit:
                sound_fmt = f"**Available:** `{_com(soundboard_stats['available'])}`/`{_com(soundboard_limit)}`"
            else:
                sound_fmt = f"**Available:** `{_com(soundboard_stats['available'])}`/`?`"

            if soundboard_stats["disabled"]:
                sound_fmt += f"\n**Disabled:** `{_com(soundboard_stats['disabled'])}`"

            if has_limit:
                sound_fmt += f"\n**Total:** `{_com(len(guild_sounds))}/{_com(soundboard_limit)}` (`{format_percentage(len(guild_sounds) / soundboard_limit)}`)"
            else:
                sound_fmt += f"\n**Total:** `{_com(len(guild_sounds))}/?` (`?`)"

            soundboard_value = sound_fmt

        title_text = f"# {guild.name or '`Unknown Guild`'}"
        footer_text = f"-# Requested by {ctx.author} (`{ctx.author.id}`)"

        guild_info_lines = [f"**ID:** `{guild.id}`"]
        if owner_value:
            guild_info_lines.append(f"**Owner:** {owner_value}")

        guild_info_lines.append(f"**Created:** {format_discord_date(guild.created_at)}")

        bot_member = guild.me if is_full_guild else None
        if bot_member is not None and bot_member.joined_at is not None:
            guild_info_lines.append(
                f"**Bot Joined:** {format_discord_date(bot_member.joined_at)}"
            )

        description = getattr(guild, "description", None) or getattr(
            partial_invite_guild, "description", None
        )
        if description:
            guild_info_lines.append(f"**Description:** {description}")

        nsfw_level = getattr(guild, "nsfw_level", None) or getattr(
            partial_invite_guild, "nsfw_level", None
        )
        if nsfw_level is not None:
            guild_info_lines.append(
                f"**NSFW Level:** {format_enum_with_color(nsfw_level, NSFW_LEVEL_COLORS)}"
            )

        verification_level = getattr(guild, "verification_level", None) or getattr(
            partial_invite_guild, "verification_level", None
        )
        if verification_level is not None:
            guild_info_lines.append(
                f"**Verification Level:** {format_enum_with_color(verification_level, VERIFICATION_LEVEL_COLORS)}"
            )

        if is_full_guild:
            guild_info_lines.append(
                f"**MFA Level:** {format_enum_with_color(guild.mfa_level, MFA_LEVEL_COLORS)}"
            )
            guild_info_lines.append(
                f"**Preferred Locale:** `{str(guild.preferred_locale).replace('_', '-')}`"
            )
            guild_info_lines.append(
                f"**Bitrate Limit:** `{_com(int(guild.bitrate_limit))}` bps"
            )
            guild_info_lines.append(
                f"**Explicit Content Filter:** {format_enum_with_color(guild.explicit_content_filter, CONTENT_FILTER_COLORS)}"
            )
            guild_info_lines.append(
                f"**Default Notifications:** {guild.default_notifications.name.replace('_', ' ').title()}"
            )

        # partial data comes from a preview or invite, so say what is missing
        note_value = None
        if not is_full_guild:
            note_value = (
                "Invite and guild preview data only. Some details aren't available."
                if is_guild_preview and is_invite_guild_preview
                else "Guild preview data only. Some details aren't available."
                if is_guild_preview
                else "Partial invite data only. Some details aren't available."
            )

        banner = getattr(guild, "banner", None)
        splash = getattr(guild, "splash", None)
        discovery_splash = getattr(guild, "discovery_splash", None)

        children: list[discord.ui.Item] = []
        if getattr(guild, "icon", None) is not None:
            children.append(
                ui.Section(
                    ui.TextDisplay(title_text),
                    accessory=ui.Thumbnail(media=guild.icon.url),
                )
            )
        else:
            children.append(ui.TextDisplay(title_text))

        _section(children, "Guild Info", "\n".join(guild_info_lines))
        _section(children, "Note", note_value)
        _section(children, "Members", members_value)
        _section(children, "Boosts", boosts_value)
        _section(children, "Channels", channels_value)
        _section(children, "Special Channels", special_value)
        _section(children, "Roles", roles_value)
        _section(children, "Features", features_value)

        gallery_items = []
        if banner:
            gallery_items.append(
                discord.MediaGalleryItem(media=banner.url, description="Guild Banner")
            )
        if splash:
            gallery_items.append(
                discord.MediaGalleryItem(media=splash.url, description="Invite Splash")
            )
        if discovery_splash:
            gallery_items.append(
                discord.MediaGalleryItem(
                    media=discovery_splash.url, description="Discovery Splash"
                )
            )
        if gallery_items:
            children.append(ui.Separator())
            children.append(ui.TextDisplay("### Appearance"))
            children.append(ui.MediaGallery(*gallery_items))

        expression_parts = [
            f"**{label}**\n{value}"
            for label, value in (
                ("Emoji", emoji_value),
                ("Stickers", sticker_value),
                ("Soundboard", soundboard_value),
            )
            if value
        ]
        _section(children, "Expressions", "\n\n".join(expression_parts))
        _section(children, "Invite", invite_value)

        action_row = ui.ActionRow()
        if invite_registry is not None:
            action_row.add_item(
                ui.Button(
                    label="Join Server",
                    style=discord.ButtonStyle.link,
                    url=invite_registry.invite_url
                    or f"https://discord.gg/{invite_registry.invite_code}",
                )
            )
            children.append(ui.Separator())
            children.append(action_row)

        children.append(ui.Separator())
        children.append(ui.TextDisplay(footer_text))

        container = ui.Container(*children, accent_colour=discord.Color.blurple())
        view = CustomBaseViewV2()
        view.add_item(container)
        return await ctx.reply(view=view)

    @hybrid_command(
        name="roleinfo",
        description="Get information about a role.",
        aliases=["rinfo"],
    )
    @app_commands.describe(
        role="A role mention or role ID.",
        guild_id="Server ID to look in. Defaults to this server.",
    )
    @app_commands.allowed_installs(guilds=True, users=True)
    @app_commands.allowed_contexts(guilds=True, dms=True, private_channels=True)
    @Cooldown(1, 5, BucketType.user)
    async def roleinfo(self, ctx: ContextU, role: str, guild_id: int | None = None):
        """Shows info about a role. Pass a server ID to look in another server."""
        await ctx.defer(ephemeral=True)

        if guild_id is None:
            if ctx.guild is None:
                return await ctx.reply("Run this in a server, or pass a server ID.")
            guild = ctx.guild
        else:
            guild = self.bot.get_guild(guild_id)
            if guild is None:
                return await ctx.reply("I'm not in that server.")

        # the bot owner can look into any server the bot is in; everyone else must be a member
        if not await self.bot.is_owner(ctx.author) and not await _is_member(
            guild, ctx.author.id
        ):
            return await ctx.reply(
                "You need to be a member of that server to look up its roles."
            )

        role_id = _parse_role_id(role)
        target = guild.get_role(role_id) if role_id is not None else None
        if target is None:
            return await ctx.reply(
                "No role found in that server. Give a role mention or role ID."
            )

        perms = target.permissions
        if perms.administrator:
            perms_value = "Administrator"
        else:
            perms_value = (
                ", ".join(name.replace("_", " ").title() for name, value in perms if value)
                or None
            )

        tags = target.tags
        type_labels = [
            label
            for label, is_set in (
                ("Default (@everyone)", target.is_default()),
                ("Managed", target.managed),
                ("Bot Role", target.is_bot_managed()),
                ("Integration Role", target.is_integration()),
                ("Server Booster Role", target.is_premium_subscriber()),
                ("Server Purchasable", bool(tags and tags.is_available_for_purchase())),
                ("Linked Role", bool(tags and tags.is_guild_connection())),
            )
            if is_set
        ]

        if target.icon is not None:
            icon_value = "Image"
        elif isinstance(target.display_icon, str):
            icon_value = target.display_icon
        else:
            icon_value = "None"

        members_label = "Members" if self.bot.intents.members else "Members (cached)"
        color_value = (
            f"`#{target.colour.value:06x}`" if target.colour.value else "Default"
        )
        info_lines = [
            f"**ID:** `{target.id}`",
            f"**Mention:** {target.mention}",
            f"**Server:** {discord.utils.escape_markdown(guild.name)} (`{guild.id}`)",
            f"**Type:** {', '.join(type_labels) or 'Standard'}",
            f"**Created:** {format_discord_date(target.created_at)}",
            f"**Position:** `{_com(target.position)}`",
            f"**Color:** {color_value}",
        ]
        if target.secondary_colour is not None:
            info_lines.append(
                f"**Secondary Color:** `#{target.secondary_colour.value:06x}`"
            )
        if target.tertiary_colour is not None:
            info_lines.append(
                f"**Tertiary Color:** `#{target.tertiary_colour.value:06x}`"
            )
        info_lines += [
            f"**Hoisted:** {_yes_no(target.hoist)}",
            f"**Mentionable:** {_yes_no(target.mentionable)}",
            f"**Assignable By Me:** {_yes_no(target.is_assignable())}",
            f"**Onboarding Prompt:** {_yes_no(target.flags.in_prompt)}",
            f"**Icon:** {icon_value}",
            f"**{members_label}:** `{_com(len(target.members))}`",
        ]

        tag_lines = []
        if tags is not None:
            if tags.bot_id:
                tag_lines.append(f"**Bot ID:** `{tags.bot_id}`")
            if tags.integration_id:
                tag_lines.append(f"**Integration ID:** `{tags.integration_id}`")
            if tags.subscription_listing_id:
                tag_lines.append(
                    f"**Subscription Listing ID:** `{tags.subscription_listing_id}`"
                )

        title_text = f"# {discord.utils.escape_markdown(target.name)}"
        children: list[discord.ui.Item] = []
        if target.icon is not None:
            children.append(
                ui.Section(
                    ui.TextDisplay(title_text),
                    accessory=ui.Thumbnail(media=target.icon.url),
                )
            )
        else:
            children.append(ui.TextDisplay(title_text))

        _section(children, "Role Info", "\n".join(info_lines))
        _section(children, "Tags", "\n".join(tag_lines))
        _section(children, "Permissions", perms_value)

        children.append(ui.Separator())
        children.append(
            ui.TextDisplay(f"-# Requested by {ctx.author} (`{ctx.author.id}`)")
        )

        accent = target.colour if target.colour.value else discord.Color.blurple()
        container = ui.Container(*children, accent_colour=accent)
        view = CustomBaseViewV2()
        view.add_item(container)
        return await ctx.reply(view=view)

    @hybrid_command(
        name="channelinfo",
        description="Get information about a channel.",
        aliases=["cinfo"],
    )
    @app_commands.describe(channel="A channel mention or ID. Defaults to this channel.")
    @app_commands.allowed_installs(guilds=True, users=True)
    @app_commands.allowed_contexts(guilds=True, dms=True, private_channels=True)
    @Cooldown(1, 5, BucketType.user)
    async def channelinfo(self, ctx: ContextU, channel: str | None = None):
        """Shows info about a channel. Defaults to the channel you run this in."""
        await ctx.defer(ephemeral=True)

        if channel is None:
            target = ctx.channel
        else:
            channel_id = _parse_mention_id(channel, CHANNEL_MENTION_RE)
            if channel_id is None:
                return await ctx.reply("Give a channel mention or channel ID.")
            target = self.bot.get_channel(channel_id)
            if target is None:
                try:
                    target = await self.bot.fetch_channel(channel_id)
                except discord.HTTPException:
                    return await ctx.reply(
                        "No channel found. Give a channel mention or channel ID."
                    )

        # same rule as roleinfo: the bot owner sees anything, everyone else must be able to see it
        guild = getattr(target, "guild", None)
        if not await self.bot.is_owner(ctx.author):
            if guild is None:
                visible = target.id == ctx.channel.id
            else:
                try:
                    member = guild.get_member(ctx.author.id)
                    if member is None:
                        member = await guild.fetch_member(ctx.author.id)
                except discord.HTTPException:
                    member = None
                visible = (
                    member is not None and target.permissions_for(member).view_channel
                )
            if not visible:
                return await ctx.reply("You can't see that channel.")

        name = getattr(target, "name", None) or str(target)
        info_lines = [
            f"**ID:** `{target.id}`",
            f"**Mention:** <#{target.id}>",
            f"**Type:** {target.type.name.replace('_', ' ').title()}",
        ]
        if guild is not None:
            info_lines.append(
                f"**Server:** {discord.utils.escape_markdown(guild.name)} (`{guild.id}`)"
            )
        if isinstance(target, discord.Thread):
            info_lines.append(f"**Parent:** <#{target.parent_id}>")
        category = getattr(target, "category", None)
        if category is not None:
            info_lines.append(
                f"**Category:** {discord.utils.escape_markdown(category.name)}"
            )
        info_lines.append(f"**Created:** {format_discord_date(target.created_at)}")
        if isinstance(target, discord.abc.GuildChannel):
            info_lines.append(f"**Position:** `{_com(target.position)}`")
        if hasattr(target, "is_nsfw"):
            info_lines.append(f"**NSFW:** {_yes_no(target.is_nsfw())}")
        slowmode = getattr(target, "slowmode_delay", None)
        if slowmode is not None:
            slowmode_value = f"{slowmode}s" if slowmode else "Off"
            info_lines.append(f"**Slowmode:** `{slowmode_value}`")
        if isinstance(target, (discord.VoiceChannel, discord.StageChannel)):
            info_lines += [
                f"**Bitrate:** `{target.bitrate // 1000} kbps`",
                f"**User Limit:** `{target.user_limit or 'Unlimited'}`",
                f"**Connected:** `{_com(len(target.members))}`",
            ]
        if isinstance(target, discord.ForumChannel):
            info_lines.append(f"**Tags:** `{_com(len(target.available_tags))}`")
        if isinstance(target, discord.Thread):
            info_lines += [
                f"**Owner:** <@{target.owner_id}>",
                f"**Messages:** `{_com(target.message_count)}`",
                f"**Members:** `{_com(target.member_count)}`",
                f"**Archived:** {_yes_no(target.archived)}",
                f"**Locked:** {_yes_no(target.locked)}",
            ]

        children: list[discord.ui.Item] = [
            ui.TextDisplay(f"# {discord.utils.escape_markdown(name)}")
        ]
        _section(children, "Channel Info", "\n".join(info_lines))
        _section(children, "Topic", getattr(target, "topic", None))
        return await ctx.reply(view=_info_view(children, ctx.author))

    @hybrid_command(
        name="emojiinfo",
        description="Get information about emojis or stickers.",
        aliases=["einfo", "stickerinfo", "sinfo"],
    )
    @app_commands.describe(
        emoji_str="Emojis, emoji IDs, sticker IDs or names, separated by spaces. Leave empty to use the stickers on the message you reply to.",
    )
    @app_commands.allowed_installs(guilds=True, users=True)
    @app_commands.allowed_contexts(guilds=True, dms=True, private_channels=True)
    @Cooldown(1, 5, BucketType.user)
    async def emojiinfo(self, ctx: ContextU, *, emoji_str: str | None = None):
        """Shows info about emojis or stickers. Give several separated by spaces, or reply to a message with stickers."""
        await ctx.defer(ephemeral=True)
        tokens = (emoji_str or "").split()

        entries: list[list[ui.Item]] = []
        if tokens:
            if len(tokens) > EMOJI_INFO_MAX:
                return await ctx.reply(f"Give up to {EMOJI_INFO_MAX} at a time.")
            for token in tokens:
                entries += await self._emoji_entries(ctx, token)
        else:
            # prefix use only: every sticker on the message being replied to
            replied = getattr(getattr(ctx.message, "reference", None), "resolved", None)
            items = getattr(replied, "stickers", None) or getattr(
                ctx.message, "stickers", None
            )
            if not items:
                return await ctx.reply(
                    "Give an emoji or sticker ID, or reply to a message with a sticker."
                )
            for item in items:
                try:
                    entries.append(_sticker_children(await item.fetch()))
                except discord.HTTPException:
                    entries.append(
                        [ui.TextDisplay("I couldn't fetch one of those stickers.")]
                    )

        containers = [
            ui.Container(*children, accent_colour=discord.Color.blurple())
            for children in entries
        ]
        await create_paginator_v2(
            ctx,
            containers,
            paginator=ButtonPaginatorV2,
            author_id=ctx.author.id,
            per_page=EMOJI_INFO_PER_PAGE,
        )

    async def _emoji_entries(self, ctx: ContextU, token: str) -> list[list[ui.Item]]:
        """Resolves one argument to one entry per emoji it names. A failure becomes an entry saying why."""

        def fail(message: str) -> list[list[ui.Item]]:
            return [[ui.TextDisplay(f"**`{token}`**\n{message}")]]

        custom = CUSTOM_EMOJI_RE.fullmatch(token)
        if custom or token.isdecimal():
            emoji_id = int(custom.group(3)) if custom else int(token)
            obj = self.bot.get_emoji(emoji_id)
            if obj is None and custom:
                # not in a server the bot is in, but the mention still gives the name, ID and animation
                obj = discord.PartialEmoji(
                    name=custom.group(2), id=emoji_id, animated=bool(custom.group(1))
                )
            elif obj is None:
                try:
                    obj = await self.bot.fetch_sticker(emoji_id)
                except discord.HTTPException:
                    return fail("No emoji or sticker found with that ID.")

        elif parts := _unicode_emoji_parts(token):
            # unicode emoji, possibly several stuck together, e.g. 👍🔥
            return [[_unicode_emoji_display(part)] for part in parts]

        else:
            name = token.strip(":")
            guild_emojis = ctx.guild.emojis if ctx.guild else []
            obj = discord.utils.get(guild_emojis, name=name) or discord.utils.get(
                self.bot.emojis, name=name
            )
            if obj is None:
                return fail(
                    "No emoji or sticker found with that name. Try its ID or mention it."
                )

        # emojis and server stickers belong to a server, so only its members (or the owner) may look them up
        if (
            isinstance(obj, (discord.Emoji, discord.GuildSticker))
            and not await self.bot.is_owner(ctx.author)
            and (obj.guild is None or not await _is_member(obj.guild, ctx.author.id))
        ):
            return fail(
                "You need to be a member of that server to look up its emoji or stickers."
            )

        if isinstance(obj, discord.Sticker):
            return [_sticker_children(obj)]
        return [_emoji_children(obj)]


async def setup(bot):
    cog = PublicInfoCommands(bot)
    await bot.add_cog(cog)
