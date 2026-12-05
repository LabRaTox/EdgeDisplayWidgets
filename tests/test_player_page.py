"""The page the video window and the Twitch tile load (frontend/player.html)."""

from __future__ import annotations

from pathlib import Path

PAGE = (Path(__file__).resolve().parents[1] / "frontend" / "player.html").read_text(encoding="utf-8")


def test_twitch_embed_names_its_own_host_as_parent():
    # Twitch only plays on a page whose host it is told; that is ours.
    assert "parent=${parent}" in PAGE
    assert "encodeURIComponent(location.hostname)" in PAGE
    assert "https://player.twitch.tv/?channel=" in PAGE
    assert "https://www.twitch.tv/embed/" in PAGE


def test_twitch_channel_is_checked_before_it_goes_into_a_url():
    assert "/^[a-z0-9_]{3,25}$/.test(id)" in PAGE
    assert "muted=true" in PAGE


def test_tile_can_leave_the_chat_out():
    assert 'params.get("chat") === "0"' in PAGE
