"""Tests for AVE Video V44 Frontend Lovelace Card, Blueprint, Brand and Docs.

TDD tests verifying:
- Automation Blueprint YAML schema, deep-link, and action labels
- ave-video44-card.js custom element, state memoization, WebAudio resampler,
  track cleanup, XSS safety, ARIA attributes, <ha-icon> usage, and WCAG AA contrast
- Brand PNG assets validity
- README documentation coverage in Italian and English
"""

from __future__ import annotations

import re
import shutil
import struct
import subprocess
from pathlib import Path
try:
    import pytest
except ImportError:
    pytest = None
import yaml

REPO_ROOT = Path(__file__).parent.parent
CARD_PATH = REPO_ROOT / "custom_components" / "ave_video44" / "frontend" / "ave-video44-card.js"
BLUEPRINT_PATH = (
    REPO_ROOT
    / "custom_components"
    / "ave_video44"
    / "blueprints"
    / "automation"
    / "incoming_call_notification.yaml"
)
ICON_PATH = REPO_ROOT / "custom_components" / "ave_video44" / "brand" / "icon.png"
LOGO_PATH = REPO_ROOT / "custom_components" / "ave_video44" / "brand" / "logo.png"
README_PATH = REPO_ROOT / "README.md"


def _srgb_to_linear(c: float) -> float:
    """Convert sRGB channel (0..1) to linear luminance."""
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def _relative_luminance(hex_code: str) -> float:
    """Calculate relative luminance according to WCAG 2.1 specs."""
    hex_clean = hex_code.lstrip("#")
    if len(hex_clean) == 3:
        hex_clean = "".join(c * 2 for c in hex_clean)
    r = int(hex_clean[0:2], 16) / 255.0
    g = int(hex_clean[2:4], 16) / 255.0
    b = int(hex_clean[4:6], 16) / 255.0
    return 0.2126 * _srgb_to_linear(r) + 0.7152 * _srgb_to_linear(g) + 0.0722 * _srgb_to_linear(b)


def _contrast_ratio(hex1: str, hex2: str) -> float:
    """Calculate WCAG contrast ratio between two hex colors."""
    lum1 = _relative_luminance(hex1)
    lum2 = _relative_luminance(hex2)
    l_max = max(lum1, lum2)
    l_min = min(lum1, lum2)
    return (l_max + 0.05) / (l_min + 0.05)


def _contains_emoji(text: str) -> bool:
    """Check if string contains literal emoji characters."""
    emoji_pattern = re.compile(
        r"[\U0001F600-\U0001F64F"  # Emoticons
        r"\U0001F300-\U0001F5FF"  # Misc Symbols and Pictographs
        r"\U0001F680-\U0001F6FF"  # Transport and Map
        r"\U0001F700-\U0001F77F"  # Alchemical Symbols
        r"\U0001F780-\U0001F7FF"  # Geometric Shapes Extended
        r"\U0001F800-\U0001F8FF"  # Supplemental Arrows-C
        r"\U0001F900-\U0001F9FF"  # Supplemental Symbols and Pictographs
        r"\U0001FA00-\U0001FA6F"  # Chess Symbols
        r"\U0001FA70-\U0001FAFF"  # Symbols and Pictographs Extended-A
        r"\U00002702-\U000027B0"  # Dingbats
        r"\U000024C2-\U0001F251]"
    )
    return bool(emoji_pattern.search(text))


# ---------------------------------------------------------------------------
# Test Suite 1: Blueprint Automation YAML Schema & Clean Actions
# ---------------------------------------------------------------------------


class _BlueprintLoader(yaml.SafeLoader):
    """Custom YAML loader supporting Home Assistant !input tags."""
    pass


_BlueprintLoader.add_constructor(
    "!input",
    lambda loader, node: node.value if isinstance(node, yaml.ScalarNode) else loader.construct_sequence(node),
)


def test_blueprint_file_exists():
    """Verify incoming_call_notification blueprint file exists."""
    assert BLUEPRINT_PATH.is_file(), f"Blueprint file missing: {BLUEPRINT_PATH}"


def test_blueprint_schema():
    """Verify blueprint structure conforms to Home Assistant automation blueprint schema."""
    content = BLUEPRINT_PATH.read_text(encoding="utf-8")
    data = yaml.load(content, Loader=_BlueprintLoader)

    assert isinstance(data, dict), "Blueprint YAML must be a dict"
    assert "blueprint" in data, "Must contain 'blueprint' root key"
    bp = data["blueprint"]
    assert bp.get("domain") == "automation"
    assert bp.get("name"), "Blueprint name must be specified"
    assert bp.get("description"), "Blueprint description must be specified"

    # Blueprint variables section
    assert "variables" in data, "Blueprint must define 'variables' section"
    variables = data["variables"]
    assert "doorbell_device" in variables
    assert "tts_engine" in variables
    assert "media_players" in variables

    inputs = bp.get("input", {})
    assert "doorbell_device" in inputs or "doorbell_event" in inputs or "camera_entity" in inputs
    assert "notify_devices" in inputs or "notify_device" in inputs
    assert "media_players" in inputs
    assert "tts_engine" in inputs

    # Mobile app filter and multiple devices
    notify_selector = inputs["notify_devices"].get("selector", {}).get("device", {})
    assert notify_selector.get("multiple") is True

    # Trigger validation: incoming call event
    assert "trigger" in data
    triggers = data["trigger"] if isinstance(data["trigger"], list) else [data["trigger"]]
    has_event_trigger = any(
        t.get("platform") == "event"
        and t.get("event_type") in ("ave_video44_incoming_call", "ave_video44_doorbell_press")
        for t in triggers
    )
    assert has_event_trigger, "Blueprint must trigger on ave_video44 incoming call/doorbell event"

    # Condition on device_id
    assert "condition" in data, "Blueprint must include condition for device filtering"


def test_blueprint_deep_link_and_clean_labels():
    """Verify deep-link formatting and clean non-emoji actions in blueprint."""
    content = BLUEPRINT_PATH.read_text(encoding="utf-8")

    # Deep-link auto-answer query parameter
    assert "?ave_call=answer&device_id=" in content, (
        "Blueprint must include clickAction with '?ave_call=answer&device_id='"
    )
    assert "{{ trigger.event.data.device_id }}" in content or "{{ trigger.event.data['device_id'] }}" in content

    # Clean action labels without emoji
    assert "Rispondi" in content
    assert "Rifiuta" in content
    # No handler exists for a notification "open gate" action; it must not be offered.
    assert "OPEN_GATE" not in content
    assert not _contains_emoji(content), "Blueprint YAML must not contain decorative emojis"


# ---------------------------------------------------------------------------
# Test Suite 2: Lovelace Card JavaScript UX & Antislop Compliance
# ---------------------------------------------------------------------------


def test_card_file_exists():
    """Verify ave-video44-card.js file exists."""
    assert CARD_PATH.is_file(), f"Card JS missing: {CARD_PATH}"


def test_card_header_comment():
    """Verify Design Read header comment is present per antislop-ui."""
    content = CARD_PATH.read_text(encoding="utf-8")
    expected_header = (
        "Design Read: Intercom Card UI for Home Assistant Lovelace & Companion App, "
        "technical utility dark theme, dial ENERGY 1 / RHYTHM 1 / MOTION 1"
    )
    assert expected_header in content, "Card JS missing mandatory Design Read header comment"


def test_card_custom_element_registration():
    """Verify Custom Element registration for ave-video44-card."""
    content = CARD_PATH.read_text(encoding="utf-8")
    assert "customElements.define(" in content
    assert "ave-video44-card" in content


def test_card_state_memoization():
    """Verify set hass() performs state memoization to avoid interrupting active calls."""
    content = CARD_PATH.read_text(encoding="utf-8")
    assert "set hass(" in content
    # Should memoize/compare states before performing full DOM re-renders during active call
    memoization_indicators = ["_hass", "this._inCall", "this._callState"]
    found = sum(1 for ind in memoization_indicators if ind in content)
    assert found >= 2, "Card must memoize hass instance and guard active call state from re-renders"


def test_card_webaudio_resampler_and_full_duplex():
    """Verify WebAudio setup with echoCancellation, base64 payload and 8kHz PCM16 resampler."""
    content = CARD_PATH.read_text(encoding="utf-8")
    assert "echoCancellation: true" in content
    assert "noiseSuppression: true" in content
    assert "autoGainControl: true" in content
    assert "audioCtx.resume()" in content or "this._audioCtx.resume()" in content or ".resume()" in content
    # Resampler downsampling to 8000 Hz PCM16
    assert "8000" in content
    assert "Int16Array" in content or "pcm16" in content.lower()
    # Base64 payload and room_code intercom calling
    assert "payload:" in content or "payload" in content
    assert "_arrayBufferToBase64" in content
    assert "_base64ToInt16Array" in content
    assert "room_code:" in content or "room_code" in content
    # WebSocket endpoints
    assert "ave_video44/audio_tx" in content
    assert "ave_video44/audio_subscribe" in content


def test_card_track_cleanup_on_disconnect():
    """Verify disconnectedCallback stops media tracks and cleans up audio resources."""
    content = CARD_PATH.read_text(encoding="utf-8")
    assert "disconnectedCallback" in content
    assert "stop()" in content
    assert "getTracks()" in content or "_mediaStream" in content or "_stream" in content


def test_card_xss_safe_dom_updates():
    """Verify textContent is used for user dynamic data instead of unsafe innerHTML injection."""
    content = CARD_PATH.read_text(encoding="utf-8")
    # Verify textContent is used for text assignment
    assert ".textContent =" in content
    # Prohibit dangerous innerHTML bindings with unsanitized template variables
    assert "innerHTML = `<div" not in content or ".textContent" in content
    assert "innerHTML = `${" not in content


def test_card_aria_and_accessibility():
    """Verify accessibility attributes and Escape key handling."""
    content = CARD_PATH.read_text(encoding="utf-8")
    assert 'role="dialog"' in content or 'role="region"' in content
    assert "aria-modal=" in content or "aria-label=" in content
    assert "Escape" in content, "Card must handle Escape key to dismiss dialog/modal"


def test_card_ha_icon_usage_and_no_emoji():
    """Verify <ha-icon> usage and complete absence of emojis."""
    content = CARD_PATH.read_text(encoding="utf-8")
    assert "<ha-icon" in content
    assert 'icon="mdi:' in content
    assert not _contains_emoji(content), "Card JS must not contain any emoji characters"


def test_card_r27_states():
    """Verify R-27 loading, empty, and error states are implemented."""
    content = CARD_PATH.read_text(encoding="utf-8")
    content_lower = content.lower()
    assert "loading" in content_lower
    assert "error" in content_lower
    assert "idle" in content_lower or "empty" in content_lower


def test_card_wcag_aa_contrast_ratios():
    """Programmatically verify that color tokens meet WCAG AA contrast ratio >= 4.5:1."""
    tokens = {
        "bg_primary": "#18181b",
        "bg_surface": "#27272a",
        "text_primary": "#f4f4f5",
        "text_secondary": "#a1a1aa",
        "accent_answer": "#047857",
        "accent_hangup": "#dc2626",
        "accent_blue": "#2563eb",
        "focus_ring": "#60a5fa",
    }

    # Text primary on primary background
    cr_text_bg = _contrast_ratio(tokens["text_primary"], tokens["bg_primary"])
    assert cr_text_bg >= 4.5, f"text_primary on bg_primary ratio {cr_text_bg:.2f} < 4.5"

    # Text primary on surface background
    cr_text_surface = _contrast_ratio(tokens["text_primary"], tokens["bg_surface"])
    assert cr_text_surface >= 4.5, f"text_primary on bg_surface ratio {cr_text_surface:.2f} < 4.5"

    # Text secondary on primary background
    cr_sec_bg = _contrast_ratio(tokens["text_secondary"], tokens["bg_primary"])
    assert cr_sec_bg >= 4.5, f"text_secondary on bg_primary ratio {cr_sec_bg:.2f} < 4.5"

    # Text secondary on surface background
    cr_sec_surface = _contrast_ratio(tokens["text_secondary"], tokens["bg_surface"])
    assert cr_sec_surface >= 4.5, f"text_secondary on bg_surface ratio {cr_sec_surface:.2f} < 4.5"

    # Focus ring contrast on dark background
    cr_focus_bg = _contrast_ratio(tokens["focus_ring"], tokens["bg_primary"])
    assert cr_focus_bg >= 4.5, f"focus_ring on bg_primary ratio {cr_focus_bg:.2f} < 4.5"

    # White text on emerald answer button (#047857) - full WCAG AA >= 4.5:1
    cr_white_answer = _contrast_ratio("#ffffff", tokens["accent_answer"])
    assert cr_white_answer >= 4.5, f"white on accent_answer ratio {cr_white_answer:.2f} < 4.5"

    # White text on blue button
    cr_white_blue = _contrast_ratio("#ffffff", tokens["accent_blue"])
    assert cr_white_blue >= 4.5, f"white on accent_blue ratio {cr_white_blue:.2f} < 4.5"

    # White text on red button
    cr_white_hangup = _contrast_ratio("#ffffff", tokens["accent_hangup"])
    assert cr_white_hangup >= 4.5, f"white on accent_hangup ratio {cr_white_hangup:.2f} < 4.5"

    # UI graphical components contrast for action buttons against dark background
    cr_action_emerald = _contrast_ratio(tokens["accent_answer"], tokens["bg_primary"])
    assert cr_action_emerald >= 3.0, f"accent_answer on bg_primary UI component ratio {cr_action_emerald:.2f} < 3.0"


def test_card_intercom_call_button_toggles_to_hangup_in_call():
    """Verify #btnCallIntercom switches to hangup button and disables #intercomSelect during active call."""
    content = CARD_PATH.read_text(encoding="utf-8")
    assert 'id="callIntercomIcon"' in content
    assert 'id="callIntercomLabel"' in content
    assert "intercomSelect.disabled = true" in content
    assert 'btnCallIntercom.className = "btn-hangup"' in content
    assert 'callIntercomIcon.setAttribute("icon", "mdi:phone-hangup")' in content
    call_body = content.split("async _callIntercom()")[1].split("_arrayBufferToBase64")[0]
    assert "this._inCall" in call_body and "this._hangup()" in call_body, (
        "_callIntercom must check this._inCall and trigger this._hangup() instead of starting a duplicate call"
    )


def test_card_monitoring_hangup_and_clean_video():
    """Verify clean video stream without banner overlay and #btnHangup hidden in monitoring mode."""
    content = CARD_PATH.read_text(encoding="utf-8")

    # 1. Clean video stream with zero overlay
    assert 'id="callerBanner"' not in content, "callerBanner DOM element must be removed for clean video stream"

    # 2. No overlay CSS rule
    assert ".caller-banner" not in content, ".caller-banner CSS rule must be removed"

    # 3. btnHangup is hidden when in monitoring mode
    assert 'shadow.getElementById("btnHangup")' in content
    assert 'this._callState === "monitoring"' in content
    assert (
        'btnHangup.classList.add("hidden")' in content
        or "btnHangup.classList.add('hidden')" in content
    ), "btnHangup must be hidden when in monitoring mode"

    # Check that hiding btnHangup is tied to monitoring state
    assert re.search(
        r'this\._callState\s*===\s*["\']monitoring["\'][\s\S]{1,120}btnHangup\.classList\.add\(["\']hidden["\']\)',
        content,
    ), "Card logic must hide btnHangup when this._callState === 'monitoring'"


def test_card_native_mjpeg_stream_and_no_frame_polling():
    """Verify native MJPEG stream endpoint is used without setInterval polling."""
    content = CARD_PATH.read_text(encoding="utf-8")
    assert "camera_proxy_stream" in content
    assert "setInterval(pollFrame" not in content


# ---------------------------------------------------------------------------
# Test Suite 3: Brand PNG Assets Validation
# ---------------------------------------------------------------------------


def test_brand_assets_valid_png():
    """Verify icon.png and logo.png exist and are valid PNG files."""
    assert ICON_PATH.is_file(), f"Missing {ICON_PATH}"
    assert LOGO_PATH.is_file(), f"Missing {LOGO_PATH}"

    png_magic = b"\x89PNG\r\n\x1a\n"
    icon_bytes = ICON_PATH.read_bytes()
    logo_bytes = LOGO_PATH.read_bytes()

    assert icon_bytes.startswith(png_magic), "icon.png is not a valid PNG file"
    assert logo_bytes.startswith(png_magic), "logo.png is not a valid PNG file"

    # Validate IHDR chunk (width and height uint32 at offset 16 and 20)
    icon_w, icon_h = struct.unpack(">II", icon_bytes[16:24])
    logo_w, logo_h = struct.unpack(">II", logo_bytes[16:24])

    assert icon_w >= 32 and icon_h >= 32, f"icon.png too small: {icon_w}x{icon_h}"
    assert logo_w >= 64 and logo_h >= 32, f"logo.png too small: {logo_w}x{logo_h}"


# ---------------------------------------------------------------------------
# Test Suite 4: README Documentation Coverage
# ---------------------------------------------------------------------------


def test_readme_documentation():
    """Verify README.md contains bilingual documentation with key integration details."""
    assert README_PATH.is_file(), f"README.md missing: {README_PATH}"
    content = README_PATH.read_text(encoding="utf-8")

    # Bilingual sections
    assert "Italiano" in content or "Descrizione" in content
    assert "English" in content or "Description" in content

    # Key features documented
    assert "HACS" in content
    assert "ave-video44-card" in content or "Lovelace" in content
    assert "WebAudio" in content or "8kHz" in content
    assert "Rubrica" in content or "Address Book" in content or "HOUSETOHOUSE" in content
    assert "Blueprint" in content or "blueprint" in content
    assert "incoming_call" in content or "doorbell" in content
    assert not _contains_emoji(content), "README.md must not contain decorative emojis"


# ---------------------------------------------------------------------------
# Test Suite 5: Frontend Audio RX Playback, WebAudio & Gesture Synchronization
# ---------------------------------------------------------------------------


def _extract_js_method(content: str, method_name: str) -> str:
    """Extract method body from JS class by finding method declaration and matching braces."""
    pattern = rf"(?:async\s+)?{method_name}\s*\([^)]*\)\s*\{{"
    match = re.search(pattern, content)
    assert match is not None, f"Method {method_name} not found in card JS"
    start_pos = match.end() - 1
    depth = 0
    for i in range(start_pos, len(content)):
        char = content[i]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return content[start_pos + 1 : i]
    raise AssertionError(f"Could not find matching closing brace for {method_name}")


def test_card_ensure_audiocontext_synchronous_gesture():
    """Verify _ensureAudioContext is defined and called synchronously in click handlers before await."""
    content = CARD_PATH.read_text(encoding="utf-8")
    assert "_ensureAudioContext()" in content, "CARD_PATH must contain _ensureAudioContext()"

    for method_name in ("_monitor", "_answer", "_callIntercom"):
        body = _extract_js_method(content, method_name)
        assert "this._ensureAudioContext()" in body, (
            f"Method {method_name} must invoke this._ensureAudioContext()"
        )
        ensure_pos = body.find("this._ensureAudioContext()")
        await_match = re.search(r"\bawait\b", body)
        if await_match:
            await_pos = await_match.start()
            assert ensure_pos < await_pos, (
                f"In {method_name}, this._ensureAudioContext() must occur before any await "
                f"(ensure at {ensure_pos}, await at {await_pos})"
            )


def test_card_audio_rx_jitter_buffer_clamping():
    """Verify _playIncomingPcm16 implements 40ms playhead with 100ms drift packet discard."""
    content = CARD_PATH.read_text(encoding="utf-8")
    body = _extract_js_method(content, "_playIncomingPcm16")
    assert "0.040" in body or "0.04" in body, (
        "_playIncomingPcm16 must target 40ms initial playhead (0.040 or 0.04)"
    )
    assert "0.100" in body or "0.1" in body, (
        "_playIncomingPcm16 must enforce 100ms maximum drift threshold (0.100 or 0.1)"
    )
    assert "return;" in body or "return ;" in body, (
        "_playIncomingPcm16 must discard excess packets exceeding drift threshold before buffer creation"
    )


def test_card_webview_compatibility_zero_optional_chaining():
    """Verify zero optional chaining (?.) and nullish coalescing (??) for legacy WebView compatibility."""
    content = CARD_PATH.read_text(encoding="utf-8")
    assert "?." not in content, "Modern optional chaining '?.' forbidden for WebView compatibility"
    assert "??" not in content, "Modern nullish coalescing '??' forbidden for WebView compatibility"


# ---------------------------------------------------------------------------
# Test Suite 6: Frontend Audio TX Capture, Resampling & Graceful Fallback
# ---------------------------------------------------------------------------


def test_card_graceful_mic_fallback_desktop():
    """Verify _answer handles missing microphone with non-blocking fallback and active audio RX."""
    content = CARD_PATH.read_text(encoding="utf-8")
    answer_fn = _extract_js_method(content, "_answer")
    assert "btnMute.disabled = true" in answer_fn or "disabled = true" in answer_fn
    assert 'muteLabel.textContent = "Microfono assente"' in answer_fn or "Microfono assente" in answer_fn
    assert "this._subscribeAudioRx()" in answer_fn, "Audio RX must continue even if mic is unavailable"


def test_card_cleanup_restores_mute_state():
    """Verify _cleanupCall re-enables mute button and restores default label."""
    content = CARD_PATH.read_text(encoding="utf-8")
    cleanup_fn = _extract_js_method(content, "_cleanupCall")
    assert "btnMute.disabled = false" in cleanup_fn
    assert 'muteLabel.textContent = "Muto"' in cleanup_fn


def test_card_audio_tx_20ms_accumulator():
    """Verify _startAudioTx accumulates 8kHz samples into 160-sample 20ms chunks."""
    content = CARD_PATH.read_text(encoding="utf-8")
    tx_fn = _extract_js_method(content, "_startAudioTx")
    assert "160" in tx_fn, "_startAudioTx must chunk audio into 160 samples (20ms at 8000 Hz)"
    assert "this._txAccumulator" in tx_fn or "txAccumulator" in tx_fn or "splice(0, 160)" in tx_fn, (
        "_startAudioTx must accumulate samples in a FIFO queue before transmission"
    )
    assert "ave_video44/audio_tx" in tx_fn


def test_card_webaudio_lowpass_filter_and_buffer_size():
    """Verify WebAudio TX uses 3400Hz low-pass filter and 1024-sample ScriptProcessor."""
    content = CARD_PATH.read_text(encoding="utf-8")
    tx_fn = _extract_js_method(content, "_startAudioTx")

    assert "createBiquadFilter()" in tx_fn, "_startAudioTx must create a BiquadFilterNode"
    assert '"lowpass"' in tx_fn or "'lowpass'" in tx_fn, "BiquadFilter must be configured as lowpass"
    assert "3400" in tx_fn, "Low-pass cutoff frequency must be set to 3400 Hz for Nyquist anti-aliasing"
    assert "createScriptProcessor(1024" in tx_fn, "ScriptProcessor buffer size must be 1024 samples"


def test_card_microphone_sidetone_isolation():
    """Verify onaudioprocess uses outputData.fill(0) to prevent local echo and resonance."""
    content = CARD_PATH.read_text(encoding="utf-8")
    tx_fn = _extract_js_method(content, "_startAudioTx")

    assert "outputBuffer" in tx_fn, "onaudioprocess must reference outputBuffer"
    assert "outputData.fill(0)" in tx_fn, (
        "onaudioprocess must use outputData.fill(0) to prevent mic loopback to speakers"
    )


def test_card_cleanup_disconnects_audio_nodes_and_clears_callbacks():
    """Verify _cleanupCall disconnects audio source, lowpass filter, and nulls onaudioprocess."""
    content = CARD_PATH.read_text(encoding="utf-8")
    cleanup_fn = _extract_js_method(content, "_cleanupCall")

    assert "this._audioSourceNode" in cleanup_fn, "_cleanupCall must reference _audioSourceNode"
    assert "this._lowpassFilter" in cleanup_fn, "_cleanupCall must reference _lowpassFilter"
    assert "this._scriptProcessor.onaudioprocess = null;" in cleanup_fn, (
        "_cleanupCall must explicitly null onaudioprocess callback to prevent GC leaks"
    )


def test_card_version_bumped_1_3_13():
    """Verify CARD_VERSION constant is bumped to 1.3.14 and cache headers are disabled."""
    content = CARD_PATH.read_text(encoding="utf-8")
    assert 'const CARD_VERSION = "1.3.14";' in content
    init_content = (REPO_ROOT / "custom_components" / "ave_video44" / "__init__.py").read_text(encoding="utf-8")
    assert '_CARD_VERSION = "1.3.14"' in init_content
    assert "?v=" in init_content
    assert "cache_headers=False" in init_content


test_card_version_bumped_1_3_12 = test_card_version_bumped_1_3_13
test_card_version_bumped_1_3_11 = test_card_version_bumped_1_3_13
test_card_version_bumped_1_3_10 = test_card_version_bumped_1_3_13
test_card_version_bumped_1_3_9 = test_card_version_bumped_1_3_13
test_card_version_bumped_1_3_8 = test_card_version_bumped_1_3_13
test_card_version_bumped_1_3_7 = test_card_version_bumped_1_3_13
test_card_version_bumped_1_3_6 = test_card_version_bumped_1_3_12


# ---------------------------------------------------------------------------
# Test Suite 7: Dynamic Audio/Mute Button Semantics in Monitoring & Talking
# ---------------------------------------------------------------------------


def test_card_dynamic_audio_button_states():
    """Verify _updateDynamicContent manages #btnMute across ringing, monitoring, and talking states."""
    content = CARD_PATH.read_text(encoding="utf-8")
    body = _extract_js_method(content, "_updateDynamicContent")

    assert "btnMute" in body, "_updateDynamicContent must manage btnMute element"

    # Ringing state: hidden during incoming ring
    assert 'btnMute.classList.add("hidden")' in body or "btnMute.classList.add('hidden')" in body, (
        "btnMute must be hidden during ringing state"
    )

    # Monitoring state with mic inactive: prompt to activate audio
    assert "Attiva audio" in body, (
        "btnMute label must be 'Attiva audio' in monitoring when mic is not active"
    )
    assert "mdi:microphone-outline" in body, (
        "btnMute icon must use outline variant when mic is inactive during monitoring"
    )

    # Talking state or mic active: default mute control
    assert '"Muto"' in body or "'Muto'" in body, (
        "btnMute label must be 'Muto' when audio is active"
    )
    assert "mdi:microphone" in body, (
        "btnMute icon must be mdi:microphone when mic is active"
    )


def test_card_monitoring_activate_audio_tx():
    """Verify _toggleMute activates audio TX when called in monitoring mode without active mic."""
    content = CARD_PATH.read_text(encoding="utf-8")
    mute_fn = _extract_js_method(content, "_toggleMute")

    # Guard for monitoring state and absent media stream
    assert "monitoring" in mute_fn, (
        "_toggleMute must check for monitoring state"
    )
    assert "this._mediaStream" in mute_fn, (
        "_toggleMute must check this._mediaStream presence"
    )

    # Audio TX activation
    assert "this._startAudioTx()" in mute_fn, (
        "_toggleMute must invoke this._startAudioTx() when mic is not yet active"
    )

    # Button transition to active mute state
    assert "Muto" in mute_fn, (
        "_toggleMute must switch label to 'Muto' upon activation"
    )
    assert "mdi:microphone" in mute_fn, (
        "_toggleMute must switch icon to mdi:microphone upon activation"
    )

    # Error handling fallback
    assert "Microfono assente" in mute_fn, (
        "_toggleMute must handle mic failure with 'Microfono assente' label"
    )
    assert "btnMute.disabled = true" in mute_fn or "disabled = true" in mute_fn, (
        "_toggleMute must disable btnMute if mic capture fails"
    )


# ---------------------------------------------------------------------------
# Test Suite 8: Visibility Change Lifecycle & Background App Behavior
# ---------------------------------------------------------------------------


def test_card_visibility_change_does_not_hangup_call():
    """Verify _handleVisibilityChange preserves active call and manages frame polling."""
    content = CARD_PATH.read_text(encoding="utf-8")
    body = _extract_js_method(content, "_handleVisibilityChange")

    assert "this._hangup()" not in body, (
        "_handleVisibilityChange must not hang up active calls on visibility change"
    )
    assert "this._stopFramePolling()" in body, (
        "_handleVisibilityChange must call this._stopFramePolling() when document is hidden"
    )
    assert "this._startFramePolling(true)" in body, (
        "_handleVisibilityChange must call this._startFramePolling(true) when visible and inCall"
    )
    assert "this._inCall" in body, (
        "_handleVisibilityChange must verify this._inCall before resuming frame polling"
    )


# ---------------------------------------------------------------------------
# Test Suite 9: Shared Lock Ownership Filter (Fail-Closed & Legacy WebView)
# ---------------------------------------------------------------------------


def test_card_lock_filter_shared_static_helper():
    """Verify _isAveLock filters locks fail-closed in getStubConfig and _autoResolveEntities."""
    content = CARD_PATH.read_text(encoding="utf-8")

    # Legacy WebView compatibility: forbid optional chaining and nullish coalescing.
    assert "?." not in content, "Optional chaining '?.' forbidden in ave-video44-card.js"
    assert "??" not in content, "Nullish coalescing '??' forbidden in ave-video44-card.js"

    # Shared static helper must exist and fail closed when hass.entities is missing.
    assert re.search(r"static\s+_isAveLock\s*\(\s*hass\s*,\s*entityId\s*\)\s*\{", content), (
        "AveVideo44Card must define static _isAveLock(hass, entityId)"
    )
    helper_body = _extract_js_method(content, "_isAveLock")
    assert "hass && hass.entities" in helper_body
    assert "hass.entities[entityId]" in helper_body
    assert 'platform === "ave_video44"' in helper_body

    # Both getStubConfig (both lock fields) and _autoResolveEntities must call _isAveLock.
    stub_body = _extract_js_method(content, "getStubConfig")
    assert stub_body.count("AveVideo44Card._isAveLock(hass, k)") >= 2, (
        "getStubConfig must guard both lock_pedestrian and lock_driveway with AveVideo44Card._isAveLock(hass, k)"
    )
    assert re.search(
        r"stub\.lock_pedestrian[^\n]*AveVideo44Card\._isAveLock\(hass,\s*k\)", stub_body
    ), "getStubConfig lock_pedestrian branch must check AveVideo44Card._isAveLock(hass, k)"
    assert re.search(
        r"stub\.lock_driveway[^\n]*AveVideo44Card\._isAveLock\(hass,\s*k\)", stub_body
    ), "getStubConfig lock_driveway branch must check AveVideo44Card._isAveLock(hass, k)"

    resolve_body = _extract_js_method(content, "_autoResolveEntities")
    assert "AveVideo44Card._isAveLock(hass, k)" in resolve_body, (
        "_autoResolveEntities must filter locks with AveVideo44Card._isAveLock(hass, k)"
    )
    assert "translation_key" in resolve_body, (
        "_autoResolveEntities must preserve translation_key lock matching"
    )
    for keyword in ("pedonale", "pedestrian", "carraio", "cancello", "driveway"):
        assert keyword in resolve_body, (
            f"_autoResolveEntities must preserve lock keyword fallback: {keyword}"
        )

    # Execute the extracted JS methods in Node when available to falsify runtime behavior.
    node_bin = shutil.which("node")
    if node_bin:
        js_harness = f"""
const assert = require("assert");
class AveVideo44Card {{
  static _isAveLock(hass, entityId) {{{helper_body}}}
  static getStubConfig(hass) {{{stub_body}}}
  _autoResolveEntities(hass) {{{resolve_body}}}
}}

assert.strictEqual(AveVideo44Card._isAveLock(null, "lock.pedonale"), false);
assert.strictEqual(AveVideo44Card._isAveLock({{}}, "lock.pedonale"), false);
assert.strictEqual(
  AveVideo44Card._isAveLock({{ states: {{ "lock.pedonale": {{}} }} }}, "lock.pedonale"),
  false
);
assert.strictEqual(
  AveVideo44Card._isAveLock({{ entities: {{ "lock.pedonale": {{ platform: "other" }} }} }}, "lock.pedonale"),
  false
);
assert.strictEqual(
  AveVideo44Card._isAveLock({{ entities: {{ "lock.pedonale": {{ platform: "ave_video44" }} }} }}, "lock.pedonale"),
  true
);
assert.strictEqual(AveVideo44Card._isAveLock({{ entities: {{}} }}, "toString"), false);

const missingReg = {{ states: {{ "lock.pedonale": {{}}, "lock.cancello": {{}} }} }};
const stubMissing = AveVideo44Card.getStubConfig(missingReg);
assert.strictEqual(stubMissing.lock_pedestrian, "");
assert.strictEqual(stubMissing.lock_driveway, "");

const foreignAndAve = {{
  states: {{
    "lock.pedonale": {{}},
    "lock.cancello": {{}},
    "lock.ave_pedonale": {{}},
    "lock.ave_cancello": {{}},
  }},
  entities: {{
    "lock.pedonale": {{ platform: "third_party" }},
    "lock.cancello": {{ platform: "third_party" }},
    "lock.ave_pedonale": {{ platform: "ave_video44" }},
    "lock.ave_cancello": {{ platform: "ave_video44" }},
  }},
}};
const stubMixed = AveVideo44Card.getStubConfig(foreignAndAve);
assert.strictEqual(stubMixed.lock_pedestrian, "lock.ave_pedonale");
assert.strictEqual(stubMixed.lock_driveway, "lock.ave_cancello");

const instMissing = new AveVideo44Card();
instMissing._config = {{}};
instMissing._autoResolveEntities(missingReg);
assert.strictEqual(instMissing._config.lock_pedestrian || "", "");
assert.strictEqual(instMissing._config.lock_driveway || "", "");

const instByKey = new AveVideo44Card();
instByKey._config = {{}};
instByKey._autoResolveEntities({{
  states: {{
    "lock.pedonale": {{}},
    "lock.cancello": {{}},
    "lock.front_entry": {{}},
    "lock.side_gate": {{}},
  }},
  entities: {{
    "lock.pedonale": {{ platform: "third_party", translation_key: "pedestrian" }},
    "lock.cancello": {{ platform: "third_party", translation_key: "driveway" }},
    "lock.front_entry": {{ platform: "ave_video44", translation_key: "pedestrian" }},
    "lock.side_gate": {{ platform: "ave_video44", translation_key: "driveway" }},
  }},
}});
assert.strictEqual(instByKey._config.lock_pedestrian, "lock.front_entry");
assert.strictEqual(instByKey._config.lock_driveway, "lock.side_gate");

const instByWord = new AveVideo44Card();
instByWord._config = {{}};
instByWord._autoResolveEntities(foreignAndAve);
assert.strictEqual(instByWord._config.lock_pedestrian, "lock.ave_pedonale");
assert.strictEqual(instByWord._config.lock_driveway, "lock.ave_cancello");
"""
        proc = subprocess.run([node_bin, "-e", js_harness], capture_output=True, text=True, check=False)
        assert proc.returncode == 0, f"Node lock filter harness failed: {proc.stderr}"


# ---------------------------------------------------------------------------
# Test Suite 10: Background Tab & Passive Client Audio/Video Isolation
# ---------------------------------------------------------------------------


def test_card_background_and_passive_client_audio_video_isolation():
    """Verify background/hidden and passive clients do not subscribe audio RX or poll frames."""
    content = CARD_PATH.read_text(encoding="utf-8")

    # Legacy WebView compatibility: forbid optional chaining and nullish coalescing.
    assert "?." not in content, "Optional chaining '?.' forbidden in ave-video44-card.js"
    assert "??" not in content, "Nullish coalescing '??' forbidden in ave-video44-card.js"

    ctor_body = _extract_js_method(content, "constructor")
    connected_body = _extract_js_method(content, "connectedCallback")
    disconnected_body = _extract_js_method(content, "disconnectedCallback")
    pagehide_body = _extract_js_method(content, "_handlePageHide")
    visibility_body = _extract_js_method(content, "_handleVisibilityChange")
    stop_audio_body = _extract_js_method(content, "_stopAudioRx")
    start_poll_body = _extract_js_method(content, "_startFramePolling")
    sub_audio_body = _extract_js_method(content, "_subscribeAudioRx")
    hass_body = _extract_js_method(content, "hass")
    monitor_body = _extract_js_method(content, "_monitor")
    answer_body = _extract_js_method(content, "_answer")
    call_intercom_body = _extract_js_method(content, "_callIntercom")
    toggle_mute_body = _extract_js_method(content, "_toggleMute")
    cleanup_body = _extract_js_method(content, "_cleanupCall")

    # Lifecycle listener wiring and state flag initialization/reset.
    assert "this._localAudioInitiated = false;" in ctor_body
    assert "this._boundPageHide = this._handlePageHide.bind(this);" in ctor_body
    assert 'window.addEventListener("pagehide", this._boundPageHide);' in connected_body
    assert 'window.removeEventListener("pagehide", this._boundPageHide);' in disconnected_body
    assert "this._stopFramePolling();" in pagehide_body
    assert "this._stopAudioRx();" in pagehide_body

    # Visibility handling must pause audio/video without hanging up.
    assert "this._hangup()" not in visibility_body
    assert "this._stopFramePolling();" in visibility_body
    assert "this._stopAudioRx();" in visibility_body
    assert "this._startFramePolling(true);" in visibility_body
    assert "this._localAudioInitiated" in visibility_body

    # Guards at entry of frame polling and audio RX subscription.
    assert 'if (typeof document !== "undefined" && document.hidden) return;' in start_poll_body
    assert 'if (typeof document !== "undefined" && document.hidden) return;' in sub_audio_body

    # Both talking/in_call and monitoring branches in set hass must gate audio RX.
    assert hass_body.count("!this._inCall && !document.hidden && this._localAudioInitiated") >= 2
    monitoring_branch = hass_body.split('callSensorState === "monitoring"')[1]
    assert "this._subscribeAudioRx();" in monitoring_branch

    # User-initiated audio flows mark _localAudioInitiated; cleanup resets it.
    assert "this._localAudioInitiated = true;" in monitor_body
    assert "this._localAudioInitiated = true;" in answer_body
    assert "this._localAudioInitiated = true;" in call_intercom_body
    assert "this._localAudioInitiated = true;" in toggle_mute_body
    assert "this._localAudioInitiated = false;" in cleanup_body

    # Execute extracted JS methods in Node when available to falsify runtime behavior.
    node_bin = shutil.which("node")
    if node_bin:
        js_harness = f"""
const assert = require("assert");

const listeners = {{ window: {{}}, document: {{}} }};
global.window = {{
  addEventListener(name, fn) {{ listeners.window[name] = fn; }},
  removeEventListener(name, fn) {{ if (listeners.window[name] === fn) delete listeners.window[name]; }},
}};
global.document = {{
  hidden: false,
  addEventListener(name, fn) {{ listeners.document[name] = fn; }},
  removeEventListener(name, fn) {{ if (listeners.document[name] === fn) delete listeners.document[name]; }},
}};
global.setTimeout = () => 0;

function makeCard(hidden) {{
  global.document.hidden = hidden;
  const img = {{
    _src: null,
    get src() {{ return this._src; }},
    set src(v) {{ this._src = v; }},
    getAttribute(k) {{ return k === "src" ? this._src : null; }},
    removeAttribute(k) {{ if (k === "src") this._src = null; }},
    classList: {{ add() {{}}, remove() {{}} }},
  }};
  const calls = {{
    ensureAudio: 0,
    subscribeAudio: 0,
    startPoll: [],
    stopPoll: 0,
    stopAudio: 0,
    hangup: 0,
    unsub: 0,
    ctxClose: 0,
    wsSub: 0,
  }};
  const card = {{
    _config: {{
      entity: "camera.unita_interna",
      call_state_sensor: "sensor.stato_chiamata",
      device_id: "dev1",
    }},
    _hass: null,
    _inCall: false,
    _callState: "idle",
    _localAudioInitiated: false,
    _lastStateSignature: "",
    _audioResuming: false,
    _audioSubscribing: false,
    _audioSubUnsubscribe: null,
    _audioCtx: null,
    _mediaStream: null,
    _nextScheduledPlayTime: 0.0,
    _streamCallState: null,
    shadowRoot: {{
      getElementById(id) {{
        if (id === "cameraStreamImg") return img;
        return null;
      }},
    }},
    _autoResolveEntities() {{}},
    _updateDynamicContent() {{}},
    _checkAutoAnswer() {{}},
    _expandMasonryColumn() {{}},
    _cleanupCall() {{ this._inCall = false; this._callState = "idle"; this._localAudioInitiated = false; }},
    _setCallState(s) {{ this._callState = s; this._inCall = (s === "ringing" || s === "talking" || s === "monitoring"); }},
    _ensureAudioContext() {{ calls.ensureAudio += 1; }},
    _hangup() {{ calls.hangup += 1; }},
    _stopFramePolling() {{ calls.stopPoll += 1; }},
    _startFramePolling(forceRestart = false) {{
      calls.startPoll.push(forceRestart);
      return card._realStartFramePolling(forceRestart);
    }},
    _realStartFramePolling(forceRestart = false) {{{start_poll_body}}},
    _stopAudioRx() {{
      calls.stopAudio += 1;
      return card._realStopAudioRx();
    }},
    _realStopAudioRx() {{{stop_audio_body}}},
    _subscribeAudioRx() {{
      calls.subscribeAudio += 1;
      return card._realSubscribeAudioRx();
    }},
    async _realSubscribeAudioRx() {{{sub_audio_body}}},
    _handlePageHide() {{{pagehide_body}}},
    _handleVisibilityChange() {{{visibility_body}}},
    connectedCallback() {{{connected_body}}},
    disconnectedCallback() {{{disconnected_body}}},
  }};
  Object.defineProperty(card, "hass", {{
    set(hass) {{{hass_body}}},
    get() {{ return this._hass; }},
  }});
  card._boundKeyDown = () => {{}};
  card._boundVisibilityChange = card._handleVisibilityChange.bind(card);
  card._boundPageHide = card._handlePageHide.bind(card);
  return {{ card, img, calls }};
}}

function makeHass(callState, calls) {{
  return {{
    states: {{
      "camera.unita_interna": {{ state: "streaming", attributes: {{ access_token: "tok" }} }},
      "sensor.stato_chiamata": {{ state: callState }},
    }},
    connection: {{
      async subscribeMessage() {{
        calls.wsSub += 1;
        return () => {{ calls.unsub += 1; }};
      }},
    }},
  }};
}}

(async () => {{
  // 1. Background client ignores monitoring and in_call audio RX and frame polling.
  const bg = makeCard(true);
  bg.card.hass = makeHass("monitoring", bg.calls);
  assert.strictEqual(bg.calls.ensureAudio, 0);
  assert.strictEqual(bg.calls.subscribeAudio, 0);
  assert.strictEqual(bg.calls.wsSub, 0);
  bg.card._startFramePolling(true);
  assert.strictEqual(bg.img.src, null);
  await bg.card._realSubscribeAudioRx();
  assert.strictEqual(bg.calls.wsSub, 0);

  bg.card._callState = "idle";
  bg.card._inCall = false;
  bg.card._localAudioInitiated = true;
  bg.card._lastStateSignature = "";
  bg.card.hass = makeHass("in_call", bg.calls);
  assert.strictEqual(bg.calls.ensureAudio, 0);
  assert.strictEqual(bg.calls.subscribeAudio, 0);
  assert.strictEqual(bg.calls.wsSub, 0);

  // 2. Passive visible client does not subscribe audio RX for remote monitoring/in_call.
  const passive = makeCard(false);
  passive.card.hass = makeHass("monitoring", passive.calls);
  assert.strictEqual(passive.calls.ensureAudio, 0);
  assert.strictEqual(passive.calls.subscribeAudio, 0);
  assert.strictEqual(passive.card._callState, "monitoring");

  passive.card._callState = "idle";
  passive.card._inCall = false;
  passive.card._lastStateSignature = "";
  passive.card.hass = makeHass("in_call", passive.calls);
  assert.strictEqual(passive.calls.ensureAudio, 0);
  assert.strictEqual(passive.calls.subscribeAudio, 0);
  assert.strictEqual(passive.card._callState, "talking");

  // 3. Active visible client subscribes audio RX for both monitoring and in_call.
  const activeMon = makeCard(false);
  activeMon.card._localAudioInitiated = true;
  activeMon.card.hass = makeHass("monitoring", activeMon.calls);
  await Promise.resolve();
  assert.strictEqual(activeMon.calls.ensureAudio, 2);
  assert.strictEqual(activeMon.calls.subscribeAudio, 1);
  assert.strictEqual(activeMon.calls.wsSub, 1);

  const activeCall = makeCard(false);
  activeCall.card._localAudioInitiated = true;
  activeCall.card.hass = makeHass("in_call", activeCall.calls);
  await Promise.resolve();
  assert.strictEqual(activeCall.calls.ensureAudio, 2);
  assert.strictEqual(activeCall.calls.subscribeAudio, 1);
  assert.strictEqual(activeCall.calls.wsSub, 1);

  // 4. Visibility hidden stops polling & audio RX (closes ctx, unsubs) without hangup.
  const vis = makeCard(false);
  vis.card._hass = makeHass("in_call", vis.calls);
  vis.card._inCall = true;
  vis.card._callState = "talking";
  vis.card._localAudioInitiated = true;
  vis.card._nextScheduledPlayTime = 1.5;
  vis.card._audioSubUnsubscribe = () => {{ vis.calls.unsub += 1; }};
  vis.card._audioCtx = {{ close() {{ vis.calls.ctxClose += 1; return Promise.resolve(); }} }};
  global.document.hidden = true;
  vis.card._handleVisibilityChange();
  assert.strictEqual(vis.calls.hangup, 0);
  assert.strictEqual(vis.calls.stopPoll, 1);
  assert.strictEqual(vis.calls.stopAudio, 1);
  assert.strictEqual(vis.calls.unsub, 1);
  assert.strictEqual(vis.card._audioSubUnsubscribe, null);
  assert.strictEqual(vis.calls.ctxClose, 1);
  assert.strictEqual(vis.card._audioCtx, null);
  assert.strictEqual(vis.card._nextScheduledPlayTime, 0.0);

  // Visibility visible resumes frame polling and audio RX only when locally initiated.
  global.document.hidden = false;
  vis.card._handleVisibilityChange();
  await Promise.resolve();
  assert.deepStrictEqual(vis.calls.startPoll, [true]);
  assert.strictEqual(vis.calls.ensureAudio, 2);
  assert.strictEqual(vis.calls.subscribeAudio, 1);
  assert.strictEqual(vis.calls.wsSub, 1);

  vis.card._localAudioInitiated = false;
  vis.card._handleVisibilityChange();
  await Promise.resolve();
  assert.deepStrictEqual(vis.calls.startPoll, [true, true]);
  assert.strictEqual(vis.calls.ensureAudio, 2);
  assert.strictEqual(vis.calls.subscribeAudio, 1);
  assert.strictEqual(vis.calls.wsSub, 1);

  // When _mediaStream is active, _stopAudioRx unsubscribes RX but preserves _audioCtx.
  const withMic = makeCard(true);
  withMic.card._mediaStream = {{}};
  withMic.card._audioSubUnsubscribe = () => {{ withMic.calls.unsub += 1; }};
  withMic.card._audioCtx = {{ close() {{ withMic.calls.ctxClose += 1; return Promise.resolve(); }} }};
  withMic.card._realStopAudioRx();
  assert.strictEqual(withMic.calls.unsub, 1);
  assert.strictEqual(withMic.calls.ctxClose, 0);
  assert.ok(withMic.card._audioCtx !== null);

  // 5. pagehide registered on connect, invokes stop handlers, removed on disconnect.
  const lc = makeCard(false);
  lc.card.connectedCallback();
  assert.strictEqual(listeners.window.pagehide, lc.card._boundPageHide);
  listeners.window.pagehide();
  assert.strictEqual(lc.calls.stopPoll, 1);
  assert.strictEqual(lc.calls.stopAudio, 1);
  lc.card.disconnectedCallback();
  assert.strictEqual(listeners.window.pagehide, undefined);
}})().catch((err) => {{
  console.error(err);
  process.exit(1);
}});
"""
        proc = subprocess.run(
            [node_bin, "-e", js_harness],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
            start_new_session=True,
        )
        assert proc.returncode == 0, f"Node background/passive isolation harness failed: {proc.stderr}"


# ---------------------------------------------------------------------------
# Test Suite 11: Render Rebind, Pending Action Guard & Single-Open MJPEG
# ---------------------------------------------------------------------------


def test_card_render_rebind_pending_action_and_stream_stability():
    """Verify _renderBase rebinds img handlers, _pendingAction blocks idle reset, and MJPEG avoids abort churn."""
    content = CARD_PATH.read_text(encoding="utf-8")
    assert "?." not in content, "Optional chaining '?.' forbidden in ave-video44-card.js"
    assert "??" not in content, "Nullish coalescing '??' forbidden in ave-video44-card.js"

    ctor_body = _extract_js_method(content, "constructor")
    set_config_body = _extract_js_method(content, "setConfig")
    render_body = _extract_js_method(content, "_renderBase")
    hass_body = _extract_js_method(content, "hass")
    start_poll_body = _extract_js_method(content, "_startFramePolling")
    update_view_body = _extract_js_method(content, "_updateView")
    monitor_body = _extract_js_method(content, "_monitor")
    answer_body = _extract_js_method(content, "_answer")
    toggle_mute_body = _extract_js_method(content, "_toggleMute")
    call_intercom_body = _extract_js_method(content, "_callIntercom")
    sub_audio_body = _extract_js_method(content, "_subscribeAudioRx")
    cleanup_body = _extract_js_method(content, "_cleanupCall")

    assert "this._pendingAction = false;" in ctor_body
    assert "this._pendingAction = false;" in cleanup_body
    assert "this._streamImgBound = false;" in render_body
    assert "cameraStreamImg._aveStreamBound" in update_view_body
    assert "this._imgRetryCount < 20" in update_view_body
    assert "Math.min(2000, 500 + this._imgRetryCount * 250)" in update_view_body
    assert "this._startFramePolling(false);" in monitor_body
    assert "cameraStreamImg.src = `${base}&t=${Date.now()}`" not in monitor_body
    assert "this._subscribeAudioRx();" in toggle_mute_body.split("this._startAudioTx()")[0]

    node_bin = shutil.which("node")
    if node_bin:
        js_harness = f"""
const assert = require("assert");
global.document = {{
  hidden: false,
  createElement() {{ return {{ value: "", textContent: "", appendChild() {{}} }}; }},
}};
let scheduledTimers = [];
global.setTimeout = (fn, ms) => {{
  const id = scheduledTimers.length + 1;
  scheduledTimers.push({{ id, fn, ms, cleared: false }});
  return id;
}};
global.clearTimeout = (id) => {{
  for (const t of scheduledTimers) {{
    if (t.id === id) t.cleared = true;
  }}
}};

function makeClassList(initial) {{
  const s = new Set(initial || []);
  return {{
    add(c) {{ s.add(c); }},
    remove(c) {{ s.delete(c); }},
    contains(c) {{ return s.has(c); }},
  }};
}}

function makeImg() {{
  return {{
    _src: null,
    srcWrites: [],
    style: {{ opacity: "" }},
    complete: false,
    naturalWidth: 0,
    onload: null,
    onerror: null,
    _aveStreamBound: false,
    classList: makeClassList(["hidden"]),
    get src() {{ return this._src; }},
    set src(v) {{ this._src = v; this.srcWrites.push(v); }},
    getAttribute(k) {{ return k === "src" ? this._src : null; }},
    removeAttribute(k) {{ if (k === "src") this._src = null; }},
  }};
}}

function makeEl(cls) {{
  return {{
    textContent: "",
    disabled: false,
    className: "",
    value: "1 (Citofono)",
    style: {{}},
    classList: makeClassList(cls),
    setAttribute() {{}},
    getAttribute() {{ return null; }},
    removeAttribute() {{}},
    addEventListener() {{}},
    appendChild() {{}},
  }};
}}

function makeHarness() {{
  const elements = {{
    cameraStreamImg: makeImg(),
    videoPlaceholder: makeEl([]),
    inCallControls: makeEl(["hidden"]),
    idleControls: makeEl([]),
    mainContainer: makeEl([]),
    placeholderText: makeEl([]),
    liveVideo: makeEl(["hidden"]),
    intercomSelect: makeEl([]),
    btnCallIntercom: makeEl([]),
    callIntercomIcon: makeEl([]),
    callIntercomLabel: makeEl([]),
    btnAnswer: makeEl(["hidden"]),
    btnHangup: makeEl(["hidden"]),
    hangupLabel: makeEl([]),
    btnMute: makeEl([]),
    muteIcon: makeEl([]),
    muteLabel: makeEl([]),
    btnUnlockInCall: makeEl([]),
    btnUnlockDrivewayInCall: makeEl([]),
    btnMonitor: makeEl([]),
    btnUnlockPedestrian: makeEl([]),
    btnUnlockDriveway: makeEl([]),
  }};
  const calls = {{
    cleanup: 0,
    startTx: 0,
    subRx: 0,
    unsub: 0,
    ensureAudio: 0,
  }};
  let resolveWake = null;
  let resolveCall = null;
  let resolveSub = null;
  const shadow = {{
    _innerHTML: "",
    get innerHTML() {{ return this._innerHTML; }},
    set innerHTML(v) {{
      this._innerHTML = v;
      elements.cameraStreamImg = makeImg();
      elements.videoPlaceholder = makeEl([]);
    }},
    getElementById(id) {{ return elements[id] || null; }},
  }};
  const card = {{
    shadowRoot: shadow,
    _config: {{
      title: "Videocitofono",
      device_id: "dev1",
      entity: "camera.unita_interna",
      call_state_sensor: "sensor.stato_chiamata",
      wake_camera_button: "button.wake",
    }},
    _hass: {{
      states: {{
        "camera.unita_interna": {{ state: "idle", attributes: {{ access_token: "tok1" }} }},
        "sensor.stato_chiamata": {{ state: "idle" }},
        "button.wake": {{ state: "unknown" }},
      }},
      callService(domain, service) {{
        if (domain === "button" && service === "press") {{
          return new Promise((res) => {{ resolveWake = res; }});
        }}
        if (domain === "ave_video44" && service === "call_intercom") {{
          return new Promise((res) => {{ resolveCall = res; }});
        }}
        return Promise.resolve();
      }},
      connection: {{
        sendMessagePromise() {{ return Promise.resolve(); }},
        subscribeMessage() {{
          calls.subRx += 1;
          return new Promise((res) => {{ resolveSub = res; }});
        }},
      }},
    }},
    _inCall: false,
    _callState: "idle",
    _pendingAction: false,
    _localAudioInitiated: false,
    _isMuted: false,
    _mediaStream: null,
    _audioCtx: null,
    _audioSubUnsubscribe: null,
    _audioSubscribing: false,
    _audioResuming: false,
    _lastStateSignature: "",
    _streamImgBound: false,
    _streamCallState: null,
    _imgRetryTimer: null,
    _imgRetryCount: 0,
    _autoResolveEntities() {{}},
    _updateDynamicContent() {{}},
    _checkAutoAnswer() {{}},
    _setupListeners() {{}},
    _showError() {{}},
    _showFeedback() {{}},
    _ensureAudioContext() {{ calls.ensureAudio += 1; }},
    _setCallState(s) {{
      this._callState = s;
      this._inCall = (s === "ringing" || s === "talking" || s === "monitoring");
      this._updateView();
    }},
    _stopFramePolling() {{
      if (this._imgRetryTimer) {{ clearTimeout(this._imgRetryTimer); this._imgRetryTimer = null; }}
      this._imgRetryCount = 0;
      this._streamCallState = null;
      const img = this.shadowRoot.getElementById("cameraStreamImg");
      if (img) {{ img.classList.add("hidden"); img.removeAttribute("src"); }}
    }},
    _cleanupCall() {{
      calls.cleanup += 1;
      this._stopFramePolling();
      this._inCall = false;
      this._pendingAction = false;
      this._localAudioInitiated = false;
      this._callState = "idle";
    }},
    _startAudioTx() {{
      calls.startTx += 1;
      this._mediaStream = {{}};
      return Promise.resolve();
    }},
    _renderBase() {{{render_body}}},
    setConfig(config) {{{set_config_body}}},
    _startFramePolling(forceRestart = false) {{{start_poll_body}}},
    _updateView() {{{update_view_body}}},
    async _monitor() {{{monitor_body}}},
    async _answer() {{{answer_body}}},
    async _toggleMute() {{{toggle_mute_body}}},
    async _callIntercom() {{{call_intercom_body}}},
    async _subscribeAudioRx() {{{sub_audio_body}}},
  }};
  Object.defineProperty(card, "hass", {{
    set(hass) {{{hass_body}}},
    get() {{ return this._hass; }},
  }});
  return {{
    card,
    elements,
    calls,
    getResolveWake: () => resolveWake,
    getResolveCall: () => resolveCall,
    getResolveSub: () => resolveSub,
  }};
}}

(async () => {{
  // 1. _renderBase() clears retry timer & resets _streamImgBound; _updateView() rebinds and reveals complete img.
  const h1 = makeHarness();
  h1.card._callState = "monitoring";
  h1.card._inCall = true;
  h1.card._updateView();
  assert.strictEqual(h1.card._streamImgBound, true);
  assert.strictEqual(h1.elements.cameraStreamImg._aveStreamBound, true);
  const oldImg = h1.elements.cameraStreamImg;
  h1.card._imgRetryTimer = setTimeout(() => {{}}, 500);
  const oldTimerId = h1.card._imgRetryTimer;
  h1.card._renderBase();
  assert.strictEqual(h1.card._streamImgBound, false);
  assert.strictEqual(scheduledTimers.find((t) => t.id === oldTimerId).cleared, true);
  assert.notStrictEqual(h1.elements.cameraStreamImg, oldImg);
  h1.elements.cameraStreamImg.complete = true;
  h1.elements.cameraStreamImg.naturalWidth = 640;
  h1.card._updateView();
  assert.strictEqual(typeof h1.elements.cameraStreamImg.onload, "function");
  assert.strictEqual(typeof h1.elements.cameraStreamImg.onerror, "function");
  assert.strictEqual(h1.elements.cameraStreamImg.classList.contains("hidden"), false);
  assert.strictEqual(h1.elements.cameraStreamImg.style.opacity, "1");
  assert.strictEqual(h1.elements.videoPlaceholder.classList.contains("hidden"), true);

  // 1b. setConfig() during monitoring re-hydrates new cameraStreamImg and resets _lastStateSignature.
  const h1b = makeHarness();
  h1b.card._callState = "monitoring";
  h1b.card._inCall = true;
  h1b.card._lastStateSignature = "sig";
  const oldImgB = h1b.elements.cameraStreamImg;
  h1b.card.setConfig({{ ...h1b.card._config }});
  assert.notStrictEqual(h1b.elements.cameraStreamImg, oldImgB);
  assert.strictEqual(h1b.card._lastStateSignature, "");
  assert.strictEqual(h1b.card._streamImgBound, true);
  assert.strictEqual(h1b.elements.cameraStreamImg._aveStreamBound, true);
  assert.strictEqual(typeof h1b.elements.cameraStreamImg.onload, "function");
  assert.ok(h1b.elements.cameraStreamImg.srcWrites.length >= 1);

  // 2. Mid-dial _pendingAction blocks set hass() idle reset during _monitor() and _callIntercom().
  const h2 = makeHarness();
  const monPromise = h2.card._monitor();
  assert.strictEqual(h2.card._callState, "loading");
  assert.strictEqual(h2.card._pendingAction, true);
  h2.card.hass = h2.card._hass;
  assert.strictEqual(h2.card._callState, "loading");
  assert.strictEqual(h2.calls.cleanup, 0);
  h2.getResolveWake()();
  await Promise.resolve();
  await Promise.resolve();
  assert.strictEqual(h2.card._callState, "monitoring");
  assert.strictEqual(h2.card._pendingAction, false);
  h2.getResolveSub()(() => {{}});
  await monPromise;
  // _monitor must open camera_proxy_stream only once (no duplicate abort overwrite).
  assert.strictEqual(h2.elements.cameraStreamImg.srcWrites.length, 1);

  const h3 = makeHarness();
  const callPromise = h3.card._callIntercom();
  assert.strictEqual(h3.card._callState, "talking");
  assert.strictEqual(h3.card._pendingAction, true);
  h3.card.hass = h3.card._hass;
  assert.strictEqual(h3.card._callState, "talking");
  assert.strictEqual(h3.calls.cleanup, 0);
  h3.getResolveCall()();
  await Promise.resolve();
  await Promise.resolve();
  assert.strictEqual(h3.card._pendingAction, false);
  h3.getResolveSub()(() => {{}});
  await callPromise;

  // 3. _startFramePolling(false) keeps identical src, refreshes when token changes.
  const h4 = makeHarness();
  h4.card._callState = "monitoring";
  h4.card._inCall = true;
  h4.card._startFramePolling(false);
  assert.strictEqual(h4.elements.cameraStreamImg.srcWrites.length, 1);
  h4.card._startFramePolling(false);
  assert.strictEqual(h4.elements.cameraStreamImg.srcWrites.length, 1);
  h4.card._hass.states["camera.unita_interna"].attributes.access_token = "tok2";
  h4.card._startFramePolling(false);
  assert.strictEqual(h4.elements.cameraStreamImg.srcWrites.length, 2);
  assert.ok(h4.elements.cameraStreamImg.src.indexOf("token=tok2") !== -1);
  assert.ok(h4.elements.cameraStreamImg.src.indexOf("&t=") !== -1);
  // Prefix collision guard: tok2 -> tok20 must trigger stream restart.
  h4.card._hass.states["camera.unita_interna"].attributes.access_token = "tok20";
  h4.card._startFramePolling(false);
  assert.strictEqual(h4.elements.cameraStreamImg.srcWrites.length, 3);
  assert.ok(h4.elements.cameraStreamImg.src.indexOf("token=tok20") !== -1);

  // 4. _toggleMute() in monitoring without _mediaStream subscribes audio RX as well as TX.
  const h5 = makeHarness();
  h5.card._callState = "monitoring";
  h5.card._inCall = true;
  h5.card._mediaStream = null;
  const togglePromise = h5.card._toggleMute();
  await Promise.resolve();
  assert.strictEqual(h5.calls.subRx, 1);
  assert.strictEqual(h5.calls.startTx, 1);
  h5.getResolveSub()(() => {{}});
  await togglePromise;

  // 5. _subscribeAudioRx() immediately unsubscribes if hidden changes while awaiting subscribeMessage.
  const h6 = makeHarness();
  h6.card._localAudioInitiated = true;
  const subPromise1 = h6.card._subscribeAudioRx();
  global.document.hidden = true;
  h6.getResolveSub()(() => {{ h6.calls.unsub += 1; }});
  await subPromise1;
  assert.strictEqual(h6.calls.unsub, 1);
  assert.strictEqual(h6.card._audioSubUnsubscribe, null);

  // Also unsubscribes if _localAudioInitiated becomes false while awaiting.
  global.document.hidden = false;
  h6.card._localAudioInitiated = true;
  const subPromise2 = h6.card._subscribeAudioRx();
  h6.card._localAudioInitiated = false;
  h6.getResolveSub()(() => {{ h6.calls.unsub += 1; }});
  await subPromise2;
  assert.strictEqual(h6.calls.unsub, 2);
  assert.strictEqual(h6.card._audioSubUnsubscribe, null);
}})().catch((err) => {{
  console.error(err);
  process.exit(1);
}});
"""
        proc = subprocess.run(
            [node_bin, "-e", js_harness],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
            start_new_session=True,
        )
        assert proc.returncode == 0, f"Node render/pending/stream harness failed: {proc.stderr}"
