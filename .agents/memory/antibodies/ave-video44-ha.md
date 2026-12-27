# Crash Antibodies — Ave-video44-HA (SIP/WebRTC Intercom & Lovelace Card)

## [AB-AVE-001] WebAudio Autoplay Resume & Dynamic RX Jitter Buffer
- **Target Files**: `custom_components/ave_video44/**/*.js`, `custom_components/ave_video44/**/*.py`, `www/**/*.js`
- **Root Cause**: I browser mobile/WebView bloccano `AudioContext` in stato `suspended` se non ripreso dentro un gesto utente, e gli stall dell'event loop di Home Assistant (es. `lidarr` che blocca il MainThread per 2.4s) accumulano ~120 pacchetti UDP nel socket del kernel causando un ritardo di 1.5s o sovrapposizioni audio se non limitati.
- **Invariant**: Invocare sempre `await audioCtx.resume()` sul gesto di risposta/apertura chiamata, limitare i burst post-stall in `_process_inbound_audio_socket` (`> 10` frame in un ciclo -> ultimi `4` frame, aggiornando comunque `roc/seq` SRTP) e mantenere in `_playIncomingPcm16` `leadTime = 0.040` e `maxDrift = 0.250` con scarto dei frame oltre `maxDrift` quando `AudioContext` è `running`.
- **onFailure Mandate**: Chiudere e rilasciare `MediaStreamTrack` e `AudioContext` nel blocco `finally` a fine chiamata.
- **Forbidden Regex**: `new\s+AudioContext\(\)\s*;\s*//\s*no\s+resume`

## [AB-AVE-002] Lovelace `ll-rebuild` Storm Prevention & Cache-Busting
- **Target Files**: `custom_components/ave_video44/**/*.js`, `www/**/*.js`
- **Root Cause**: Emettere `ll-rebuild` o ricreare il DOM WebRTC ad ogni aggiornamento di `hass` (`set hass(obj)`) distrugge lo stream video attivo e congela la UI di Home Assistant.
- **Invariant**: Il setter `set hass(value)` deve aggiornare il DOM solo se cambiano gli stati delle entità monitorate dal citofono, mai durante lo streaming attivo.
- **onFailure Mandate**: Conservare il riferimento al player video attivo durante gli aggiornamenti di stato non correlati.
- **Forbidden Regex**: `set\s+hass\s*\([^)]*\)\s*\{\s*this\.render\(\)`

## [AB-AVE-003] WebSocket RTSP Redaction, SIP TCP/UDP Bounds & Pre-Commit Test Gate
- **Target Files**: `custom_components/ave_video44/websocket_api.py`, `custom_components/ave_video44/core/sip_session.py`, `custom_components/ave_video44/core/protocol.py`
- **Root Cause**: Risposte WebSocket `action=monitor` con credenziali RTSP in chiaro, letture SIP TCP senza tetto su header/`Content-Length`, e socket UDP RTP in chiaro (`RTP/AVP`) che accettano pacchetti da IP arbitrari sulla LAN espongono l'impianto domestico a leak di credenziali, OOM e hijacking audio.
- **Invariant**: Mascherare sempre le credenziali in `rtsp_url` prima dell'invio via WebSocket, imporre `MAX_SIP_HEADER_BYTES`/`MAX_SIP_CONTENT_LENGTH` in `_read_sip_msg`, filtrare gli IP sorgente UDP con `_is_trusted_udp_source` solo su flussi `RTP/AVP` non cifrati (e `AveSipSession` LAN), ed eseguire sempre l'intera suite `pytest` prima di ogni `git commit` / `git push`.
- **onFailure Mandate**: Scartare i frame UDP `RTP/AVP` da IP non autorizzati e svuotare `_rx_buf` sollevando `ValueError` su messaggi SIP fuori limite.
- **Forbidden Regex**: `send_result\([^)]*"rtsp_url"\s*:\s*rtsp_url\s*\)`

## [AB-AVE-005] Cloud SRTP (`RTP/SAVP`) Relay IP Asymmetry & Symmetric RTP (RFC 4961)
- **Target Files**: `custom_components/ave_video44/core/sip_session.py`
- **Root Cause**: In GVS Cloud (`eu.open-sips.gvs-icloud.com`), il `200 OK` SDP spesso riporta in `c=IN IP4` l'IP privato del monitor interno o un IP di signaling diverso dagli IP pubblici dei relay `rtpproxy` da cui arrivano i pacchetti UDP audio/video SRTP. Filtrare `_video_sock` o `RTP/SAVP` su `_audio_sock` tramite `addr[0] == self._remote_ip` scarta il 100% del video e impedisce il Symmetric RTP learning dell'audio.
- **Invariant**: Per i flussi `RTP/SAVP` (SRTP), l'autenticazione del mittente DEVE avvenire crittograficamente tramite HMAC-SHA1 (`_decrypt_srtp_packet` con `hmac.compare_digest` per l'audio e demuxer SRTP FFmpeg per il video) PRIMA di aggiornare `(self._remote_ip, self._remote_audio_port)` via Symmetric RTP, senza pre-filtrare l'IP sorgente UDP rispetto al `c=IN IP4` dell'SDP iniziale. Inoltre, i retry `INVITE` dopo `603 Decline` devono gestire eventuali challenge `401/407` sul nuovo `CSeq`.
- **onFailure Mandate**: Scartare qualsiasi pacchetto `RTP/SAVP` il cui tag HMAC-SHA1 fallisca la verifica prima di toccare `self._remote_ip` o `self._remote_audio_port`.
- **Forbidden Regex**: `while\s+self\._video_sock:\s*\n\s*pkt,\s*addr\s*=\s*self\._video_sock\.recvfrom\(65535\)\s*\n\s*if\s+not\s+self\._is_trusted_udp_source`

## [AB-AVE-004] CI `requirements_test.txt` Parity & `conftest.py` Voluptuous Stub Drift
- **Target Files**: `requirements_test.txt`, `pyproject.toml`, `tests/conftest.py`, `tests/test_repo_governance.py`
- **Root Cause**: L'uso di flag ad-hoc `uv run --with <pkg>` (o pacchetti già presenti in `.venv`) nasconde localmente l'assenza di dipendenze terze parti in `requirements_test.txt`, causando il fallimento della GitHub Action `Validate` (`pip install -r requirements_test.txt`) o l'attivazione di stub incompleti in `tests/conftest.py` (es. `vol.All` / `vol.Length`).
- **Invariant**: Ogni libreria terza parte importata in `custom_components/` o `tests/` deve essere dichiarata sia in `requirements_test.txt` sia in `pyproject.toml`, verificata via AST in `test_ci_requirements_test_parity_with_imports()`, e i test pre-commit devono girare con `uv run --isolated --no-project --with-requirements requirements_test.txt pytest`.
- **onFailure Mandate**: Bloccare il commit se `test_ci_requirements_test_parity_with_imports` o `test_conftest_voluptuous_fallback_stub_contract` falliscono.
- **Forbidden Regex**: `vol_mod\.Schema\s*=\s*lambda`

## [AB-AVE-006] Empty `device_id` WebSocket Audio Routing & `"in_call"` State Preservation Across Renewals
- **Target Files**: `custom_components/ave_video44/websocket_api.py`, `custom_components/ave_video44/coordinator.py`, `custom_components/ave_video44/frontend/ave-video44-card.js`
- **Root Cause**: Nella Lovelace card `device_id` è vuoto (`""`) di default; se `get_active_sip_session` e `ws_audio_subscribe`/`ws_audio_tx` controllano solo `if dev_str:`, ignorano `coordinator.cloud_sip_sessions` e instradano sia i callback audio RX sia i frame microfono TX sulla sessione dummy LAN `coordinator.sip_session` (causando assenza totale di audio RX/TX su Web PC e Mobile pur con video RTSP/MJPEG funzionante). Inoltre, forzare `self.call_state = "monitoring"` in `async_wake_camera` / `async_commit_session` o deviare `_callIntercom()` su `_monitor()` degrada le chiamate vocali attive a monitoraggio passivo senza microfono.
- **Invariant**: Risolvere sempre `device_id` vuoto tramite `coordinator.resolve_target_device_id(device_id)` (e auto-risolvere `attributes.device_id` in `_autoResolveEntities`), registrare i callback audio RX a livello di coordinator (`_audio_rx_callbacks`) propagando i listener a `existing`, nuove sessioni e rinnovi (`async_commit_session`), preservare `self.call_state == "in_call"` durante `async_wake_camera`/`async_commit_session`, e avviare sempre `_subscribeAudioRx()` + `_startAudioTx()` in `_callIntercom()`.
- **onFailure Mandate**: Rimuovere il callback da `coordinator._audio_rx_callbacks` e da tutte le sessioni SIP in `_unsubscribe()` e fare fallback a modalità listen-only se `getUserMedia` fallisce.
- **Forbidden Regex**: `if\s+cleanCode\s*===\s*"1"\s*\|\|\s*target\.toLowerCase\(\)\.indexOf\("citofono"\)\s*!==\s*-1\)\s*\{\s*this\._monitor\(\);\s*return;`

## [AB-AVE-007] Hybrid SRTP/Plain-RTP `488` Negotiation, TLS Cert Fail-Closed, Cloud `RTP/AVP` Relay Latch & Unlock/Relogin Guards
- **Target Files**: `custom_components/ave_video44/core/sip_session.py`, `custom_components/ave_video44/coordinator.py`
- **Root Cause**: I terminali 2-fili (es. `VI2F-PIT7WF` fw 1.4.7) rifiutano ogni offerta `RTP/SAVP` con `488 Not Acceptable Here` e accettano l'unlock solo a chiamata SIP attiva su TLS `8061`, mentre uno switch incondizionato a `RTP/AVP` o un fallback TCP `5060` su errori di certificato TLS rompe i terminali SRTP (`TS-SMART`), espone a downgrade MITM (CWE-295/757), e fa scartare l'audio `RTP/AVP` dietro relay `rtpproxy` asimmetrici. Inoltre, un controllo `deviceIntercomInfo` truthy blocca l'unlock sui dispositivi non-SIP, i socket UDP restano aperti se `open_connection` fallisce, e re-login `-4008` concorrenti invalidano i token a vicenda.
- **Invariant**: Offrire `RTP/SAVP` di default con fallback automatico a `RTP/AVP` su `488` (cache `_plain_rtp_devices` con `discard` su errore e `video_proto` anti-downgrade `"RTP/SAVP"` in `parse_200_ok_sdp`/`_generate_local_sdp`); intercettare `ssl.SSLCertVerificationError` fail-closed **prima** del fallback TCP `5060` per soli errori di raggiungibilità `(OSError, asyncio.TimeoutError)`; in `RTP/AVP` consentire first-packet Symmetric RTP learning solo da IP `is_global and not is_multicast` con latch `_audio_relay_locked` escluso loopback e fail-closed `_cloud_session_started` se `trusted` è vuoto; in `async_unlock` usare `resolve_target_device_id` + `_get_target_sip_uri`, ritornare `dict` `call_not_connected` (mai `bool`), e proteggere `finally: async_hangup_call` con `if was_idle:`; serializzare `_async_relogin(failed_token)` con `_relogin_lock` catturando `token_before` **prima** dell'`await` API.
- **onFailure Mandate**: Chiudere sempre `_video_sock`, `_rtcp_sock`, `_audio_sock`, svuotare `_rx_buf` e resettare `_audio_relay_locked`/`_cloud_session_started` in `async_stop()` anche quando `not had_opened`, e ripulire eventuali stati `"monitoring"` orfani nel `finally: if was_idle:` di `async_unlock` senza attendere `pulse_duration`.
- **Forbidden Regex**: `except\s+ssl\.SSLCertVerificationError[^:\n]*:\s*\n[^\n]{0,200}5060`
