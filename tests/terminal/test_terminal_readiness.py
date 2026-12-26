"""Readiness, cancellation, fan-out and replay on a real selectable fd."""

import asyncio
import os
from unittest.mock import Mock

import pytest

from jupyter_workdeck.terminal_sessions import TerminalSession

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX terminal support")


@pytest.fixture
def stream(tmp_path):
    read, write = os.pipe()
    process = Mock()
    process.poll.return_value = 0
    session = TerminalSession("stream", tmp_path, "/bin/sh", read, process, slot="shell")
    try:
        yield session, write
    finally:
        session.stop()
        os.close(write)


def test_two_views_and_http_consumer_receive_same_split_unicode(stream):
    session, write = stream

    async def run():
        for data in ("aΔ".encode(), "🎛".encode(), b"hello"):
            cursor = session.output_offset
            waits = [asyncio.create_task(session.wait_for_output(cursor)) for _ in range(2)]
            await asyncio.sleep(0)
            assert len(session._readers) == 2
            os.write(write, data[:1])
            os.write(write, data[1:])
            assert session.read_since(65536, cursor)[0] == data.decode()
            await asyncio.wait_for(asyncio.gather(*waits), 0.8)
            assert not session._readers
            await asyncio.wait_for(session.wait_for_output(cursor), 0.2)
            for _ in range(2):
                assert session.read_since(65536, cursor)[0] == data.decode()

    asyncio.run(run())


def test_cancel_one_view_leaves_neighbor_and_fd_alive(stream):
    session, write = stream

    async def run():
        live = asyncio.create_task(session.wait_for_output(0))
        for _ in range(20):
            waiter = asyncio.create_task(session.wait_for_output(0))
            await asyncio.sleep(0)
            waiter.cancel()
            with pytest.raises(asyncio.CancelledError):
                await waiter
            assert len(session._readers) == 1
        os.write(write, b"still running")
        await asyncio.wait_for(live, 0.8)
        assert not session._readers
        assert session.read(100) == "still running"

    asyncio.run(run())


def test_close_wakes_pending_read_and_is_idempotent(stream):
    session, _ = stream

    async def run():
        waiter = asyncio.create_task(session.wait_for_output(0))
        await asyncio.sleep(0)
        session.stop()
        await asyncio.wait_for(waiter, 0.8)
        assert not session._readers
        assert session.fd == -1
        assert session.read() == ""

    asyncio.run(run())


def test_unsupported_loop_releases_reader(stream, monkeypatch):
    session, _ = stream

    async def run():
        monkeypatch.setattr(
            asyncio.get_running_loop(), "add_reader", Mock(side_effect=NotImplementedError)
        )
        await session.wait_for_output(0)
        assert not session._readers

    asyncio.run(run())
