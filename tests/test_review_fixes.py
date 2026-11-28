"""Regression tests for the safety fixes from the external code review."""

import asyncio
import logging
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.ave_video44 import coordinator as coord_mod
from custom_components.ave_video44.coordinator import (
    AveVideo44Coordinator,
    _is_safe_media_url,
    _safe_stream_path,
)


def _active(coord, dev_id="9991"):
    """Put the coordinator in an active-session state (no cold wake)."""
    sess = MagicMock()
    sess.is_active = True
    coord.cloud_sip_sessions[str(dev_id)] = sess
    coord.call_state = "monitoring"
    return sess


# --- Unlock: one command per request, strict success ---------------------------

@pytest.mark.asyncio
async def test_unlock_sends_single_command_on_success(mock_coordinator):
    _active(mock_coordinator)
    res = await mock_coordinator.async_unlock("9991", "1")
    assert res["success"] is True
    mock_coordinator.api.command_unlock.assert_awaited_once()
    mock_coordinator.api.unlock.assert_not_called()


@pytest.mark.asyncio
async def test_unlock_falls_back_only_on_explicit_rejection(mock_coordinator):
    _active(mock_coordinator)
    mock_coordinator.api.command_unlock = AsyncMock(return_value={"success": False, "code": 500})
    mock_coordinator.api.unlock = AsyncMock(return_value={"success": True})
    res = await mock_coordinator.async_unlock("9991", "1")
    assert res["success"] is True
    assert res["unlock_ok"] is True
    mock_coordinator.api.unlock.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome", [asyncio.TimeoutError(), RuntimeError("boom"), None, "garbage"])
async def test_unlock_no_fallback_when_outcome_unknown(mock_coordinator, outcome):
    """A timeout/exception may still have opened the gate: never send a second command."""
    _active(mock_coordinator)
    if isinstance(outcome, BaseException):
        mock_coordinator.api.command_unlock = AsyncMock(side_effect=outcome)
    else:
        mock_coordinator.api.command_unlock = AsyncMock(return_value=outcome)
    res = await mock_coordinator.async_unlock("9991", "1")
    assert res["success"] is False
    assert res["skipped_reason"] == "cloud_unreachable"
    mock_coordinator.api.unlock.assert_not_called()


@pytest.mark.parametrize(
    "resp,expected",
    [
        (True, "ok"),
        ({"success": True}, "ok"),
        ({"code": 0}, "ok"),
        ({"statusCode": "200"}, "ok"),
        ({"code": 200, "success": False}, "rejected"),  # previously counted as success
        ({"code": 500}, "rejected"),
        ({"message": "?"}, "unknown"),
        (None, "unknown"),
        (ValueError("x"), "unknown"),
    ],
)
def test_classify_unlock_response(resp, expected):
    assert AveVideo44Coordinator._classify_unlock_response(resp) == expected


@pytest.mark.asyncio
async def test_unlock_rejects_unknown_lock_id(mock_coordinator):
    _active(mock_coordinator)
    res = await mock_coordinator.async_unlock("9991", "7")
    assert res["success"] is False
    assert res["skipped_reason"] == "invalid_lock_id"
    mock_coordinator.api.command_unlock.assert_not_called()


# --- Unlock: deadline ---------------------------------------------------------

@pytest.mark.asyncio
async def test_slow_wake_aborts_unlock_and_hangs_up(mock_coordinator):
    """A wake that outlives the deadline must not be followed by an unlock."""
    mock_coordinator.call_state = "idle"
    mock_coordinator.cloud_sip_sessions.clear()

    async def _slow_wake(*_a, **_k):
        await asyncio.sleep(10)

    mock_coordinator.async_wake_camera = AsyncMock(side_effect=_slow_wake)
    mock_coordinator.async_hangup_call = AsyncMock()
    with patch.object(coord_mod, "UNLOCK_MAX_DELAY_S", 0.05):
        res = await mock_coordinator.async_unlock("9991", "1")
    assert res["success"] is False
    assert res["skipped_reason"] == "wake_timeout"
    mock_coordinator.api.command_unlock.assert_not_called()
    mock_coordinator.api.unlock.assert_not_called()
    mock_coordinator.async_hangup_call.assert_awaited_once()


@pytest.mark.asyncio
async def test_deadline_passed_after_sip_wait_aborts(mock_coordinator):
    mock_coordinator.call_state = "idle"
    mock_coordinator.cloud_sip_sessions.clear()
    sess = MagicMock()
    sess.is_active = True

    async def _slow_sip(timeout):
        await asyncio.sleep(timeout + 0.05)
        return False

    sess.wait_for_sip_connected = _slow_sip

    async def _wake(*_a, **_k):
        mock_coordinator.cloud_sip_sessions["9991"] = sess

    mock_coordinator.async_wake_camera = AsyncMock(side_effect=_wake)
    mock_coordinator.async_hangup_call = AsyncMock()
    with patch.object(coord_mod, "UNLOCK_MAX_DELAY_S", 0.2):
        res = await mock_coordinator.async_unlock("9991", "1")
    assert res["success"] is False
    assert res["skipped_reason"] == "wake_timeout"
    mock_coordinator.api.command_unlock.assert_not_called()
    mock_coordinator.async_hangup_call.assert_awaited_once()


# --- ffmpeg URL injection -----------------------------------------------------

@pytest.mark.parametrize(
    "url,expected",
    [
        ("rtsps://h:8322/stream/1/123/0/1", "/stream/1/123/0/1"),
        ("rtsps://h/stream/1/x -f image2 /config/x.jpg", None),
        ("rtsps://h/stream/1/x\t-i", None),
        ("rtsps://h/stream/'a'", None),
        ("rtsps://h/stream/../../etc", None),
        ("rtsps://h/nothing", None),
        (None, None),
        (123, None),
    ],
)
def test_safe_stream_path(url, expected):
    assert _safe_stream_path(url) == expected


def test_is_safe_media_url():
    assert _is_safe_media_url("rtsps://u:p@eu-video.gvs-icloud.com:8322/stream/1/2/0/1")
    assert not _is_safe_media_url("rtsps://h/a b")
    assert not _is_safe_media_url("rtsps://h/a\"b")
    assert not _is_safe_media_url("file:///config/secrets.yaml")
    assert not _is_safe_media_url(None)


def test_mqtt_malformed_server_url_is_ignored(mock_coordinator, caplog):
    mock_coordinator.active_rtsp_url = None
    payload = {
        "code": "monitoring",
        "action": 1,
        "deviceId": 9991,
        "value": {"result": {"serverUrl": "rtsps://x/stream/1 -y -f image2 /config/pwn.jpg"}},
    }
    with caplog.at_level(logging.WARNING):
        mock_coordinator._handle_mqtt_event_on_loop("monitoring", payload)
    assert mock_coordinator.active_rtsp_url is None
    assert "malformed serverUrl" in caplog.text


def test_mqtt_valid_server_url_is_used(mock_coordinator):
    payload = {
        "code": "monitoring",
        "action": 1,
        "deviceId": 9991,
        "value": {"result": {"serverUrl": "rtsps://x:1/stream/1/9991/0/1"}},
    }
    mock_coordinator._handle_mqtt_event_on_loop("monitoring", payload)
    assert mock_coordinator.active_rtsp_url.endswith("/stream/1/9991/0/1")


def test_mqtt_event_for_foreign_device_is_ignored(mock_coordinator):
    mock_coordinator.call_state = "idle"
    payload = {
        "code": "monitoring",
        "action": 1,
        "deviceId": "someone-else",
        "value": {"result": {"serverUrl": "rtsps://x:1/stream/1/a/0/1"}},
    }
    mock_coordinator._handle_mqtt_event_on_loop("monitoring", payload)
    assert mock_coordinator.call_state == "idle"
    assert mock_coordinator.active_rtsp_url is None


def test_get_rtsp_url_rejects_invalid_device_ip(mock_coordinator):
    mock_coordinator.devices = [{"deviceId": 1, "ip": "1.2.3.4 -i /etc/passwd"}]
    mock_coordinator.active_rtsp_url = None
    assert mock_coordinator.get_rtsp_url(1) is None
    mock_coordinator.devices = [{"deviceId": 1, "ip": "192.168.1.9"}]
    assert mock_coordinator.get_rtsp_url(1).startswith("rtsp://192.168.1.9:554/live/")


def test_get_rtsp_url_refuses_unsafe_active_url(mock_coordinator):
    mock_coordinator.devices = [{"deviceId": 1}]
    mock_coordinator.active_device_id = "1"
    mock_coordinator.active_rtsp_url = "rtsps://h/stream/1 -y out.jpg"
    assert mock_coordinator.get_rtsp_url(1) is None


# --- Websocket unlock reports failures ----------------------------------------

@pytest.mark.asyncio
async def test_ws_unlock_failure_is_reported(mock_hass, mock_coordinator):
    from custom_components.ave_video44 import DOMAIN
    from custom_components.ave_video44 import websocket_api as ws_api

    mock_hass.data[DOMAIN] = {"entries": {"e": mock_coordinator}}
    mock_coordinator.async_unlock = AsyncMock(
        return_value={"success": False, "skipped_reason": "cloud_rejected"}
    )
    conn = MagicMock()
    await ws_api.ws_call_control(
        mock_hass, conn, {"id": 1, "device_id": 9991, "action": "unlock", "lock_id": "1"}
    )
    conn.send_error.assert_called_once_with(1, "unlock_failed", "cloud_rejected")
    conn.send_result.assert_not_called()


# --- Lock 2 disabled by default -----------------------------------------------

def test_driveway_lock_disabled_by_default(mock_coordinator):
    from custom_components.ave_video44.lock import AveVideo44Lock

    ped = AveVideo44Lock(mock_coordinator, 9991, lock_id=1)
    drv = AveVideo44Lock(mock_coordinator, 9991, lock_id=2)
    assert getattr(ped, "_attr_entity_registry_enabled_default", True) is True
    assert drv._attr_entity_registry_enabled_default is False


# --- No direct .storage writes ------------------------------------------------

def test_integration_never_writes_lovelace_storage():
    from pathlib import Path

    src = (Path(__file__).parent.parent / "custom_components/ave_video44/__init__.py").read_text()
    assert "write_text" not in src
    assert "open(" not in src
    assert "_sync_storage_files" not in src


# --- Diagnostics redaction ----------------------------------------------------

@pytest.mark.asyncio
async def test_diagnostics_redacts_identifiers(mock_hass, mock_entry, mock_coordinator):
    from custom_components.ave_video44 import diagnostics

    mock_coordinator.devices = [
        {"deviceId": 1, "ip": "10.0.0.5", "mac": "AA", "userId": 42, "deviceName": "Casa",
         "deviceIntercomInfo": {"username": "sip:secret"}}
    ]
    mock_coordinator.active_caller_name = "Mario"
    mock_entry.runtime_data = mock_coordinator
    out = await diagnostics.async_get_config_entry_diagnostics(mock_hass, mock_entry)
    text = repr(out)
    for leaked in ("10.0.0.5", "sip:secret", "Casa", "Mario"):
        assert leaked not in text
    assert "intercom_book" not in out["coordinator"]
