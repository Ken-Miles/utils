from __future__ import annotations

import datetime
import difflib
import logging
import re
import uuid
from collections import Counter
from functools import lru_cache
from typing import (
    TYPE_CHECKING,
    Any,
)
from urllib.parse import urlencode

import discord
from discord import app_commands
from discord.utils import MISSING

from .clock import UTC, now, time, utcnow
from .constants import (
    CODEBLOCK_LANGUAGES,
    DISCORD_FILE_SIZE_LIMIT,
    RE_URL,
    CodeblockLanguage,
    Snowflake,
    emojidict,
)
from .constants import (
    DEFAULT_FOOTER_NAME as DEFAULT_FOOTER_NAME,  # noqa: F401 - tests import it from here
)
from .enums import IntegrationType
from .settings import settings
from .views import SendModalView

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from discord.abc import Snowflake as DiscordSnowflake
    from discord.activity import ActivityTypes
    from discord.ext import commands
    from discord.ext.commands import Bot

    from .context import ContextU

logger = logging.getLogger(__name__)

# fmt: off
__all__ = (
    'makeembed',
    'makeembed_bot',
    'make_footer',
    'formatstat',
    'makeembed_failedaction',
    'makeembed_partialaction',
    'makeembed_successfulaction',
    'dctimestamp',
    'dchyperlink',
    'parse_discord_snowflake',
    'snowflake_timestamp',
    'UTC',
    'utcnow',
    'now',
    'time',
    'read_asset',
    'get_any_key',
    'create_codeblock',
    '_autocomplete',
    'generic_autocomplete',
    'merge_permissions',
    'generate_transaction_id',
    'oauth_url',
    'get_max_file_upload_limit',
    'string_io',
    'list_to_occurance_dict',
    'send_modal_hybrid',
    'get_copyable_slash_command_format',
    'USER_PROFILE_URL_PREFIX',
    'user_profile_url',
    'format_discord_date',
    'unmapped_public_flag_bits',
    'display_roles',
    'role_icon_markup',
    'ACTIVITY_VERBS',
    'activity_line',
    'user_nameplate',
)
# fmt: on


def makeembed(
    title: str | app_commands.locale_str | None = MISSING,
    timestamp: datetime.datetime | None = MISSING,
    color: discord.Colour | None = None,
    description: str | app_commands.locale_str | None = MISSING,
    author: str | app_commands.locale_str | None = None,
    author_url: str | app_commands.locale_str | None = None,
    author_icon_url: str | app_commands.locale_str | None = None,
    footer: str | app_commands.locale_str | None = None,
    footer_icon_url: str | app_commands.locale_str | None = None,
    url: str | app_commands.locale_str | None = MISSING,
    image: str | app_commands.locale_str | None = None,
    thumbnail: str | app_commands.locale_str | None = None,
) -> discord.Embed:  # embedtype: Union[str, app_commands.locale_str]='rich'):
    """Creates an embed.

    Parameters
    ----------
    title : Optional[Union[:class:`str`, :class:`discord.app_commands.locale_str`]]
        The title of the embed.
    timestamp : Optional[:class:`datetime.datetime`]
        The timestamp of the embed.
    color : Optional[:class:`discord.Colour`]
        The color of the embed.
    description : Optional[Union[:class:`str`, :class:`discord.app_commands.locale_str`]]
        The description of the embed.
    author : Optional[Union[:class:`str`, :class:`discord.app_commands.locale_str`]]
        The author of the embed. Sets the name of the author.
    author_url : Optional[Union[:class:`str`, :class:`discord.app_commands.locale_str`]]
        The author URL of the embed. Sets the URL of the author.
    author_icon_url : Optional[Union[:class:`str`, :class:`discord.app_commands.locale_str`]]
        The author icon URL of the embed. Sets the icon URL of the
        author.
    footer : Optional[Union[:class:`str`, :class:`discord.app_commands.locale_str`]]
        The footer of the embed. Sets the text of the footer.
    footer_icon_url : Optional[Union[:class:`str`, :class:`discord.app_commands.locale_str`]]
        The footer icon URL of the embed. Sets the icon URL of the
        footer.
    url : Optional[Union[:class:`str`, :class:`discord.app_commands.locale_str`]]
        The URL of the embed. Sets the URL of the embed.
    image : Optional[Union[:class:`str`, :class:`discord.app_commands.locale_str`]]
        The image of the embed. Sets the image URL of the embed.
    thumbnail : Optional[Union[:class:`str`, :class:`discord.app_commands.locale_str`]]
        The thumbnail of the embed. Sets the thumbnail URL of the embed.

    Returns
    -------
    :class:`discord.Embed`
        The created embed.
    """

    embed = discord.Embed()
    # if title is not None:
    # locale_str isn't a str subclass; str() it so the embed payload stays JSON-serialisable
    if title:
        embed.title = str(title)
    # if timestamp is not None:
    if timestamp:
        embed.timestamp = timestamp
    # if color is not None:
    if color:
        embed.color = color
    # if description is not None:
    if description:
        embed.description = str(description)
    # if url is not None:
    if url:
        embed.url = str(url)
    if author is not None:
        embed.set_author(name=author, url=author_url, icon_url=author_icon_url)
    if footer is not None:
        embed.set_footer(text=footer, icon_url=footer_icon_url)
    if image is not MISSING:
        embed.set_image(url=image)
    if thumbnail is not MISSING:
        embed.set_thumbnail(url=thumbnail)

    return embed


def formatstat(value: float | int | None, fmt: str = '{:,}', na: str = 'n/a') -> str:
    """Formats a stat for display, or `na` when stats.cc didn't send it.

    formatstat(1234) -> "1,234", formatstat(60.0, "{:.1f}%") -> "60.0%", formatstat(None) -> "n/a".
    Use it so unknown values read as unknown rather than as 0.
    """
    if value is None:
        return na
    return fmt.format(value)


def make_footer(
    *,
    bot: Bot | None = None,
    bot_owner: discord.User | None = None,
    command_user: discord.abc.User | None = None,
) -> tuple[str, str | None]:
    """The footer makeembed_bot uses when none is given, and its icon URL (or None).

    With command_user: "Requested by {user}", with that user's avatar.
    Otherwise: "Made by @owner". The owner comes from bot_owner, then the bot's team
    or application owner, then bot.owner_id, and falls back to settings.footer_name.
    """
    if command_user:
        return f'Requested by {command_user}', command_user.display_avatar.url

    owner_obj = bot_owner or None
    owner_name = None
    # Prefer explicit bot_owner if provided
    if bot_owner is not None:
        owner_obj = bot_owner
        owner_name = getattr(bot_owner, 'name', str(bot_owner))
    else:
        # Try to get app_info from bot if not provided
        resolved_app_info = bot.application if bot else None

        if resolved_app_info and resolved_app_info.team:
            team_members = list(resolved_app_info.team.members)
            if team_members:
                owner_obj = team_members[0]
                owner_name = getattr(owner_obj, 'name', str(owner_obj))
        elif resolved_app_info and resolved_app_info.owner:
            owner_obj = resolved_app_info.owner
            owner_name = getattr(owner_obj, 'name', str(owner_obj))

    # Fallbacks
    if owner_name is None and owner_obj is not None:
        # set owner_name if we have owner_obj
        owner_name = getattr(owner_obj, 'name', str(owner_obj))
    if owner_name is None and bot and getattr(bot, 'owner_id', None):
        # try to get owner_name from bot.owner_id if we have a bot and it has an owner_id
        owner_name = str(bot.owner_id)
    footer = f'Made by @{owner_name}' if owner_name else f'Made by {settings.footer_name}'

    if bot and bot.user:
        icon_url = bot.user.display_avatar.url
    elif owner_obj:
        icon_url = owner_obj.display_avatar.url
    else:
        icon_url = None
    return footer, icon_url


def makeembed_bot(
    title: str | app_commands.locale_str | None = MISSING,
    timestamp: datetime.datetime | None = MISSING,
    color: discord.Colour | None = None,
    description: str | app_commands.locale_str | None = MISSING,
    author: str | app_commands.locale_str | None = None,
    author_url: str | app_commands.locale_str | None = None,
    author_icon_url: str | app_commands.locale_str | None = None,
    footer: str | app_commands.locale_str | None = None,
    footer_icon_url: str | app_commands.locale_str | None = None,
    url: str | app_commands.locale_str | None = MISSING,
    image: str | app_commands.locale_str | None = None,
    thumbnail: str | app_commands.locale_str | None = None,
    *,
    bot: Bot | None = None,
    bot_owner: discord.User | None = None,
    command_user: discord.abc.User | None = None,
) -> discord.Embed:  # embedtype: Union[str, app_commands.locale_str]='rich'):
    """Creates an embed for the bot.
    Changed defaults for makeembed: color, footer, timestamp.

    bot, app_info, bot_owner can be provided to provide an footer text and icon.

    if command_user is provided, a "requested by {user}" and author icon will be added.

    This method provides default values for parameters of :meth:`makeembed`.
    """

    if not timestamp:
        timestamp = utcnow()

    # Only set footer to "made by owner" if a command user isn't provided
    if not footer:
        footer, default_icon_url = make_footer(bot=bot, bot_owner=bot_owner, command_user=command_user)
        footer_icon_url = footer_icon_url or default_icon_url

    # i would put this in the default args, but then it will only be when the bot is started
    return makeembed(
        title=title,
        timestamp=timestamp,
        color=color,
        description=description,
        author=author,
        author_url=author_url,
        author_icon_url=author_icon_url,
        footer=footer,
        footer_icon_url=footer_icon_url,
        url=url,
        image=image,
        thumbnail=thumbnail,
    )


def makeembed_failedaction(
    description: str | app_commands.locale_str | None = MISSING,
    *,
    title: str | app_commands.locale_str | None = MISSING,
    timestamp: datetime.datetime | None = MISSING,
    color: discord.Colour | None = discord.Color.brand_red(),
    author: str | app_commands.locale_str | None = None,
    author_url: str | app_commands.locale_str | None = None,
    author_icon_url: str | app_commands.locale_str | None = None,
    footer: str | app_commands.locale_str | None = None,
    footer_icon_url: str | app_commands.locale_str | None = None,
    url: str | app_commands.locale_str | None = MISSING,
    image: str | app_commands.locale_str | None = None,
    thumbnail: str | app_commands.locale_str | None = None,
    **kwargs,
) -> discord.Embed:
    """Creates an embed for a failed action.
    Changed defaults for makeembed_bot: color, footer.
    This method calls :meth:`makeembed_bot` with the changed defaults.
    """

    if not title:
        title = f'{emojidict.get(False)} Action Failed'
    # kwargs["title"] = kwargs.get("title", f"{emojidict.get(False)} Action Failed")
    # if not color:
    #     color = discord.Color.brand_red()
    # kwargs["color"] = kwargs.get("color", discord.Color.brand_red())
    emb = makeembed_bot(
        title=title,
        timestamp=timestamp,
        color=color,
        description=description,
        author=author,
        author_url=author_url,
        author_icon_url=author_icon_url,
        footer=footer,
        footer_icon_url=footer_icon_url,
        url=url,
        image=image,
        thumbnail=thumbnail,
        **kwargs,
    )
    return emb


def makeembed_partialaction(
    description: str | app_commands.locale_str | None = MISSING,
    *,
    title: str | app_commands.locale_str | None = MISSING,
    timestamp: datetime.datetime | None = MISSING,
    color: discord.Colour | None = discord.Color.gold(),
    author: str | app_commands.locale_str | None = None,
    author_url: str | app_commands.locale_str | None = None,
    author_icon_url: str | app_commands.locale_str | None = None,
    footer: str | app_commands.locale_str | None = None,
    footer_icon_url: str | app_commands.locale_str | None = None,
    url: str | app_commands.locale_str | None = MISSING,
    image: str | app_commands.locale_str | None = None,
    thumbnail: str | app_commands.locale_str | None = None,
    **kwargs,
):
    """Creates an embed for a partially successful action.
    Changed defaults for makeembed_bot: color.
    This method calls :meth:`makeembed_bot` with the changed defaults.
    """

    if not title:
        title = f'{emojidict.get("yellow")} Action Partially Successful'

    emb = makeembed_bot(
        title=title,
        timestamp=timestamp,
        color=color,
        description=description,
        author=author,
        author_url=author_url,
        author_icon_url=author_icon_url,
        footer=footer,
        footer_icon_url=footer_icon_url,
        url=url,
        image=image,
        thumbnail=thumbnail,
        **kwargs,
    )
    return emb


def makeembed_successfulaction(
    description: str | app_commands.locale_str | None = MISSING,
    *,
    title: str | app_commands.locale_str | None = MISSING,
    timestamp: datetime.datetime | None = MISSING,
    color: discord.Colour | None = discord.Color.brand_green(),
    author: str | app_commands.locale_str | None = None,
    author_url: str | app_commands.locale_str | None = None,
    author_icon_url: str | app_commands.locale_str | None = None,
    footer: str | app_commands.locale_str | None = None,
    footer_icon_url: str | app_commands.locale_str | None = None,
    url: str | app_commands.locale_str | None = MISSING,
    image: str | app_commands.locale_str | None = None,
    thumbnail: str | app_commands.locale_str | None = None,
    **kwargs,
) -> discord.Embed:
    """Changed defaults for makeembed_bot: color.
    This method calls :meth:`makeembed_bot` with the changed defaults.
    """
    if not title:
        title = f'{emojidict.get(True)} Action Successful'

    emb = makeembed_bot(
        title=title,
        timestamp=timestamp,
        color=color,
        description=description,
        author=author,
        author_url=author_url,
        author_icon_url=author_icon_url,
        footer=footer,
        footer_icon_url=footer_icon_url,
        url=url,
        image=image,
        thumbnail=thumbnail,
        **kwargs,
    )
    return emb


# timestamptype = Literal["t", "T", "d", "D", "f", "F", "R"]
timestamptype = (
    discord.utils.TimestampStyle
)  # helps with type checking when using inplace replacement for discord.utils.format_dt


# @discord.utils.copy_doc(discord.utils.format_dt)
def dctimestamp(dt: datetime.datetime | int | float, format: timestamptype | None = 'f') -> str:
    """Formats a timestamp for Discord.
    This method functions similar to :meth:`discord.utils.format_dt`, except it can also accepts a :class:`int` or :class:`float` as the timestamp.
    In addition, if no format/style is specified, it uses the "f" format by default instead of no format at all.

    Discord Timestamps allows for a locale-independent way of presenting data using Discord specific Markdown.

    +-------------+----------------------------+-----------------+
    |    Style    |       Example Output       |   Description   |
    +=============+============================+=================+
    | t           | 22:57                      | Short Time      |
    +-------------+----------------------------+-----------------+
    | T           | 22:57:58                   | Long Time       |
    +-------------+----------------------------+-----------------+
    | d           | 17/05/2016                 | Short Date      |
    +-------------+----------------------------+-----------------+
    | D           | 17 May 2016                | Long Date       |
    +-------------+----------------------------+-----------------+
    | f (default) | 17 May 2016 22:57          | Short Date Time |
    +-------------+----------------------------+-----------------+
    | F           | Tuesday, 17 May 2016 22:57 | Long Date Time  |
    +-------------+----------------------------+-----------------+
    | R           | 5 years ago                | Relative Time   |
    +-------------+----------------------------+-----------------+

    For more information, you can view the Discord Documentation on :ddocs:`reference#message-formatting`.

    Parameters
    ----------
    dt: Union[:class:`datetime.datetime`, :class:`int`, :class:`float`]
        The timestamp to format.
    format: :class:`timestamptype`
        The format to use. Defaults to ``"f"``.

    Returns
    -------
    :class:`str`
        The formatted timestamp.
    """

    if isinstance(dt, datetime.datetime):
        dt = int(dt.timestamp())
    if isinstance(dt, (int, float)):
        dt = int(dt)

    if not format:  # user intentionally provided None
        return f'<t:{int(dt)}>'
    return f'<t:{int(dt)}:{format[:1]}>'


def dchyperlink(
    text: str | app_commands.locale_str | None = None,
    url: str | app_commands.locale_str | None = None,
    *,
    hovertext: str | app_commands.locale_str | None = None,
    suppress_embed: bool | None = None,
    **kwargs,
) -> str:
    """Creates a hyperlink for Discord.
    This method creates a hyperlink for Discord, with the option to suppress the embed.

    The return string will be in the following format which will create a hyperlink in Discord:
    `[text](url "hovertext")`

    .. note::
        If the `text` parameter is a URL, the `url` and `text` parameters will be switched.

    Parameters
    ----------
    url : Union[:class:`str`, :class:`discord.app_commands.locale_str`]
        The URL to hyperlink to.
    text : Union[:class:`str`, :class:`discord.app_commands.locale_str`]
        The text to show up as the hyperlink.
    hovertext : Optional[Union[:class:`str`, :class:`discord.app_commands.locale_str`]]
        The text to display when the link is hovered over. Defaults to ``None``.
    suppress_embed : Optional[:class:`bool`]
        Whether to suppress the embed created by the link. If set explicitly, overrides any supresson passed into the url (eg. removes <> from the URL if False is passed). None means that it will remain unchanged Defaults to ``None``.

    Returns
    -------
    :class:`str`
        The hyperlink string.
    """

    if not text:
        # legacy support, accept old texttoclick param
        text = kwargs.get('texttoclick', None) or url or ''

    # url and text could be switched; Discord may wrap URLs in <...> when suppressing embeds.
    if RE_URL.match(str(text).strip('<>')) is not None:
        text, url = url, text

    text = f'[{text}]'
    hovertext = f' "{hovertext}"' if hovertext is not None else ''

    if suppress_embed is not None:
        url = str(url).strip('<>')

    if suppress_embed is True:
        url = f'<{url}>'

    return f'{text}({url}{hovertext})'


def parse_discord_snowflake(snowflake: str | int) -> Snowflake:
    """Returns a :class:`Snowflake` object from a Discord snowflake.
    See [this](https://i.imgur.com/UxWvdYD.png) image for more information.

    Parameters
    ----------
    snowflake: Union[:class:`str`, :class:`int`]
        The snowflake to parse.

    Returns
    -------
    :class:`discord.Snowflake`
        The parsed snowflake.
    """
    return Snowflake(snowflake=snowflake, discord_snowflake=True)


@discord.utils.copy_doc(parse_discord_snowflake)
def snowflake_timestamp(snowflake: int | str) -> datetime.datetime:
    """Parses a Discord snowflake and returns the creation date in UTC.
    Wrapper for :func:`discord.utils.parse_discord_snowflake`.

    Parameters
    ----------
    snowflake: Union[:class:`str`, :class:`int`]
        The snowflake to parse.

    Returns
    -------
    :class:`datetime.datetime`
        The creation date of the snowflake.
    """

    return parse_discord_snowflake(snowflake).datetime


def get_any_key(
    keys: Iterable[str],
    d: Mapping[Any, Any],
    *,
    default: Any = None,
    case_sensitive: bool = False,
    try_spaces: bool = False,
) -> tuple[Any, str | None]:
    """Tries to get any key from the provided dictionary.

    Parameters
    ----------
    keys : Iterable[:class:`Hashable`]
        The keys to try to get from the dictionary.
    d : Dict[:class:`Hashable`, :class:`Any`]
        The dictionary to get the keys from.
    default : :class:`Any`
        The default value to return if none of the keys are found.
    case_sensitive : :class:`bool`
        Whether to perform a case sensitive search. Defaults to ``False``.
    try_spaces : :class:`bool`

        Whether to try replacing separator characters (such as spaces, underscores, etc.) in the keys. Defaults to ``False``.
    Returns
    -------
    :class:`Any`
        The value of the first key found in the dictionary, or the default value if none of the keys are found. If no keys are found, returns `default` (or None if default is not provided).
    :class:`Hashable`
        The key that was found in the dictionary. If no keys are found, returns None.
    The return is a tuple of the value and the key found.
    """

    for key in keys:
        search_key = key
        if not case_sensitive and isinstance(search_key, str):
            search_key = search_key.lower()
            d_keys: Mapping[Any, Any] = {k.lower(): v for k, v in d.items() if isinstance(k, str)}
        else:
            d_keys = d

        if try_spaces and isinstance(search_key, str):
            SPACING_CHARS = [' ', '_', '-']
            possible_keys = set()
            possible_keys.add(search_key)
            for spacing_char in SPACING_CHARS:
                for other_spacing_char in SPACING_CHARS:
                    if spacing_char == other_spacing_char:
                        continue
                possible_keys.add(search_key.replace(spacing_char, other_spacing_char))
            for pk in possible_keys:
                if pk in d_keys:
                    return d_keys.get(pk, default), pk
        else:
            if search_key in d_keys:
                return d_keys.get(search_key, default), search_key  # should never default here but just in case it does

    return default, None


async def create_codeblock(content: str | app_commands.locale_str, lang: CodeblockLanguage = 'py') -> str:
    """Creates a codeblock for formatted for Discord.

    Parameters
    ----------
    content: Union[:class:`str`, :class:`discord.app_commands.locale_str`]
        The content of the codeblock.
    lang: CodeblockLanguage, optional
        The language code of the codeblock. Defaults to ``py``.

    Returns
    -------
    :class:`str`
        The formatted codeblock.

    Raises
    ------
    :class:`ValueError`
        If the language is not a valid language code.
    """
    if lang not in CODEBLOCK_LANGUAGES:
        raise ValueError(f'Invalid Language: {lang}')
    fmt: str | app_commands.locale_str = '```'
    return f'{fmt}{lang}\n{content}{fmt}'


# add some mentioning method shortcuts

# regexes for each of the mention patterns

# supports old format as well with the ! inside
USER_MENTION_STR_FORMAT: re.Pattern[str] = re.compile(r'<@!?(\d+)>')

ROLE_MENTION_STR_FORMAT: re.Pattern[str] = re.compile(r'<@&(\d+)>')

CHANNEL_MENTION_STR_FORMAT: re.Pattern[str] = re.compile(r'<#(\d+)>')


def _generic_mention_str(
    obj: discord.abc.User | discord.Role | discord.abc.GuildChannel | int | str,
    /,
    *,
    pattern: re.Pattern[str],
    mention_prefix: str,
    default_dpy: bool = True,
) -> str:
    """Returns a normalized mention string from an object, raw ID, or mention string."""
    mention_str = ''

    if not obj:
        return ''

    if isinstance(obj, (discord.abc.User, discord.Role, discord.abc.GuildChannel)):
        if default_dpy:
            # default to what discord.py uses
            return obj.mention
        obj = int(obj.id)

    if isinstance(obj, str):
        raw_obj = obj.strip()

        # If it's already a valid mention for this type, extract the ID from the regex capture group.
        match = pattern.fullmatch(raw_obj)
        if match is not None:
            obj = int(match.group(1))
        else:
            # Fallback to raw numeric IDs passed as strings.
            if raw_obj.isdigit():
                obj = int(raw_obj)
            else:
                # Can't parse this into the requested mention type.
                return raw_obj

    if isinstance(obj, int):
        mention_str = f'<{mention_prefix}{obj}>'

    return mention_str


def user_mention_str(user_obj: discord.abc.User | int | str, /, default_dpy: bool = True) -> str:
    """Returns a user mention string for the given user object or ID.

    Parameters
    ----------
    user_obj: Union[:class:`discord.abc.User`, :class:`discord.User`, :class:`discord.Member`, :class:`int`, :class:`str`]
        The user object or ID to mention.
    default_dpy: bool
        Whether to use the default discord.py mention format if available. If false, uses a constant mention format defined in the utils library. Default to True.
    Returns
    -------
    :class:`str`
        The user mention string. Empty string if invalid input is given.
    """
    return _generic_mention_str(
        user_obj,
        pattern=USER_MENTION_STR_FORMAT,
        mention_prefix='@',
        default_dpy=default_dpy,
    )


def role_mention_str(role_obj: discord.Role | int | str, /, default_dpy: bool = True) -> str:
    """Returns a role mention string for the given role object or ID."""
    return _generic_mention_str(
        role_obj,
        pattern=ROLE_MENTION_STR_FORMAT,
        mention_prefix='@&',
        default_dpy=default_dpy,
    )


umention = user_mention_str
rmention = role_mention_str


def channel_mention_str(channel_obj: discord.abc.GuildChannel | int | str, /, default_dpy: bool = True) -> str:
    """Returns a channel mention string for the given channel object or ID.

    Parameters
    ----------
    channel_obj: Union[:class:`discord.abc.GuildChannel`, :class:`int`, :class:`str`]
        The channel object or ID to mention.

    Returns
    -------
    :class:`str`
        The channel mention string. Empty string if invalid input is given.
    """
    return _generic_mention_str(
        channel_obj,
        pattern=CHANNEL_MENTION_STR_FORMAT,
        mention_prefix='#',
        default_dpy=default_dpy,
    )


cmention = channel_mention_str

USER_PROFILE_URL_PREFIX = 'https://discord.com/users/'

ACTIVITY_VERBS: dict[discord.ActivityType, str] = {
    discord.ActivityType.playing: 'Playing',
    discord.ActivityType.listening: 'Listening to',
    discord.ActivityType.watching: 'Watching',
    discord.ActivityType.competing: 'Competing in',
    discord.ActivityType.streaming: 'Streaming',
}


def user_profile_url(user: discord.abc.User | int | str, /) -> str:
    """Returns the URL that opens a user's Discord profile, e.g. for a link button."""
    user_id = user.id if isinstance(user, discord.abc.User) else user
    return f'{USER_PROFILE_URL_PREFIX}{user_id}'


def format_discord_date(dt: datetime.datetime | None, /) -> str:
    """Returns a full date followed by a relative one, e.g. ``<t:..:F> (<t:..:R>)``. Returns ``'N/A'`` for ``None``."""
    if dt is None:
        return 'N/A'
    return f'{dctimestamp(dt, "F")} ({dctimestamp(dt, "R")})'


def unmapped_public_flag_bits(value: int, /) -> list[int]:
    """Returns the bit positions set in a ``public_flags`` value that discord.py has no name for.

    Discord adds badges before discord.py names them, so callers can log these to spot new ones.
    """
    known = 0
    for mask in discord.PublicUserFlags.VALID_FLAGS.values():
        known |= mask
    unknown = value & ~known
    return [bit for bit in range(unknown.bit_length()) if unknown >> bit & 1]


def display_roles(roles: Sequence[discord.Role], /, *, include_everyone: bool = False) -> list[discord.Role]:
    """Returns roles highest first, as Discord shows them. Drops @everyone unless ``include_everyone`` is true.

    Takes roles sorted lowest first, like :attr:`discord.Member.roles`.
    """
    return [role for role in reversed(roles) if include_everyone or not role.is_default()]


def role_icon_markup(role: discord.Role, /) -> str:
    """Returns a role's icon as message text, with a trailing space: the unicode emoji, or an ``icon`` link
    for an image icon (text can't show it inline). Returns ``''`` when the role has no icon."""
    icon = role.display_icon
    if icon is None:
        return ''
    if isinstance(icon, str):
        return f'{icon} '
    return f'{dchyperlink("icon", icon.url)} '


def activity_line(activity: ActivityTypes, /) -> str:
    """Returns one line describing an activity, e.g. ``Playing **Chess**``."""
    if isinstance(activity, discord.Spotify):
        return f'Listening to **{activity.title}** by {activity.artist}'
    if isinstance(activity, discord.CustomActivity):
        return f'Custom status: {activity.name or "(empty)"}'
    return f'{ACTIVITY_VERBS.get(activity.type, "Doing")} **{activity.name or "Unknown"}**'


def user_nameplate(user: discord.User | discord.Member, /) -> discord.Collectible | None:
    """Returns the user's nameplate collectible, or ``None``. Use ``.static.url`` for its image.

    Always ``None`` before discord.py 2.7, which added collectibles.
    """
    if discord.version_info < (2, 7):
        return None
    return next((c for c in user.collectibles if c.type is discord.CollectibleType.nameplate), None)


async def read_asset(asset: discord.Asset | None, /) -> bytes | None:
    """Reads a Discord asset, such as an avatar, icon, banner or splash, into bytes.

    Any error while reading is logged and ``None`` is returned, so one unreadable asset
    (for example an icon Discord has removed) cannot abort the caller.

    Parameters
    ----------
    asset: Optional[:class:`discord.Asset`]
        The asset to read. ``None`` returns ``None`` without a request.

    Returns
    -------
    Optional[:class:`bytes`]
        The raw bytes of the asset, or ``None`` if it is missing or could not be read.
    """
    if not asset:
        return None
    try:
        return await asset.read()
    except Exception:
        logger.exception('Failed to read Discord asset %s', getattr(asset, 'url', asset))
        return None


@lru_cache(maxsize=1000)
def _autocomplete(
    current: str | app_commands.locale_str, items: Sequence[Any], cutoff: float = 0.4
) -> Sequence[tuple[str, Any]]:
    """
    Internal method for autocompleting a command choice. Utilizes an LRU cache (see :meth:`functools.lru_cache`) to store the results.
    If you want to use this method, use :meth:`generic_autocomplete` instead.
    """
    if not items:
        return []

    if isinstance(current, app_commands.locale_str):
        current = current.message
    current = current.lower().strip()

    if not current:
        if isinstance(items[0], tuple) and len(items[0]) == 2:
            return items[:24]
        else:
            return [(str(item), item) for item in items[:24]]

    if isinstance(items[0], tuple) and len(items[0]) == 2:
        item_names = [x[0] for x in items]
    else:
        item_names = items

    allmatches = difflib.get_close_matches(current, item_names, n=24, cutoff=cutoff)

    matched_items = []
    for match in allmatches:
        if isinstance(items[0], tuple) and len(items[0]) == 2:
            for item in items:
                if item[0] == match:
                    matched_items.append(item)
        else:
            matched_items.append((match, match))

    return matched_items


# @alru_cache(maxsize=1000)
async def generic_autocomplete(
    current: str | app_commands.locale_str,
    items: Sequence[Any] | Sequence[tuple[Any, Any]],
    interaction: discord.Interaction | None = None,
    cutoff: float = 0.4,
) -> list[app_commands.Choice]:
    """Autocompletes a command choice.

    Parameters
    ----------
    current: Union[:class:`str`, :class:`discord.app_commands.locale_str`]
        The current input.
    items: Union[Sequence[Any], Sequence[Tuple[Any, Any]]]
        The items to autocomplete. Can either be a list of items or a list of tuples with the first element being the name of the item and the second element being the value of the item.
    interaction: Optional[:class:`discord.Interaction`]
        The interaction related to this autocomplete. None by default.
    cutoff: Optional[:class:`float`]
        The cutoff decimal to be passed into :meth:`difflib.get_close_matches`. 0.4 by default.

    Returns
    -------
    List[:class:`discord.app_commands.Choice`]
        The list of choices for the autocomplete. Will return a maximum of 24 choices.
    """
    allmatches = _autocomplete(current, tuple(items), cutoff=cutoff)
    return [app_commands.Choice(name=x[0], value=x[1]) for x in allmatches]


def merge_permissions(
    overwrite: discord.PermissionOverwrite,
    permissions: discord.Permissions,
    **perms: bool,
) -> None:
    """Merges the passed permissions into a permission overwrite.

    .. note::
        This merge of permissions is done in place, meaning the overwrite object passed in will be merged. This means that this method does not return anything.

    Parameters
    ----------
    overwrite : discord.PermissionOverwrite
        The permission overwrite to merge the permissions into.
    permissions : discord.Permissions
        The permissions to merge.
    """
    for perm, value in perms.items():
        if getattr(permissions, perm):
            setattr(overwrite, perm, value)


def generate_transaction_id(guild_id: int | None = None, user_id: int | None = None, length: int = 36) -> str:
    """Generates a UUID for an error.

    Parameters
    ----------
    guild_id: Optional[:class:`int`]
        The ID of the guild for the transaction.
    user_id: Optional[:class:`int`]
        The ID of the user for the transaction.
    length: :class:`int`
        How long the UUID should be. Defaults to ``36``.

    Returns
    -------
    :class:`str`
        The UUID for the error.
    """
    if guild_id is None:
        guild_id = 0
    if user_id is None:
        user_id = 0
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f'{guild_id}-{user_id}-{utcnow().timestamp()}'))[:length]


def oauth_url(
    client_id: int | str,
    *,
    permissions: discord.Permissions = MISSING,
    guild: DiscordSnowflake = MISSING,
    integration_type: IntegrationType | int = IntegrationType.guild,
    redirect_uri: str = MISSING,
    scopes: Iterable[str] = MISSING,
    disable_guild_select: bool = False,
    state: str | app_commands.locale_str = MISSING,
) -> str:
    """A helper function that returns the OAuth2 URL for inviting the bot into guilds.

    This method is modified from the :meth:`discord.utils.oauth_url` method in discord.py to include the `integration_type` parameter.

    Parameters
    ----------
    client_id: Union[:class:`int`, :class:`str`]
        The client ID of the bot.
    permissions: :class:`discord.Permissions`
        The permissions the bot should have in the guild. Defaults to ``MISSING``..
    guild: :class:`discord.abc.Snowflake`
        The guild to preselect in the authorization screen. Defaults to ``MISSING``..
    integration_type : Union[:class:`src.kens_utils.enums.IntegrationType`, :class:`int`]
        The type of integration for the bot. Defaults to :class:`src.kens_utils.enums.IntegrationType.guild`.
    redirect_uri: :class:`str`
        The redirect URI for the bot. Defaults to ``MISSING``.
    scopes: Iterable[:class:`str`]
        The scopes the bot should have. Defaults to ``MISSING``.
    disable_guild_select: :class:`bool`
        Whether to disable the guild select. Defaults to ``False``.
    state: Union[:class:`str`, :class:`discord.app_commands.locale_str`]
        The state of the bot. Defaults to ``MISSING``.

    Returns
    -------
    :class:`str`
        The OAuth2 URL for inviting the bot into guilds.
    """

    url = f'https://discord.com/oauth2/authorize?client_id={client_id}'
    url += '&scope=' + '+'.join(scopes or ('bot', 'applications.commands'))
    if permissions is not MISSING:
        url += f'&permissions={permissions.value}'
    if guild is not MISSING:
        url += f'&guild_id={guild.id}'
    if disable_guild_select:
        url += '&disable_guild_select=true'
    if redirect_uri is not MISSING:
        url += '&response_type=code&' + urlencode({'redirect_uri': redirect_uri})
    if state is not MISSING:
        url += f'&{urlencode({"state": state})}'
    if integration_type is not MISSING:
        url += f'&integration_type={int(integration_type)}'

    return url


def get_max_file_upload_limit(
    ctx: commands.Context | None = None,
    *,
    interaction: discord.Interaction | None = None,
    guild: discord.Guild | None = None,
):
    """This method returns the maximum file upload limit for a guild, if provided.
    If a guild isn't provided, returns the default file upload limit for Discord (defined as ``DISCORD_FILE_SIZE_LIMIT``).

    You can find the current file upload limit for Discord at :ddocs:`reference#uploading-files`.

    .. note::
        The `guild` parameter will take precedence over the `ctx` and `interaction` parameters. The `ctx` and `interaction` parameters are only used if `guild` is not provided.

    Parameters
    ----------
    ctx: Optional[:class:`discord.ext.commands.Context`]
        The context object related to the context of the guild. defaults to ``None``.
    interaction: Optional[:class:`discord.Interaction`]
        The interaction object related to the context of the guild. defaults to ``None``.
    guild: Optional[discord.Guild]
        The guild to get the file upload limit for. defaults to ``None``.
    """
    if not guild:
        if ctx:
            guild = ctx.guild
        elif interaction:
            guild = interaction.guild

    if guild:
        return guild.filesize_limit

    return DISCORD_FILE_SIZE_LIMIT


def string_io(text: str) -> bytes:
    """StringIO for the `fp` parameter of a :class:`discord.File` is not officially supported, it only "works on accident".
    Because it could stop working at some point, this function takes a string and encodes it as a `bytes` object, and works
    as a drop-in replacement for StringIO in a `discord.File` context."""
    return text.encode('utf-8')


def list_to_occurance_dict(items: list[str], *, normalize_items: bool = False, reverse: bool = True) -> dict[str, int]:
    """Method that counts the amount of strings in a list, and turns it into a dictionary with the string and the count.

    Example:
        items = ["apple", "orange", "cherry", "apple", "cherry", "banana"]
        reverse = False
        ->
        {"apple": 2, "cherry": 2, "banana": 1, "orange": 1}

    The ``reverse`` argument will return the dictionary from greatest to least if False. Defaults to True.

    The ``normalize_items`` argument will strip and lowercase all strings before constricting the dictonary.

    Example (same as above, with reverse=False):
        {"banana": 1, "orange": 1, "apple": 2, "cherry": 2}
    """
    if normalize_items:
        items = [item.strip().lower() for item in items]

    # better than a for loop ig
    occurrence_counter = Counter(items)

    # sort the counter dictionary
    sorted_occurrence = sorted(
        occurrence_counter.most_common(),
        key=lambda x: (x[1], x[0]) if reverse else (-x[1], x[0]),
    )

    return dict(sorted_occurrence)


async def send_modal_hybrid(ctx: ContextU, modal: discord.ui.Modal, *args, **kwargs) -> discord.Message | None:
    """A method that will send a modal in a hybrid command context.
    You can only reply with a modal in reply to interactions,
    meaning that you cannot send a modal if it is in reply to a prefix command.
    To get around this, this method replies with a button/view that the user can click to open the modal.
    If the command was invoken with an interaction, it will reply with a modal as normal.
    Args and Kwargs passed in will be used for the `ctx.reply` call if its a context command.
    Reply will be sent ephemerally by default.

    Parameters
    ----------
    ctx: ContextU
        The context of the command.

    Returns
    -------
    Optional[discord.Message]
        The message if it was a context invocation, or None if an interaction response.
    """

    if ctx.interaction:
        await ctx.interaction.response.send_modal(modal)
        return None

    if not args and 'embed' not in kwargs.keys():  # no content, no embed
        kwargs['embed'] = makeembed_bot(description='Click the button below to open the modal/form.')

    if kwargs.get('ephemeral', None) is None:
        kwargs['ephemeral'] = True

    kwargs['view'] = SendModalView(modal=modal, author_id=ctx.author.id)
    kwargs['view'].message = await ctx.reply(*args, **kwargs)
    return kwargs['view'].message


def get_copyable_slash_command_format(qualified_name: str, kwargs: dict[str, str | int | float | bool]):
    """This method generates a copyable slash command that is runnable when copied.
    If you are looking for a clickable mention of a slash command, look into the :meth:`src.MentionableTree.get_command_mention` method on the :class:`src.MentionableTree` class.

    Parameters
    ----------
    qualified_name : str
        Full name of the slash command.

    Any args or kwargs passed will be used in the copyable slash command.

    Example:

    qualified_name="lookup ranked", kwargs={"platform": "Xbox", "username": "myusernamehere"}
    -> "/lookup ranked platform:Xbox username:myusernamehere"
    """
    qualified_name = qualified_name.strip().lstrip('/')  # no whitespace, remove slash from beginning if present

    actual_kwargs = {}
    # special formatting for boolean values, null values
    for key, value in kwargs.items():
        if value is None:
            value = ''  # the key shuold still show, but just be blank if passed in.
        elif isinstance(value, bool):
            value = str(value)
        elif isinstance(value, int):
            value = str(value)
        actual_kwargs[key] = value

    return f'/{qualified_name} {" ".join([k + ":" + str(v) for k, v in actual_kwargs.items()])}'
