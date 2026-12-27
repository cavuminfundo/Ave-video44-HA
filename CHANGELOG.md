# What is new in AVE Video V44 for Home Assistant

What changes with each update, in plain words. The most recent entries are at
the top. Versions are the "episode" number of the integration: update from
**HACS → AVE Video V44 → Update**.

Every release is written in both languages, English first.

---

# Novità di AVE Video V44 per Home Assistant

Cosa cambia a ogni aggiornamento, spiegato in parole semplici.
Le voci più recenti sono in alto. Le versioni indicano la "puntata"
dell'integrazione: aggiorna da **HACS → AVE Video V44 → Aggiorna**.

## [Non rilasciato]

### 🇬🇧 English
**Unlock works again on 2-wire terminals (VI2F-PIT7WF, firmware 1.4.7).** Verified at the gate on 2026-11-28 by capturing the official app's traffic and replaying its sequence.
- **Call offer is plain RTP (`core/sip_session.py`)**: the terminal answered `488 Not Acceptable Here` to every SRTP (`RTP/SAVP`) offer, so no call was set up and the unlock did nothing. The integration now offers `RTP/AVP`, which the terminal accepts, as it does for the app. The local ffmpeg video descriptor follows the answer (plain RTP when it carries no keys).
- **SIP over TLS on port 8061**, like the app, instead of unencrypted TCP 5060. AVE's server offers only the `AES256-GCM-SHA384` cipher, which is enabled explicitly; its certificate is still verified. This also closes the plaintext-SIP finding from the review.
- **Unlock only while the call is connected**: the cloud accepts the unlock command at any time, but the gate only acts on it during a call. If the call does not connect, the unlock now fails with `call_not_connected` instead of sending a command that does nothing.
- **Real `senderId`**: the account's user id from the login is stored and sent, instead of the hardcoded `34964` used when the device record had none.
- **Automatic re-login**: the AVE account allows one signed-in client, so the phone app and HA log each other out. When the session has expired (`-4008 System need to login`), the integration signs in again with the stored password and retries once; the refused request never reached the gate. Note that this logs the phone app out.
Safety fixes from an external code review. Nothing new to configure for most users.
- **Unlock can no longer fire late (`coordinator.py`)**: an unlock from idle is abandoned if the command cannot be sent within 12 seconds of the request (wake, SIP setup and REST call all count). Before, a slow or failing wake could still open the gate about a minute after the tap.
- **One command per tap (`coordinator.py`)**: the backup endpoint (`device-monitoring/unlock`) is used only when the first one gives a clear refusal. A timeout or error no longer triggers a second command, because the first may already have opened the gate. A reply with `success: false` is now a failure even when its code is 200.
- **Failures are reported**: the `ave_video44.unlock` service and the card's websocket unlock now return an error instead of silent success. `lock_id` accepts only `1` or `2`.
- **ffmpeg argument injection closed (`coordinator.py`)**: a `serverUrl` from cloud MQTT is accepted only if its `/stream…` path uses plain URL characters, and every RTSP URL is checked again before it reaches ffmpeg. Device IPs must be valid addresses. MQTT events for devices that are not on your account are ignored.
- **No more edits to Home Assistant's storage files (`__init__.py`)**: the integration no longer rewrites `.storage/lovelace_dashboards` or `.storage/lovelace.ave_video44`. Create the dashboard yourself from Settings → Dashboards; the sidebar option still hides it.
- **Options menu fixed (`config_flow.py`)**: the audio switch on the first options page no longer crashes on current Home Assistant (it tried to assign `ConfigEntry.options`).
- **Card safety (`frontend/ave-video44-card.js`)**: auto-detection picks only this integration's locks (never another brand's `lock.cancello…`), asks for confirmation before opening (`confirm_unlock: false` to turn off), and ignores repeat taps while a request is in flight.
- **Driveway lock disabled by default (`lock.py`)** for new installs; existing entities keep their state.
- **Blueprint**: removed the "Apri Cancello" notification button, which had no handler.
- **Privacy**: diagnostics now redact user IDs, SIP usernames, names, IP and MAC addresses and the phonebook; failed logins no longer log the account email.

### 🇮🇹 Italiano
**L'apertura funziona di nuovo sui posti interni a due fili (VI2F-PIT7WF, firmware 1.4.7).** Verificato al cancello il 28/11/2026 registrando il traffico dell'app ufficiale e ripetendone la sequenza.
- **Offerta di chiamata in RTP semplice (`core/sip_session.py`)**: il posto interno rispondeva `488 Not Acceptable Here` a ogni offerta SRTP (`RTP/SAVP`), quindi la chiamata non partiva e l'apertura non aveva effetto. Ora l'integrazione offre `RTP/AVP`, accettato come per l'app. Il descrittore video locale per ffmpeg segue la risposta.
- **SIP su TLS porta 8061**, come l'app, invece di TCP 5060 in chiaro. Il server AVE offre solo il cifrario `AES256-GCM-SHA384`, abilitato esplicitamente; il certificato viene comunque verificato. Chiude anche il problema del SIP in chiaro segnalato dalla revisione.
- **Apertura solo a chiamata connessa**: il cloud accetta il comando in qualsiasi momento, ma il cancello lo esegue solo durante una chiamata. Se la chiamata non si connette, l'apertura fallisce con `call_not_connected`.
- **`senderId` corretto**: viene usato l'ID utente dell'account ottenuto dal login, invece del valore fisso `34964`.
- **Nuovo accesso automatico**: l'account AVE consente un solo dispositivo connesso, quindi app e HA si disconnettono a vicenda. A sessione scaduta (`-4008`) l'integrazione rientra con la password salvata e riprova una volta. Attenzione: questo disconnette l'app sul telefono.

Correzioni di sicurezza da una revisione esterna del codice. Per la maggior parte degli utenti non c'è nulla da configurare.
- **L'apertura non può più partire in ritardo (`coordinator.py`)**: un'apertura da inattivo viene annullata se il comando non parte entro 12 secondi dalla richiesta (risveglio, SIP e chiamata REST inclusi). Prima un risveglio lento o fallito poteva aprire il cancello anche un minuto dopo il tocco.
- **Un solo comando per tocco (`coordinator.py`)**: l'endpoint di riserva (`device-monitoring/unlock`) si usa solo se il primo rifiuta chiaramente. Un timeout o un errore non fanno più partire un secondo comando, perché il primo potrebbe aver già aperto. Una risposta con `success: false` è ora un errore anche con codice 200.
- **Gli errori vengono segnalati**: il servizio `ave_video44.unlock` e l'apertura via websocket della card restituiscono un errore invece di un falso successo. `lock_id` accetta solo `1` o `2`.
- **Chiusa l'iniezione di argomenti in ffmpeg (`coordinator.py`)**: un `serverUrl` ricevuto via MQTT è accettato solo se il percorso `/stream…` usa caratteri URL semplici, e ogni URL RTSP viene ricontrollato prima di arrivare a ffmpeg. Gli IP dei dispositivi devono essere indirizzi validi. Gli eventi MQTT di dispositivi non tuoi vengono ignorati.
- **Nessuna modifica ai file di archiviazione di Home Assistant (`__init__.py`)**: l'integrazione non riscrive più `.storage/lovelace_dashboards` né `.storage/lovelace.ave_video44`. Crea la plancia da Impostazioni → Plance; l'opzione della barra laterale la nasconde ancora.
- **Menu opzioni corretto (`config_flow.py`)**: l'interruttore audio nella prima pagina delle opzioni non va più in errore sulle versioni attuali di Home Assistant.
- **Card più sicura (`frontend/ave-video44-card.js`)**: il rilevamento automatico sceglie solo serrature di questa integrazione, chiede conferma prima di aprire (`confirm_unlock: false` per disattivarla) e ignora i tocchi ripetuti durante una richiesta.
- **Cancello carraio disattivato di default (`lock.py`)** nelle nuove installazioni; le entità esistenti restano come sono.
- **Blueprint**: rimosso il pulsante di notifica "Apri Cancello", che non aveva alcun gestore.
- **Privacy**: la diagnostica oscura ID utente, utenti SIP, nomi, indirizzi IP e MAC e la rubrica; i login falliti non registrano più l'email dell'account.

## v1.3.13 — 2026-12-27

### 🇬🇧 English
- **Background audio isolation & anti-race lifecycle (`frontend/ave-video44-card.js`, `coordinator.py`, `camera.py`)**: Stopped background mobile tabs from subscribing to audio RX or opening MJPEG streams, ensured `_session_watchdog` resets `call_state` to `"idle"` after session teardown, and guarded `async_wake_camera` with per-device hangup generations so manual hangup cannot be reopened by a late wake.
- **Card re-hydration, mid-dial state guard & single-open MJPEG (`frontend/ave-video44-card.js`, `core/sip_session.py`)**: Fixed `setConfig()`/`_renderBase()` leaving `<img id="cameraStreamImg">` unbound or without `src` during active monitoring, guarded `"loading"`/`"talking"` transitions with `_pendingAction`, refined token prefix comparison in `_startFramePolling()`, avoided duplicate MJPEG aborts in `_monitor()`, enabled audio RX when toggling mute in `"monitoring"`, and added SRTP/plain-RTP audio RX drop diagnostics.

### 🇮🇹 Italiano
- **Isolamento audio in background e ciclo di vita anti-race (`frontend/ave-video44-card.js`, `coordinator.py`, `camera.py`)**: Impedito ai tab/app mobile in background di sottoscrivere l'audio RX o aprire lo stream MJPEG, garantito il reset di `call_state` a `"idle"` da parte di `_session_watchdog` a fine sessione e protetto `async_wake_camera` con generazioni di hangup per dispositivo così che il riaggancio manuale non venga riaperto da un risveglio tardivo.
- **Re-idratazione card, guardia stato in avvio chiamata e MJPEG single-open (`frontend/ave-video44-card.js`, `core/sip_session.py`)**: Risolto il problema di `setConfig()`/`_renderBase()` che lasciava `<img id="cameraStreamImg">` non legato o senza `src` durante il monitoraggio attivo, protette le transizioni `"loading"`/`"talking"` con `_pendingAction`, raffinato il confronto di prefisso token in `_startFramePolling()`, evitati doppi abort MJPEG in `_monitor()`, abilitato l'audio RX attivando il microfono in `"monitoring"` e aggiunti i contatori diagnostici sui drop audio RX SRTP/plain-RTP.

## v1.3.12 — 2026-11-11

### 🇬🇧 English
- **Ultra-Low-Latency Audio RX & Post-Stall Burst Capping (`core/sip_session.py`, `frontend/ave-video44-card.js`)**: Eliminated the ~1.5s audio playback lag after Home Assistant event-loop stalls (e.g., `lidarr` blocking the MainThread for 2.4s and queueing ~120 UDP packets in the kernel socket buffer). `_process_inbound_audio_socket` now authenticates all queued SRTP packets to keep the RFC 3711 `(roc, seq)` high-water mark synchronized while capping any single post-stall drain burst (`> 10` frames) to the latest `4` frames (`80ms`). In `_playIncomingPcm16`, tightened `maxDrift` to `250ms` (`leadTime = 40ms`) and dropped excess frames beyond `250ms` while the `AudioContext` is running, preventing multi-second queues and overlapping `AudioBufferSourceNode` schedules.

### 🇮🇹 Italiano
- **Audio RX a Bassissima Latenza (<250ms) & Scarto Burst Post-Stall (`core/sip_session.py`, `frontend/ave-video44-card.js`)**: Eliminato il ritardo di ~1,5s sull'audio ricevuto dal citofono dopo gli stall dell'event loop di Home Assistant (es. `lidarr` che blocca il MainThread per 2,4s accumulando ~120 pacchetti UDP nel buffer del kernel). `_process_inbound_audio_socket` autentica ora tutti i pacchetti SRTP in coda per mantenere sincronizzato l'indice crittografico RFC 3711 `(roc, seq)`, ma limita i burst post-stall (`> 10` frame in un singolo ciclo) agli ultimi `4` frame (`80ms` live). In `_playIncomingPcm16`, ridotto `maxDrift` a `250ms` (`leadTime = 40ms`) con scarto dei frame in eccesso oltre i `250ms` quando `AudioContext` è in esecuzione, evitando code di riproduzione e sovrapposizioni di buffer audio.

## v1.3.11 — 2026-11-11

### 🇬🇧 English
- **Two-Way Audio Routing When `device_id` Is Unset (`websocket_api.py`, `coordinator.py`, `frontend/ave-video44-card.js`)**: Fixed a critical bug where Lovelace cards without an explicit `device_id` sent `device_id: ""` on `ave_video44/audio_subscribe` and `ave_video44/audio_tx`, causing `get_active_sip_session` to bypass `coordinator.cloud_sip_sessions` and route both incoming intercom audio callbacks and outgoing microphone frames to the disconnected LAN fallback session. Added `coordinator.resolve_target_device_id()`, coordinator-level audio RX callback persistence (`_audio_rx_callbacks`) across pre-wake subscriptions and session renewals (`async_commit_session`), and automatic `device_id` resolution from entity attributes in `_autoResolveEntities()`.
- **Full Bidirectional Audio on Outbound Intercom Calls & Call State Persistence (`frontend/ave-video44-card.js`, `coordinator.py`)**: Removed the early redirect to `_monitor()` in `_callIntercom()` when calling `"1 (Citofono)"` so clicking **Call** starts both audio RX and microphone TX (`_startAudioTx()`) and refreshes the camera stream; preserved `call_state = "in_call"` across `async_wake_camera` and `async_commit_session` renewals, enabled `audio_subscribe` and the **Hangup** button in `"monitoring"` mode, and replaced silent frame dropping (`maxDrift = 100ms`) in `_playIncomingPcm16()` with dynamic playhead realignment (`maxDrift = 500ms`).
- **SIP `REGISTER` Handshake Resilience & Audio NAT Keepalive (`core/sip_session.py`)**: Increased initial SIP `REGISTER` timeout from `2.5s` to `5.0s` to tolerate Home Assistant event-loop stalls without triggering premature TCP teardown and RTSP video-only fallback, and tightened audio NAT keepalive cadence to `0.5s`.

### 🇮🇹 Italiano
- **Routing Audio Bidirezionale con `device_id` Vuoto (`websocket_api.py`, `coordinator.py`, `frontend/ave-video44-card.js`)**: Risolto un bug critico per cui la card Lovelace senza `device_id` esplicito inviava `device_id: ""` su `ave_video44/audio_subscribe` e `ave_video44/audio_tx`, facendo sì che `get_active_sip_session` ignorasse `coordinator.cloud_sip_sessions` e instradasse sia l'ascolto audio dal citofono sia i frame del microfono sulla sessione dummy LAN inattiva. Aggiunti `coordinator.resolve_target_device_id()`, la persistenza dei callback audio RX a livello di coordinator (`_audio_rx_callbacks`) anche prima del risveglio telecamera e durante i rinnovi di sessione (`async_commit_session`), e l'auto-risoluzione di `device_id` dagli attributi delle entità in `_autoResolveEntities()`.
- **Audio Bidirezionale Completo sulle Chiamate verso il Citofono & Persistenza Stato `"in_call"` (`frontend/ave-video44-card.js`, `coordinator.py`)**: Rimossa la deviazione anticipata su `_monitor()` in `_callIntercom()` per il target `"1 (Citofono)"` così che il pulsante **Chiama** attivi sia la ricezione audio sia il microfono (`_startAudioTx()`) aggiornando lo stream video; preservato `call_state = "in_call"` durante `async_wake_camera` e `async_commit_session`, abilitati `audio_subscribe` e il tasto **Termina** anche in modalità `"monitoring"`, e sostituito lo scarto silenzioso dei pacchetti (`maxDrift = 100ms`) nel jitter buffer `_playIncomingPcm16()` con il riallineamento dinamico del cursore (`maxDrift = 500ms`).
- **Resilienza Handshake SIP `REGISTER` & Keepalive NAT Audio (`core/sip_session.py`)**: Innalzato il timeout del primo `REGISTER` SIP da `2.5s` a `5.0s` per assorbire eventuali stall dell'event loop di Home Assistant senza chiudere prematuramente il socket TCP (evitando il fallback su RTSP solo-video), e ridotto a `0.5s` l'intervallo di keepalive NAT audio.

## v1.3.10 — 2026-11-11

### 🇬🇧 English
- **Fix Cloud SRTP Video Streaming & Symmetric RTP Audio (`core/sip_session.py`)**: Resolved a regression in `v1.3.9` where `CloudSipMediaSession` filtered incoming SRTP (`RTP/SAVP`) audio and video packets against the initial SDP `c=IN IP4` address (which in GVS Cloud often carries the indoor monitor's private LAN IP or signaling IP rather than the OpenSIPS `rtpproxy` media relay IP). For `RTP/SAVP` streams, cryptographic HMAC-SHA1 verification (`_decrypt_srtp_packet` for audio and FFmpeg's SRTP demuxer for video) now authenticates packets before Symmetric RTP (`RFC 4961`) updates `(self._remote_ip, self._remote_audio_port)`, while `_is_trusted_udp_source` source-IP filtering remains enforced on unencrypted `RTP/AVP` streams and `AveSipSession` LAN calls.
- **SIP `603 Decline` Reconnect Re-Authentication (`core/sip_session.py`)**: Handled `401 Unauthorized` / `407 Proxy Authentication Required` challenges during `INVITE` retry loops after `603 Decline` (monitor cooldown), preventing call setup aborts on rapid reconnects.

### 🇮🇹 Italiano
- **Ripristino Video SRTP Cloud & Audio Symmetric RTP (`core/sip_session.py`)**: Risolta una regressione introdotta nella `v1.3.9` in cui `CloudSipMediaSession` filtrava i pacchetti audio e video SRTP (`RTP/SAVP`) in ingresso confrontandoli con l'indirizzo `c=IN IP4` dell'SDP iniziale (che su GVS Cloud spesso riporta l'IP privato del monitor interno o un IP di signaling anziché l'IP pubblico del relay media `rtpproxy` di OpenSIPS). Per i flussi `RTP/SAVP`, l'autenticazione avviene ora crittograficamente tramite verifica HMAC-SHA1 (`_decrypt_srtp_packet` per l'audio e demuxer SRTP di FFmpeg per il video) prima che il Symmetric RTP (`RFC 4961`) aggiorni `(self._remote_ip, self._remote_audio_port)`, mantenendo il filtro `_is_trusted_udp_source` sui flussi `RTP/AVP` non cifrati e sulle chiamate LAN `AveSipSession`.
- **Riautenticazione SIP su Retry dopo `603 Decline` (`core/sip_session.py`)**: Aggiunta la gestione dei challenge `401 Unauthorized` / `407 Proxy Authentication Required` durante il retry `INVITE` successivo a `603 Decline` (cooldown del monitor interno), evitando l'interruzione della chiamata nelle riconnessioni ravvicinate.

## v1.3.9 — 2026-11-11

### 🇬🇧 English
- **WebSocket API Hardening (`websocket_api.py`)**: Redacted embedded RTSP credentials (`rtsp://***:***@...`) in `ave_video44/call_control` (`action="monitor"`) responses, added a 32 KB Base64 / 24 KB PCM16 payload size cap, per-session 150 fps rate limiting, and deterministic LRU eviction at 32 sessions on `ave_video44/audio_tx`.
- **SIP TCP & UDP Media Session Hardening (`core/sip_session.py`)**: Enforced anti-OOM limits (`MAX_SIP_HEADER_BYTES = 16384`, `MAX_SIP_CONTENT_LENGTH = 65536`) in `_read_sip_msg`, source IP filtering (`_is_trusted_udp_source`) on inbound UDP audio/video sockets and `AveSipSession.datagram_received` to prevent Symmetric RTP hijacking and video injection, plus path-traversal sanitization (`_sanitize_device_id`) on temporary SDP descriptors.
- **Domain Service Schemas & Binary Protocol Bounds (`__init__.py`, `core/protocol.py`)**: Added strict Voluptuous validation schemas (`SERVICE_UNLOCK_SCHEMA`, `SERVICE_CALL_INTERCOM_SCHEMA`, `SERVICE_CALL_ACTION_SCHEMA`) to `hass.services.async_register` and enforced `payload_length >= 16` header boundary validation in `parse_gvs_udp_packet`.
- **CI Dependency Parity & Governance Tests (`requirements_test.txt`, `tests/conftest.py`, `tests/test_repo_governance.py`)**: Added `voluptuous>=0.13.1` to `requirements_test.txt` and `pyproject.toml`, expanded the fallback `_build_voluptuous_stub()` in `tests/conftest.py`, and added AST-based import parity checks so CI and local isolated test runs stay 1:1 aligned.

### 🇮🇹 Italiano
- **Hardening WebSocket API (`websocket_api.py`)**: Mascherate le credenziali RTSP (`rtsp://***:***@...`) nelle risposte `ave_video44/call_control` (`action="monitor"`), introdotto limite di dimensione payload a 32 KB Base64 / 24 KB PCM16, rate limiting a 150 fps per sessione ed eviction LRU deterministica a 32 sessioni su `ave_video44/audio_tx`.
- **Hardening Sessione SIP TCP & Media UDP (`core/sip_session.py`)**: Imposti limiti anti-OOM (`MAX_SIP_HEADER_BYTES = 16384`, `MAX_SIP_CONTENT_LENGTH = 65536`) in `_read_sip_msg`, filtro sugli IP sorgente UDP (`_is_trusted_udp_source`) sui socket audio/video e `AveSipSession.datagram_received` contro dirottamento Symmetric RTP e iniezione video, e sanitizzazione contro path traversal (`_sanitize_device_id`) sui descrittori SDP temporanei.
- **Schemi Servizi HA & Bounds Protocollo Binario (`__init__.py`, `core/protocol.py`)**: Aggiunti schemi di validazione Voluptuous (`SERVICE_UNLOCK_SCHEMA`, `SERVICE_CALL_INTERCOM_SCHEMA`, `SERVICE_CALL_ACTION_SCHEMA`) a `hass.services.async_register` e validazione `payload_length >= 16` in `parse_gvs_udp_packet`.
- **Parità Dipendenze CI & Test di Governance (`requirements_test.txt`, `tests/conftest.py`, `tests/test_repo_governance.py`)**: Aggiunto `voluptuous>=0.13.1` a `requirements_test.txt` e `pyproject.toml`, esteso lo stub di fallback `_build_voluptuous_stub()` in `tests/conftest.py` e introdotti controlli AST sugli import di terze parti per garantire parità 1:1 tra ambiente CI e test isolati locali.

## v1.3.8 — 2026-11-02

### 🇬🇧 English
- **Fix Lovelace "Configuration Error" on Mobile & Web**: Removed recursive Shadow DOM `ll-rebuild` event storm dispatched against container elements (`HUI-VIEW`, `HUI-MASONRY-VIEW`, `HUI-ROOT`, `HA-PANEL-LOVELACE`, `HUI-ERROR-CARD`), restoring standard Lovelace card lifecycle.
- **HTTP Cache Control**: Disabled 31-day HTTP cache headers (`cache_headers=False`) on frontend card bundle endpoints (`_CARD_URL` and `_LEGACY_CARD_URL`) paired with SemVer query busting `?v=1.3.8` so Companion App WebViews and browsers load updated card bundles immediately.

### 🇮🇹 Italiano
- **Risoluzione "Errore di configurazione" Lovelace su Mobile e Web**: Rimossa la tempesta di eventi `ll-rebuild` emessi ricorsivamente contro i container dello Shadow DOM (`HUI-VIEW`, `HUI-MASONRY-VIEW`, `HUI-ROOT`, `HA-PANEL-LOVELACE`, `HUI-ERROR-CARD`), ripristinando il normale ciclo di vita della card Lovelace.
- **Controllo Cache HTTP**: Disabilitati gli header di caching HTTP a 31 giorni (`cache_headers=False`) sugli endpoint dei bundle frontend (`_CARD_URL` e `_LEGACY_CARD_URL`) abbinati al query busting SemVer `?v=1.3.8`, garantendo che l'app Companion e i browser ricevano immediatamente gli aggiornamenti della card.

## v1.3.7 — 2026-11-01

### 🇬🇧 English
- **Local Brand Static Assets & HACS Update Icon Override**: Registered local brand static files (`/ave_video44_brand/icon.png` and `/ave_video44_brand/logo.png`) with `cache_headers=True`, and implemented an automatic `entity_picture` override in `homeassistant_customize` and an idempotent `EVENT_STATE_CHANGED` listener for `update.ave_video_v44_update` to prevent 404 missing icon warnings in HACS.

### 🇮🇹 Italiano
- **Asset Statici Brand Locale e Override Icona HACS Update**: Registrati i file statici del brand locale (`/ave_video44_brand/icon.png` e `/ave_video44_brand/logo.png`) con `cache_headers=True`, e implementato l'override automatico di `entity_picture` in `homeassistant_customize` e un listener idempotente su `EVENT_STATE_CHANGED` per `update.ave_video_v44_update` per risolvere l'icona mancante con errore 404 in HACS.

## v1.3.6 — 2026-11-01

### 🇬🇧 English
- **Companion App Lovelace Error Card Auto-Recovery**: Added `_triggerLovelaceRebuild()` in `ave-video44-card.js` to recursively traverse Home Assistant's Shadow DOM (`HUI-ERROR-CARD`, `HUI-VIEW`, `HUI-MASONRY-VIEW`, `HUI-ROOT`, `HA-PANEL-LOVELACE`) and dispatch `ll-rebuild` on initialization and `visibilitychange`, plus wrapped `setConfig` rendering in a defensive `try / catch`.
- **HTTP Cache-Busting on Mobile WebViews**: Enabled `cache_headers=True` on `StaticPathConfig` paired with versioned query string `?v=1.3.6` to prevent the 2000ms `customElements.whenDefined` timeout over 5G/VPN connections.
- **Non-Disruptive Token Refresh**: Guarded `async_reload_entry` in `__init__.py` to skip full integration reloads when only `entry.data` (`token`/`session_id`) is updated by the coordinator and `entry.options` remain unchanged.

### 🇮🇹 Italiano
- **Auto-ripristino "Errore di configurazione" su App Companion**: Aggiunto `_triggerLovelaceRebuild()` in `ave-video44-card.js` per attraversare ricorsivamente gli Shadow DOM di Home Assistant (`HUI-ERROR-CARD`, `HUI-VIEW`, `HUI-MASONRY-VIEW`, `HUI-ROOT`, `HA-PANEL-LOVELACE`) ed emettere `ll-rebuild` all'avvio e su `visibilitychange`, proteggendo inoltre `setConfig` con un blocco `try / catch`.
- **Caching HTTP con Version-Busting su WebView Mobile**: Abilitato `cache_headers=True` su `StaticPathConfig` abbinato alla query string `?v=1.3.6` per evitare il timeout di 2000ms di Lovelace su reti 5G/VPN.
- **Rinnovo Token senza Reload Distruttivo**: Protetto `async_reload_entry` in `__init__.py` per evitare lo smontaggio e il reload completo dell'integrazione quando il coordinator aggiorna silenziosamente `token`/`session_id` in `entry.data` senza modifiche a `entry.options`.

## v1.3.5 — 2026-10-31

### 🇬🇧 English
- **WebAudio Anti-Aliasing**: added 3400 Hz Butterworth low-pass filter before 8kHz downsampling, completely eliminating spectral aliasing and robotic/metallic voice distortions.
- **Low-Latency Capture**: reduced ScriptProcessor buffer from 2048 to 1024 samples, halving hardware capture delay and eliminating packet bursts.
- **Sidetone Isolation**: muted local output buffer during microphone capture to prevent acoustic echo, sidetone and feedback loops.
- **Dynamic RX Jitter Buffer**: implemented 40ms target playhead with early packet discard on drift >100ms, eliminating comb filtering and backlog latency.
- **Fire-and-Forget Audio TX**: added optional `ack` flag to `ave_video44/audio_tx` (default `false`), eliminating 50 JSON ACK messages/sec over WebSocket.
- **SIP Session Resilience**: extended REGISTER timeout retry sleep to 3.0s in compliance with Lesson 26 hardware cooldown, preventing OpenSIPS TCP resets.

### 🇮🇹 Italiano
- **Anti-Aliasing WebAudio**: aggiunto filtro passa-basso Butterworth a 3400 Hz pre-downsampling a 8 kHz, eliminando distorsioni metalliche e voce robotica da ripiegamento di Nyquist.
- **Cattura a Bassa Latenza**: ridotto il buffer ScriptProcessor da 2048 a 1024 campioni, dimezzando il ritardo di cattura ed eliminando l'invio a raffiche binate.
- **Isolamento Sidetone**: azzerato il buffer d'uscita locale durante la cattura microfonica per prevenire eco acustico, sidetone e risonanze.
- **Jitter Buffer RX Dinamico**: playhead iniziale a 40 ms con scarto preventivo dei frame su drift >100 ms, azzerando sovrapposizioni e distorsioni da comb filtering.
- **Audio TX Fire-and-Forget**: introdotto parametro opzionale `ack` su `ave_video44/audio_tx` (default `false`), rimuovendo 50 messaggi JSON ACK/s su WebSocket.
- **Resilienza Sessione SIP**: esteso a 3.0s il cooldown su timeout REGISTER iniziale in conformità alla Lezione 26, evitando reset TCP da parte di OpenSIPS.

## v1.3.4 — 2026-10-29

### 🇬🇧 English
- **Pure-Python SRTP & G.711 Audio RX**: Replaced FFmpeg audio RX subprocess and pipe buffering with zero-latency (~0.08 ms) pure-Python SRTP decryption (RFC 3711 HMAC-SHA1 80-bit and 32-bit verification, CSRC / `0x10` header extensions, `0x20` padding, and monotonic ROC rollover tracking) and G.711 A-law/μ-law lookup decoding directly into 320-byte PCM16 chunks.
- **Authenticated Symmetric RTP & SDP Negotiation**: Implemented Symmetric RTP (RFC 4961) learning `(remote_ip, remote_audio_port)` only upon valid HMAC packet authentication (preventing UDP spoofing), offered PCMA (`8 0 101`) priority in INVITE SDP, preserved `AES_CM_128_HMAC_SHA1_80` crypto suites, and conditioned TX encryption to negotiated `RTP/SAVP`.
- **Coordinator Answer & Watchdog Synchronization**: Added automatic camera wake-up (`async_wake_camera`) when answering calls before active SIP session creation in `coordinator.async_answer_call()`, and synchronized audio stall watchdog startup with event loop monitoring.
- **WebAudio Autoplay & Session Ordering**: Added synchronous `AudioContext` unlock to `_monitor()`, `_answer()`, `_callIntercom()`, and `_toggleMute()` before async dispatch, reordered session activation to establish SIP media before starting audio RX/TX, and preserved `_nextScheduledPlayTime` timeline in `_playIncomingPcm16()` without frame drops during suspended audio states.

### 🇮🇹 Italiano
- **SRTP & G.711 Audio RX Pure-Python**: Sostituito il sottoprocesso FFmpeg audio e il buffering su `pipe:1` con decifratura SRTP nativa pure-Python a latenza zero (~0.08 ms, conforme RFC 3711 con HMAC-SHA1 a 80 e 32 bit, estensioni di intestazione `0x10`, padding `0x20` e rollover ROC monotono) e decodifica diretta G.711 A-law/μ-law in chunk PCM16 a 320 byte.
- **Symmetric RTP Autenticato e Negoziazione SDP**: Implementato Symmetric RTP (RFC 4961) con apprendimento dell'endpoint `(remote_ip, remote_audio_port)` vincolato al superamento dell'autenticazione HMAC (anti-spoofing UDP), priorità del codec `PCMA` (`8 0 101`) nell'INVITE SDP, mantenimento della suite crittografica `AES_CM_128_HMAC_SHA1_80`, e cifratura TX applicata solo con profilo `RTP/SAVP`.
- **Risposta Coordinator e Sincronizzazione Watchdog**: Avvio automatico del risveglio telecamera (`async_wake_camera`) all'accettazione della chiamata prima della sessione SIP attiva in `coordinator.async_answer_call()`, e sincronizzazione del watchdog stallo audio con il monitoraggio dell'event loop.
- **Sblocco WebAudio e Sequenza Chiamata**: Sblocco sincrono dell'`AudioContext` in `_monitor()`, `_answer()`, `_callIntercom()` e `_toggleMute()` prima di qualsiasi `await`, riordinata l'attivazione della sessione prima di avviare RX/TX audio, ed eliminato lo scarto di frame e il reset del cursore temporale `_nextScheduledPlayTime` in `_playIncomingPcm16()` durante lo stato `"suspended"`.

## v1.3.3 — 2026-10-29

### 🇬🇧 English
- **SRTP Key Derivation (TX Audio)**: Fixed SRTP Key Derivation Function (RFC 3711 §4.3.1 AES-128-CTR PRF for $k_e, k_a, k_s$) in `_encrypt_srtp_packet`, eliminating `HMAC mismatch` packet drops and restoring clear outbound audio transmission.
- **Symmetric RTP & NAT Punching (RX Audio)**: Restored periodic G.711 silence keepalive packets (1 Hz when mic is idle) on `_audio_sock` to punch NAT firewall pinholes and enable Symmetric RTP (RFC 4961) audio reception.
- **WebAudio Lifecycle (Lovelace Card)**: Added idempotent WebSocket subscription guards and automatic `AudioContext.resume()` when entering `suspended` state in `ave-video44-card.js`, preventing browser autoplay audio lockups.

### 🇮🇹 Italiano
- **Derivazione Chiavi SRTP (Audio TX)**: Risolto il calcolo della Key Derivation Function SRTP (RFC 3711 §4.3.1 AES-128-CTR PRF per $k_e, k_a, k_s$) in `_encrypt_srtp_packet`, eliminando lo scarto dei pacchetti audio per `HMAC mismatch` verso il posto esterno.
- **Symmetric RTP & NAT Punching (Audio RX)**: Ripristinato il keepalive audio G.711 di silenzio (1 Hz a microfono inattivo) su `_audio_sock` per aprire le sessioni NAT e abilitare la ricezione audio tramite Symmetric RTP (RFC 4961).
- **Ciclo di Vita WebAudio (Card Lovelace)**: Implementata la guardia idempotente per la sottoscrizione WebSocket e il `resume()` automatico dell'`AudioContext` in caso di stato `suspended` in `ave-video44-card.js`, prevenendo il blocco dell'audio dovuto alle policy autoplay del browser.

## v1.3.2 — 2026-10-29

### 🇬🇧 English
- **Audio RX (Listening)**: Fixed inbound RTP audio stream drop caused by dummy H.264 video keepalive packets mistakenly sent to the audio port; added fallback to plain `RTP/AVP` SDP.
- **Audio Lifecycle & Continuity**: Preserved registered WebAudio RX callbacks across 40s session renewals in coordinator.
- **Card Backgrounding**: Fixed accidental call drops when switching browser tabs or putting app to background by removing auto-hangup from visibility change handler.
- **Video Quality**: Boosted MJPEG encoding quality from `-q:v 6` to `-q:v 2` for crisp details and sharp edges; requested HD stream (`resolutionLevel: 1`) on camera monitoring start.

### 🇮🇹 Italiano
- **Audio RX (Ascolto)**: Risolto il drop del flusso RTP audio in ricezione causato da pacchetti video dummy H.264 inviati erroneamente sulla porta audio; aggiunto supporto di fallback all'SDP plain `RTP/AVP`.
- **Continuità Chiamata**: Preservate le callback WebAudio registrate durante i rinnovi automatici della sessione ogni 40s nel coordinator.
- **Card Web / Companion App**: Risolta la chiusura accidentale della chiamata al cambio di scheda o backgrounding rimuovendo l'auto-hangup dall'handler di visibilità.
- **Qualità Video**: Aumentata la definizione della codifica MJPEG da `-q:v 6` a `-q:v 2` per la massima nitidezza dei dettagli e dei bordi; richiesta risoluzione HD (`resolutionLevel: 1`) all'avvio del monitoraggio telecamera.

## v1.3.1 — 2026-10-27

### 🇬🇧 English
- **Dynamic Audio Button (Monitoring & Call UX)**:
  - In video-only mode ("Attiva Video"), the audio button displays **"Attiva audio"** with `mdi:microphone-outline`. Clicking it dynamically activates the device microphone (`_startAudioTx`), enabling two-way conversation with the outdoor station without opening a formal call.
  - Once audio transmission is active, the button seamlessly transforms into **"Muto"** (`mdi:microphone`), allowing full-duplex mute/unmute control.
  - During incoming call ringing, the audio button is gracefully hidden (only Answer and Reject are visible).

### 🇮🇹 Italiano
- **Pulsante Audio Dinamico (UX Monitoraggio e Chiamata)**:
  - In modalità solo video ("Attiva Video"), il pulsante audio mostra **"Attiva audio"** con icona `mdi:microphone-outline`. Cliccandoci sopra viene attivato istantaneamente il microfono (`_startAudioTx`), permettendo di parlare verso il posto esterno senza necessità di avviare una chiamata formale.
  - Una volta attivato il parlato, il pulsante commuta automaticamente in **"Muto"** (`mdi:microphone`), permettendo di silenziare o riattivare la propria voce.
  - Durante lo squillo di una chiamata in arrivo, il pulsante audio viene opportunamente nascosto (lasciando visibili solo "Rispondi" e "Rifiuta").

## v1.3.0 — 2026-10-26

### 🇬🇧 English
- **Feature (Two-Way Audio)**: Full bidirectional audio support for outdoor doorstations and indoor intercoms.
- **Audio RX (Listening)**: Real-time incoming audio playback during camera monitoring and active calls via WebAudio.
- **Audio TX (Talking)**: Real-time outbound voice streaming from HA Companion App microphone with hardware echo cancellation downsampled to 8000 Hz PCM16.
- **SRTP & Codecs**: Pure-Python G.711u / G.711a companding tables and RFC 3711 AES-CTR packetizer with HMAC-SHA1-80 auth tag.
- **Resilience**: Jitter buffer with 120ms initial playout and 300ms clamping; graceful fallback to listen-only mode on desktop devices lacking a microphone.
- **Telemetry & Safety**: Periodic RMS dBFS audio level logging in debug mode; `enable_audio` toggle in options flow.
- **Fix (Lock Relay Mapping)**: Fixed lock relay mapping on 2-wire bus: Lock 1 (Pedestrian) commands functionId="3", Lock 2 (Driveway) commands functionId="23", fixing pedestrian gate unresponsiveness and gate inversion.

### 🇮🇹 Italiano
- **Novità (Audio Bidirezionale)**: Supporto completo all'audio bidirezionale per posti esterni e intercom interni.
- **Audio RX (Ascolto)**: Riproduzione audio in tempo reale durante il monitoraggio telecamera e in chiamata attiva tramite WebAudio.
- **Audio TX (Parlato)**: Trasmissione vocale in tempo reale dal microfono dell'app Home Assistant Companion con cancellazione d'eco hardware e campionamento a 8000 Hz PCM16.
- **SRTP & Codec**: Tabelle pure-Python per compressione ITU-T G.711u / G.711a e packetizer RFC 3711 AES-CTR con auth tag HMAC-SHA1-80.
- **Resilienza**: Jitter buffer WebAudio con avvio a 120ms e clamping a 300ms; fallback automatico in modalità solo ascolto per workstation desktop prive di microfono.
- **Telemetria & Sicurezza**: Rilevamento periodico dei livelli RMS in dBFS nei log di debug; opzione `enable_audio` configurabile nelle opzioni dell'integrazione.
- **Correzione (Mappatura Serrature)**: Risolta l'anomalia di apertura serrature su bus a 2 fili: Lock 1 (Pedonale) comanda functionId="3" e Lock 2 (Carraio) comanda functionId="23", ripristinando il corretto funzionamento del cancelletto pedonale ed eliminando l'inversione.

## v1.2.16 — 2026-10-26

### 🇬🇧 English

- **Cloud SIP Video Stream Resilience**:
  - Pre-renewal disabled by default (`PRE_RENEW_ENABLED = False`): real-world cloud telemetry showed the cloud rejects or ignores concurrent SIP REGISTER attempts while a session is active.
  - Added session termination reason tracking (`end_reason`): detects RTP inactivity (>3.0s idle after 25s session age) marking `rtp_timeout` and promptly terminating the stale session.
  - Camera fallback stream renewal now responds to both `remote_bye` and `rtp_timeout`, preventing stream freezing when the cloud stops RTP without sending BYE.
  - Optimized SIP REGISTER retry: read timeout reduced to 2.5s with up to 4 attempts and 0.5s backoff (maximum 12s total).
- **Structured Door Unlock & Error Handling**:
  - `coordinator.async_unlock` now returns a structured outcome dictionary (`command_unlock_ok`, `unlock_ok`, `skipped_reason`, `success`).
  - Added clean INFO audit logs for unlock operations with masked payloads (no secrets exposed) and explicit notification when unlock is skipped because SIP is inactive.
  - `lock` and `button` entities raise `HomeAssistantError` if the unlock request fails or is skipped, preventing false "unlocked" states and phantom relock timers.
  - Added optional `home_id` context parameter to `api.unlock` and `api.unlock_remote`.

### 🇮🇹 Italiano

- **Resilienza del Flusso Video Cloud SIP**:
  - Pre-rinnovo disattivato di default (`PRE_RENEW_ENABLED = False`): la telemetria reale ha mostrato che il cloud ignora o rifiuta REGISTER concorrenti mentre una sessione è attiva.
  - Tracciamento del motivo di chiusura sessione (`end_reason`): rileva l'inattività RTP (>3.0s senza pacchetti dopo 25s di sessione) contrassegnando `rtp_timeout` e chiudendo la sessione ferma.
  - Il rinnovo fallback della telecamera si attiva ora sia su `remote_bye` che su `rtp_timeout`, prevenendo il blocco del video quando il cloud ferma l'RTP prima o senza inviare il BYE.
  - Riprova REGISTER ottimizzata: timeout di lettura ridotto a 2.5s con fino a 4 tentativi e backoff a 0.5s (massimo 12s totali).
- **Apertura Serratura Strutturata e Gestione Errori**:
  - `coordinator.async_unlock` restituisce un dizionario strutturato con l'esito dei tentativi (`command_unlock_ok`, `unlock_ok`, `skipped_reason`, `success`).
  - Aggiunti log INFO di audit per le operazioni di sblocco con parametri mascherati (nessun segreto) e segnalazione esplicita quando lo sblocco è saltato perché il SIP non è attivo.
  - Le entità `lock` e `button` sollevano `HomeAssistantError` in caso di errore o sblocco non eseguibile, evitando falsi stati "sbloccato" e timer di riblocco errati.
  - Parametro opzionale `home_id` aggiunto ad `api.unlock` e `api.unlock_remote` per inviare sempre l'header di contesto impianto.

## v1.2.15 — 2026-10-26

### 🇬🇧 English

- **Early Pre-Renewal at 16s**:
  - Shifted pre-renewal trigger from 24.0s to 16.0s (`PRE_RENEW_AFTER_S = 16.0`), initiating session preparation well before the ~26s event loop stall and ~32s cloud BYE.
- **Structured Pre-Renewal Failure Diagnostics**:
  - Added structured warning telemetry for pre-renewal failures across coordinator and camera with stages (`prepare_none`, `start_false`, `first_frame_timeout`, `cancelled`, `exception`), elapsed milliseconds, and failure reasons without exposing secrets.
  - Added debug logging for incoming SIP REGISTER and INVITE response status lines and realm.
- **Event Loop Stall Watchdog**:
  - Added a per-session daemon watchdog thread in `CloudSipMediaSession` monitoring monotonic heartbeat timestamps updated every 50ms by the lag loop.
  - Emits a warning with the event loop thread frame stack (up to 3 dumps per session, max 25 frames) when a stall >1.0s is detected, without touching asyncio objects.

### 🇮🇹 Italiano

- **Rinnovo Preventivo Anticipato a 16s**:
  - Anticipato il trigger di pre-rinnovo da 24.0s a 16.0s (`PRE_RENEW_AFTER_S = 16.0`), avviando la preparazione della sessione prima del blocco dell'event loop a ~26s e del BYE cloud a ~32s.
- **Diagnostica Strutturata dei Fallimenti di Pre-Rinnovo**:
  - Aggiunta telemetria di warning strutturata per fallimenti del pre-rinnovo su coordinator e camera per i vari stati (`prepare_none`, `start_false`, `first_frame_timeout`, `cancelled`, `exception`), con millisecondi trascorsi e motivo dell'errore senza mostrare dati sensibili.
  - Aggiunto log a livello debug di status line e realm per risposte SIP REGISTER e INVITE.
- **Watchdog per Rallentamenti dell'Event Loop**:
  - Introdotto un thread daemon per sessione in `CloudSipMediaSession` che controlla un timestamp monotonic di heartbeat aggiornato ogni 50ms dal loop di lag.
  - Emette un warning con lo stack di frame del thread dell'event loop (massimo 3 dump per sessione, troncato a 25 frame) quando viene rilevato uno stallo >1.0s, senza interagire con oggetti asyncio.

## v1.2.14 — 2026-10-26

### 🇬🇧 English

- **Pre-emptive Make-Before-Break Video Session Renewal & Zero Video Freeze**:
  - Pre-emptive background renewal: when an active Cloud SIP session reaches 24 seconds (`PRE_RENEW_AFTER_S = 24.0`), a new media session is prepared in the background before cloud BYE (~32s) and smoothly swapped on first frame received, completely eliminating the 20-30s frozen video gap.
  - Unique per-session SDP path: appends a random hex identifier to `/tmp/ave_video44_{device_id}_{uuid}.sdp` preventing filesystem collision and file deletion between overlapping FFmpeg sessions.
  - Unexpected ~8s hangup prevention: `async_commit_session` stops the old session directly without triggering user hangup or cloud monitoring cancellation (`action=3`); `is_stale` recognizes remote BYE immediately without 8s delay, and `get_active_sip_session` avoids tear-down during session swap.
  - Post-BYE fallback: preserves post-BYE renewal loop if remote BYE arrives prematurely before pre-renewal is ready.
  - Cancellation cleanup: ensured immediate stop and cleanup of renewal sessions upon task cancellation or early client disconnect.

### 🇮🇹 Italiano

- **Rinnovo Preventivo Make-Before-Break della Sessione Video e Zero Freeze Video**:
  - Rinnovo preventivo in background: quando una sessione Cloud SIP attiva raggiunge i 24 secondi (`PRE_RENEW_AFTER_S = 24.0`), una nuova sessione viene preparata in background prima del BYE del cloud (~32s) e scambiata istantaneamente all'arrivo del primo fotogramma, eliminando il blocco video di 20-30s.
  - Path SDP univoco per sessione: aggiunge un identificativo esadecimale a `/tmp/ave_video44_{device_id}_{uuid}.sdp` prevenendo collisioni sul filesystem e cancellazioni premature tra sessioni FFmpeg parallele.
  - Prevenzione hangup inatteso a ~8s: `async_commit_session` ferma la vecchia sessione direttamente senza impostare l'hangup utente né inviare `action=3` al cloud; `is_stale` riconosce immediatamente il BYE remoto senza attendere 8s, e `get_active_sip_session` non chiude la chiamata durante il passaggio di sessione.
  - Fallback post-BYE: mantiene il meccanismo di recupero post-BYE se il BYE del cloud arriva prima che la nuova sessione sia pronta.
  - Pulizia su cancellazione: garantito arresto immediato e pulizia delle sessioni di rinnovo in caso di cancellazione del task o disconnessione anticipata del client.

## v1.2.13 — 2026-10-26

### 🇬🇧 English

- **Seamless Video Auto-Renewal on Remote BYE & Session-Expires Logging**:
  - Transparent auto-renewal in `camera.py`: when AVE cloud terminates video monitoring with a remote SIP BYE (~32s), the MJPEG stream automatically triggers coordinator camera wake and seamlessly transitions to the renewed session without closing or resetting the HTTP response (up to 20 renewals per connection, max 3 consecutive failures).
  - Explicit hangup tracking: coordinator maintains `user_hangup` state to avoid renewing streams when the user explicitly terminates or answers the call.
  - SIP session timing telemetry: logs negotiated `Session-Expires`, `Min-SE`, `Supported`, `Expires`, and `Server` headers from SIP 200 OK responses to aid in session timer diagnosis.

### 🇮🇹 Italiano

- **Rinnovo Automatico Sessione Video su BYE Remoto e Log Session-Expires**:
  - Rinnovo trasparente in `camera.py`: quando il cloud AVE invia un BYE remoto (~32s) terminando il monitoraggio video, lo stream MJPEG chiama automaticamente il wake del coordinator passando alla nuova sessione senza interrompere o chiudere la connessione HTTP (fino a 20 rinnovi per connessione, max 3 tentativi consecutivi).
  - Tracciamento hangup utente: il coordinator tiene traccia dello stato `user_hangup` per impedire rinnovi indesiderati in caso di chiusura manuale o risposta alla chiamata.
  - Telemetria timer di sessione SIP: registra a debug gli header `Session-Expires`, `Min-SE`, `Supported`, `Expires` e `Server` ricevuti nel 200 OK SIP per diagnosticare i timer di scadenza della sessione.

## v1.2.12 — 2026-10-26

### 🇬🇧 English

- **FFmpeg Passthrough & Video Latency Telemetry**:
  - Replaced `fps=25` filter with `-fps_mode passthrough` and `-use_wallclock_as_timestamps 1` in FFmpeg video decoding pipeline, eliminating artificial frame duplication, drops, and ~3.5s video stalls caused by rate governor mismatch with source frame rates (~19 fps).
  - Event loop latency telemetry: monitors asyncio event loop responsiveness every 50 ms and logs maximum lag every 5 seconds.
  - FFmpeg process CPU telemetry: monitors process CPU utilization via `/proc/<pid>/stat` and system load average (`load1`) every 5 seconds.

### 🇮🇹 Italiano

- **FFmpeg Passthrough e Telemetria Latenza Video**:
  - Sostituito il filtro `fps=25` con `-fps_mode passthrough` e `-use_wallclock_as_timestamps 1` nella pipeline di decodifica FFmpeg, eliminando duplicazione/scarto artificiale di frame e stalli da ~3.5 s dovuti alla discrepanza rispetto al frame rate sorgente (~19 fps).
  - Telemetria lag event loop: monitora la reattività dell'event loop asyncio ogni 50 ms e registra il ritardo massimo ogni 5 secondi.
  - Telemetria CPU processo FFmpeg: calcola l'utilizzo CPU del processo da `/proc/<pid>/stat` e il load average di sistema (`load1`) ogni 5 secondi.

## v1.2.11 — 2026-10-26

### 🇬🇧 English

- **Video Diagnostic Telemetry & Jitter Analysis**:
  - Source frame rate monitoring: tracks incoming RTP packets and counts video frames using RTP marker bit (`0x80`), logging `src_fps` and `max_pkt_gap_ms` every 5 seconds.
  - FFmpeg MJPEG gap tracking: measures inter-frame delivery intervals, calculating maximum and 95th-percentile gaps (`max_gap_ms`, `p95_gap_ms`) to detect decoder stuttering.
  - MJPEG streaming telemetry: tracks served frames to HTTP clients and inter-write send intervals (`max_send_gap_ms`) including network write/drain await latency in `camera.py`.
  - FFmpeg command logging: logs sanitized FFmpeg spawn command line at debug level.

### 🇮🇹 Italiano

- **Telemetria Diagnostica Frame Video e Analisi Jitter**:
  - Monitoraggio frame rate sorgente: analizza i pacchetti RTP in ingresso rilevando i frame video tramite RTP marker bit (`0x80`), registrando `src_fps` e `max_pkt_gap_ms` ogni 5 secondi.
  - Tracciamento intervalli MJPEG FFmpeg: calcola l'intervallo tra fotogrammi consecutivi estratti da FFmpeg con valori massimo e 95° percentile (`max_gap_ms`, `p95_gap_ms`) per diagnosticare scatti e jitter nel decoder.
  - Telemetria streaming MJPEG: traccia i frame inviati ai client HTTP e l'intervallo massimo tra scritture consecutive (`max_send_gap_ms`), includendo la latenza di await di write/drain in `camera.py`.
  - Log comando FFmpeg: registra a livello debug la riga di comando sanitizzata di avvio processo FFmpeg.

## v1.2.10 — 2026-10-26

### 🇬🇧 English

- **High-Performance 25 FPS Video & Real-Time MJPEG Streaming**:
  - Upgraded video target rate from 15 FPS to 25 FPS (`MJPEG_TARGET_FPS = 25`) in FFmpeg video filter pipeline.
  - Intercom card switches to native Home Assistant MJPEG video stream (`camera_proxy_stream`) during active calls and monitoring instead of snapshot polling.
  - Ultra-responsive UDP relay loop: yields immediately (`asyncio.sleep(0)`) when RTP video packets arrive and applies minimal backoff only when socket is empty, eliminating artificial forwarding latency.
  - Server-side MJPEG stream deduplication: guarantees each decoded frame is served exactly once (`next_seq > last_seq`), preventing stale duplicate frames during stream timeouts.

### 🇮🇹 Italiano

- **Video ad Alte Prestazioni a 25 FPS e Streaming MJPEG Nativo**:
  - Incrementato il frame rate video da 15 a 25 FPS (`MJPEG_TARGET_FPS = 25`) nella pipeline di decodifica FFmpeg.
  - Card citofonica aggiornata per usare lo stream MJPEG nativo di Home Assistant (`camera_proxy_stream`) durante chiamate e monitoraggio attivo al posto del polling snapshot.
  - Loop di relay UDP ad alta reattività: yield immediato (`asyncio.sleep(0)`) alla ricezione di pacchetti RTP video e backoff minimo solo a socket vuoto, eliminando latenze artificiali di inoltro.
  - Deduplicazione frame nello stream MJPEG: ogni nuovo frame decodificato viene servito una sola volta (`next_seq > last_seq`), prevenendo l'invio di frame duplicati o obsoleti sui timeout.

## v1.2.9 — 2026-10-26

### 🇬🇧 English

- **Media & Signaling Diagnostic Debug Telemetry**:
  - Added low-frequency, non-invasive `_LOGGER.debug` counters (every 5 seconds) for inbound SRTP video packets and byte rates.
  - Added real-time MJPEG frame counter and instantaneous FPS rate logging in the frame extractor loop.
  - Added audio RX packet counter logging and audio TX queued vs. sent metrics in SIP session and WebSocket streaming APIs.
  - Added session startup diagnostics for local and remote audio/video ports and negotiated SDP audio payload types.
  - Enhanced remote SIP `BYE` handling with safe header diagnostics (such as `Reason`, `CSeq`, `User-Agent`) without credentials or sensitive data.
  - No functional changes.

### 🇮🇹 Italiano

- **Diagnostica e Telemetria Debug per Flussi Multimediali e Segnalazione**:
  - Aggiunti contatori diagnostici `_LOGGER.debug` a bassa frequenza (ogni 5 secondi) per pacchetti e byte SRTP video in ingresso.
  - Aggiunto conteggio frame JPEG estratti con calcolo del rate FPS istantaneo nel loop di decodifica MJPEG.
  - Aggiunto conteggio pacchetti audio RX e tracciamento frame TX accodati rispetto a trasmessi nella sessione SIP e nelle API WebSocket audio.
  - Aggiunti log di avvio sessione con porte locali/remote audio e video e payload type SDP audio negoziato.
  - Migliorato il tracciamento dei messaggi SIP `BYE` remoti registrando gli header informativi (`Reason`, `CSeq`, `User-Agent`) senza esporre credenziali o dati sensibili.
  - Nessuna variazione funzionale.

## v1.2.8 — 2026-10-25

### 🇬🇧 English

- **Lovelace Card UI Streamlining**:
  - Removed redundant duplicate "Chiudi" hangup button (`#btnHangup`) during outdoor station video monitoring sessions, preserving a single clean close action via `#btnCallIntercom`.
  - Completely removed the video feed overlay banner (`#callerBanner`) and its styles, providing a 100% unobstructed, crystal-clear camera view across all card states.

### 🇮🇹 Italiano

- **Snellimento Interfaccia Card Lovelace**:
  - Rimosso il doppio pulsante "Chiudi" in alto (`#btnHangup`) durante le sessioni di monitoraggio del posto esterno, mantenendo un unico e chiaro comando di chiusura tramite `#btnCallIntercom`.
  - Rimossa completamente la sovraimpressione video (`#callerBanner`) e i relativi stili, offrendo una vista telecamera pulita al 100% e priva di ostacoli visivi in tutti gli stati della card.

## v1.2.7 — 2026-10-25

### 🇬🇧 English

- **Dynamic Intercom Call Button & Hangup Toggle**:
  - Dynamically switches the intercom call button (`#btnCallIntercom`, "Chiama") into a red hangup button ("Chiudi" / "Termina" / "Rifiuta") during active call or monitoring sessions (`_inCall`).
  - Pressing the button while in a call triggers `_hangup()`, preventing accidental duplicate call requests.
  - Automatically disables the intercom address book selector (`#intercomSelect`) during active sessions and disables both controls during the connection phase (`loading`).

### 🇮🇹 Italiano

- **Commutazione Dinamica Tasto Chiamata Intercom e Chiusura**:
  - Commutazione dinamica del pulsante `#btnCallIntercom` ("Chiama") in un pulsante rosso di chiusura ("Chiudi" / "Termina" / "Rifiuta") durante una chiamata o sessione di monitoraggio attiva (`_inCall`).
  - La pressione del pulsante durante la chiamata invoca `_hangup()`, prevenendo l'invio accidentale di chiamate duplicate.
  - Disabilitazione automatica del selettore rubrica `#intercomSelect` durante le sessioni attive e disabilitazione di entrambi i controlli durante la fase di connessione (`loading`).

## v1.2.6 — 2026-10-25

### 🇬🇧 English

- **SIP Session Liveness, Remote BYE Listener & 2-Wire Bus Cooldown**:
  - Fixed SIP session lockups (`TimeoutError` / `603 Decline`) occurring after closing a video stream or reopening the Android Companion App.
  - Implemented RTP packet liveness tracking (`last_rtp_ts`) to proactively detect dead media channels.
  - Added background listener for remote SIP `BYE` messages to promptly terminate sessions when the outdoor station or server ends the dialog.
  - Added automatic cleanup of orphaned SIP sessions if no client frame reads occur for 20 seconds.
  - Enforced a mandatory 3.0-second 2-wire bus cooldown interval between consecutive SIP sessions, preventing OpenSIPS re-invite rejections while the physical bus discharges.
- **Mobile Companion App Lifecycle & Request Abort**:
  - Eliminated Lovelace *"Configuration error"* (`Errore di configurazione`) dialogs when switching or backgrounding the Android Companion App while video is playing.
  - Integrated `AbortController` to cancel in-flight HTTP frame fetches immediately upon disconnect.
  - Hooked `visibilitychange` and `disconnectedCallback` events in `ave-video44-card.js` for graceful session hangup and stream teardown.
- **15 FPS Smooth Live Video**:
  - Increased video playback rate from ~3 FPS to a smooth 15 FPS.
  - Optimized FFmpeg pipeline parameters (`fps=15`, `-fflags nobuffer -flags low_delay`).
  - Tuned the card's asynchronous frame rendering loop to a 65ms pipelined cadence.
- **Low-Latency Gate & Door Cold Unlock**:
  - Drastically reduced cold unlock latency on 2-wire installations by waiting only for the SIP `200 OK` handshake (`wait_for_sip_connected`) followed by a brief 0.35s bus stabilization delay, rather than awaiting full H.264 video frame decoding.

### 🇮🇹 Italiano

- **Tracciamento Liveness SIP, Ascolto BYE Remoto e Cooldown Bus 2 Fili**:
  - Risolti i blocchi della sessione SIP (`TimeoutError` / `603 Decline`) che si verificavano dopo la chiusura dello stream video o alla riapertura dell'app Android.
  - Introdotto il tracciamento della liveness dei pacchetti RTP (`last_rtp_ts`) per rilevare tempestivamente la caduta dei canali multimediali.
  - Implementato l'ascolto in background dei messaggi SIP `BYE` remoti per rilasciare immediatamente il dialogo quando il posto esterno o il server chiudono la chiamata.
  - Aggiunto l'auto-rilascio delle sessioni orfane dopo 20 secondi di inattività delle letture dei frame da parte dei client.
  - Introdotto un intervallo di cooldown obbligatorio di 3.0 secondi sul bus 2 fili tra sessioni SIP consecutive, evitando che OpenSIPS rifiuti nuovi inviti mentre il bus fisico si scarica.
- **Ciclo di Vita Companion App Mobile e Abort delle Richieste**:
  - Eliminato il popup Lovelace *"Errore di configurazione"* causato dalla chiusura e riapertura dell'app Companion Android durante lo streaming attivo.
  - Integrato `AbortController` in `ave-video44-card.js` per annullare istantaneamente le richieste HTTP di frame in volo al momento della disconnessione.
  - Gestiti gli eventi `visibilitychange` e `disconnectedCallback` per eseguire un hangup pulito e terminare lo stream alla messa in background dell'app.
- **Video Live Fluido a 15 FPS**:
  - Incrementata la fluidità dello streaming video live da circa 3 FPS a 15 FPS stabili.
  - Ottimizzati i parametri FFmpeg (`fps=15`, `-fflags nobuffer -flags low_delay`).
  - Ottimizzato il loop asincrono di rendering dei frame nella card Lovelace a un intervallo di 65 ms.
- **Sblocco Cancello e Cancelletto a Bassa Latenza da Riposo**:
  - Ridotta drasticamente la latenza di sblocco a riposo (cold unlock) sui sistemi a 2 fili attendendo unicamente il `200 OK` del SIP (`wait_for_sip_connected`) e una breve stabilizzazione del bus di 0.35s, invece di attendere la decodifica del flusso video completo.

## v1.2.5 — 2026-10-25

### 🇬🇧 English

- **2-Wire Bus Relay Unlock via `commandDevice` (`functionId="23"` / `"24"`) & Auto-Wake Handshake**:
  - Fixed failure to actuate Pedestrian Gate (Lock 1) and Driveway Gate (Lock 2) on 2-wire `TS-SMART` indoor monitors (`VI2F-PIT7WF`, `TS-SMART7xx`, `TS-SMART10xx`, `protocol="0"`).
  - Implemented the proprietary cloud command endpoint `POST /smarthome/api/device/command/control` extracted from Android bytecode (`LinphoneTalkBack.unlock`):
    - Pedestrian gate unlock: `functionId="23"` with JSON payload `value='{"outDoorNumber":"1","lockStatus":1}'`.
    - Driveway sliding gate unlock: `functionId="24"` with JSON payload `value='{"outDoorNumber":"1","lockStatus":1}'`.
  - Added temporary SIP/SRTP auto-wake handshake: when an unlock command is initiated in idle state (`call_state === "idle"`), the integration briefly wakes the unpowered 2-wire outdoor station to energize its internal relay coil on the bus before pulsing the unlock command.
- **In-Call Dual Unlock Controls (`ave-video44-card.js`)**:
  - Added the **Apri Cancello** (Driveway Gate) button during active video monitoring and call states, providing direct dual-lock control alongside **Apri Cancelletto** (Pedestrian Gate).

### 🇮🇹 Italiano

- **Sblocco Relè Bus 2 Fili via `commandDevice` (`functionId="23"` / `"24"`) e Handshake di Auto-Risveglio**:
  - Risolto il mancato azionamento di Cancelletto (Serratura 1) e Cancello Carraio (Serratura 2) sui monitor `TS-SMART` a 2 fili (`VI2F-PIT7WF`, `TS-SMART7xx`, `TS-SMART10xx`, `protocol="0"`).
  - Implementato l'endpoint cloud proprietario `POST /smarthome/api/device/command/control` estratto dal bytecode Android (`LinphoneTalkBack.unlock`):
    - Sblocco cancelletto pedonale: `functionId="23"` con payload JSON `value='{"outDoorNumber":"1","lockStatus":1}'`.
    - Sblocco cancello carraio: `functionId="24"` con payload JSON `value='{"outDoorNumber":"1","lockStatus":1}'`.
  - Introdotto l'handshake di auto-risveglio temporaneo via SIP/SRTP: quando il comando apriporta viene impartito a riposo (`idle`), l'integrazione risveglia brevemente il posto esterno per alimentare la bobina del relè sul bus 2 fili prima di trasmettere l'impulso di sblocco.
- **Controlli Doppia Serratura Durante la Chiamata (`ave-video44-card.js`)**:
  - Aggiunto nella card Lovelace il pulsante **Apri Cancello** (carraio) anche durante il monitoraggio video e la conversazione attiva, accanto ad **Apri Cancelletto** (pedonale).

## v1.2.4 — 2026-10-25

### 🇬🇧 English

- **Pipelined TCP SIP Parser & Concurrent Wake Lock**:
  - Fixed TCP framing bug in `CloudSipMediaSession._read_sip_msg()` that dropped subsequent SIP frames when multiple messages (`100 Giving it a try`, `180 Ringing`, and `200 OK`) arrived packed in the same TCP segment.
  - Maintained consistent `Call-ID` and `tag` values across SIP `REGISTER` challenges and authentication responses.
  - Introduced an `asyncio.Lock` in `async_wake_camera` to serialize concurrent OpenSIPS connection attempts from rapid button taps.
- **Mobile WebView / VPN Frame Loop & Outbound Intercom Routing**:
  - Replaced native `multipart/x-mixed-replace` on `<img class="hidden">` with an asynchronous `fetch` -> `Blob` -> `URL.createObjectURL` frame loop against `/api/camera_proxy/`, eliminating black screen stalls on Android WebView / iOS Companion apps and WireGuard/Tailscale VPN connections where `onload` failed to fire.
  - Fixed intercom call button target matching for entries formatted like `"1 (Citofono)"` in `select.rubrica_interni`.
  - Hidden the *"Rispondi"* (Answer) button during outgoing call states (`call_state === "ringing"` when initiated locally).

### 🇮🇹 Italiano

- **Parser SIP TCP Pipelined e Lock di Risveglio Concorrente**:
  - Risolto il bug di framing TCP in `CloudSipMediaSession._read_sip_msg()` che scartava i messaggi SIP successivi quando `100 Giving it a try`, `180 Ringing` e `200 OK` giungevano concatenati all'interno del medesimo segmento TCP.
  - Mantenuti `Call-ID` e `tag` coerenti durante la procedura di challenge-response per la registrazione SIP (`REGISTER`).
  - Introdotto un `asyncio.Lock` in `async_wake_camera` per serializzare i tentativi di connessione concorrenti verso OpenSIPS a fronte di tocchi rapidi e ripetuti.
- **Rendering Frame Loop con Blob URL per WebView Mobile/VPN e Routing Interfono in Uscita**:
  - Sostituito lo streaming diretto `multipart/x-mixed-replace` su tag `<img class="hidden">` con un loop asincrono `fetch` -> `Blob` -> `URL.createObjectURL` su `/api/camera_proxy/`, risolvendo il problema del riquadro nero su Android WebView, iOS Companion app e VPN (WireGuard/Tailscale) in cui l'evento `onload` non veniva scatenato.
  - Corretto il parsing dell'estensione citofonica per voci di rubrica con formato `"1 (Citofono)"` sul pulsante *Chiama*.
  - Nascosto il pulsante *Rispondi* durante le chiamate in uscita avviate dalla postazione interna.

## v1.2.3 — 2026-10-25

### 🇬🇧 English

- **Frontend-Backend Stream Synchronization & Multipart Boundary Fix**:
  - Resolved race condition when clicking *"Attiva Video"* in `ave-video44-card.js`: the frontend previously opened `/api/camera_proxy_stream` before the Cloud SIP/SRTP handshake settled, resulting in `HTTP 502 Bad Gateway`.
  - Added `async_wait_for_wake` synchronization in `AveVideo44Camera` to hold stream initialization until the media session state transitions from standby to active.
  - Aligned the MJPEG stream boundary to Home Assistant Core's native `multipart/x-mixed-replace; boundary=--frameboundary` specification.
  - Eliminated superfluous `control_monitoring` API calls (port 8322 RTSPS) for 2-wire Cloud SIP `TS-SMART` systems (`protocol="0"`).
- **Non-Blocking SDP I/O & Intercom Self-URI Filtering**:
  - Moved temporary SDP descriptor file I/O to `asyncio.to_thread`, preventing event loop blocking warnings during SIP media session bootstrap.
  - Filtered the indoor monitor's own SIP proxy URI from intercom auto-discovery to prevent loopback entries in `select.rubrica_interni`.

### 🇮🇹 Italiano

- **Sincronizzazione Stream Frontend-Backend e Allineamento Boundary Multipart**:
  - Risolta la race condition al click su *"Attiva Video"* in `ave-video44-card.js`: il frontend tentava di aprire `/api/camera_proxy_stream` prima del completamento dell'handshake SIP/SRTP ricevendo `HTTP 502 Bad Gateway`.
  - Aggiunto il coordinamento asincrono `async_wait_for_wake` su `AveVideo44Camera` per attendere che la sessione multimediale sia pienamente stabilita prima di servire i frame.
  - Allineato il boundary del flusso MJPEG allo standard nativo di Home Assistant Core (`multipart/x-mixed-replace; boundary=--frameboundary`).
  - Eliminata la chiamata superflua a `control_monitoring` (porta 8322 RTSPS) per i dispositivi Cloud SIP serie `TS-SMART` (`protocol="0"`).
- **I/O SDP Non Bloccante e Filtraggio Self-URI Rubrica Interfono**:
  - Spostata la scrittura su disco del descrittore SDP temporaneo su `asyncio.to_thread` per eliminare i warning di blocco dell'event loop di Home Assistant.
  - Filtrato l'URI SIP proxy del monitor stesso durante l'auto-discovery della rubrica interfono, evitando voci di loopback in `select.rubrica_interni`.

## v1.2.2 — 2026-10-25

### 🇬🇧 English

- **Cloud SIP + SRTP H.264 Video Engine (`CloudSipMediaSession`)**:
  - Fixed live video streaming for 2-wire bus `TS-SMART` indoor monitors (`VI2F-PIT7WF`, `TS-SMART7xx`, `TS-SMART10xx`, `protocol="0"`), which do not support RTSPS on port 8322 but require authenticated SIP `INVITE` signaling to `eu.open-sips.gvs-icloud.com:5060`.
  - Implemented the 14 proprietary GVS/AVE custom SIP headers, including mandatory `enableVideo: 1`, `proxyDeviceId`, and `proxyFlag: 1`.
  - Mandatory SRTP negotiation (`RTP/SAVP` with `AES_CM_128_HMAC_SHA1_80` crypto attribute) for secure real-time media ingestion.
  - Symmetric RTP NAT hole-punching: transmits initial probe packets to establish bi-directional firewall pinholes so the cloud media server can deliver inbound H.264 RTP packets to Home Assistant.
  - Low-latency H.264 Annex-B depacketization and FFmpeg `image2pipe` transcoding directly into JPEG frames.
- **Camera Entity Instant MJPEG & Still Frame**:
  - `AveVideo44Camera` now delivers instant JPEG frames decoded directly from the active SIP/SRTP session for both live `multipart/x-mixed-replace` streaming in the Bubble Card and `async_camera_image` snapshot requests.
- **MQTT TLS Port 18883 & Home Topic Subscriptions**:
  - Updated cloud MQTTS connection to port `18883` and added subscriptions to plant-level topics `smarthome/device/{homeId}` and `smarthome/device/status/{homeId}` for reliable ring and monitoring state event delivery.

### 🇮🇹 Italiano

- **Cloud SIP + SRTP H.264 Video Engine (`CloudSipMediaSession`)**:
  - Risolto lo streaming video sui videocitofoni 2 fili serie `TS-SMART` (`VI2F-PIT7WF`, `TS-SMART7xx`, `TS-SMART10xx`, `protocol="0"`), i quali non utilizzano RTSPS sulla porta `8322` ma richiedono una sessione SIP `INVITE` autenticata verso `eu.open-sips.gvs-icloud.com:5060`.
  - Implementati i 14 header SIP proprietari GVS/AVE, incluso `enableVideo: 1` obbligatorio, `proxyDeviceId` e `proxyFlag: 1`.
  - Negoziazione SRTP obbligatoria (`RTP/SAVP` con suite `AES_CM_128_HMAC_SHA1_80`) per l'acquisizione sicura dei flussi multimediali in tempo reale.
  - NAT hole-punching RTP simmetrico: invio di pacchetti probe iniziali per aprire i varchi nei firewall stateful e router NAT, consentendo al media server cloud di instradare i pacchetti RTP H.264 verso Home Assistant.
  - Depacketizzazione H.264 Annex-B e decodifica a bassissima latenza tramite FFmpeg `image2pipe` direttamente in frame JPEG continui.
- **Camera Entity Instant MJPEG & Still Frame**:
  - `AveVideo44Camera` serve ora istantaneamente i frame JPEG decodificati dalla sessione SIP/SRTP sia per lo streaming live `multipart/x-mixed-replace` nella Bubble Card sia per gli snapshot `async_camera_image`.
- **Porta MQTT TLS 18883 e Sottoscrizioni Topic di Impianto**:
  - Aggiornata la connessione MQTTS cloud sulla porta `18883` e introdotte le sottoscrizioni ai topic di impianto `smarthome/device/{homeId}` e `smarthome/device/status/{homeId}` per la ricezione tempestiva degli eventi di suoneria e monitoraggio.

## v1.2.1 — 2026-10-25

### 🇬🇧 English

- **Fixed Cold F5 Reload Configuration Error on `Videocitofono` Dashboard**:
  - Resolved `"Errore di configurazione: Elemento personalizzato inesistente: ave-video44-card"` warning on browser F5 reload by using a standard Lovelace view layout with single-card desktop expansion (`max-width: 780px`) instead of `panel: true` (`hui-panel-view`), ensuring Home Assistant's `ll-rebuild` event is reliably dispatched once custom element scripts finish evaluating.
  - Implemented non-blocking executor thread offloading (`hass.async_add_executor_job`) for storage dashboard synchronization to prevent event loop blocking.
- **Fixed Idle Video Viewport & Camera Wake Control Visibility**:
  - Added strict `isVideoActive` guard ensuring the idle standby graphic (`#videoPlaceholder`) is not prematurely hidden by snapshot image attempts when the 2-wire camera is unpowered.
  - Added an interactive "Attiva Video" bubble button directly inside `#videoPlaceholder` allowing one-tap camera wake-up directly from the video area.
  - Wrapped hangup button text inside a dedicated `#hangupLabel` element to preserve the telephone hangup icon across call lifecycle transitions.

### 🇮🇹 Italiano

- **Risolto Errore di Configurazione su Ricarica F5 della Dashboard `Videocitofono`**:
  - Risolto il messaggio `"Errore di configurazione: Elemento personalizzato inesistente: ave-video44-card"` al ricaricamento forzato della pagina (F5) migrando la vista della plancia da `panel: true` (`hui-panel-view`) a una vista standard con espansione singola scheda centrata a 780px, garantendo la ricezione costante dell'evento `ll-rebuild` dopo l'inizializzazione dello script nel browser.
  - Sincronizzazione non bloccante della plancia in `.storage` demandata al thread executor (`hass.async_add_executor_job`) per salvaguardare la reattività dell'event loop.
- **Correzione Viewport Video a Riposo e Controllo Risveglio Telecamera**:
  - Introdotto il controllo `isVideoActive` per evitare che tentativi di caricamento di `cameraStreamImg` nascondano erroneamente il placeholder a riposo (`#videoPlaceholder`) quando la telecamera a 2 fili è disalimentata.
  - Inserito un pulsante a bolla interattivo "Attiva Video" direttamente all'interno dell'area `#videoPlaceholder` per risvegliare il posto esterno con un tocco sullo schermo.
  - Isolato il testo del pulsante di chiusura chiamata in `#hangupLabel` per preservare stabilmente l'icona del ricevitore telefonico durante le transizioni di stato.

## v1.2.0 — 2026-10-25

### 🇬🇧 English

- **Live RTSPS Cloud Video Streaming & FFmpeg Camera Proxy**:
  - Implemented secure TLS RTSPS live video streaming (`rtsps://{user}:{pwd}@{domain}:8322/stream/1/{deviceId}/0/{targetNum}`) using cloud basic credentials and dedicated port 8322.
  - Dynamically updates active stream endpoints on MQTT `"code": "monitoring"` events (`value.result.serverUrl`).
  - Added FFmpeg MJPEG proxy in `camera.py` (`-rtsp_transport tcp`) for snapshots and live streams, returning `None` when idle to prevent stream errors while 2-wire hardware is unpowered.
  - Graceful monitoring session teardown: sends `action: 3` via `POST /smarthome/api/device-monitoring/monitoring` upon call hangup or monitoring preview closure.
- **Bubble Card UI Redesign & Customizable Card Title (`ave-video44-card.js`)**:
  - Complete card interface redesign inspired by modern **Bubble Card** principles: pill card container (`border-radius: 28px`), circular icon bubbles (`border-radius: 50%`) inside full-pill action buttons (`.bubble-pill-btn`, `border-radius: 999px`), floating status badges, and rounded 16:9 video frame (`border-radius: 22px`).
  - Customizable title (`config.title` / `Titolo Card`), configurable both in YAML and via the visual card editor (`ave-video44-card-editor`, default `"AVE Video V44"`).
  - Responsive multi-device layout: desktop grid (`repeat(auto-fit, minmax(200px, 1fr))`) and mobile-optimized layout constrained to `max-width: 780px` in panel view.
  - Clean video loading states: keeps `<video id="liveVideo">` hidden while empty and automatically retries `cameraStreamImg` during 2-wire wake-up delays.
- **Optional `Videocitofono` Sidebar Dashboard Toggle (`enable_sidebar_panel`)**:
  - Added `enable_sidebar_panel` toggle (default `True`) in Integration Options (**Settings -> Devices & Services -> AVE Video V44 -> Configure -> General settings**).
  - Allows users to show or hide the dedicated `Videocitofono` panel dashboard in the Home Assistant sidebar navigation.
- **On-Demand Camera Wake Button (`button.*_attiva_telecamera` / `wake_camera`) & Lovelace Card Monitor Control**:
  - Added an enabled-by-default Camera Wake button (`button.attiva_telecamera` / `button.posto_esterno_attiva_telecamera`) allowing users to power up and stream the 2-wire outdoor doorstation camera on demand.
  - In 2-wire bus installations, outdoor doorstation cameras are powered down when idle to conserve energy. Waking the camera dispatches `POST /smarthome/api/device-monitoring/monitoring` with `action: 1` (`resolutionLevel: 0`, `monitoringDeviceNumber`), returning an active session `callId`, setting state to `monitoring`, and dynamically acquiring the live RTSP stream URL.
  - The bundled Lovelace card includes an `"Attiva Video"` (`#btnMonitor`) idle control button, triggering on-demand live video with a single click.
- **1-Click Intercom Auto-Discovery & Startup Seeding (`OptionsFlow` & Coordinator)**:
  - Added 1-click **Intercom Auto-Discovery** (`Scopri automaticamente interni e posti esterni (Auto-Discovery)`) as the primary option in integration options (**Settings -> Devices & Services -> AVE Video V44 -> Configure**).
  - Automatically queries `user-current-home`, `monitoring-list`, and local UDP 8300 broadcasts to extract and register room units, extensions (`deviceIntercomInfo`), and doorstation relays (`extraConfig`).
  - Automatically seeds `intercom_book` on startup if empty, immediately providing functional extension listings in `select.rubrica_interni`.
- **Immutable Cache-Bypass Card Static Path (`/ave_video44_card/ave-video44-card.js`)**:
  - Switched the primary Lovelace card static path to `/ave_video44_card/ave-video44-card.js?v=1.2.0` with `cache_headers=False` (retaining backward-compatible alias at `/ave_video44_frontend/`).
  - Eliminates persistent caching issues in mobile Companion App WebViews and Service Workers, ensuring instant delivery of card updates.

### 🇮🇹 Italiano

- **Streaming Cloud Live RTSPS e Proxy Telecamera FFmpeg**:
  - Implementato lo streaming live sicuro TLS RTSPS (`rtsps://{user}:{pwd}@{domain}:8322/stream/1/{deviceId}/0/{targetNum}`) tramite credenziali cloud basic e porta dedicata 8322.
  - Sincronizzazione dinamica dell'endpoint di streaming con gli eventi MQTT `"code": "monitoring"` (`value.result.serverUrl`).
  - Aggiunto proxy FFmpeg MJPEG in `camera.py` (`-rtsp_transport tcp`) per snapshot e streaming live, con restituzione di `None` a riposo per azzerare gli errori di connessione quando il posto esterno a 2 fili è spento.
  - Rilascio corretto della sessione di monitoraggio: invio di `action: 3` via `POST /smarthome/api/device-monitoring/monitoring` alla chiusura dell'anteprima o al termine della conversazione.
- **Riprogettazione Grafica Bubble Card e Titolo Personalizzabile (`ave-video44-card.js`)**:
  - Interfaccia della card completamente ridisegnata ispirata ai canoni estetici **Bubble Card**: contenitore a pillola (`border-radius: 28px`), icone circolari a bolla (`border-radius: 50%`) all'interno dei pulsanti d'azione a pillola (`.bubble-pill-btn`, `border-radius: 999px`), badge di stato fluttuante e viewport video 16:9 arrotondato (`border-radius: 22px`).
  - Titolo della card personalizzabile (`config.title` / `Titolo Card`), modificabile sia da YAML che dall'editor visuale (`ave-video44-card-editor`, predefinito `"AVE Video V44"`).
  - Layout responsive desktop/mobile: griglia desktop (`repeat(auto-fit, minmax(200px, 1fr))`) e ottimizzazione per schermi mobile con larghezza massima limitata a `780px` in visualizzazione pannello (`panel`).
  - Gestione fluida degli stati di caricamento: elemento video nascosto se privo di sorgente e tentativi automatici di ricaricamento di `cameraStreamImg` durante il transitorio di accensione del posto esterno.
- **Controllo Visibilita Dashboard Laterale `Videocitofono` (`enable_sidebar_panel`)**:
  - Nuova opzione `enable_sidebar_panel` (abilitata per impostazione predefinita) in Opzioni Integrazione (**Impostazioni -> Dispositivi e Servizi -> AVE Video V44 -> Configura -> Impostazioni generali**).
  - Consente di mostrare o nascondere la plancia `Videocitofono` nella barra laterale di navigazione di Home Assistant.
- **Pulsante di Risveglio Telecamera On-Demand (`button.*_attiva_telecamera` / `wake_camera`) e Controllo Monitor su Card Lovelace**:
  - Aggiunta un'entità pulsante abilitata per impostazione predefinita (`button.attiva_telecamera` / `button.posto_esterno_attiva_telecamera`) per accendere e visualizzare su richiesta la telecamera del posto esterno a 2 fili.
  - Negli impianti bus a 2 fili le telecamere dei posti esterni sono spente a riposo per risparmio energetico. La pressione del pulsante invia la richiesta cloud `POST /smarthome/api/device-monitoring/monitoring` con `action: 1`, ottenendo l'ID sessione `callId`, portando lo stato su `monitoring` e abilitando dinamicamente il flusso RTSP live.
  - La card Lovelace integrata include ora il pulsante di visualizzazione a riposo `"Attiva Video"` (`#btnMonitor`), avviando lo streaming istantaneamente con un clic.
- **Auto-Discovery Interfoni a 1 Clic e Auto-Seeding all'Avvio (`OptionsFlow` e Coordinator)**:
  - Aggiunta la procedura a 1 clic **Scopri automaticamente interni e posti esterni (Auto-Discovery)** come prima scelta nelle opzioni dell'integrazione (**Impostazioni -> Dispositivi e Servizi -> AVE Video V44 -> Configura**).
  - Scansiona e rileva automaticamente gli interni, le estensioni (`deviceIntercomInfo`) e i posti esterni (`extraConfig`) tramite API cloud e broadcast UDP locali sulla porta 8300.
  - Popolamento automatico (auto-seeding) della rubrica `intercom_book` all'avvio dell'integrazione se vuota, garantendo la disponibilità immediata dei contatti in `select.rubrica_interni`.
- **Nuovo Percorso Risorsa Card Anti-Cache (`/ave_video44_card/ave-video44-card.js`)**:
  - Modificato il percorso statico primario della card Lovelace in `/ave_video44_card/ave-video44-card.js?v=1.2.0` con `cache_headers=False` (mantenendo l'alias retrocompatibile su `/ave_video44_frontend/`).
  - Risolve definitivamente i problemi di caching ostinato delle WebView mobile (Home Assistant Companion App) e dei Service Worker del browser.

## v1.1.2 — 2026-10-25

### 🇬🇧 English

- **Fixed Lovelace Dashboard Custom Element Error (`Custom element doesn't exist: ave-video44-card`)**:
  - Resolved missing card in Home Assistant's Visual Card Picker (searching for `"ave"`) and `Custom element doesn't exist` dashboard warnings.
  - Integration setup (`async_setup_entry`) now invokes `_async_register_card(hass)` directly to register `/ave_video44_frontend/ave-video44-card.js?v=1.1.2` as a JavaScript module (`res_type: "module"`) inside Home Assistant's Lovelace Storage resource registry (`lovelace.resources`), guaranteeing reliable loading across dashboard reloads and mobile app sessions.
- **Idempotent Frontend Custom Element & Visual Card Registration**:
  - Added guards with `customElements.get("ave-video44-card")` and duplicate checks on `window.customCards` array in `ave-video44-card.js` to ensure clean, error-free reloads without browser console warnings.

### 🇮🇹 Italiano

- **Risolto Errore Lovelace Custom Element (`Custom element doesn't exist: ave-video44-card`)**:
  - Risolta la mancata visualizzazione della card nel selettore visuale delle schede (cercando `"ave"`) e l'errore `Custom element doesn't exist` nelle dashboard Lovelace.
  - L'avvio dell'integrazione (`async_setup_entry`) richiama ora direttamente `_async_register_card(hass)` registrando programmaticamente l'URL `/ave_video44_frontend/ave-video44-card.js?v=1.1.2` come modulo JavaScript (`res_type: "module"`) nel registro risorse Lovelace (`lovelace.resources`), garantendo il caricamento immediato anche su app Companion e riavvii.
- **Registrazione Idempotente dell'Elemento e della Card Visuale**:
  - Introdotti controlli di protezione con `customElements.get("ave-video44-card")` e verifica duplicati su `window.customCards` in `ave-video44-card.js` per prevenire errori di doppia definizione e warning nella console del browser.

## v1.1.1 — 2026-10-25

### 🇬🇧 English

- **Fixed RTSP Connection Refused on 2-Wire Cloud Indoor Monitors (`TS-SMART`)**:
  - Resolved `Error opening stream (Connection refused, rtsp://127.0.0.1:554/live/sub)` on 2-wire bus outdoor doorstations when connected via cloud indoor monitors.
  - In 2-wire installations, outdoor station cameras are physically powered down and inactive during idle states. `camera.py` now returns `None` from `get_rtsp_url()` and `stream_source()` when idle, preventing Home Assistant stream workers from repeatedly spamming connection attempts to inactive local endpoints.
  - Dynamically enables `CameraEntityFeature.STREAM` only when an active RTSP/RTSPS stream URL is actually available.
- **Added Cloud Video Monitoring Endpoints (`core/api.py`)**:
  - Implemented `get_monitoring_list()` and `control_monitoring()` cloud REST API endpoints matching the AVE/GVS cloud protocol, allowing on-demand activation of video streams.
- **Added Offline Device Registry Fallback in Coordinator (`coordinator.py`)**:
  - Added graceful fallback handling in `DataUpdateCoordinator` so device entities remain properly initialized in the Home Assistant registry even if cloud authentication or devices are temporarily unreachable during initial startup.

### 🇮🇹 Italiano

- **Risolto Errore di Connessione RTSP Rifiutata sui Monitor Cloud a 2 Fili (`TS-SMART`)**:
  - Risolto l'errore `Error opening stream (Connection refused, rtsp://127.0.0.1:554/live/sub)` che si verificava con posti esterni su bus 2 fili connessi tramite monitor interno cloud.
  - Negli impianti a 2 fili le telecamere dei posti esterni sono fisicamente spente e disalimentate quando a riposo. L'entità `camera.py` restituisce ora `None` da `get_rtsp_url()` e `stream_source()` in stato di idle, impedendo ai worker di Home Assistant di effettuare tentativi continui di connessione su endpoint locali non raggiungibili.
  - Abilitazione dinamica di `CameraEntityFeature.STREAM` solo ed esclusivamente quando è disponibile un URL di streaming RTSP/RTSPS attivo.
- **Aggiunti Endpoint Cloud di Monitoraggio Video (`core/api.py`)**:
  - Implementati gli endpoint REST cloud `get_monitoring_list()` e `control_monitoring()` conformi al protocollo AVE/GVS, consentendo l'attivazione video su richiesta dal cloud.
- **Aggiunto Fallback Offline nel Registro Dispositivi del Coordinator (`coordinator.py`)**:
  - Gestione resiliente dello stato offline nel `DataUpdateCoordinator`: le entità e i dispositivi rimangono registrati e coerenti nel registro di Home Assistant anche in caso di disconnessione temporanea o mancata risposta cloud durante l'avvio.

## v1.1.0 — 2026-10-25

### 🇬🇧 English

- **Disabled Duplicate Unlock Button Entities (`Apriporta Pedonale` / `Apriporta Carraio`) by Default**:
  - The instantaneous pulse unlock buttons (`button.apriporta_pedonale`, `button.apriporta_carraio`) are now disabled by default in the Home Assistant Entity Registry (`_attr_entity_registry_enabled_default = False`) to prevent UI clutter and confusion.
  - The dedicated lock entities (`lock.serratura_pedonale`, `lock.cancello_carraio`) provide state feedback and pulse timing. Existing installations are automatically migrated on integration startup without breaking user configurations.
- **Guided Intercom Phonebook Wizard in Integration Options (`OptionsFlow`)**:
  - Replaced error-prone raw comma-separated string formatting with an intuitive step-by-step wizard in **Settings -> Devices & services -> AVE Video V44 -> Configure**:
    - **Add/Edit Intercom Contact**: Input friendly Room Name (e.g. `"Taverna"`) and Hardware Extension/IP/SIP Address (e.g. `"0102"` or `"192.168.88.52"`).
    - **Remove Intercom Contact**: Simple single-click dropdown selection to delete obsolete contacts.
    - **General Settings**: Adjust relay unlock pulse duration (seconds) and preferred video stream (sub-stream vs main-stream).
  - Clean `"Nessun interfono configurato"` default fallback option displayed on `select.destinazione_interfono` when the address book is empty, eliminating the confusing `unknown` state.
- **Zero-YAML Lovelace Card Auto-Registration & Visual Editor**:
  - Automatic frontend resource injection via `add_extra_js_url` with `?v=1.1.0` cache-busting: no manual YAML configuration or manual Lovelace resource registration required.
  - Dynamic entity auto-discovery (`getStubConfig(hass)` and `_autoResolveEntities`): automatically detects camera, locks, and sensors from registered `ave_video44` devices in Home Assistant.
  - Built-in visual card editor (`AveVideo44CardEditor` / `ave-video44-card-editor`) with sanitized DOM property manipulation to guard against XSS.

### 🇮🇹 Italiano

- **Disabilitazione Pulsanti Sblocco Duplicati (`Apriporta Pedonale` / `Apriporta Carraio`) per Impostazione Predefinita**:
  - I pulsanti di apertura impulsiva (`button.apriporta_pedonale`, `button.apriporta_carraio`) sono ora disabilitati per impostazione predefinita nel Registro Entità (`_attr_entity_registry_enabled_default = False`) per evitare duplicazioni visive nella scheda Controlli.
  - Le entità serratura dedicate (`lock.serratura_pedonale`, `lock.cancello_carraio`) gestiscono lo sblocco e il feedback visivo. Le installazioni esistenti vengono migrate automaticamente all'avvio senza alterare le configurazioni personalizzate.
- **Wizard Guidato per la Rubrica Interfoni nelle Opzioni (`OptionsFlow`)**:
  - Sostituita la precedente configurazione a stringa manuale con una procedura guidata passo-passo in **Impostazioni -> Dispositivi e servizi -> AVE Video V44 -> Configura**:
    - **Aggiungi/Modifica contatto interfono**: Inserimento guidato del Nome Locale (es. `"Taverna"`) e Codice/Indirizzo Stanza o IP/SIP (es. `"0102"` o `"192.168.88.52"`).
    - **Rimuovi contatto interfono**: Selezione rapida da menu a tendina per eliminare contatti obsoleti.
    - **Impostazioni generali**: Configurazione della durata impulso relè e del flusso video preferito.
  - Opzione predefinita pulita `"Nessun interfono configurato"` su `select.destinazione_interfono` quando la rubrica è vuota, eliminando lo stato `unknown`.
- **Auto-Registrazione Zero-YAML della Card Lovelace ed Editor Visuale**:
  - Iniezione automatica della risorsa frontend via `add_extra_js_url` con cache-busting `?v=1.1.0`: la card è immediatamente disponibile in **Aggiungi scheda** senza modifiche manuali a `configuration.yaml` o alle risorse Lovelace.
  - Auto-discovery dinamico dei dispositivi ed entità (`getStubConfig(hass)` e `_autoResolveEntities`): configurazione istantanea con rilevamento automatico di telecamera, serrature e sensori associati.
  - Editor visuale interattivo (`AveVideo44CardEditor` / `ave-video44-card-editor`) conforme agli standard di sicurezza DOM per prevenire vulnerabilità XSS.

## v1.0.2 — 2026-10-25

### 🇬🇧 English

- **Fixed AVE/GVS Cloud Cryptographic Signature (`compute_gvs_sign`)**: Corrected HMAC-SHA1 signature computation according to official AVE Android APK v2.1.2 disassembly, applying mandatory Base64 pre-encoding of sorted query parameters prior to HMAC-SHA1 hashing (`base64(HMAC-SHA1(secret, base64(sorted_query_string))).lower()`).
- **Official APK v2.1.2 REST Endpoints Alignment**:
  - Aligned email login to `POST /usercenter/api/uc/loginToGvs/email` using Retrofit `@QueryMap` URL parameters and form-urlencoded body (`@FieldMap`).
  - Added robust response envelope parsing supporting both `"result"` and `"data"` JSON payloads.
  - Added persistent `JSESSIONID` cookie tracking across authenticated cloud requests.
  - Updated plant and device discovery endpoints to `GET /smarthome/api/home/queryHomeList`, `GET /smarthome/api/quick-display-device/user-current-home`, and `GET /smarthome/api/device/getInfo`.
- **Automatic Session & Plant (`homeId`) Self-Healing**: Enhanced `AveVideo44Coordinator` with automatic credential verification and transparent `homeId` recovery for pre-existing configuration entries without requiring integration reconfiguration.
- **Home Assistant 2025/2026 Options Dialog Compatibility Fix**: Fixed `AttributeError: property 'config_entry' of 'AveVideo44OptionsFlow' object has no setter` when opening the integration Configure dialog, respecting Home Assistant Core's read-only `config_entry` property contract.

### 🇮🇹 Italiano

- **Correzione Firma Crittografica Cloud AVE/GVS (`compute_gvs_sign`)**: Corretto il calcolo della firma HMAC-SHA1 in conformità al decompilato dell'APK ufficiale AVE v2.1.2, applicando la codifica Base64 preliminare della query string ordinata prima del digest HMAC-SHA1 (`base64(HMAC-SHA1(secret, base64(sorted_query_string))).lower()`).
- **Allineamento Endpoint REST con APK Ufficiale v2.1.2**:
  - Allineato il login email su `POST /usercenter/api/uc/loginToGvs/email` con separazione dei parametri query (`@QueryMap`) e corpo form-urlencoded (`@FieldMap`).
  - Supportata la doppia decodifica dell'envelope JSON di risposta (`"result"` e `"data"`).
  - Integrata la persistenza del cookie di sessione `JSESSIONID` per tutte le chiamate successive.
  - Aggiornati gli endpoint di discovery impianto e dispositivi a `GET /smarthome/api/home/queryHomeList`, `GET /smarthome/api/quick-display-device/user-current-home` e `GET /smarthome/api/device/getInfo`.
- **Autoriparazione Sessione e Impianto (`homeId`) nel Coordinator**: `AveVideo44Coordinator` ora rileva e ripristina automaticamente sessioni scadute e il parametro `homeId` per voci di configurazione create con versioni precedenti, senza richiedere la riconfigurazione manuale dell'integrazione.
- **Compatibilità Finestra Opzioni su Home Assistant 2025/2026**: Risolto l'errore `AttributeError: property 'config_entry' of 'AveVideo44OptionsFlow' object has no setter` all'apertura del menu "Configura", rispettando la proprietà in sola lettura `config_entry` introdotta nelle versioni recenti di Home Assistant Core.

## v1.0.1 — 2026-10-24

### 🇬🇧 English

- **Complete Official 8-File Brand Suite (`custom_components/ave_video44/brand/`)**: Integrated crisp high-resolution brand assets derived directly from official AVE Video V44 assets (`ic_login_logo.png` and `icon.png`):
  - Standard & Retina integration icons: `icon.png` (256×256) and `icon@2x.png` (512×512).
  - Dark-mode compatible icons: `dark_icon.png` (256×256) and `dark_icon@2x.png` (512×512).
  - Light-mode brand logos: `logo.png` (240×256) and `logo@2x.png` (480×512) featuring the signature red AVE emblem with dark wordmark.
  - Dark-mode brand logos: `dark_logo.png` (240×256) and `dark_logo@2x.png` (480×512) featuring the red AVE emblem with crisp white wordmark for maximum contrast on dark Home Assistant dashboards.
- **Home Assistant Brand Icons Specification & Translations (`icons.json`)**: Added `icons.json` and standardized `_attr_translation_key` / `_attr_icon` mappings across all 7 supported entity platforms (`lock`, `button`, `binary_sensor`, `sensor`, `event`, `select`, `camera`), providing contextual Material Design Icons for doorbell states, ring conditions, locks, and intercom selectors.
- **Hero Brand Header & Prominent Caution Disclaimer**: Added centered brand header (`<img src=".../logo.png" width="240" />`), streamlined HACS badges, and bilingual active-development / physical access control `[!CAUTION]` disclaimer to `README.md`.

### 🇮🇹 Italiano

- **Suite Ufficiale Completa a 8 File per il Brand (`custom_components/ave_video44/brand/`)**: Integrati gli asset grafici ufficiali ad alta risoluzione ricavati direttamente dall'applicazione AVE Video V44 (`ic_login_logo.png` e `icon.png`):
  - Icone integrazione standard e retina: `icon.png` (256×256) e `icon@2x.png` (512×512).
  - Icone per tema scuro: `dark_icon.png` (256×256) e `dark_icon@2x.png` (512×512).
  - Loghi ufficiali per tema chiaro: `logo.png` (240×256) e `logo@2x.png` (480×512) con emblema geometrico rosso AVE e logotipo nero.
  - Loghi ufficiali per tema scuro: `dark_logo.png` (240×256) e `dark_logo@2x.png` (480×512) con emblema rosso AVE e logotipo bianco ad alto contrasto per le dashboard scure di Home Assistant.
- **Specifiche Icone Native Home Assistant e Traduzioni (`icons.json`)**: Aggiunto il file `icons.json` e normalizzate le mappature `_attr_translation_key` / `_attr_icon` su tutte le 7 piattaforme (`lock`, `button`, `binary_sensor`, `sensor`, `event`, `select`, `camera`), garantendo icone Material Design coerenti per campanello, stati di chiamata, serrature e selettori rubrica.
- **Header Hero con Logo Ufficiale e Disclaimer `[!CAUTION]`**: Inserito il logo centrato (`width="240"`), ripuliti i badge HACS e aggiunto il banner bilingue di avvertenza `[!CAUTION]` in `README.md` per l'uso consapevole su impianti di controllo accessi fisici in fase di sviluppo attivo.

## v1.0.0 — 2026-10-24

### 🇬🇧 English

- **Initial Release of AVE Video V44 Home Assistant Integration (`ave_video44`)**: First production-grade release providing complete local and cloud integration for AVE Video V44 intercom systems (VI2F-PIT7WF, TS-SMART7, TS-SMART10, and GVS outdoor doorstations).
- **Direct HACS Download Support**: Native HACS integration (`content_in_root: false`) without requiring release asset zip archives, enabling direct repository updates from `cavuminfundo/Ave-video44-HA`.
- **Hybrid Cloud & Local Protocol Architecture**:
  - Cloud REST API with HMAC-SHA1 request signing supporting account password (SHA-256) and email OTP authentication.
  - Persistent MQTTS push listener over TLS (`eu.emqx.gvs-icloud.com:8883`) delivering instant doorbell ring and call events.
  - Local LAN binary protocol engine (`UDP:8300`) with GVS 10-byte magic header (`GVSGVS\xa5\xa5\xa5\xa5`) for direct hardware control.
  - SIP signaling over UDP/TCP (`port 5060`) supporting remote unlock via SIP `INFO` messages.
- **Full-Duplex WebAudio Intercom & 8kHz Resampling Engine**:
  - Custom Lovelace card (`ave-video44-card.js`) automatically registered on startup.
  - Real-time bidirectional voice communication over authenticated Home Assistant WebSockets.
  - Downsampling of browser microphone audio (44.1kHz/48kHz) to 8000 Hz mono 16-bit PCM, bridged to G.711a (PCMA) RTP streams.
  - Legacy Android WebView compatibility with strict exclusion of ES2020+ operators (`?.`, `??`).
- **Comprehensive Home Assistant Native Entities**:
  - `camera`: Live RTSP H.264 video feed compatible with go2rtc and WebRTC.
  - `lock`: Independent pedestrian gate (`Lock 1`) and driveway sliding gate (`Lock 2`) control with automatic pulse relocking.
  - `button`: Quick pulse unlock actions for dashboards and shortcuts.
  - `event`: Doorbell call events (`doorbell_press`, `call_answered`, `call_missed`) with `doorbell` device class.
  - `binary_sensor`: Real-time call in progress and network connectivity monitoring.
  - `sensor`: Call state tracker and duration telemetry.
  - `select`: Inter-apartment intercom directory (`HOUSETOHOUSE`) dynamically populated from integration options.
- **Automated Companion App Blueprint**: Included blueprint (`incoming_call_notification.yaml`) providing high-priority push notifications with visitor snapshot, actionable interactive buttons (Answer, Unlock, Reject), instant deep link (`?ave_call=answer`), and optional multi-room TTS voice announcements.
- **Enterprise Repository Governance & CI/CD**:
  - Automated GitHub Actions suite for HACS validation, Hassfest manifest compliance, card legacy WebView syntax verification, SemVer version synchronization guard, and security dependency auditing (`pip-audit`).
  - Automated GitHub Release workflow triggered on `vX.Y.Z` tags with automated bilingual changelog extraction.
  - Strict zero plaintext secrets policy and sanitized diagnostics export (`diagnostics.py`).

### 🇮🇹 Italiano

- **Rilascio Iniziale dell'Integrazione AVE Video V44 per Home Assistant (`ave_video44`)**: Primo rilascio di livello industriale per il controllo completo, sia locale che cloud, dei sistemi videocitofonici AVE Video V44 (serie VI2F-PIT7WF, TS-SMART7, TS-SMART10 e posti esterni AVE/GVS).
- **Supporto Download Diretto HACS**: Integrazione HACS nativa (`content_in_root: false`) senza necessità di archivio zip di release, consentendo aggiornamenti diretti dal repository `cavuminfundo/Ave-video44-HA`.
- **Architettura Ibrida Cloud e Protocollo Locale**:
  - Client REST API cloud asincrono con firma dei parametri HMAC-SHA1, supporto autenticazione con password (SHA-256) e codice OTP via email.
  - Listener push MQTTS persistente su TLS (`eu.emqx.gvs-icloud.com:8883`) per la notifica istantanea degli eventi di suoneria e stato chiamata.
  - Motore di protocollo binario su rete locale LAN (`UDP:8300`) con header magico GVS a 10 byte (`GVSGVS\xa5\xa5\xa5\xa5`) per controllo diretto dei dispositivi.
  - Segnalazione SIP su porta UDP/TCP `5060` con supporto per apertura serratura remota tramite messaggi SIP `INFO`.
- **Interfono WebAudio Full-Duplex e Motore di Ricampionamento 8kHz**:
  - Card Lovelace personalizzata (`ave-video44-card.js`) registrata automaticamente all'avvio.
  - Comunicazione vocale bidirezionale in tempo reale tramite WebSocket autenticato nativo di Home Assistant.
  - Ricampionamento dell'audio microfonico da 44.1kHz/48kHz a 8000 Hz mono PCM a 16 bit, traslato in stream RTP G.711a (PCMA).
  - Piena compatibilità con WebView Android legacy grazie all'esclusione rigorosa di operatori moderni incompatibili (`?.`, `??`).
- **Piattaforme di Entità Native Home Assistant**:
  - `camera`: Streaming video live RTSP H.264 compatibile con go2rtc e WebRTC.
  - `lock`: Controllo indipendente del cancelletto pedonale (`Lock 1`) e del cancello carraio (`Lock 2`) con auto-ripristino impulsivo dello stato.
  - `button`: Pulsanti per apertura impulsiva immediata da dashboard e widget.
  - `event`: Notifica eventi campanello (`doorbell_press`, `call_answered`, `call_missed`) con device class `doorbell`.
  - `binary_sensor`: Sensori di chiamata in corso e connettività online dei dispositivi.
  - `sensor`: Monitoraggio stato chiamata citofonica e durata conversazione.
  - `select`: Rubrica interni intercom multi-appartamento (`HOUSETOHOUSE`) configurabile direttamente dalle opzioni.
- **Blueprint per Notifiche Interattive Smartphone**: Template di automazione incluso (`incoming_call_notification.yaml`) con invio notifica push ad alta priorità, fermo immagine del visitatore, pulsanti rapidi (Rispondi, Apri Cancello, Rifiuta), deep link automatico (`?ave_call=answer`) e annunci vocali TTS su smart speaker.
- **Governance del Repository e CI/CD**:
  - Suite GitHub Actions completa per validazione HACS, conformità manifest Hassfest, verifica sintassi WebView della card, sincronizzazione SemVer e audit delle vulnerabilità di sicurezza (`pip-audit`).
  - Workflow di rilascio automatico attivato dal push di tag `vX.Y.Z` con estrazione automatica delle note bilingui dal changelog.
  - Politica di riservatezza a zero credenziali in chiaro e diagnostica completamente anonimizzata (`diagnostics.py`).
