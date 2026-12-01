"""The help command: subcommand and cog visibility for owners, and the translation callable."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from discord.ext import commands

from ..src.kens_utils.help_command import HelpCog, _backup_command_embed, get_translation_callable


async def _noop(ctx):
    pass


def _fake_bot(is_owner: bool = False):
    return SimpleNamespace(
        get_command_mention=AsyncMock(side_effect=lambda name: f'`/{name}`'),
        is_owner=AsyncMock(return_value=is_owner),
    )


def _field(embed, name):
    return next(f.value for f in embed.fields if f.name == name)


@pytest.mark.asyncio
async def test_group_embed_lists_hidden_subcommands_only_for_owner():
    group = commands.Group(_noop, name='group')
    group.add_command(commands.Command(_noop, name='shown'))
    group.add_command(commands.Command(_noop, name='secret', hidden=True))
    bot = _fake_bot()

    embed = await _backup_command_embed(group, '!', bot, author_is_owner=False)
    assert 'shown' in _field(embed, 'Subcommands') and 'secret' not in _field(embed, 'Subcommands')

    embed = await _backup_command_embed(group, '!', bot, author_is_owner=True)
    assert 'secret' in _field(embed, 'Subcommands')


@pytest.mark.asyncio
async def test_cog_help_hides_hidden_commands_from_non_owner():
    visible = commands.Command(_noop, name='visible')
    hidden = commands.Command(_noop, name='hidden', hidden=True)
    cog = SimpleNamespace(qualified_name='Stats', description='Stats', get_commands=lambda: [visible, hidden])

    for is_owner, expects_hidden in ((False, False), (True, True)):
        bot = _fake_bot(is_owner)
        context = SimpleNamespace(bot=bot, author=SimpleNamespace(id=1), interaction=None, clean_prefix='!')
        view = await HelpCog.__ainit__(cog, context=context)
        embed = await view.embed()
        listed = _field(embed, 'Commands')
        assert 'visible' in listed
        assert ('hidden' in listed) is expects_hidden
        view.stop()


@pytest.mark.asyncio
async def test_translation_without_interaction_only_formats():
    translate = await get_translation_callable(None)
    assert await translate('Hi {n}', n=3) == 'Hi 3'
    assert await translate('Plain') == 'Plain'


@pytest.mark.asyncio
async def test_translation_uses_the_interaction_translator_and_falls_back():
    interaction = SimpleNamespace(translate=AsyncMock(return_value='Salut {n}'))
    translate = await get_translation_callable(interaction)
    assert await translate('Hi {n}', n=3) == 'Salut 3'

    interaction = SimpleNamespace(translate=AsyncMock(return_value=None))
    translate = await get_translation_callable(interaction)
    assert await translate('Hi {n}', n=3) == 'Hi 3'


@pytest.mark.asyncio
async def test_help_description_comes_from_configure_then_bot_description():
    from ..src.kens_utils.help_command import HelpView
    from ..src.kens_utils.settings import configure, settings

    bot = SimpleNamespace(
        user=SimpleNamespace(mention='@bot', name='bot', display_avatar=SimpleNamespace(url='u')),
        description='From the bot.',
        is_owner=AsyncMock(return_value=False),
    )
    context = SimpleNamespace(bot=bot, author=SimpleNamespace(id=1), interaction=None, clean_prefix='!')
    try:
        assert (await HelpView(context=context, cogs=[]).embed()).description.endswith('From the bot.')

        configure(help_description='From configure.')
        assert (await HelpView(context=context, cogs=[]).embed()).description.endswith('From configure.')
    finally:
        settings.help_description = None
