"""DataUpdateCoordinator for AVE Video V44 integration."""

import asyncio
from datetime import datetime, timezone
import inspect
import ipaddress
import json
import logging
import re
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
import urllib.parse

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_ACCOUNT,
    CONF_ENABLE_AUDIO,
    CONF_INTERCOM_BOOK,
    CONF_PASSWORD,
    CONF_UNLOCK_PULSE_DURATION,
    DEFAULT_ENABLE_AUDIO,
    DEFAULT_PREFERRED_VIDEO_STREAM,
    DEFAULT_UNLOCK_PULSE_DURATION,
    DOMAIN,
    UNLOCK_MAX_DELAY_S,
    UNLOCK_SIP_WAIT_S,
)
from .core.api import AveCloudApi
from .core.mqtt import AveMqttListener
from .core.sip_session import AveSipSession, CloudSipMediaSession

_LOGGER = logging.getLogger(__name__)

# Only these characters may appear in a cloud-supplied RTSP stream path. The path is
# later handed to ffmpeg (whose input string is shlex-split by haffmpeg), so spaces,
# quotes and shell/ffmpeg metacharacters must never get through.
_STREAM_PATH_RE = re.compile(r"/stream[A-Za-z0-9/_.%?=&\-]{0,256}")


def _safe_stream_path(server_url: Any) -> Optional[str]:
    """Return the '/stream...' path from a cloud serverUrl, or None if unsafe/absent."""
    if not isinstance(server_url, str) or "/stream" not in server_url:
        return None
    candidate = server_url[server_url.index("/stream"):]
    if not _STREAM_PATH_RE.fullmatch(candidate) or ".." in candidate:
        return None
    return candidate


# Final gate before a URL is handed to ffmpeg: a single rtsp(s) URL with no
# whitespace, quotes, backslashes or control characters (which shlex would split on).
_SAFE_MEDIA_URL_RE = re.compile(r"rtsps?://[^\s\"'\\\x00-\x1f\x7f]{1,1024}")


def _is_safe_media_url(url: Any) -> bool:
    return isinstance(url, str) and bool(_SAFE_MEDIA_URL_RE.fullmatch(url))


class AveVideo44Coordinator(DataUpdateCoordinator[Dict[str, Any]]):
    """Coordinates updates and state management for AVE Video V44."""

    _WATCHDOG_IDLE_GRACE_S: float = 5.0

    def __init__(self, hass: HomeAssistant, entry: Any) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=None,
        )
        self.entry = entry
        self.config_entry = entry
        self.entry_id = entry.entry_id
        self.home_id = entry.data.get("home_id") if getattr(entry, "data", None) else None

        session = None
        try:
            session = async_get_clientsession(hass)
        except Exception:
            pass

        self.api = AveCloudApi(
            session=session,
            token=entry.data.get("token"),
            session_id=entry.data.get("session_id"),
            user_id=entry.data.get("user_id"),
        )

        self.sip_session = AveSipSession()
        self.cloud_sip_sessions: Dict[str, CloudSipMediaSession] = {}
        self._plain_rtp_devices: set[str] = set()
        self._relogin_lock = asyncio.Lock()
        self._audio_rx_callbacks: Set[Callable[[bytes], None]] = set()
        self._wake_events: Dict[str, asyncio.Event] = {}
        self._wake_lock = asyncio.Lock()
        self.mqtt_listener: Optional[AveMqttListener] = None
        self._last_frame_request_ts: Dict[str, float] = {}
        self._watchdog_tasks: Dict[str, asyncio.Task] = {}
        self.user_hangup: Set[str] = set()
        self._hangup_generation: Dict[str, int] = {}

        self.devices: List[Dict[str, Any]] = []
        self.call_state: str = "idle"
        self.active_caller_id: str = ""
        self.active_caller_name: str = ""
        self.active_device_id: Optional[str] = None
        self.last_call_time: Optional[str] = None
        self.last_ring_event: Optional[Dict[str, Any]] = None
        self.selected_intercom_targets: Dict[str, str] = {}
        self._ring_callbacks: List[Callable[[str, Dict[str, Any]], None]] = []
        self.active_rtsp_url: Optional[str] = None
        self._last_rtsp_auth: Optional[Tuple[str, str, str, str, int]] = None

        self.intercom_book: Dict[str, str] = self._parse_intercom_book()

    def _parse_intercom_book(self) -> Dict[str, str]:
        """Parse CONF_INTERCOM_BOOK string into code->name dictionary."""
        book_raw = (
            self.entry.options.get(CONF_INTERCOM_BOOK)
            or self.entry.data.get(CONF_INTERCOM_BOOK)
            or ""
        )
        book: Dict[str, str] = {}
        for entry in book_raw.split(","):
            if "=" in entry:
                code, name = entry.split("=", 1)
                code_str = code.strip()
                if code_str:
                    book[code_str] = name.strip()
        return book

    def update_intercom_book(self) -> None:
        """Refresh parsed book after options update."""
        self.intercom_book = self._parse_intercom_book()
        self.async_update_listeners()

    def resolve_caller_name(self, caller_id: str) -> str:
        """Resolve room code against intercom book or fallback to original id."""
        return self.intercom_book.get(caller_id, caller_id)

    def resolve_target_device_id(self, device_id: Optional[int | str] = None) -> str:
        """Resolve target device ID from explicit value, active device, active session, or first device."""
        dev_str = str(device_id).strip() if device_id is not None else ""
        if dev_str:
            return dev_str
        if self.active_device_id:
            return str(self.active_device_id).strip()
        for k, sess in self.cloud_sip_sessions.items():
            if sess and getattr(sess, "is_active", False):
                return str(k)
        if self.cloud_sip_sessions:
            return str(next(iter(self.cloud_sip_sessions.keys())))
        if isinstance(self.devices, dict) and self.devices:
            return str(next(iter(self.devices.keys())))
        if isinstance(self.devices, list) and self.devices:
            first = self.devices[0]
            if isinstance(first, dict) and first.get("deviceId") is not None:
                return str(first.get("deviceId"))
        return ""

    def add_audio_rx_callback(
        self, callback: Callable[[bytes], None], device_id: Optional[int | str] = None
    ) -> None:
        """Register an audio RX callback across current and future SIP sessions."""
        self._audio_rx_callbacks.add(callback)
        dev_str = self.resolve_target_device_id(device_id)
        target = self.cloud_sip_sessions.get(dev_str) if dev_str else None
        if target and hasattr(target, "add_rx_pcm16_callback"):
            target.add_rx_pcm16_callback(callback)
        elif self.sip_session and hasattr(self.sip_session, "add_rx_pcm16_callback"):
            self.sip_session.add_rx_pcm16_callback(callback)

    def remove_audio_rx_callback(self, callback: Callable[[bytes], None]) -> None:
        """Unregister an audio RX callback from coordinator and all SIP sessions."""
        self._audio_rx_callbacks.discard(callback)
        for sess in list(self.cloud_sip_sessions.values()):
            if sess and hasattr(sess, "remove_rx_pcm16_callback"):
                sess.remove_rx_pcm16_callback(callback)
        if self.sip_session and hasattr(self.sip_session, "remove_rx_pcm16_callback"):
            self.sip_session.remove_rx_pcm16_callback(callback)

    def handle_incoming_call(
        self, caller_id: str, call_type: str, device_id: int | str
    ) -> None:
        """Process incoming call notification."""
        self.call_state = "ringing"
        self.active_caller_id = str(caller_id)
        self.active_caller_name = self.resolve_caller_name(self.active_caller_id)
        self.active_device_id = str(device_id)
        self.last_call_time = datetime.now(timezone.utc).isoformat()

        self.hass.bus.async_fire(
            "ave_video44_incoming_call",
            {
                "caller_id": self.active_caller_id,
                "caller_name": self.active_caller_name,
                "call_type": str(call_type),
                "device_id": device_id,
            },
        )
        self.async_update_listeners()

    def handle_ring_event(
        self, device_id: int | str, ring_type: str, caller_id: str = ""
    ) -> None:
        """Record and dispatch doorbell ring event."""
        self.last_ring_event = {
            "device_id": str(device_id),
            "ring_type": ring_type,
            "caller_id": caller_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        for cb in list(self._ring_callbacks):
            try:
                cb(ring_type, self.last_ring_event)
            except Exception as err:
                _LOGGER.error("Error in ring callback: %s", err)
        self.async_update_listeners()

    def register_ring_callback(
        self, callback: Callable[[str, Dict[str, Any]], None]
    ) -> Callable[[], None]:
        """Register listener for ring events."""
        self._ring_callbacks.append(callback)
        return lambda: self._ring_callbacks.remove(callback) if callback in self._ring_callbacks else None

    async def async_call_intercom(
        self, device_id: int | str, room_code: Optional[str] = None
    ) -> None:
        """Initiate outbound intercom call."""
        dev_str = self.resolve_target_device_id(device_id)
        target = room_code or self.selected_intercom_targets.get(str(dev_str), "")
        _LOGGER.debug("Calling intercom target %s from device %s", target, dev_str)
        target_str = str(target).strip()
        if target_str == "1" or target_str.startswith("1 ") or "citofono" in target_str.lower():
            self.call_state = "in_call"
            self.active_device_id = dev_str
            self.active_caller_id = target
            self.active_caller_name = self.resolve_caller_name(target)
            await self.async_wake_camera(dev_str, monitoring_device_number="1")
            self.async_update_listeners()
            return

        self.call_state = "in_call"
        self.active_device_id = dev_str
        self.active_caller_id = target
        self.active_caller_name = self.resolve_caller_name(target)
        self.async_update_listeners()

    async def async_answer_call(self, device_id: Optional[int | str] = None) -> None:
        """Accept active incoming call."""
        target_dev = self.resolve_target_device_id(device_id)
        _LOGGER.debug("Answering call on device %s (resolved %s)", device_id, target_dev)

        self.call_state = "in_call"
        if target_dev:
            self.active_device_id = target_dev
        elif device_id is not None:
            self.active_device_id = str(device_id)

        if target_dev and not self.cloud_sip_sessions.get(target_dev):
            await self.async_wake_camera(target_dev)

        self.async_update_listeners()

    async def async_wait_for_wake(self, device_id: int | str, timeout: float = 10.0) -> None:
        """Wait for an ongoing wake_camera attempt to finish on this device."""
        ev = self._wake_events.get(str(device_id))
        if ev and not ev.is_set():
            try:
                await asyncio.wait_for(ev.wait(), timeout=timeout)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                pass

    async def async_wake_camera(
        self, device_id: int | str, monitoring_device_number: Optional[str] = None
    ) -> Optional[str]:
        """Wake outdoor camera / start live monitoring session."""
        dev_str = self.resolve_target_device_id(device_id)
        _LOGGER.debug("Waking camera for device %s (resolved %s)", device_id, dev_str)
        self.user_hangup.discard(dev_str)
        raw_dev_str = str(device_id) if device_id is not None else ""
        if raw_dev_str:
            self.user_hangup.discard(raw_dev_str)
        hangup_gen = self._hangup_generation.get(dev_str, 0)
        raw_hangup_gen = (
            self._hangup_generation.get(raw_dev_str, 0)
            if raw_dev_str and raw_dev_str != dev_str
            else hangup_gen
        )

        def _was_hung_up() -> bool:
            if dev_str in self.user_hangup or self._hangup_generation.get(dev_str, 0) != hangup_gen:
                return True
            return bool(
                raw_dev_str
                and raw_dev_str != dev_str
                and (
                    raw_dev_str in self.user_hangup
                    or self._hangup_generation.get(raw_dev_str, 0) != raw_hangup_gen
                )
            )

        wake_ev = asyncio.Event()
        self._wake_events[dev_str] = wake_ev

        try:
            dev = next((d for d in self.devices if str(d.get("deviceId")) == dev_str), None)
            mon_num = monitoring_device_number
            if not mon_num:
                if dev and isinstance(dev.get("extraConfig"), dict):
                    mon_num = str(dev["extraConfig"].get("deviceNumber", "1"))
                else:
                    mon_num = "1"

            # Check for Cloud SIP session (TS-SMART 2-wire intercom)
            target_sip_uri = self._get_target_sip_uri(dev)

            started_sip = False
            if target_sip_uri and self.api:
                async with self._wake_lock:
                    if _was_hung_up():
                        return None
                    if dev_str in self.cloud_sip_sessions:
                        existing = self.cloud_sip_sessions[dev_str]
                        now = time.monotonic()
                        last_rtp = getattr(existing, "last_rtp_ts", 0.0)
                        last_rtp_val = float(last_rtp) if isinstance(last_rtp, (int, float)) else 0.0
                        is_stale = getattr(existing, "remote_bye", False) or (
                            existing.is_active and last_rtp_val > 0 and (now - last_rtp_val) >= 8.0
                        )
                        if existing.is_active and not is_stale:
                            for cb in list(self._audio_rx_callbacks):
                                if hasattr(existing, "add_rx_pcm16_callback"):
                                    existing.add_rx_pcm16_callback(cb)
                            self.notify_frame_read(dev_str)
                            self.active_rtsp_url = None
                            self.active_device_id = dev_str
                            if self.call_state != "in_call":
                                self.call_state = "monitoring"
                            self.async_update_listeners()
                            return target_sip_uri

                        old_sess = self.cloud_sip_sessions.pop(dev_str)
                        try:
                            await old_sess.async_stop()
                        except Exception:
                            pass

                    prefer_plain_rtp = dev_str in self._plain_rtp_devices
                    try:
                        token_before = getattr(self.api, "token", None)
                        sip_acct = await self.api.get_sip_account(dev_str)
                        if not (isinstance(sip_acct, dict) and sip_acct.get("username")) and await self._async_relogin(failed_token=token_before):
                            sip_acct = await self.api.get_sip_account(dev_str)
                        if _was_hung_up():
                            return None
                        if isinstance(sip_acct, dict) and sip_acct.get("username") and sip_acct.get("password"):
                            user_id = str(
                                self._sender_user_id(dev)
                            )
                            ffmpeg_bin = "ffmpeg"
                            try:
                                from homeassistant.components.ffmpeg import DATA_FFMPEG
                                if hasattr(self, "hass") and self.hass and DATA_FFMPEG in self.hass.data:
                                    ffmpeg_bin = getattr(self.hass.data[DATA_FFMPEG], "binary", "ffmpeg")
                            except Exception:
                                pass

                            enable_audio = (
                                self.entry.options.get(
                                    CONF_ENABLE_AUDIO,
                                    self.entry.data.get(CONF_ENABLE_AUDIO, DEFAULT_ENABLE_AUDIO),
                                )
                                if hasattr(self, "entry") and self.entry
                                else DEFAULT_ENABLE_AUDIO
                            )

                            session = CloudSipMediaSession(
                                device_id=dev_str,
                                sip_username=str(sip_acct["username"]),
                                sip_password=str(sip_acct["password"]),
                                target_sip_uri=target_sip_uri,
                                user_id=user_id,
                                target_device_num=str(mon_num or "1"),
                                sender_name="Citofono",
                                ffmpeg_binary=ffmpeg_bin,
                                enable_audio=enable_audio,
                                prefer_plain_rtp=prefer_plain_rtp,
                            )
                            for cb in list(self._audio_rx_callbacks):
                                if hasattr(session, "add_rx_pcm16_callback"):
                                    session.add_rx_pcm16_callback(cb)
                            self.cloud_sip_sessions[dev_str] = session
                            started_sip = await session.async_start()
                            if _was_hung_up():
                                if self.cloud_sip_sessions.get(dev_str) is session:
                                    self.cloud_sip_sessions.pop(dev_str, None)
                                try:
                                    await session.async_stop()
                                except Exception:
                                    pass
                                return None
                            if not started_sip:
                                self.cloud_sip_sessions.pop(dev_str, None)
                                if prefer_plain_rtp:
                                    self._plain_rtp_devices.discard(dev_str)
                            else:
                                if getattr(session, "negotiated_plain_rtp", False) is True:
                                    self._plain_rtp_devices.add(dev_str)
                                self.notify_frame_read(dev_str)
                                old_task = self._watchdog_tasks.pop(dev_str, None)
                                if old_task and not old_task.done():
                                    old_task.cancel()
                                self._watchdog_tasks[dev_str] = asyncio.create_task(
                                    self._session_watchdog(dev_str, session)
                                )
                    except Exception as sip_err:
                        self.cloud_sip_sessions.pop(dev_str, None)
                        if prefer_plain_rtp:
                            self._plain_rtp_devices.discard(dev_str)
                        _LOGGER.debug("Could not start CloudSipMediaSession: %s", sip_err)

            if started_sip:
                self.active_rtsp_url = None
                self.active_device_id = dev_str
                if self.call_state != "in_call":
                    self.call_state = "monitoring"
                self.async_update_listeners()
                return target_sip_uri

            if _was_hung_up():
                return None

            if self.api:
                try:
                    await self.api.control_monitoring(
                        dev_str,
                        monitoring_device_number=mon_num,
                        action=1,
                        resolution_level=1,
                    )
                except Exception as err:
                    _LOGGER.error("Failed to start camera monitoring on API: %s", err)

            scheme = "rtsps"
            domain = "eu-video.gvs-icloud.com"
            port = 8322
            user = ""
            pwd = ""

            if self.api:
                try:
                    rtsp_cfg = await self.api.get_rtsp_config()
                    if isinstance(rtsp_cfg, dict):
                        auth = rtsp_cfg.get("auth")
                        if isinstance(auth, dict):
                            basic = auth.get("basic")
                            if isinstance(basic, dict):
                                user = basic.get("username") or ""
                                pwd = basic.get("password") or ""
                        if not user:
                            user = rtsp_cfg.get("account") or rtsp_cfg.get("username") or ""
                        if not pwd:
                            pwd = rtsp_cfg.get("password") or ""

                        endpoints = rtsp_cfg.get("serverEndpoints")
                        if isinstance(endpoints, list) and endpoints:
                            ep0 = endpoints[0]
                            if isinstance(ep0, dict):
                                domain = ep0.get("domain") or domain
                                ports_val = ep0.get("ports")
                                if isinstance(ports_val, str):
                                    try:
                                        ports_val = json.loads(ports_val)
                                    except Exception:
                                        pass
                                if isinstance(ports_val, dict):
                                    port = ports_val.get("rtsps") or ports_val.get("rtsp") or port
                        else:
                            domain = rtsp_cfg.get("domain") or domain
                            port = rtsp_cfg.get("port") or port
                except Exception as err:
                    _LOGGER.debug("Error fetching rtsp config: %s", err)

            user_enc = urllib.parse.quote(str(user), safe="") if user else ""
            pwd_enc = urllib.parse.quote(str(pwd), safe="") if pwd else ""
            target_num = mon_num or "1"
            target_enc = urllib.parse.quote(str(target_num), safe="")

            self._last_rtsp_auth = (scheme, user_enc, pwd_enc, domain, port)

            auth_part = f"{user_enc}:{pwd_enc}@" if user_enc and pwd_enc else ""
            self.active_rtsp_url = f"{scheme}://{auth_part}{domain}:{port}/stream/1/{dev_str}/0/{target_enc}"
            _LOGGER.debug("Active RTSP URL constructed for device %s (credentials redacted)", dev_str)

            self.active_device_id = dev_str
            if self.call_state != "in_call":
                self.call_state = "monitoring"
            self.async_update_listeners()
            return self.active_rtsp_url
        finally:
            wake_ev.set()

    def notify_frame_read(self, device_id: int | str) -> None:
        """Record timestamp of camera frame read to prevent idle hangup."""
        dev_str = self.resolve_target_device_id(device_id)
        self._last_frame_request_ts[dev_str] = time.monotonic()

    def get_active_sip_session(self, device_id: int | str) -> Optional[CloudSipMediaSession]:
        """Return active Cloud SIP session for device, terminating if stale (>10s without RTP)."""
        dev_str = self.resolve_target_device_id(device_id)
        sess = self.cloud_sip_sessions.get(dev_str)
        if not sess or not sess.is_active:
            return None
        now = time.monotonic()
        last_rtp = getattr(sess, "last_rtp_ts", 0.0)
        last_rtp_val = float(last_rtp) if isinstance(last_rtp, (int, float)) else 0.0
        if last_rtp_val > 0 and (now - last_rtp_val) > 10.0:
            _LOGGER.warning(
                "SIP session for device %s is stale (>10.0s without RTP: %.1fs), terminating",
                dev_str,
                now - last_rtp_val,
            )
            sess.is_active = False
            if self.cloud_sip_sessions.get(dev_str) is sess:
                asyncio.create_task(self.async_hangup_call(dev_str))
            return None
        return sess

    async def _session_watchdog(self, device_id: str, session: CloudSipMediaSession) -> None:
        """Monitor active SIP session for frame reader activity and max session duration."""
        start_ts = time.monotonic()
        try:
            while session.is_active and self.cloud_sip_sessions.get(device_id) is session:
                await asyncio.sleep(2.0)
                now = time.monotonic()
                # Check frame read inactivity (>20.0s)
                last_read = self._last_frame_request_ts.get(device_id, start_ts)
                last_read_val = float(last_read) if isinstance(last_read, (int, float)) else start_ts
                if (now - last_read_val) > 20.0:
                    _LOGGER.info(
                        "Watchdog: no frame requests for >20.0s (%.1fs) on device %s, hanging up",
                        now - last_read,
                        device_id,
                    )
                    await self.async_hangup_call(device_id)
                    break
                # Check max session duration (>90.0s)
                if (now - start_ts) > 90.0:
                    _LOGGER.info(
                        "Watchdog: max session duration reached (%.1fs) on device %s, hanging up",
                        now - start_ts,
                        device_id,
                    )
                    await self.async_hangup_call(device_id)
                    break

            # Allow brief renewal grace window before clearing a naturally ended session.
            if self.cloud_sip_sessions.get(device_id) is session and not session.is_active:
                deadline = time.monotonic() + self._WATCHDOG_IDLE_GRACE_S
                while (
                    self.cloud_sip_sessions.get(device_id) is session
                    and not session.is_active
                    and device_id not in self.user_hangup
                ):
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    await asyncio.sleep(min(0.5, max(0.01, remaining)))

                if self.cloud_sip_sessions.get(device_id) is session and not session.is_active:
                    self.cloud_sip_sessions.pop(device_id, None)
                    self._last_frame_request_ts.pop(device_id, None)
                    if (
                        not any(getattr(s, "is_active", False) for s in self.cloud_sip_sessions.values())
                        and self.call_state != "idle"
                    ):
                        self.active_rtsp_url = None
                        self.call_state = "idle"
                        self.active_caller_id = ""
                        self.active_caller_name = ""
                        self.active_device_id = None
                        self.async_update_listeners()
        except asyncio.CancelledError:
            pass
        except Exception as err:
            _LOGGER.debug("Watchdog error on device %s: %s", device_id, err)

    async def async_get_camera_frame(
        self, device_id: int | str, timeout: float = 6.0
    ) -> Optional[bytes]:
        """Get latest camera frame from active CloudSipMediaSession."""
        session = self.get_active_sip_session(device_id)
        if session and session.is_active:
            self.notify_frame_read(device_id)
            return await session.wait_for_first_frame(timeout=timeout)
        return None

    async def async_prepare_renewal_session(
        self, device_id: int | str, monitoring_device_number: Optional[str] = None
    ) -> Optional[CloudSipMediaSession]:
        """Pre-emptively prepare a new CloudSipMediaSession before old session expires."""
        t0 = time.monotonic()
        dev_str = str(device_id)
        if dev_str in self.user_hangup or not self.api:
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            reason = "user_hangup" if dev_str in self.user_hangup else "no_api"
            _LOGGER.warning("pre-renew failed stage=prepare_none elapsed_ms=%d reason=%s", elapsed_ms, reason)
            return None

        dev = next((d for d in self.devices if str(d.get("deviceId")) == dev_str), None)
        target_sip_uri = self._get_target_sip_uri(dev)

        if not target_sip_uri:
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            _LOGGER.warning("pre-renew failed stage=prepare_none elapsed_ms=%d reason=no_target_sip_uri", elapsed_ms)
            return None

        mon_num = monitoring_device_number
        if not mon_num:
            if dev and isinstance(dev.get("extraConfig"), dict):
                mon_num = str(dev["extraConfig"].get("deviceNumber", "1"))
            else:
                mon_num = "1"

        session = None
        prefer_plain_rtp = dev_str in self._plain_rtp_devices
        try:
            sip_acct = await self.api.get_sip_account(dev_str)
            if not (isinstance(sip_acct, dict) and sip_acct.get("username") and sip_acct.get("password")):
                elapsed_ms = int((time.monotonic() - t0) * 1000)
                _LOGGER.warning("pre-renew failed stage=prepare_none elapsed_ms=%d reason=no_sip_account", elapsed_ms)
                return None

            user_id = str(
                self._sender_user_id(dev)
            )
            ffmpeg_bin = "ffmpeg"
            try:
                from homeassistant.components.ffmpeg import DATA_FFMPEG
                if hasattr(self, "hass") and self.hass and DATA_FFMPEG in self.hass.data:
                    ffmpeg_bin = getattr(self.hass.data[DATA_FFMPEG], "binary", "ffmpeg")
            except Exception:
                pass

            enable_audio = (
                self.entry.options.get(CONF_ENABLE_AUDIO)
                if self.entry and hasattr(self.entry, "options") and CONF_ENABLE_AUDIO in self.entry.options
                else (
                    self.entry.data.get(CONF_ENABLE_AUDIO, DEFAULT_ENABLE_AUDIO)
                    if self.entry and hasattr(self.entry, "data")
                    else DEFAULT_ENABLE_AUDIO
                )
            )

            session = CloudSipMediaSession(
                device_id=dev_str,
                sip_username=str(sip_acct["username"]),
                sip_password=str(sip_acct["password"]),
                target_sip_uri=target_sip_uri,
                user_id=user_id,
                target_device_num=str(mon_num or "1"),
                sender_name="Citofono",
                ffmpeg_binary=ffmpeg_bin,
                enable_audio=enable_audio,
                prefer_plain_rtp=prefer_plain_rtp,
            )
            started = await session.async_start()
            if not started:
                if prefer_plain_rtp:
                    self._plain_rtp_devices.discard(dev_str)
                elapsed_ms = int((time.monotonic() - t0) * 1000)
                _LOGGER.warning("pre-renew failed stage=start_false elapsed_ms=%d reason=start_failed", elapsed_ms)
                await session.async_stop()
                return None
            if getattr(session, "negotiated_plain_rtp", False) is True:
                self._plain_rtp_devices.add(dev_str)
            return session
        except asyncio.CancelledError:
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            _LOGGER.warning("pre-renew failed stage=cancelled elapsed_ms=%d reason=cancelled", elapsed_ms)
            if session:
                try:
                    await session.async_stop()
                except Exception:
                    pass
            raise
        except Exception as err:
            if prefer_plain_rtp:
                self._plain_rtp_devices.discard(dev_str)
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            _LOGGER.warning("pre-renew failed stage=exception elapsed_ms=%d reason=%s", elapsed_ms, type(err).__name__)
            if session:
                try:
                    await session.async_stop()
                except Exception:
                    pass
            return None

    async def async_commit_session(
        self, device_id: int | str, new_session: CloudSipMediaSession
    ) -> Optional[CloudSipMediaSession]:
        """Commit new pre-renewed session, replacing active session and stopping old one."""
        dev_str = self.resolve_target_device_id(device_id)
        raw_dev_str = str(device_id) if device_id is not None else ""
        if (dev_str and dev_str in self.user_hangup) or (raw_dev_str and raw_dev_str in self.user_hangup):
            try:
                await new_session.async_stop()
            except Exception:
                pass
            return None

        old_sess = self.cloud_sip_sessions.get(dev_str) if dev_str else None
        if old_sess and hasattr(old_sess, "_rx_pcm16_callbacks") and hasattr(new_session, "add_rx_pcm16_callback"):
            for cb in list(old_sess._rx_pcm16_callbacks):
                new_session.add_rx_pcm16_callback(cb)
        for cb in list(self._audio_rx_callbacks):
            if hasattr(new_session, "add_rx_pcm16_callback"):
                new_session.add_rx_pcm16_callback(cb)

        target_dev = dev_str or raw_dev_str or str(getattr(new_session, "device_id", "") or "")
        self.cloud_sip_sessions[target_dev] = new_session
        self.notify_frame_read(target_dev)

        old_task = self._watchdog_tasks.pop(target_dev, None)
        if old_task and not old_task.done():
            old_task.cancel()

        self._watchdog_tasks[target_dev] = asyncio.create_task(
            self._session_watchdog(target_dev, new_session)
        )

        self.active_rtsp_url = None
        self.active_device_id = target_dev
        if self.call_state != "in_call":
            self.call_state = "monitoring"
        self.async_update_listeners()

        if old_sess and old_sess is not new_session:
            try:
                await old_sess.async_stop()
            except Exception as err:
                _LOGGER.debug("Error stopping old session on commit: %s", err)

        return old_sess

    async def async_hangup_call(self, device_id: int | str) -> None:
        """Terminate active call or monitoring session."""
        dev_str = self.resolve_target_device_id(device_id)
        raw_dev_str = str(device_id) if device_id is not None else ""
        _LOGGER.debug("Hanging up call/monitoring on device %s (resolved %s)", device_id, dev_str)
        if dev_str:
            self.user_hangup.add(dev_str)
            self._hangup_generation[dev_str] = self._hangup_generation.get(dev_str, 0) + 1
        if raw_dev_str:
            self.user_hangup.add(raw_dev_str)
            if raw_dev_str != dev_str:
                self._hangup_generation[raw_dev_str] = self._hangup_generation.get(raw_dev_str, 0) + 1

        watchdog = self._watchdog_tasks.pop(dev_str, None) if dev_str else None
        if not watchdog and raw_dev_str:
            watchdog = self._watchdog_tasks.pop(raw_dev_str, None)
        if watchdog and not watchdog.done():
            watchdog.cancel()

        if dev_str:
            self._last_frame_request_ts.pop(dev_str, None)
        if raw_dev_str:
            self._last_frame_request_ts.pop(raw_dev_str, None)

        sess = None
        if dev_str and dev_str in self.cloud_sip_sessions:
            sess = self.cloud_sip_sessions.pop(dev_str)
        elif raw_dev_str and raw_dev_str in self.cloud_sip_sessions:
            sess = self.cloud_sip_sessions.pop(raw_dev_str)
        elif self.cloud_sip_sessions:
            sess_key = next(iter(self.cloud_sip_sessions.keys()))
            sess = self.cloud_sip_sessions.pop(sess_key)

        if sess:
            try:
                await sess.async_stop()
            except Exception as err:
                _LOGGER.debug("Error stopping CloudSipMediaSession on hangup: %s", err)

        target_dev_for_api = dev_str or raw_dev_str
        if self.api and (self.call_state == "monitoring" or self.active_rtsp_url):
            dev = next((d for d in self.devices if str(d.get("deviceId")) == target_dev_for_api), None)
            mon_num = "1"
            if dev and isinstance(dev.get("extraConfig"), dict):
                mon_num = str(dev["extraConfig"].get("deviceNumber", "1"))
            try:
                await self.api.control_monitoring(
                    target_dev_for_api or device_id,
                    monitoring_device_number=mon_num,
                    action=3,
                )
            except Exception as err:
                _LOGGER.debug("Error stopping camera monitoring: %s", err)

        self.active_rtsp_url = None
        self.call_state = "idle"
        self.active_caller_id = ""
        self.active_caller_name = ""
        self.active_device_id = None
        self.async_update_listeners()

    def _extract_discovered_intercoms_from_devices(
        self, devices: List[Dict[str, Any]]
    ) -> Dict[str, str]:
        """Extract discovered intercom contacts from devices extraConfig and deviceIntercomInfo."""
        discovered: Dict[str, str] = {}
        for dev in devices:
            dev_id_str = str(dev.get("deviceId") or "")
            extra = dev.get("extraConfig")
            if isinstance(extra, dict):
                dev_num = extra.get("deviceNumber")
                if dev_num is not None:
                    name = extra.get("deviceName") or dev.get("deviceName") or "Citofono"
                    discovered[str(dev_num)] = str(name)

            intercom_info = dev.get("deviceIntercomInfo")
            if isinstance(intercom_info, list):
                for item in intercom_info:
                    if isinstance(item, dict):
                        item_dev_id = str(item.get("deviceId") or "")
                        if item_dev_id and item_dev_id == dev_id_str:
                            continue
                        ha_zone = str(item.get("haZone") or "")
                        username = str(item.get("username") or "")
                        dev_name = item.get("deviceName") or "Unità interna"
                        code = username or (f"010{ha_zone}" if ha_zone else "")
                        if code:
                            label = f"Zona {ha_zone} - {dev_name}" if ha_zone else str(dev_name)
                            discovered[code] = label
            elif isinstance(intercom_info, dict):
                item_dev_id = str(intercom_info.get("deviceId") or "")
                if not (item_dev_id and item_dev_id == dev_id_str):
                    ha_zone = str(intercom_info.get("haZone") or "")
                    username = str(intercom_info.get("username") or "")
                    dev_name = intercom_info.get("deviceName") or "Unità interna"
                    code = username or (f"010{ha_zone}" if ha_zone else "")
                    if code:
                        label = f"Zona {ha_zone} - {dev_name}" if ha_zone else str(dev_name)
                        discovered[code] = label
        return discovered

    async def async_discover_intercoms(self) -> Dict[str, str]:
        """Discover intercom and doorstation contacts from cloud and local devices."""
        discovered = self._extract_discovered_intercoms_from_devices(self.devices)
        if self.api:
            for dev in self.devices:
                dev_id = dev.get("deviceId")
                if dev_id:
                    try:
                        mon_list = await self.api.get_monitoring_list(str(dev_id))
                        if isinstance(mon_list, list):
                            for item in mon_list:
                                if isinstance(item, dict):
                                    num = item.get("deviceNumber")
                                    name = item.get("name") or item.get("deviceName")
                                    if num is not None and name:
                                        discovered[str(num)] = str(name)
                    except Exception as err:
                        _LOGGER.debug("Error querying monitoring list for %s: %s", dev_id, err)
        return discovered

    def _get_target_sip_uri(self, dev: Optional[Dict[str, Any]]) -> Optional[str]:
        """Return target Cloud SIP URI for device, if configured."""
        intercom_info = dev.get("deviceIntercomInfo") if dev else None
        if isinstance(intercom_info, dict):
            u = intercom_info.get("username", "")
            if str(u).startswith("sip:"):
                return str(u)
        elif isinstance(intercom_info, list) and intercom_info:
            for item in intercom_info:
                if isinstance(item, dict):
                    u = item.get("username", "")
                    if str(u).startswith("sip:"):
                        return str(u)
        return None

    def _device_supports_cloud_sip(self, dev_str: str) -> bool:
        """Return True if device has a configured Cloud SIP URI."""
        dev = next((d for d in self.devices if str(d.get("deviceId")) == dev_str), None)
        return bool(self._get_target_sip_uri(dev))

    def _sender_user_id(self, dev: Optional[Dict[str, Any]]) -> str:
        """Numeric id of the signed-in AVE account, sent as SIP ``senderId``."""
        entry_data = getattr(getattr(self, "entry", None), "data", None) or {}
        return str(
            getattr(self.api, "user_id", None)
            or entry_data.get("user_id")
            or (dev.get("userId") if dev else None)
            or (dev.get("createUser") if dev else None)
            or ""
        )

    async def _async_relogin(self, failed_token: Optional[str] = None) -> bool:
        """Sign in again with the stored password and persist the new session.

        The AVE account allows one signed-in client at a time, so the session is
        lost whenever the phone app signs in. Signing in here logs the app out.
        """
        async with self._relogin_lock:
            if (
                failed_token
                and self.api
                and self.api.token
                and self.api.token != failed_token
            ):
                return True
            entry = getattr(self, "config_entry", None) or getattr(self, "entry", None)
            data = getattr(entry, "data", None) or {}
            account, password = data.get(CONF_ACCOUNT), data.get(CONF_PASSWORD)
            if not (self.api and account and password):
                return False
            try:
                await self.api.login_with_password(account, password)
            except Exception as err:
                _LOGGER.warning("AVE re-login failed: %s", err)
                return False
            _LOGGER.info("AVE session expired; signed in again")
            if hasattr(self.hass, "config_entries") and hasattr(self.hass.config_entries, "async_update_entry"):
                new_data = dict(data)
                new_data["token"] = self.api.token
                new_data["session_id"] = self.api.session_id
                if getattr(self.api, "user_id", None):
                    new_data["user_id"] = self.api.user_id
                try:
                    self.hass.config_entries.async_update_entry(entry, data=new_data)
                except Exception as err:
                    _LOGGER.debug("Could not persist refreshed session: %s", err)
            return True

    @staticmethod
    def _classify_unlock_response(resp: Any) -> str:
        """Classify a cloud unlock response as 'ok', 'rejected' or 'unknown'.

        'ok' requires a positive acknowledgement and no explicit ``success: false``.
        'rejected' is an explicit, well-formed refusal (safe to try another endpoint).
        'unknown' covers exceptions, timeouts and malformed replies: the command may
        or may not have reached the gate, so nothing else is sent.
        """
        if resp is True:
            return "ok"
        if isinstance(resp, BaseException) or not isinstance(resp, dict):
            return "unknown"
        success = resp.get("success")
        if success is False:
            return "rejected"
        if success is True:
            return "ok"
        code = resp.get("code", resp.get("statusCode"))
        if code is None:
            return "unknown"
        if str(code) in ("0", "200"):
            return "ok"
        return "rejected"

    def _log_unlock_call(
        self, dev_str: str, lock_id: Any, was_idle: bool, func_name: str, resp: Any
    ) -> None:
        if isinstance(resp, dict):
            code = resp.get("code") if "code" in resp else resp.get("statusCode")
            success = resp.get("success")
            clean_msg = str(resp.get("message") or resp.get("msg") or "")[:120]
        elif isinstance(resp, BaseException):
            code = type(resp).__name__
            success = False
            clean_msg = str(resp)[:120]
        elif resp is True:
            code, success, clean_msg = 0, True, "ok"
        else:
            code, success, clean_msg = "none", False, ""
        _LOGGER.info(
            "unlock device=%s lock=%s cold=%s func=%s code=%s success=%s msg=%s",
            dev_str, lock_id, was_idle, func_name, code, success, clean_msg,
        )

    async def async_unlock(self, device_id: int | str, lock_id: int | str = "1") -> Dict[str, Any]:
        """Unlock specified lock on device (with automatic wake on 2-wire bus if idle).

        Safety rules:
        * The command is abandoned if it cannot be sent within UNLOCK_MAX_DELAY_S of
          the request, so a slow wake never opens the gate after the user has left.
        * At most one command reaches the gate per request: the fallback endpoint is
          used only when the first one gave an explicit, well-formed rejection.
        """
        dev_str = self.resolve_target_device_id(device_id) or str(device_id)
        lock_str = str(lock_id)
        if lock_str not in ("1", "2"):
            return self._unlock_result(False, False, "invalid_lock_id")

        loop = asyncio.get_running_loop()
        deadline = loop.time() + UNLOCK_MAX_DELAY_S

        def remaining() -> float:
            return deadline - loop.time()

        has_cloud_sip = self._device_supports_cloud_sip(dev_str)
        was_idle = (
            self.call_state == "idle"
            or dev_str not in self.cloud_sip_sessions
            or not self.cloud_sip_sessions[dev_str].is_active
        ) if has_cloud_sip else (self.call_state == "idle")

        if not self.api:
            return self._unlock_result(False, False, "no_api")

        try:
            if was_idle:
                _LOGGER.info("Waking camera for cold unlock on device %s (lock %s)", dev_str, lock_str)
                try:
                    await asyncio.wait_for(
                        self.async_wake_camera(dev_str, monitoring_device_number="1"),
                        timeout=max(0.1, remaining()),
                    )
                except asyncio.TimeoutError:
                    _LOGGER.warning("unlock aborted: wake exceeded %.0fs on device %s", UNLOCK_MAX_DELAY_S, dev_str)
                    return self._unlock_result(False, False, "wake_timeout")

                # On 2-wire terminals the cloud accepts the unlock command at any time,
                # but the gate only acts on it while a call to the terminal is up.
                sess = self.cloud_sip_sessions.get(dev_str)
                if has_cloud_sip and sess is None:
                    _LOGGER.warning("unlock aborted: call to terminal %s did not start", dev_str)
                    return self._unlock_result(False, False, "call_not_connected")
                wait_fn = getattr(sess, "wait_for_sip_connected", None) if sess else None
                if callable(wait_fn):
                    connected = False
                    try:
                        res = wait_fn(timeout=max(0.1, min(UNLOCK_SIP_WAIT_S, remaining() - 0.5)))
                        connected = bool(await res) if inspect.isawaitable(res) else bool(res)
                    except Exception:
                        connected = False
                    if not connected:
                        _LOGGER.warning("unlock aborted: call to terminal %s did not connect", dev_str)
                        return self._unlock_result(False, False, "call_not_connected")
                    await asyncio.sleep(0.35)
                else:
                    await asyncio.sleep(1.0)

            sess = self.cloud_sip_sessions.get(dev_str)
            if not (sess is None or sess.is_active or not was_idle):
                _LOGGER.info("unlock skipped: reason=sip_not_active")
                dev = next((d for d in self.devices if str(d.get("deviceId")) == dev_str), None)
                if dev:
                    extra = dev.get("extraConfig")
                    dev_num = extra.get("deviceNumber") if isinstance(extra, dict) else dev.get("deviceNumber")
                    outdoor_num = dev.get("outDoorNumber") if "outDoorNumber" in dev else (
                        extra.get("outDoorNumber") if isinstance(extra, dict) else None
                    )
                    _LOGGER.info("unlock device config: deviceNumber=%s outDoorNumber=%s", dev_num, outdoor_num)
                return self._unlock_result(False, False, "sip_not_active")

            home_id = getattr(self, "home_id", None)
            attempts: List[Tuple[str, Callable[[], Any]]] = []
            if hasattr(self.api, "command_unlock"):
                attempts.append(("command_unlock", lambda: self.api.command_unlock(
                    device_id=dev_str, lock_id=lock_str,
                    monitoring_device_number="1", home_id=home_id,
                )))
            if hasattr(self.api, "unlock"):
                attempts.append(("unlock", lambda: self.api.unlock(
                    device_id=dev_str, lock_id=lock_str,
                    monitoring_device_number="1", home_id=home_id,
                )))

            results = {"command_unlock": False, "unlock": False}
            reason: Optional[str] = "cloud_rejected"
            for func_name, call in attempts:
                if remaining() <= 0:
                    _LOGGER.warning("unlock aborted: deadline passed before %s on device %s", func_name, dev_str)
                    reason = "wake_timeout"
                    break
                try:
                    token_before = getattr(self.api, "token", None)
                    resp: Any = await call()
                    if AveCloudApi.is_auth_error(resp) and remaining() > 0 and await self._async_relogin(failed_token=token_before):
                        # Refused before reaching the gate, so one retry is safe.
                        self._log_unlock_call(dev_str, lock_str, was_idle, func_name, resp)
                        resp = await call()
                except Exception as err:  # includes timeouts: outcome unknown
                    resp = err
                self._log_unlock_call(dev_str, lock_str, was_idle, func_name, resp)
                verdict = self._classify_unlock_response(resp)
                if verdict == "ok":
                    results[func_name] = True
                    reason = None
                    break
                if verdict == "unknown":
                    # The command may have reached the gate: never send a second one.
                    reason = "cloud_unreachable"
                    break
                # explicit rejection -> try the next endpoint

            success = results["command_unlock"] or results["unlock"]
            if was_idle and success:
                pulse_duration = float(
                    self.entry.options.get(CONF_UNLOCK_PULSE_DURATION, DEFAULT_UNLOCK_PULSE_DURATION)
                    if hasattr(self, "entry") and hasattr(self.entry, "options")
                    else DEFAULT_UNLOCK_PULSE_DURATION
                )
                await asyncio.sleep(max(1.5, pulse_duration))
            return self._unlock_result(results["command_unlock"], results["unlock"], reason)
        finally:
            if was_idle:
                try:
                    await self.async_hangup_call(dev_str)
                except Exception as err:
                    _LOGGER.debug("Hangup after unlock failed on %s: %s", dev_str, err)

    @staticmethod
    def _unlock_result(command_ok: bool, unlock_ok: bool, reason: Optional[str]) -> Dict[str, Any]:
        success = bool(command_ok or unlock_ok)
        return {
            "command_unlock_ok": bool(command_ok),
            "unlock_ok": bool(unlock_ok),
            "skipped_reason": None if success else (reason or "cloud_rejected"),
            "success": success,
        }


    def get_rtsp_url(self, device_id: int | str) -> Optional[str]:
        """Return RTSP streaming URL for requested monitor."""
        pref_stream = self.entry.options.get(
            "preferred_video_stream", DEFAULT_PREFERRED_VIDEO_STREAM
        )
        stream_path = "sub" if pref_stream == "sub_stream" else "main"

        for dev in self.devices:
            if str(dev.get("deviceId")) == str(device_id):
                ip = dev.get("ip")
                if ip and ip not in ("127.0.0.1", "0.0.0.0", "localhost"):
                    try:
                        addr = ipaddress.ip_address(str(ip))
                    except ValueError:
                        _LOGGER.warning("Ignoring invalid device IP for %s", device_id)
                    else:
                        if not addr.is_loopback and not addr.is_unspecified:
                            host = f"[{addr}]" if addr.version == 6 else str(addr)
                            return f"rtsp://{host}:554/live/{stream_path}"

        if self.active_rtsp_url and str(self.active_device_id) == str(device_id):
            if _is_safe_media_url(self.active_rtsp_url):
                return self.active_rtsp_url
            _LOGGER.warning("Refusing unsafe RTSP URL for device %s", device_id)

        return None

    async def _async_update_data(self) -> Dict[str, Any]:
        """Fetch updated device list and metadata from cloud API with auto-healing."""
        try:
            account = self.config_entry.data.get(CONF_ACCOUNT) if self.config_entry else None
            password = self.config_entry.data.get(CONF_PASSWORD) if self.config_entry else None

            if (not self.api.session_id and not self.api.token) or self.home_id in (None, 1, "1"):
                if account and password:
                    try:
                        login_data = await self.api.login_with_password(account, password)
                        new_home_id = self.home_id
                        new_home_name = self.config_entry.data.get("home_name", "Casa") if self.config_entry else "Casa"
                        if self.home_id in (None, 1, "1"):
                            homes = await self.api.get_home_list()
                            if homes:
                                new_home_id = homes[0].get("homeId", self.home_id)
                                new_home_name = homes[0].get("homeName", new_home_name)
                                self.home_id = new_home_id

                        if self.config_entry and hasattr(self.hass, "config_entries") and hasattr(self.hass.config_entries, "async_update_entry"):
                            new_data = dict(self.config_entry.data)
                            new_data["token"] = self.api.token or login_data.get("token")
                            new_data["session_id"] = self.api.session_id or login_data.get("sessionId")
                            new_data["home_id"] = new_home_id
                            new_data["home_name"] = new_home_name
                            self.hass.config_entries.async_update_entry(self.config_entry, data=new_data)
                    except Exception as err:
                        _LOGGER.warning("Coordinator auto-heal login failed: %s", err)

            home_id = self.home_id or (self.entry.data.get("home_id") if self.entry else None)
            devices = await self.api.get_devices(home_id=home_id)

            if not devices and account and password:
                try:
                    login_data = await self.api.login_with_password(account, password)
                    if self.config_entry and hasattr(self.hass, "config_entries") and hasattr(self.hass.config_entries, "async_update_entry"):
                        new_data = dict(self.config_entry.data)
                        new_data["token"] = self.api.token or login_data.get("token")
                        new_data["session_id"] = self.api.session_id or login_data.get("sessionId")
                        self.hass.config_entries.async_update_entry(self.config_entry, data=new_data)
                    devices = await self.api.get_devices(home_id=home_id)
                except Exception as err:
                    _LOGGER.debug("Re-login attempt on empty devices failed: %s", err)

            if devices:
                normalized_devices: List[Dict[str, Any]] = []
                for d in devices:
                    dev = dict(d) if isinstance(d, dict) else {}
                    dev["deviceId"] = str(dev.get("deviceId") or dev.get("id") or "")
                    dev["deviceName"] = dev.get("deviceName") or dev.get("name") or "AVE V44"
                    dev["deviceModel"] = dev.get("deviceModel") or dev.get("className") or "TS-SMART"
                    dev["firmwareVersion"] = dev.get("firmwareVersion") or dev.get("version") or "1.0"
                    dev["online"] = dev.get("online", True)
                    dev["isOnline"] = 1 if dev.get("online", True) else 0
                    if "extraConfig" in d and "extraConfig" not in dev:
                        dev["extraConfig"] = d["extraConfig"]
                    if "deviceIntercomInfo" in d and "deviceIntercomInfo" not in dev:
                        dev["deviceIntercomInfo"] = d["deviceIntercomInfo"]
                    normalized_devices.append(dev)
                self.devices = normalized_devices

                if not self.intercom_book:
                    auto_discovered = self._extract_discovered_intercoms_from_devices(self.devices)
                    if auto_discovered:
                        self.intercom_book = auto_discovered

            if not self.devices:
                try:
                    from homeassistant.helpers import device_registry as dr
                    dev_reg = dr.async_get(self.hass)
                    entries = dr.async_entries_for_config_entry(dev_reg, self.entry_id)
                    recovered: List[Dict[str, Any]] = []
                    for dev_entry in entries:
                        for ident_domain, ident_id in dev_entry.identifiers:
                            if ident_domain == DOMAIN and ident_id:
                                recovered.append({
                                    "deviceId": str(ident_id),
                                    "deviceName": dev_entry.name or dev_entry.original_name or "Unità interna AVE",
                                    "deviceModel": dev_entry.model or "TS-SMART",
                                    "firmwareVersion": dev_entry.sw_version or "1.0",
                                    "online": True,
                                    "isOnline": 1,
                                })
                    if recovered:
                        self.devices = recovered
                except Exception as dr_err:
                    _LOGGER.debug("Device registry fallback check: %s", dr_err)

            return {str(d.get("deviceId")): d for d in self.devices}
        except Exception as err:
            raise UpdateFailed(f"Error fetching AVE devices: {err}") from err

    async def async_start(self) -> None:
        """Start background listeners (MQTT & SIP transport)."""
        session_id = self.entry.data.get("session_id")
        if session_id:
            device_ids = [str(d.get("deviceId")) for d in self.devices]
            self.mqtt_listener = AveMqttListener(
                session_id=session_id,
                device_ids=device_ids,
                on_event=self._on_mqtt_event,
            )
            await self.mqtt_listener.async_start()

    def _on_mqtt_event(
        self, event_type_or_payload: Any, payload: Optional[Dict[str, Any]] = None
    ) -> None:
        """Dispatch push notifications from cloud MQTT thread-safely."""
        if payload is None and isinstance(event_type_or_payload, dict):
            payload = event_type_or_payload
            event_type = str(payload.get("code") or "unknown")
        else:
            event_type = str(event_type_or_payload)
            payload = payload or {}

        if hasattr(self.hass, "loop") and self.hass.loop:
            self.hass.loop.call_soon_threadsafe(
                self._handle_mqtt_event_on_loop, event_type, payload
            )
        else:
            self._handle_mqtt_event_on_loop(event_type, payload)

    def _handle_mqtt_event_on_loop(self, event_type: str, payload: Dict[str, Any]) -> None:
        """Handle MQTT event on event loop."""
        code = payload.get("code") or event_type
        action = payload.get("action")
        payload_dev = payload.get("deviceId")
        if payload_dev is not None and self.devices and not any(
            str(d.get("deviceId")) == str(payload_dev) for d in self.devices
        ):
            _LOGGER.debug("Ignoring MQTT event for unknown device %s", payload_dev)
            return
        dev_id = payload_dev or self.active_device_id

        if code == "monitoring" and action == 1:
            value = payload.get("value")
            server_url = None
            if isinstance(value, dict):
                res = value.get("result")
                if isinstance(res, dict):
                    server_url = res.get("serverUrl") or res.get("server_url")
                elif isinstance(res, str):
                    server_url = res
            if not server_url:
                server_url = payload.get("serverUrl")

            stream_path = _safe_stream_path(server_url)
            if server_url and stream_path is None:
                _LOGGER.warning("Ignoring monitoring event with malformed serverUrl")
            if stream_path:
                if self._last_rtsp_auth:
                    scheme, user_enc, pwd_enc, domain, port = self._last_rtsp_auth
                    auth_part = f"{user_enc}:{pwd_enc}@" if user_enc and pwd_enc else ""
                    self.active_rtsp_url = f"{scheme}://{auth_part}{domain}:{port}{stream_path}"
                else:
                    self.active_rtsp_url = f"rtsps://eu-video.gvs-icloud.com:8322{stream_path}"

            self.call_state = "monitoring"
            if dev_id:
                self.active_device_id = str(dev_id)
            self.async_update_listeners()
            return

        if code == "monitoring" and action in (0, 3):
            self.active_rtsp_url = None
            self.call_state = "idle"
            self.async_update_listeners()
            return

        if event_type == "call_incoming":
            caller_id = payload.get("callerId") or payload.get("from", "intercom")
            call_type = payload.get("callType", "DEV_DOORSTATION")
            self.handle_incoming_call(caller_id, str(call_type), dev_id or "default")
            self.handle_ring_event(dev_id or "default", "doorstation_ring", str(caller_id))
        elif event_type == "call_ended":
            self.active_rtsp_url = None
            self.call_state = "idle"
            self.async_update_listeners()

    async def async_shutdown(self) -> None:
        """Disconnect MQTT client and close SIP transport."""
        for task in list(self._watchdog_tasks.values()):
            if not task.done():
                task.cancel()
        self._watchdog_tasks.clear()
        self._last_frame_request_ts.clear()

        for sess in list(self.cloud_sip_sessions.values()):
            try:
                await sess.async_stop()
            except Exception:
                pass
        self.cloud_sip_sessions.clear()

        if self.mqtt_listener:
            await self.mqtt_listener.async_stop()
            self.mqtt_listener = None

        await self.sip_session.async_close()
        await self.api.async_close()
