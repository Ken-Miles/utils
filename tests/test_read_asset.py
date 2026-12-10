import logging
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from ..src import UTC as ROOT_UTC
from ..src.kens_utils.clock import UTC
from ..src.kens_utils.methods import read_asset


def test_utc_is_reexported_from_the_package_root():
    assert ROOT_UTC is UTC


@pytest.mark.asyncio
async def test_returns_bytes_when_the_asset_reads():
    asset = MagicMock()
    asset.read = AsyncMock(return_value=b'png-bytes')
    assert await read_asset(asset) == b'png-bytes'


@pytest.mark.asyncio
async def test_none_asset_returns_none_without_reading():
    assert await read_asset(None) is None


@pytest.mark.asyncio
async def test_removed_asset_returns_none_and_logs_the_url(caplog):
    asset = MagicMock(url='https://cdn.discordapp.com/icons/1/abc.png')
    response = MagicMock(status=404, reason='Not Found')
    asset.read = AsyncMock(side_effect=discord.NotFound(response, 'asset not found'))
    with caplog.at_level(logging.ERROR):
        assert await read_asset(asset) is None
    assert 'Failed to read Discord asset https://cdn.discordapp.com/icons/1/abc.png' in caplog.text
    assert 'NotFound' in caplog.text  # logger.exception includes the traceback


@pytest.mark.asyncio
@pytest.mark.parametrize(
    'error',
    [
        discord.Forbidden(MagicMock(status=403, reason='Forbidden'), 'no'),
        discord.HTTPException(MagicMock(status=500, reason='Server Error'), 'boom'),
        OSError('network down'),
    ],
)
async def test_any_other_error_returns_none_and_logs(error, caplog):
    asset = MagicMock(url='https://cdn.discordapp.com/icons/1/abc.png')
    asset.read = AsyncMock(side_effect=error)
    with caplog.at_level(logging.ERROR):
        assert await read_asset(asset) is None
    assert 'Failed to read Discord asset' in caplog.text
