"""One Govee light controller: sends segment and streaming commands over UDP.

This integration only sends. It never listens on UDP port 4002, which is where Govee
controllers send their replies, so it can run next to Home Assistant's built-in
"Govee lights local" integration (which keeps handling on/off, color and state).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Mapping, Sequence

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

from . import protocol
from .const import COALESCE_DELAY, SEND_GAP, STREAM_KEEPALIVE

_LOGGER = logging.getLogger(__name__)


class _SendOnly(asyncio.DatagramProtocol):
    def error_received(self, exc: Exception) -> None:  # e.g. ICMP unreachable
        _LOGGER.debug("UDP error from Govee controller: %s", exc)


class GoveeEavesDevice:
    """State and command sending for one controller."""

    def __init__(
        self,
        hass: HomeAssistant,
        host: str,
        segments: int,
        lights: int,
        repeat: int,
    ) -> None:
        self.hass = hass
        self.host = host
        self.segment_count = segments
        self.light_count = lights
        self.repeat = max(1, repeat)
        # What each segment was last set to (None = never set since start-up, or unknown).
        self.segment_colors: dict[int, protocol.RGB | None] = {
            seg: None for seg in range(1, segments + 1)
        }
        self.streaming = False
        self._transport: asyncio.DatagramTransport | None = None
        self._listeners: list[CALLBACK_TYPE] = []
        self._pending: dict[int, protocol.RGB] = {}
        self._pending_turn_on = False
        self._flush_handle: asyncio.TimerHandle | None = None
        self._send_lock = asyncio.Lock()
        self._keepalive: asyncio.Task | None = None
        self._last_frame: bytes | None = None

    # --- lifecycle ---------------------------------------------------------------------

    async def async_start(self) -> None:
        loop = self.hass.loop
        self._transport, _ = await loop.create_datagram_endpoint(
            _SendOnly, local_addr=("0.0.0.0", 0)
        )

    async def async_stop(self) -> None:
        if self._flush_handle:
            self._flush_handle.cancel()
            self._flush_handle = None
        self._cancel_keepalive()
        if self._transport:
            self._transport.close()
            self._transport = None

    # --- listeners (entities refresh their state from here) ------------------------------

    @callback
    def async_add_listener(self, update: CALLBACK_TYPE) -> Callable[[], None]:
        self._listeners.append(update)

        def remove() -> None:
            self._listeners.remove(update)

        return remove

    @callback
    def _notify(self) -> None:
        for update in list(self._listeners):
            update()

    # --- sending -------------------------------------------------------------------------

    async def _send(self, messages: Sequence[bytes], repeat: int | None = None) -> None:
        if self._transport is None:
            raise HomeAssistantError("Govee Eave Lights is not started")
        async with self._send_lock:
            for _ in range(repeat or self.repeat):
                for message in messages:
                    try:
                        self._transport.sendto(message, (self.host, protocol.COMMAND_PORT))
                    except OSError as err:
                        raise HomeAssistantError(
                            f"Could not send to the Govee lights at {self.host}: {err}"
                        ) from err
                    await asyncio.sleep(SEND_GAP)

    async def async_turn_on(self) -> None:
        await self._send([protocol.turn_message(True)])

    # --- segments ------------------------------------------------------------------------

    def check_segments(self, segments: Sequence[int]) -> None:
        bad = [s for s in segments if not 1 <= s <= self.segment_count]
        if bad:
            raise HomeAssistantError(
                f"Segment {bad[0]} doesn't exist: these lights are set up with "
                f"{self.segment_count} segments (change it in the integration's options)"
            )

    async def async_set_segments(
        self,
        colors: Mapping[int, Sequence[int]],
        *,
        turn_on: bool = True,
        wait: bool = False,
    ) -> None:
        """Color segments. Changes that arrive close together are sent as one batch, so
        switching on a group of segment entities sends one frame per color, not per segment.
        ``wait=True`` sends right away and returns once it is sent (for services)."""
        self.check_segments(list(colors))
        if self.streaming:
            await self.async_stream_stop()
        for seg, rgb in colors.items():
            color = protocol.clamp_rgb(rgb)
            self._pending[seg] = color
            self.segment_colors[seg] = color
        self._pending_turn_on |= turn_on
        self._notify()
        if wait:
            if self._flush_handle:
                self._flush_handle.cancel()
                self._flush_handle = None
            await self._flush(raise_errors=True)
        elif self._flush_handle is None:
            self._flush_handle = self.hass.loop.call_later(
                COALESCE_DELAY, lambda: self.hass.async_create_task(self._flush())
            )

    async def _flush(self, raise_errors: bool = False) -> None:
        self._flush_handle = None
        pending, self._pending = self._pending, {}
        turn_on, self._pending_turn_on = self._pending_turn_on, False
        if not pending:
            return
        messages = [protocol.turn_message(True)] if turn_on else []
        # One frame per message: the controller handles these most reliably.
        messages += [
            protocol.pt_real_message([frame])
            for frame in protocol.segment_color_frames(pending)
        ]
        _LOGGER.debug("%s: %d segment(s), %d message(s)", self.host, len(pending), len(messages))
        try:
            await self._send(messages)
        except HomeAssistantError as err:
            if raise_errors:
                raise
            _LOGGER.warning("%s", err)

    # --- streaming (one color per light) -------------------------------------------------

    def check_stream(self, count: int | None = None) -> int:
        lights = count or self.light_count
        if lights < 1:
            raise HomeAssistantError(
                "Set the number of lights in the integration's options before streaming"
            )
        if lights > protocol.MAX_STREAM_LIGHTS:
            raise HomeAssistantError(
                f"Streaming handles at most {protocol.MAX_STREAM_LIGHTS} lights per controller"
            )
        return lights

    async def async_stream(self, colors: Sequence[Sequence[int]], *, hold: bool) -> None:
        """Show one color per light. ``hold`` resends the frame every few seconds, since the
        controller may drop back to its normal mode when frames stop coming."""
        frame = protocol.razer_frame(colors)
        self._cancel_keepalive()
        if not self.streaming:
            await self._send([protocol.turn_message(True)])
            # Enter streaming mode with a few copies, since UDP can drop one. This is only
            # done when entering: re-sending it mid-stream may cause a visible blink.
            await self._send([protocol.razer_message(protocol.RAZER_ON)], repeat=3)
            self.streaming = True
        self._last_frame = frame
        await self._send([protocol.razer_message(frame)])
        for seg in self.segment_colors:
            self.segment_colors[seg] = None  # segments no longer describe what's showing
        self._notify()
        if hold:
            self._keepalive = self.hass.async_create_background_task(
                self._keep_streaming(), f"govee_eaves stream {self.host}"
            )

    async def _keep_streaming(self) -> None:
        while self.streaming and self._last_frame:
            await asyncio.sleep(STREAM_KEEPALIVE)
            try:
                await self._send([protocol.razer_message(self._last_frame)], repeat=1)
            except HomeAssistantError as err:
                _LOGGER.debug("Stream keep-alive failed: %s", err)

    def _cancel_keepalive(self) -> None:
        if self._keepalive:
            self._keepalive.cancel()
            self._keepalive = None

    async def async_stream_stop(self) -> None:
        self._cancel_keepalive()
        self._last_frame = None
        was_streaming, self.streaming = self.streaming, False
        # If the exit command never arrives the controller stays in streaming mode, so
        # send extra copies of it.
        await self._send([protocol.razer_message(protocol.RAZER_OFF)], repeat=5)
        if was_streaming:
            self._notify()
