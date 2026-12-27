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
    assert res["skipped_reason"] == "call_not_connected"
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
    mock_coordinator.devices = [{"deviceId": 1, "ip": "2001:db8::10"}]
    assert mock_coordinator.get_rtsp_url(1).startswith("rtsp://[2001:db8::10]:554/live/")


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


# --- Verified working gate sequence (2026-11-28, VI2F-PIT7WF fw 1.4.7) ---------

def test_invite_offers_plain_rtp_over_tls():
    """INVITE offers SRTP by default and plain RTP/AVP when offer_srtp=False."""
    from custom_components.ave_video44.core.sip_session import CloudSipMediaSession

    s = CloudSipMediaSession(device_id="d", sip_username="sip:u@eu.open-sips.gvs-icloud.com",
                             sip_password="p", target_sip_uri="sip:t@eu.open-sips.gvs-icloud.com", user_id="10001")
    srtp_pkt = s.build_invite_packet(cseq=1, local_ip="10.0.0.2", audio_port=4000, video_port=4002,
                                     srtp_audio_key="x", srtp_video_key="y")
    srtp_head, srtp_body = srtp_pkt.split("\r\n\r\n", 1)
    assert "m=audio 4000 RTP/SAVP 8 0 101" in srtp_body
    assert "m=video 4002 RTP/SAVP 96" in srtp_body
    assert "a=crypto:1 AES_CM_128_HMAC_SHA1_80 inline:x" in srtp_body
    assert "a=crypto:1 AES_CM_128_HMAC_SHA1_80 inline:y" in srtp_body
    assert "Via: SIP/2.0/TLS" in srtp_head and "transport=tls" in srtp_head
    assert "senderId: 10001" in srtp_head

    pkt = s.build_invite_packet(cseq=2, local_ip="10.0.0.2", audio_port=4000, video_port=4002,
                                srtp_audio_key=None, srtp_video_key=None, offer_srtp=False)
    head, body = pkt.split("\r\n\r\n", 1)
    assert "m=audio 4000 RTP/AVP 8 0 101" in body
    assert "m=video 4002 RTP/AVP 96" in body
    assert "a=crypto" not in body and "SAVP" not in body
    assert "Via: SIP/2.0/TLS" in head and "transport=tls" in head
    assert "senderId: 10001" in head
    assert f"Content-Length: {len(body.encode())}" in head
    assert "Via: SIP/2.0/TLS" in s.build_register_packet(cseq=1)


def test_local_ffmpeg_sdp_plain_when_no_crypto():
    from custom_components.ave_video44.core.sip_session import CloudSipMediaSession

    s = CloudSipMediaSession(device_id="d", sip_username="sip:u@h", sip_password="p", target_sip_uri="sip:t@h")
    plain = s._generate_local_sdp(
        ffmpeg_port=5000,
        crypto_suite="AES_CM_128_HMAC_SHA1_80",
        crypto_key="",
        video_fmtp="",
        video_proto="RTP/AVP",
    )
    assert "m=video 5000 RTP/AVP 96" in plain and "a=crypto" not in plain
    anti_dg = s._generate_local_sdp(
        ffmpeg_port=5000,
        crypto_suite="AES_CM_128_HMAC_SHA1_80",
        crypto_key="",
        video_fmtp="",
    )
    assert "m=video 5000 RTP/SAVP 96" in anti_dg and "a=crypto:1" in anti_dg
    enc = s._generate_local_sdp(ffmpeg_port=5000, crypto_suite="AES_CM_128_HMAC_SHA1_80", crypto_key="K", video_fmtp="")
    assert "RTP/SAVP" in enc and "a=crypto:1 AES_CM_128_HMAC_SHA1_80 inline:K" in enc


def test_parse_200_ok_plain_answer():
    from custom_components.ave_video44.core.sip_session import CloudSipMediaSession

    s = CloudSipMediaSession(device_id="d", sip_username="sip:u@h", sip_password="p", target_sip_uri="sip:t@h")
    res = s.parse_200_ok_sdp("v=0\r\nc=IN IP4 8.209.82.248\r\nm=audio 58828 RTP/AVP 8 101\r\nm=video 50468 RTP/AVP 96\r\n")
    assert res["audio_proto"] == "RTP/AVP"
    assert res["video_proto"] == "RTP/AVP"
    assert res["crypto_key"] == "" and res["callee_audio_key"] == ""
    assert res["remote_audio_port"] == 58828 and res["remote_video_port"] == 50468


@pytest.mark.asyncio
async def test_cloud_sip_tls_context_allows_server_cipher():
    import ssl
    from custom_components.ave_video44.core import sip_session as ss

    ss._cloud_sip_ssl_ctx = None
    ctx = await ss._async_cloud_sip_ssl_context()
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname
    assert "AES256-GCM-SHA384" in {c["name"] for c in ctx.get_ciphers()}
    assert ss.CLOUD_SIP_TLS_PORT == 8061
    assert await ss._async_cloud_sip_ssl_context() is ctx  # cached


def test_api_remembers_user_id_and_detects_expired_session():
    from custom_components.ave_video44.core.api import AveCloudApi

    api = AveCloudApi(session=None)
    api._remember_user_id({"userId": 10001, "userModel": {"id": 1}})
    assert api.user_id == "10001"
    api2 = AveCloudApi(session=None)
    api2._remember_user_id({"userModel": {"id": 10001}})
    assert api2.user_id == "10001"
    assert AveCloudApi.is_auth_error({"message": "System need to login !", "statusCode": -4008, "success": False})
    assert not AveCloudApi.is_auth_error({"success": True, "statusCode": 200})
    assert not AveCloudApi.is_auth_error(None)


def test_sender_id_uses_account_not_hardcoded(mock_coordinator):
    mock_coordinator.api.user_id = "10001"
    assert mock_coordinator._sender_user_id({"deviceId": 1}) == "10001"
    mock_coordinator.api.user_id = None
    mock_coordinator.entry.data = {**mock_coordinator.entry.data, "user_id": "777"}
    assert mock_coordinator._sender_user_id({}) == "777"


@pytest.mark.asyncio
async def test_unlock_not_sent_without_connected_call(mock_coordinator):
    mock_coordinator.call_state = "idle"
    mock_coordinator.cloud_sip_sessions.clear()
    sess = MagicMock()
    sess.is_active = True
    sess.wait_for_sip_connected = AsyncMock(return_value=False)

    async def _wake(*_a, **_k):
        mock_coordinator.cloud_sip_sessions["9991"] = sess

    mock_coordinator.async_wake_camera = AsyncMock(side_effect=_wake)
    mock_coordinator.async_hangup_call = AsyncMock()
    res = await mock_coordinator.async_unlock("9991", "1")
    assert res == {"command_unlock_ok": False, "unlock_ok": False,
                   "skipped_reason": "call_not_connected", "success": False}
    mock_coordinator.api.command_unlock.assert_not_called()
    mock_coordinator.async_hangup_call.assert_awaited_once()


@pytest.mark.asyncio
async def test_unlock_relogs_in_once_on_expired_session(mock_coordinator):
    _active(mock_coordinator)
    expired = {"message": "System need to login !", "statusCode": -4008, "success": False}
    mock_coordinator.api.command_unlock = AsyncMock(side_effect=[expired, {"success": True, "statusCode": 200}])
    mock_coordinator._async_relogin = AsyncMock(return_value=True)
    res = await mock_coordinator.async_unlock("9991", "1")
    assert res["success"] is True
    assert mock_coordinator.api.command_unlock.await_count == 2
    mock_coordinator._async_relogin.assert_awaited_once()
    mock_coordinator.api.unlock.assert_not_called()


@pytest.mark.asyncio
async def test_unlock_expired_session_relogin_fails(mock_coordinator):
    _active(mock_coordinator)
    expired = {"message": "System need to login !", "statusCode": -4008, "success": False}
    mock_coordinator.api.command_unlock = AsyncMock(return_value=expired)
    mock_coordinator.api.unlock = AsyncMock(return_value=expired)
    mock_coordinator._async_relogin = AsyncMock(return_value=False)
    res = await mock_coordinator.async_unlock("9991", "1")
    assert res["success"] is False
    assert mock_coordinator.api.command_unlock.await_count == 1


@pytest.mark.asyncio
async def test_relogin_persists_session_and_user_id(mock_coordinator, mock_hass):
    from custom_components.ave_video44.const import CONF_ACCOUNT, CONF_PASSWORD

    mock_coordinator.config_entry.data = {CONF_ACCOUNT: "a@b.c", CONF_PASSWORD: "pw"}

    async def _login(account, password):
        mock_coordinator.api.token = "T"
        mock_coordinator.api.session_id = "S"
        mock_coordinator.api.user_id = "10001"
        return {}

    mock_coordinator.api.login_with_password = AsyncMock(side_effect=_login)
    mock_hass.config_entries.async_update_entry = MagicMock()
    assert await mock_coordinator._async_relogin() is True
    saved = mock_hass.config_entries.async_update_entry.call_args.kwargs["data"]
    assert saved["token"] == "T" and saved["session_id"] == "S" and saved["user_id"] == "10001"


@pytest.mark.asyncio
async def test_unlock_cloud_sip_failed_wake_returns_dict_and_cleans_orphan_without_breaking_non_sip_or_active_calls(
    mock_coordinator,
):
    """Verify unlock handles failed Cloud SIP cold wake, non-SIP wake, and active sessions."""
    # 1. Cloud SIP idle device: wake fails leaving orphan monitoring state and no session
    mock_coordinator.devices = [
        {"deviceId": "9991", "deviceIntercomInfo": {"username": "sip:101@eu.open-sips.gvs-icloud.com"}}
    ]
    mock_coordinator.call_state = "idle"
    mock_coordinator.cloud_sip_sessions.clear()
    mock_coordinator.api.command_unlock = AsyncMock(return_value={"success": True})
    mock_coordinator.api.unlock = AsyncMock(return_value={"success": True})

    async def _failed_wake(*_a, **_k):
        mock_coordinator.call_state = "monitoring"
        return "rtsps://fallback"

    mock_coordinator.async_wake_camera = AsyncMock(side_effect=_failed_wake)
    mock_coordinator.async_hangup_call = AsyncMock()
    with patch("asyncio.sleep", AsyncMock()) as mock_sleep:
        res = await mock_coordinator.async_unlock("9991", "1")
    assert res == {
        "command_unlock_ok": False,
        "unlock_ok": False,
        "skipped_reason": "call_not_connected",
        "success": False,
    }
    mock_coordinator.api.command_unlock.assert_not_called()
    mock_coordinator.api.unlock.assert_not_called()
    mock_coordinator.async_hangup_call.assert_awaited_once_with("9991")
    mock_sleep.assert_not_called()

    # 2. Non-SIP idle device: wake succeeds without creating Cloud SIP session
    mock_coordinator.devices = [{"deviceId": "2002"}]
    mock_coordinator.call_state = "idle"
    mock_coordinator.cloud_sip_sessions.clear()
    mock_coordinator.api.command_unlock = AsyncMock(return_value={"success": True})
    mock_coordinator.async_wake_camera = AsyncMock(return_value="rtsps://ok")
    mock_coordinator.async_hangup_call = AsyncMock()
    with patch("asyncio.sleep", AsyncMock()) as mock_sleep:
        res = await mock_coordinator.async_unlock("2002", "1")
    assert res["success"] is True
    mock_coordinator.async_wake_camera.assert_awaited_once_with("2002", monitoring_device_number="1")
    mock_coordinator.api.command_unlock.assert_awaited_once()
    mock_coordinator.async_hangup_call.assert_awaited_once_with("2002")
    assert mock_sleep.await_count >= 2

    # 3. Non-SIP active call: no wake, no hangup, no sleep
    mock_coordinator.devices = [{"deviceId": "2002"}]
    mock_coordinator.call_state = "monitoring"
    mock_coordinator.cloud_sip_sessions.clear()
    mock_coordinator.api.command_unlock = AsyncMock(return_value={"success": True})
    mock_coordinator.async_wake_camera = AsyncMock()
    mock_coordinator.async_hangup_call = AsyncMock()
    with patch("asyncio.sleep", AsyncMock()) as mock_sleep:
        res = await mock_coordinator.async_unlock("2002", "1")
    assert res["success"] is True
    mock_coordinator.async_wake_camera.assert_not_called()
    mock_coordinator.async_hangup_call.assert_not_called()
    mock_sleep.assert_not_called()

    # 4. Cloud SIP active call: no wake, no hangup, no sleep
    mock_coordinator.devices = [
        {"deviceId": "9991", "deviceIntercomInfo": {"username": "sip:101@eu.open-sips.gvs-icloud.com"}}
    ]
    _active(mock_coordinator, "9991")
    mock_coordinator.api.command_unlock = AsyncMock(return_value={"success": True})
    mock_coordinator.async_wake_camera = AsyncMock()
    mock_coordinator.async_hangup_call = AsyncMock()
    with patch("asyncio.sleep", AsyncMock()) as mock_sleep:
        res = await mock_coordinator.async_unlock("9991", "1")
    assert res["success"] is True
    mock_coordinator.async_wake_camera.assert_not_called()
    mock_coordinator.async_hangup_call.assert_not_called()
    mock_sleep.assert_not_called()


@pytest.mark.asyncio
async def test_concurrent_relogin_on_4008_coalesces_under_lock(mock_coordinator):
    """Verify concurrent -4008 relogins serialize and perform only one login."""
    from custom_components.ave_video44.const import CONF_ACCOUNT, CONF_PASSWORD

    mock_coordinator.config_entry.data = {CONF_ACCOUNT: "a@b.c", CONF_PASSWORD: "pw"}
    mock_coordinator.api.token = "old_token"
    mock_coordinator.api.session_id = "old_sid"
    login_calls = 0

    async def _login(account, password):
        nonlocal login_calls
        login_calls += 1
        await asyncio.sleep(0.02)
        mock_coordinator.api.token = "new_token"
        mock_coordinator.api.session_id = "new_sid"
        return {}

    mock_coordinator.api.login_with_password = AsyncMock(side_effect=_login)
    r1, r2 = await asyncio.gather(
        mock_coordinator._async_relogin(failed_token="old_token"),
        mock_coordinator._async_relogin(failed_token="old_token"),
    )
    assert r1 is True and r2 is True
    assert login_calls == 1
    assert mock_coordinator.api.token == "new_token"

    # Also verify async_unlock captures failed_token before awaiting command_unlock
    _active(mock_coordinator, "9991")
    mock_coordinator.api.token = "stale_tok"
    expired = {"message": "System need to login !", "statusCode": -4008, "success": False}
    mock_coordinator.api.command_unlock = AsyncMock(side_effect=[expired, {"success": True, "statusCode": 200}])
    mock_coordinator._async_relogin = AsyncMock(return_value=True)
    res = await mock_coordinator.async_unlock("9991", "1")
    assert res["success"] is True
    mock_coordinator._async_relogin.assert_awaited_once_with(failed_token="stale_tok")


@pytest.mark.asyncio
async def test_coordinator_caches_and_self_heals_plain_rtp_device(mock_coordinator):
    """Verify coordinator caches negotiated_plain_rtp devices and clears cache on failure."""
    dev_id = "9991"
    mock_coordinator.devices = [
        {"deviceId": dev_id, "deviceIntercomInfo": {"username": "sip:101@eu.open-sips.gvs-icloud.com"}}
    ]
    mock_coordinator.api.get_sip_account = AsyncMock(
        return_value={"username": "sip:u@eu.open-sips.gvs-icloud.com", "password": "pw"}
    )
    mock_coordinator.api.control_monitoring = AsyncMock(return_value=1)
    mock_coordinator.api.get_rtsp_config = AsyncMock(return_value={})

    prefer_flags: list[bool] = []
    outcomes = [
        (True, True),   # wake 1: SRTP offer -> negotiated plain RTP -> cache
        (False, False), # wake 2: prefer_plain_rtp=True fails -> discard cache
        (True, False),  # wake 3: retries with prefer_plain_rtp=False
        (True, True),   # renewal 1: caches again
        (False, False), # renewal 2: prefer_plain_rtp=True fails -> discard cache
    ]

    def _make_session(**kwargs):
        prefer_flags.append(bool(kwargs.get("prefer_plain_rtp", False)))
        ok, plain = outcomes.pop(0)
        sess = MagicMock()
        sess.is_active = ok
        sess.remote_bye = False
        sess.last_rtp_ts = 0.0
        sess.negotiated_plain_rtp = plain
        sess.async_start = AsyncMock(return_value=ok)
        sess.async_stop = AsyncMock()
        return sess

    with patch("custom_components.ave_video44.coordinator.CloudSipMediaSession", side_effect=_make_session):
        await mock_coordinator.async_wake_camera(dev_id)
        assert dev_id in mock_coordinator._plain_rtp_devices
        mock_coordinator.cloud_sip_sessions.clear()

        await mock_coordinator.async_wake_camera(dev_id)
        assert dev_id not in mock_coordinator._plain_rtp_devices

        await mock_coordinator.async_wake_camera(dev_id)
        assert dev_id not in mock_coordinator._plain_rtp_devices
        mock_coordinator.cloud_sip_sessions.clear()

        prep_ok = await mock_coordinator.async_prepare_renewal_session(dev_id)
        assert prep_ok is not None
        assert dev_id in mock_coordinator._plain_rtp_devices

        prep_fail = await mock_coordinator.async_prepare_renewal_session(dev_id)
        assert prep_fail is None
        assert dev_id not in mock_coordinator._plain_rtp_devices

    assert prefer_flags == [False, True, False, False, True]


@pytest.mark.asyncio
async def test_hangup_during_inflight_wake_stops_new_session_and_stays_idle(mock_coordinator):
    """Hangup racing an in-flight wake must abort at every checkpoint and stay idle."""
    dev_id = "9991"
    mock_coordinator.devices = [
        {"deviceId": dev_id, "deviceIntercomInfo": {"username": "sip:101@eu.open-sips.gvs-icloud.com"}}
    ]
    mock_coordinator.api.control_monitoring = AsyncMock(return_value=1)
    mock_coordinator.api.get_rtsp_config = AsyncMock(return_value={})
    mock_coordinator.api.get_sip_account = AsyncMock(
        return_value={"username": "sip:u@eu.open-sips.gvs-icloud.com", "password": "pw"}
    )

    # Checkpoint 3: hangup arrives while CloudSipMediaSession.async_start() is in flight
    start_entered = asyncio.Event()
    allow_start_finish = asyncio.Event()
    created_sessions: list[MagicMock] = []

    def _make_session(**_kwargs):
        sess = MagicMock()
        sess.is_active = True
        sess.remote_bye = False
        sess.last_rtp_ts = 0.0
        sess.negotiated_plain_rtp = False
        sess.async_stop = AsyncMock()

        async def _slow_start():
            start_entered.set()
            await allow_start_finish.wait()
            return True

        sess.async_start = AsyncMock(side_effect=_slow_start)
        created_sessions.append(sess)
        return sess

    with patch("custom_components.ave_video44.coordinator.CloudSipMediaSession", side_effect=_make_session):
        wake_task = asyncio.create_task(mock_coordinator.async_wake_camera(dev_id))
        await asyncio.wait_for(start_entered.wait(), timeout=2.0)
        await mock_coordinator.async_hangup_call(dev_id)
        allow_start_finish.set()
        res = await wake_task

    assert res is None
    assert len(created_sessions) == 1
    created_sessions[0].async_stop.assert_awaited()
    assert dev_id not in mock_coordinator.cloud_sip_sessions
    assert dev_id not in mock_coordinator._watchdog_tasks
    assert mock_coordinator.call_state == "idle"
    assert mock_coordinator.active_device_id is None
    mock_coordinator.api.control_monitoring.assert_not_called()

    # Checkpoint 2 + generation guard: hangup + discard(user_hangup) during get_sip_account
    acct_entered = asyncio.Event()
    allow_acct_finish = asyncio.Event()

    async def _slow_get_sip(_dev):
        acct_entered.set()
        await allow_acct_finish.wait()
        return {"username": "sip:u@eu.open-sips.gvs-icloud.com", "password": "pw"}

    mock_coordinator.api.get_sip_account = AsyncMock(side_effect=_slow_get_sip)
    mock_coordinator.api.control_monitoring.reset_mock()
    with patch("custom_components.ave_video44.coordinator.CloudSipMediaSession") as mock_cls:
        wake_task = asyncio.create_task(mock_coordinator.async_wake_camera(dev_id))
        await asyncio.wait_for(acct_entered.wait(), timeout=2.0)
        await mock_coordinator.async_hangup_call(dev_id)
        # Simulate another wake clearing user_hangup; generation bump must still abort stale wake
        mock_coordinator.user_hangup.discard(dev_id)
        allow_acct_finish.set()
        res = await wake_task
        mock_cls.assert_not_called()

    assert res is None
    assert mock_coordinator.call_state == "idle"
    mock_coordinator.api.control_monitoring.assert_not_called()

    # Checkpoint 1: hangup while waiting for _wake_lock skips get_sip_account and RTSP fallback
    mock_coordinator.api.get_sip_account = AsyncMock(
        return_value={"username": "sip:u@eu.open-sips.gvs-icloud.com", "password": "pw"}
    )
    async with mock_coordinator._wake_lock:
        wake_task = asyncio.create_task(mock_coordinator.async_wake_camera(dev_id))
        await asyncio.sleep(0)
        await mock_coordinator.async_hangup_call(dev_id)
    res = await wake_task
    assert res is None
    mock_coordinator.api.get_sip_account.assert_not_called()
    mock_coordinator.api.control_monitoring.assert_not_called()
    assert mock_coordinator.call_state == "idle"

    # Checkpoint 4: exception during get_sip_account after hangup still skips RTSP fallback
    err_entered = asyncio.Event()
    allow_err = asyncio.Event()

    async def _failing_get_sip(_dev):
        err_entered.set()
        await allow_err.wait()
        raise RuntimeError("sip lookup failed")

    mock_coordinator.api.get_sip_account = AsyncMock(side_effect=_failing_get_sip)
    wake_task = asyncio.create_task(mock_coordinator.async_wake_camera(dev_id))
    await asyncio.wait_for(err_entered.wait(), timeout=2.0)
    await mock_coordinator.async_hangup_call(dev_id)
    allow_err.set()
    res = await wake_task
    assert res is None
    mock_coordinator.api.control_monitoring.assert_not_called()
    assert mock_coordinator.call_state == "idle"


@pytest.mark.asyncio
async def test_watchdog_resets_call_state_to_idle_after_remote_bye_without_renewal(mock_coordinator):
    """Watchdog clears ended session and resets call_state unless renewed or another session is active."""
    dev_id = "9991"
    mock_coordinator.async_update_listeners = MagicMock()

    # Case 1: natural end without renewal resets coordinator to idle after grace window
    old_sess = MagicMock()
    old_sess.is_active = False
    mock_coordinator.cloud_sip_sessions = {dev_id: old_sess}
    mock_coordinator._last_frame_request_ts = {dev_id: 123.0}
    mock_coordinator.call_state = "monitoring"
    mock_coordinator.active_rtsp_url = "rtsps://stale"
    mock_coordinator.active_caller_id = "1"
    mock_coordinator.active_caller_name = "Citofono"
    mock_coordinator.active_device_id = dev_id

    with patch.object(mock_coordinator, "_WATCHDOG_IDLE_GRACE_S", 0.06):
        await mock_coordinator._session_watchdog(dev_id, old_sess)

    assert dev_id not in mock_coordinator.cloud_sip_sessions
    assert dev_id not in mock_coordinator._last_frame_request_ts
    assert mock_coordinator.call_state == "idle"
    assert mock_coordinator.active_rtsp_url is None
    assert mock_coordinator.active_caller_id == ""
    assert mock_coordinator.active_caller_name == ""
    assert mock_coordinator.active_device_id is None
    mock_coordinator.async_update_listeners.assert_called_once()

    # Case 2: renewal swaps in a new active session during grace window -> stays monitoring
    mock_coordinator.async_update_listeners.reset_mock()
    old_sess = MagicMock()
    old_sess.is_active = False
    new_sess = MagicMock()
    new_sess.is_active = True
    mock_coordinator.cloud_sip_sessions = {dev_id: old_sess}
    mock_coordinator._last_frame_request_ts = {dev_id: 456.0}
    mock_coordinator.call_state = "monitoring"
    mock_coordinator.active_device_id = dev_id

    with patch.object(mock_coordinator, "_WATCHDOG_IDLE_GRACE_S", 0.25):
        wd_task = asyncio.create_task(mock_coordinator._session_watchdog(dev_id, old_sess))
        await asyncio.sleep(0.03)
        mock_coordinator.cloud_sip_sessions[dev_id] = new_sess
        await wd_task

    assert mock_coordinator.cloud_sip_sessions.get(dev_id) is new_sess
    assert dev_id in mock_coordinator._last_frame_request_ts
    assert mock_coordinator.call_state == "monitoring"
    assert mock_coordinator.active_device_id == dev_id
    mock_coordinator.async_update_listeners.assert_not_called()

    # Case 3: another device still has an active session -> removes ended device, keeps monitoring
    mock_coordinator.async_update_listeners.reset_mock()
    ended_sess = MagicMock()
    ended_sess.is_active = False
    other_sess = MagicMock()
    other_sess.is_active = True
    mock_coordinator.cloud_sip_sessions = {dev_id: ended_sess, "9992": other_sess}
    mock_coordinator._last_frame_request_ts = {dev_id: 789.0, "9992": 790.0}
    mock_coordinator.call_state = "monitoring"
    mock_coordinator.active_device_id = "9992"

    with patch.object(mock_coordinator, "_WATCHDOG_IDLE_GRACE_S", 0.06):
        await mock_coordinator._session_watchdog(dev_id, ended_sess)

    assert dev_id not in mock_coordinator.cloud_sip_sessions
    assert dev_id not in mock_coordinator._last_frame_request_ts
    assert mock_coordinator.cloud_sip_sessions.get("9992") is other_sess
    assert mock_coordinator.call_state == "monitoring"
    mock_coordinator.async_update_listeners.assert_not_called()


@pytest.mark.asyncio
async def test_camera_mjpeg_renewal_loop_aborts_if_user_hangup_set_during_retry(mock_coordinator):
    """MJPEG renewal retry loop must stop immediately once user_hangup is set."""
    from custom_components.ave_video44.camera import AveVideo44Camera

    class _FakeStreamResponse:
        def __init__(self, *args, **kwargs):
            self.prepare = AsyncMock()
            self.write = AsyncMock()
            self.drain = AsyncMock()

    dev_id = "9991"
    cam = AveVideo44Camera(mock_coordinator, dev_id)
    mock_coordinator.notify_frame_read = MagicMock()
    mock_coordinator.async_wait_for_wake = AsyncMock()

    # Branch 1: user_hangup set during sleep after missing/unchanged new_session
    old_sess = MagicMock()
    old_sess.is_active = False
    old_sess.remote_bye = True
    old_sess.end_reason = "remote_bye"
    old_sess.frame_seq = 1
    old_sess.wait_for_first_frame = AsyncMock(return_value=b"\xff\xd8jpeg\xff\xd9")

    mock_coordinator.cloud_sip_sessions = {dev_id: old_sess}
    mock_coordinator.user_hangup = set()
    mock_coordinator.async_wake_camera = AsyncMock(return_value=None)

    async def _sleep_sets_hangup(_secs):
        mock_coordinator.user_hangup.add(dev_id)

    with (
        patch("aiohttp.web.StreamResponse", _FakeStreamResponse),
        patch("custom_components.ave_video44.camera.asyncio.sleep", side_effect=_sleep_sets_hangup),
    ):
        resp = await cam.handle_async_mjpeg_stream(MagicMock())

    assert isinstance(resp, _FakeStreamResponse)
    assert mock_coordinator.async_wake_camera.await_count == 1

    # Branch 2: user_hangup set during sleep after new_frame is None
    new_sess = MagicMock()
    new_sess.is_active = True
    new_sess.wait_for_first_frame = AsyncMock(return_value=None)

    async def _wake_installs_frameless(_dev):
        mock_coordinator.cloud_sip_sessions[dev_id] = new_sess

    mock_coordinator.cloud_sip_sessions = {dev_id: old_sess}
    mock_coordinator.user_hangup = set()
    mock_coordinator.async_wake_camera = AsyncMock(side_effect=_wake_installs_frameless)

    with (
        patch("aiohttp.web.StreamResponse", _FakeStreamResponse),
        patch("custom_components.ave_video44.camera.asyncio.sleep", side_effect=_sleep_sets_hangup),
    ):
        resp = await cam.handle_async_mjpeg_stream(MagicMock())

    assert isinstance(resp, _FakeStreamResponse)
    assert mock_coordinator.async_wake_camera.await_count == 1


def test_cloud_sip_audio_rx_drop_diagnostic_counters():
    """CloudSipMediaSession tracks decrypt failures, unsupported payload types, and decoded PCMA packets."""
    import os
    import struct
    from custom_components.ave_video44.core.sip_session import CloudSipMediaSession, _encrypt_srtp_packet

    key = os.urandom(30)
    sess = CloudSipMediaSession(
        device_id="9991",
        sip_username="sip:u@eu.open-sips.gvs-icloud.com",
        sip_password="pw",
        target_sip_uri="sip:t@eu.open-sips.gvs-icloud.com",
    )
    sess._audio_proto = "RTP/SAVP"
    sess._srtp_rx_audio_key = key
    sess._srtp_rx_tag_len = 10
    sess._remote_ip = "198.51.100.10"
    sess._remote_audio_port = 12000

    # (a) Undecryptable SRTP packet (wrong key)
    bad_hdr = struct.pack("!BBHII", 0x80, 8, 1, 160, 0x11111111)
    bad_srtp = _encrypt_srtp_packet(bad_hdr + b"\xd5" * 160, os.urandom(30), tag_len=10)
    # (b) Valid SRTP Comfort Noise packet (PT=13)
    cn_hdr = struct.pack("!BBHII", 0x80, 13, 2, 320, 0x11111111)
    cn_srtp = _encrypt_srtp_packet(cn_hdr + b"\x7f\x00", key, tag_len=10)
    # (c) Valid SRTP PCMA packet (PT=8)
    pcma_hdr = struct.pack("!BBHII", 0x80, 8, 3, 480, 0x11111111)
    pcma_srtp = _encrypt_srtp_packet(pcma_hdr + b"\xd5" * 160, key, tag_len=10)

    pkts = [
        (bad_srtp, ("198.51.100.10", 12000)),
        (cn_srtp, ("198.51.100.10", 12000)),
        (pcma_srtp, ("198.51.100.10", 12000)),
    ]

    def _fake_recvfrom(_bufsize):
        if pkts:
            return pkts.pop(0)
        raise BlockingIOError()

    mock_sock = MagicMock()
    mock_sock.recvfrom = _fake_recvfrom
    sess._audio_sock = mock_sock

    sess._process_inbound_audio_socket()

    assert sess._audio_rx_drop_decrypt == 1
    assert sess._audio_rx_drop_pt == 1
    assert sess._audio_rx_last_drop_pt == 13
    assert sess._audio_rx_decoded_pkts == 1
    assert sess._audio_rx_drop_untrusted == 0
