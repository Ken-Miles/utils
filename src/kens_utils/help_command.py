from __future__ import annotations

import abc
import difflib
import functools
import itertools
import sys
from collections.abc import Awaitable, Callable, Generator, Iterable, Mapping, Sequence
from typing import TYPE_CHECKING, Any, Concatenate, TypeAlias, TypeVar

import discord
from discord.ext import commands
from typing_extensions import ParamSpec

from .methods import makeembed_failedaction
from .settings import settings
from .views import CustomBaseView

# self typing works differently after 3.11
if sys.version_info >= (3, 11):  # type: ignore  # noqa: UP036
    from typing import Self
else:
    from typing_extensions import Self  # type: ignore  # noqa: I001, UP035

if TYPE_CHECKING:
    from discord.ext.commands import Cog, Command, Context

    from .bot import BotU
    from .context import ContextU

# fmt: off
__all__ = (
    'BaseView',
    'CogSelecter',
    'CommandSelecter',
    'GoBack',
    'GoHome',
    'Help',
    'HelpCog',
    'HelpCommand',
    'HelpGroup',
    'HelpView',
    'Stop',
    'grouper',
)
# fmt: on

T = TypeVar('T')
P = ParamSpec('P')
BaseViewInit = Callable[Concatenate['BaseView', P], T]
CommandType: TypeAlias = commands.Command[Any, ..., Any]
GroupType: TypeAlias = commands.Group[Any, ..., Any]

DEFAULT_BOT_DESCRIPTION = 'A general purpose bot for all your needs.'
QUESTION_MARK = '\N{BLACK QUESTION MARK ORNAMENT}'
HOME = '\N{HOUSE BUILDING}'
NON_MARKDOWN_INFORMATION_SOURCE = '\N{INFORMATION SOURCE}'


def _wrap_init(__init__: BaseViewInit[P, T]) -> BaseViewInit[P, T]:
    @functools.wraps(__init__)
    def wrapped(self: BaseView, *args: P.args, **kwargs: P.kwargs) -> T:
        result = __init__(self, *args, **kwargs)
        self._add_menu_children()  # pyright: ignore[reportPrivateUsage]
        return result

    return wrapped


def _find_home(view: BaseView) -> BaseView | None:
    home: BaseView = view

    while parent := getattr(home, 'parent', None):
        home = parent

    if home is view:
        return None

    return home


def grouper(n: int, iterable: Iterable[T]) -> Generator[tuple[T, ...], None, None]:
    it = iter(iterable)
    while True:
        chunk = tuple(itertools.islice(it, n))
        if not chunk:
            return

        yield chunk


def _message_id(interaction: discord.Interaction) -> int:
    # a component interaction always comes from a message
    assert interaction.message is not None
    return interaction.message.id


def _format(text: str, format_kwargs: dict[str, Any]) -> str:
    # named placeholders ("{limit}") survive word reordering in translations; positional "{}" does not
    return text.format(**format_kwargs) if format_kwargs else text


async def get_translation_callable(
    interaction: discord.Interaction | None = None,
) -> Callable[..., Awaitable[str]]:
    """Returns a callable that translates a string for the interaction's locale and formats it with kwargs.

    Without an interaction, or when the tree has no translator, the string is returned unchanged (formatted).
    """

    async def translate(string: str | Any, /, **format_kwargs: Any) -> str:
        translated = await interaction.translate(string) if interaction else None
        return _format(translated or str(string), format_kwargs)

    return translate


async def _backup_command_embed(
    command: CommandType,
    prefix: str,
    bot: BotU,
    author_is_owner: bool = False,
    interaction: discord.Interaction | None = None,
) -> discord.Embed:
    embed = discord.Embed(
        title=command.qualified_name,
        description=command.help,
    )

    __ = await get_translation_callable(interaction)

    subcommands = getattr(command, 'commands', None)

    if command.usage:
        how_to_use = command.usage
    else:
        how_to_use = f'`{prefix}{command.qualified_name} {command.signature}'.strip() + '`'

    # if command.extras:
    #     if command.extras.get('usage_examples',None):
    #         examples = "\nExamples:"
    #         for example in command.extras['usage_examples']:
    #             examples += f"\n`{prefix}{command.qualified_name} {' '.join(example.values())}`"

    if '`' not in (slash_mention := await bot.get_command_mention(command.qualified_name)) and not subcommands:
        how_to_use += await __('\nOr clicking this -> {slash_mention}', slash_mention=slash_mention)

    embed.add_field(
        name=await __('How to use'),
        value=how_to_use,
    )

    if subcommands:
        embed.add_field(
            name=await __('Subcommands'),
            value=','.join(
                [
                    f'{await bot.get_command_mention(c.qualified_name)}'
                    for c in subcommands
                    if (not c.hidden) or (c.hidden and author_is_owner)
                ]
            ),
            inline=False,
        )

    if isinstance(command, commands.Group):
        embed.set_footer(text=await __('Select a subcommand to get more information about it.'))

    return embed


class Stop(discord.ui.Button['BaseView']):
    """A button used to stop the help command.
    Attributes
    ----------
    parent: :class:`discord.ui.View`
        The parent view of the help command.
    """

    __slots__: tuple[str, ...] = ('parent',)

    def __init__(self, parent: BaseView) -> None:
        self.parent: BaseView = parent
        super().__init__(
            style=discord.ButtonStyle.danger,
            label='Stop',
            row=4,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        """|coro|
        When called, will respond to the interaction by editing the message
        with the diabled view.
        Parameters
        ----------
        interaction: :class:`discord.Interaction`
            The interaction that was created by interacting with the button.
        """
        await interaction.response.defer()
        for child in self.parent.children:
            child.disabled = True  # type: ignore

        self.parent.stop()
        return await interaction.followup.edit_message(message_id=_message_id(interaction), view=self.parent)  # type: ignore


class GoHome(discord.ui.Button['BaseView']):
    """A button used to go home within the parent tree. Home
    is considered the root of the parent tree.
    Attributes
    ----------
    parent: Any
        The parent of the help command.
    bot: :class:`Bot`
        The bot that the help command is running on.
    """

    __slots__: tuple[str, ...] = (
        'parent',
        'bot',
    )

    def __init__(self, parent: BaseView) -> None:
        self.parent: BaseView = parent
        self.bot: BotU = parent.bot
        super().__init__(
            label='Go Home',
            emoji=HOME,
            row=4,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        """|coro|
        When called, will respond to the interaction by editing the message
        with the view's parent.
        Parameters
        ----------
        interaction: :class:`discord.Interaction`
            The interaction that was created by interacting with the button.
        """
        await interaction.response.defer()
        await interaction.followup.edit_message(
            message_id=_message_id(interaction),
            view=self.parent,
            embed=await self.parent.embed(),
        )


class GoBack(discord.ui.Button['BaseView']):
    """A button used to go back within the parent tree.
    Attributes
    ----------
    parent: :class:`discord.ui.View`
        The parent view of the help command.
    """

    __slots__: tuple[str, ...] = ('parent',)

    def __init__(self, parent: BaseView) -> None:
        super().__init__(label='Go Back', row=4)
        self.parent: BaseView = parent

    async def callback(self, interaction: discord.Interaction) -> None:
        """|coro|
        When called, will respond to the interaction by editing the message with the previous parent.
        Parameters
        ----------
        interaction: :class:`discord.Interaction`
            The interaction that was created by interacting with the button.
        """
        await interaction.response.defer()
        return await interaction.followup.edit_message(
            message_id=_message_id(interaction),
            embed=await self.parent.embed(),
            view=self.parent,
        )  # type: ignore


class BaseView(CustomBaseView, abc.ABC):
    """A base view that implements the logic that all other views implement.
    Parameters
    ----------
    context: :class:`Context`
        The context of the help command.
    timeout: Optional[:class:`float`]
        The amount of time in seconds before the view times out. Defaults
        to ``120.0``.
    parent: Optional[:class:`discord.ui.View`]
        The parent of this view. Defaults to ``None``.
    Attributes
    ----------
    context: :class:`Context`
        The context of the help command.
    timeout: Optional[:class:`float`]
        The amount of time in seconds before the view times out. Defaults
        to ``120.0``.
    parent: Optional[:class:`discord.ui.View`]
        The parent of this view. Defaults to ``None``.
    """

    __slots__: tuple[str, ...] = ('bot', 'author', 'parent', 'context')

    def __init_subclass__(cls: type[Self]) -> None:
        cls.__init__ = _wrap_init(cls.__init__)  # pyright: ignore
        return super().__init_subclass__()

    def __init__(
        self,
        *,
        context: Context[BotU],
        timeout: float | None = 120.0,
        parent: BaseView | None = None,
        **kwargs,
    ) -> None:
        self.bot: BotU = context.bot
        self.author: discord.Member | discord.User = context.author
        self.parent: BaseView | None = parent
        self.context: Context[BotU] = context
        super().__init__(timeout=timeout, author_id=context.author.id, **kwargs)

    # @abc.abstractproperty
    # def embed(self) -> discord.Embed:
    #     """:class:`discord.Embed`: The view's embed to display."""
    #     raise NotImplementedError
    async def embed(self) -> discord.Embed:
        """:class:`discord.Embed`: The view's embed to display."""
        raise NotImplementedError

    def _add_menu_children(self) -> None:
        if self.parent is not None:
            self.add_item(GoBack(self.parent))

            home = _find_home(self)
            if home:
                self.add_item(GoHome(home))

        self.add_item(Stop(self))

    def dump_kwargs(self) -> dict[str, Any]:
        """Dict[:class:`str`, Any]: A helper method to dump the view's create kwargs when creating a child view."""
        return {'context': self.context, 'timeout': self.timeout, 'parent': self}

    # already implemented in CustomBaseView

    # async def interaction_check(self, interaction: discord.Interaction) -> bool:
    #     """|coro|
    #     Called when the interaction is created. If the user is not the author of the message,
    #     it will alert the user and return ``False``.
    #     Parameters
    #     ----------
    #     interaction: :class:`discord.Interaction`
    #         The interaction that was created by interacting with the view.
    #     Returns
    #     -------
    #     :class:`bool`
    #         Whether the interaction should be allowed.
    #     """
    #     check = self.author == interaction.user

    #     if not check:
    #         await interaction.response.send_message("This menu is not for you.", ephemeral=True)
    #     return check

    # async def on_timeout(self):
    #     for child in self.children:
    #         if isinstance(child, (discord.ui.Button, discord.ui.Select)):
    #             child.disabled = True
    #     await self.context.message.edit(view=self)
    #     return await super().on_timeout()


class CommandSelecter(discord.ui.Select['BaseView']):
    """A select used to have the user select a command
    from a list of commands.
    Parameters
    ----------
    parent: :class:`BaseView`
        The parent that created this select.
    """

    __slots__: tuple[str, ...] = (
        'parent',
        '_command_mapping',
    )

    def __init__(self, *, parent: BaseView, cmds: Sequence[CommandType]) -> None:
        self.parent: BaseView = parent

        self._command_mapping: Mapping[str, CommandType] = {c.qualified_name: c for c in cmds}
        super().__init__(
            placeholder='Select a command...',
            options=[
                discord.SelectOption(
                    label=command.qualified_name,
                    description=command.brief[:100] if command.brief else '',
                    value=command.qualified_name,
                )
                for command in cmds
            ],
        )

    @classmethod
    async def __ainit__(cls, parent: BaseView, cmds: Sequence[CommandType]) -> Self:
        return cls(parent=parent, cmds=cmds)

    async def callback(self, interaction: discord.Interaction) -> None:
        """|coro|
        When called, will respond to the interaction by editing th emessage with
        a new view representing the selected command.
        Parameters
        ----------
        interaction: :class:`discord.Interaction`
            The interaction that was created by interacting with the button.
        """
        await interaction.response.defer()

        selected = self.values
        if not selected:
            return

        command = self._command_mapping[selected[0]]
        if isinstance(command, commands.Group):
            view = await HelpGroup.__ainit__(command, **self.parent.dump_kwargs())  # type: ignore
        else:
            view = await HelpCommand.__ainit__(command, **self.parent.dump_kwargs())  # type: ignore

        return await interaction.followup.edit_message(
            message_id=_message_id(interaction), embed=await view.embed(), view=view
        )  # type: ignore


class CogSelecter(discord.ui.Select['BaseView']):
    """A select prompting the user to select a cog.
    Attributes
    ----------
    parent: :class:`BaseView`
        The parent that created this view.
    """

    __slots__: tuple[str, ...] = ('parent', '_cog_mapping')

    def __init__(
        self,
        parent: BaseView,
        cog_mapping: Mapping[str, Cog],
        options: list[discord.SelectOption],
        author_is_owner: bool = False,
    ) -> None:
        self.parent: BaseView = parent
        self._cog_mapping = cog_mapping
        self.author_is_owner = author_is_owner

        super().__init__(placeholder='Select a group...', options=options, row=1)

    @classmethod
    async def __ainit__(cls, parent: BaseView, cogs: list[Cog]) -> Self:
        _cog_mapping: Mapping[str, Cog] = {c.qualified_name.lower(): c for c in cogs}

        options = []

        author_is_owner = await parent.context.bot.is_owner(parent.context.author)

        for cog in cogs:
            if getattr(cog, 'hidden', False) and not author_is_owner:
                continue

            # check if the cog is jishaku and if it's hidden
            if hasattr(cog, 'jsk') and cog.qualified_name == 'Jishaku':
                if getattr(getattr(cog, 'jsk'), 'hidden', False) and not author_is_owner:
                    continue

            if (
                all([command.hidden for command in cog.get_commands()]) and not author_is_owner
            ):  # if all commands in a cog are hidden
                continue

            description = cog.description or cog.__doc__
            options.append(
                discord.SelectOption(
                    label=cog.qualified_name,
                    value=cog.qualified_name.lower(),
                    description=description[:100] if description else '',
                )
            )

        return cls(
            parent=parent,
            cog_mapping=_cog_mapping,
            options=options,
            author_is_owner=author_is_owner,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        """|coro|
        When called, this will create a new view representing the selected cog.
        Parameters
        ----------
        interaction: :class:`discord.Interaction`
            The interaction that was used to select this option.
        """

        await interaction.response.defer()

        __ = await get_translation_callable(interaction)

        selected = self.values
        if not selected:
            return

        current_cog = self._cog_mapping[selected[0]]
        if getattr(current_cog, 'hidden', False) and not self.author_is_owner:
            return await interaction.followup.send(await __('You cannot view information about this cog.'), ephemeral=True)
        view = await HelpCog.__ainit__(
            cog=current_cog,
            **self.parent.dump_kwargs(),
        )
        view.message = interaction.message
        return await interaction.followup.edit_message(message_id=view.message.id, embed=await view.embed(), view=view)  # type: ignore


class HelpGroup(BaseView):
    """A view representing the help for a command group.
    Attributes
    ----------
    group: :class:`commands.Group`
        The group that this view represents.
    """

    __slots__: tuple[str, ...] = ('group',)

    def __init__(self, group: GroupType, author_is_owner: bool = False, **kwargs: Any) -> None:
        self.group: GroupType = group
        self.author_is_owner = author_is_owner
        super().__init__(**kwargs)

    @classmethod
    async def __ainit__(cls, group: GroupType, context: ContextU, **kwargs: Any) -> Self:
        author_is_owner = await context.bot.is_owner(context.author)
        instance = cls(group=group, context=context, author_is_owner=author_is_owner, **kwargs)
        group_commands = list(group.commands)
        for command in group_commands:
            if isinstance(command, commands.Group):
                group_commands.extend(command.commands)

        for chunk in grouper(20, group_commands):
            instance.add_item(await CommandSelecter.__ainit__(parent=instance, cmds=chunk))

        return instance

    async def embed(self) -> discord.Embed:
        """:class:`discord.Embed`: Returns an embed representing the help for the group."""
        return await _backup_command_embed(
            self.group,
            self.context.clean_prefix,
            self.context.bot,
            author_is_owner=self.author_is_owner,
            interaction=self.context.interaction,
        )


class HelpCommand(BaseView):
    """A view representing the help for a command.
    Attributes
    ----------
    command: :class:`commands.Command`
        The command that this view represents.
    """

    __slots__: tuple[str, ...] = ('command',)

    def __init__(self, command: CommandType, author_is_owner: bool = False, **kwargs: Any) -> None:
        self.command: CommandType = command
        self.author_is_owner = author_is_owner
        super().__init__(**kwargs)

    @classmethod
    async def __ainit__(cls, command: CommandType, context: ContextU, **kwargs: Any) -> Self:
        author_is_owner = await context.bot.is_owner(context.author)
        return cls(command=command, context=context, author_is_owner=author_is_owner, **kwargs)

    async def embed(self) -> discord.Embed:
        """:class:`discord.Embed`: Returns an embed representing the help for the group."""
        __ = await get_translation_callable(self.context.interaction)
        if self.command.hidden and not self.author_is_owner:
            return makeembed_failedaction(
                title=await __('Command not found'),
                description=await __('The command you are looking for was not found.'),
            )

        if help_embed := getattr(self.command, 'help_embed', None):
            return help_embed
        return await _backup_command_embed(
            self.command,
            self.context.clean_prefix,
            self.context.bot,
            author_is_owner=self.author_is_owner,
            interaction=self.context.interaction,
        )


class HelpCog(BaseView):
    """The view representing help for a specific Cog.
    Parameters
    ----------
    cog: :class:`Cog`
        The cog that this view represents.
    Attributes
    ----------
    cog: :class:`Cog`
        The cog that this view represents.
    """

    __slots__: tuple[str, ...] = ('cog', 'context')

    def __init__(
        self,
        cog: Cog,
        commands: list[Command],
        context: ContextU,
        author_is_owner: bool = False,
        **kwargs,
    ) -> None:
        self.cog: Cog = cog
        self.context = context
        self.author_is_owner = author_is_owner

        super().__init__(context=context, **kwargs)

    @classmethod
    async def __ainit__(cls, cog: Cog, context: ContextU, **kwargs: Any) -> Self:
        commands = []

        groups = []

        author_is_owner = await context.bot.is_owner(context.author)

        for cmd in cog.get_commands():
            if cmd.hidden and not author_is_owner:
                continue
            if not hasattr(cmd, 'commands'):
                commands.append(cmd)
            elif hasattr(cmd, 'commands'):
                groups.append(cmd)

        commands.extend(groups)

        instance = cls(
            cog=cog,
            commands=commands,
            context=context,
            author_is_owner=author_is_owner,
            **kwargs,
        )

        for chunk in grouper(20, commands):
            instance.add_item(await CommandSelecter.__ainit__(parent=instance, cmds=chunk))

        return instance

    async def embed(self) -> discord.Embed:
        """:class:`discord.Embed`: Returns an embed representing the help for the cog."""

        __ = await get_translation_callable(self.context.interaction)

        cog = self.cog
        embed = discord.Embed(
            title=cog.qualified_name,
            description=cog.description,
        )

        commands = [
            f'{await self.context.bot.get_command_mention(command.qualified_name)}'
            for command in cog.get_commands()
            if (not command.hidden or self.author_is_owner) and not hasattr(command, 'commands')
        ]

        groups = [
            f'`/{command.name}`'
            for command in cog.get_commands()
            if ((not command.hidden) or (command.hidden and self.author_is_owner)) and hasattr(command, 'commands')
        ]

        embed.add_field(
            name=await __('Commands'),
            value=','.join(
                commands,
            )
            or await __('No commands...'),
        )
        if groups:
            embed.add_field(
                name=await __('Groups'),
                value=','.join(
                    groups,
                )
                or await __('No groups...'),
            )
        embed.set_footer(text=await __('Use the dropdown to get more info on a command.'))
        return embed


class HelpView(BaseView):
    """The main Help View for the DuckHelper.
    When sending the initial Help Message with no arguments,
    this will be sent.
    Parameters
    ----------
    cogs: List[:class:`Cog`]
        A list of cogs to display in the help view.
    """

    __slots__: tuple[str, ...] = ()

    def __init__(self, context: ContextU, cogs: list[Cog], **kwargs: Any) -> None:
        self.cogs = cogs
        self.context = context
        super().__init__(context=context, **kwargs)
        # self.add_item(cog_selector)

    @classmethod
    async def __ainit__(cls, cogs: list[Cog], context: ContextU, **kwargs: Any) -> Self:
        instance = cls(context=context, cogs=cogs, **kwargs)
        selector = await CogSelecter.__ainit__(parent=instance, cogs=cogs)
        instance.add_item(selector)
        return instance

    async def embed(self) -> discord.Embed:
        """:class:`discord.Embed`: The master embed for this view."""
        __ = await get_translation_callable(self.context.interaction)
        try:
            prefix = self.context.clean_prefix
        except AttributeError:
            prefix = self.context.bot.user.mention  # type: ignore

        getting_help: list[str] = [
            await __(
                'Use `{prefix}help <command>` for more info on a command.',
                prefix=prefix,
            ),
            await __('There is also `{prefix}help <command> [subcommand]`.', prefix=prefix),
            await __(
                'Use `{prefix}help <category>` for more info on a category.',
                prefix=prefix,
            ),
            (await __('You can also use the menu below to view a category.')),
        ]

        embed = discord.Embed(
            title=await __('Bot Help Menu'),
            description=await __(
                "Hello, I'm {bot_mention}! {bot_description}",
                bot_mention=self.context.bot.user.mention,  # type: ignore
                bot_description=settings.help_description or self.context.bot.description or DEFAULT_BOT_DESCRIPTION,
            ),
        )
        embed.set_author(
            name=self.context.bot.user.name,
            icon_url=self.context.bot.user.display_avatar.url,  # type: ignore
        )
        embed.add_field(name=await __('Getting Help'), value='\n'.join(getting_help), inline=False)
        return embed


class Help(commands.HelpCommand):
    """The main Help Command for the Bot.
    This help command works on a parential basis. This means there is a parent hierarchy
    that can be tracked per invoke by going up the parent chain.
    """

    if TYPE_CHECKING:
        context: ContextU

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs, verify_checks=False)

    async def _filter_mapping(self, mapping: Mapping[Cog | None, list[CommandType]]) -> Mapping[Cog, list[CommandType]]:
        """An internal helper method to filter all commands."""
        cmds = sum(mapping.values(), [])
        await self.filter_commands(cmds)

        cogs: dict[Cog, list[CommandType]] = {}
        for command in cmds:
            if not command.cog:
                continue

            cogs.setdefault(command.cog, []).append(command)

        return cogs

    async def send_bot_help(self, mapping: Mapping[Cog | None, list[CommandType]]) -> discord.Message:  # type: ignore
        """|coro|
        A method used to send the bot's main help message.
        Parameters
        ----------
        mapping: Mapping[Optional[:class:`Cog`], List[:class:`commands.Command`]]
            A mapping of :class:`Cog` to its list of commands.
        Returns
        -------
        :class:`discord.Message`
            The message that was sent to the user.
        """
        corrected_mapping = await self._filter_mapping(mapping)
        view = await HelpView.__ainit__(
            list(corrected_mapping.keys()),
            context=self.context,
        )
        view.message = await self.context.send(embed=await view.embed(), view=view)
        return view.message

    async def send_cog_help(self, cog: Cog, /) -> discord.Message:  # type: ignore
        """|coro|
        A method used to send the cog help message for the given cog.
        Parameters
        ----------
        cog: :class:`Cog`
            The cog to get the help message for.
        Returns
        -------
        :class:`discord.Message`
            The message that was sent to the user.
        """
        view = await HelpCog.__ainit__(cog, context=self.context)
        view.message = await self.context.send(embed=await view.embed(), view=view)
        return view.message

    async def send_group_help(self, group: GroupType, /) -> discord.Message:  # type: ignore
        """|coro|
        A method used to display the help message for the given group.
        Parameters
        ----------
        group: :class:`commands.Group`
            The group to display help for.
        Returns
        -------
        :class:`discord.Message`
            The message that was sent to the user.
        """
        view = await HelpGroup.__ainit__(group, context=self.context)
        view.message = await self.context.send(embed=await view.embed(), view=view)
        return view.message

    async def send_command_help(self, command: CommandType, /) -> discord.Message:  # type: ignore
        """|coro|
        A method used to display the help message for the given command.
        Parameters
        ----------
        command: :class:`commands.Command`
            The group to display help for.
        Returns
        -------
        :class:`discord.Message`
            The message that was sent to the user.
        """
        view = await HelpCommand.__ainit__(command, context=self.context)
        view.message = await self.context.send(embed=await view.embed(), view=view)
        return view.message

    async def command_not_found(self, string: str, /) -> str:  # type: ignore
        """|coro|
        A coroutine called when a command is not found. This will return any matches that are similar
        to what was searched for.
        Parameters
        ----------
        string: :class:`str`
            The command that the user tried to search for but couldn't find.
        Returns
        -------
        :class:`str`
            The string that will be sent to the user alerting them that the command was not found.
        """
        __ = await get_translation_callable(self.context.interaction)

        matches = [c.qualified_name for c in self.context.bot.commands]
        matches.extend(c.qualified_name for c in self.context.bot.cogs.values())

        maybe_found = await self.context.bot.wrap(difflib.get_close_matches, string, matches, n=1, cutoff=0.01)  # type: ignore
        s = await __(
            'The command / group called "{string}" was not found. Did you mean...\n',
            string=string,
        )
        for maybe_str in maybe_found[:3]:
            s += f'`{self.context.prefix}{maybe_str}`?\n'
        return s

    async def subcommand_not_found(self, command: CommandType, string: str, /) -> str:  # type: ignore
        """|coro|
        A coroutine called when a subcommand is not found. This will return any matches that are similar
        to what was searched for.
        Parameters
        ----------
        command: :class:`commands.Command`
            The command that doesn't have a subcommand requested.
        string: :class:`str`
            The command that the user tried to search for but couldn't find.
        Returns
        -------
        :class:`str`
            The string that will be sent to the user alerting them that the command was not found.
        """
        __ = await get_translation_callable(self.context.interaction)

        fmt = [
            await __(
                'There was no subcommand named "{string}" found on that command.',
                string=string,
            )
        ]
        if isinstance(command, commands.Group):
            maybe_found = await self.context.bot.wrap(
                difflib.get_close_matches,
                string,
                [c.qualified_name for c in command.commands],
                n=1,
                cutoff=0.01,
            )  # type: ignore
            fmt.append(await __(' Did you mean...\n'))
            for maybe_str in maybe_found[:3]:
                fmt.append(f'`{maybe_str}`\n')

        return ''.join(fmt)


async def setup(bot: BotU) -> None:
    bot.help_command = Help()


async def teardown(bot: BotU) -> None:
    bot.help_command = commands.MinimalHelpCommand()
