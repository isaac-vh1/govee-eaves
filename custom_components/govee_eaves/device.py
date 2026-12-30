"""One Govee light controller: sends segment and streaming commands over UDP.

This only sends. It never listens on UDP port 4002, which is where Govee controllers send
their replies (see discovery.py for the one exception), so it can run next to Home Assistant's built-in
"Govee lights local" integration (which keeps handling on/off, color and state).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable, Iterator, Mapping, Sequence

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from . import effects, mix, protocol
from .own import Effect
from .const import (
    BULB_MODE_SKETCH,
    BULB_MODE_STREAM,
    COALESCE_DELAY,
    FOLLOW_SETTLE,
    SEND_GAP,
    SKETCH_MIN_INTERVAL,
    STREAM_EXPIRES,
    STREAM_KEEPALIVE,
)
from .scenes import Scene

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
        bulb_mode: str = BULB_MODE_STREAM,
    ) -> None:
        self.hass = hass
        # How bulb-by-bulb pictures go out: streamed frames, or sketches on lights that
        # don't take a stream (first-generation Permanent Outdoor Lights).
        self.bulb_mode = bulb_mode
        self._last_sketch: tuple[bytes, int, float] = (b"", 0, 0.0)
        self.entry_id = ""
        self.platforms: list[str] = []  # that were set up for it
        self.host = host
        self.segment_count = segments
        self.lights = lights  # on this controller
        # Strings with their own controller that belong to the same house: how many bulbs
        # each has, and its device while that is running. Their bulbs count on from ours.
        self.joined: Callable[[], list[tuple[int, GoveeEavesDevice | None]]] = list
        self.repeat = max(1, repeat)
        # What each segment was last set to (None = never set since start-up, or unknown).
        self.segment_colors: dict[int, protocol.RGB | None] = {
            seg: None for seg in range(1, segments + 1)
        }
        self.streaming = False
        # The whole run, for the main light entity.
        self.power = False
        self.brightness = 255
        self.rgb: protocol.RGB = (255, 255, 255)
        self.scenes: dict[str, Scene] = {}
        self.scene: str | None = None  # name of the Govee scene showing, if any
        self._before_off: dict[int, protocol.RGB | None] | None = None
        self._last_command = float("-inf")
        self.follow_settle = FOLLOW_SETTLE
        self._transport: asyncio.DatagramTransport | None = None
        self._listeners: list[CALLBACK_TYPE] = []
        self._pending: dict[int, protocol.RGB] = {}
        self._pending_turn_on = False
        self._flush_handle: asyncio.TimerHandle | None = None
        self._send_lock = asyncio.Lock()
        self._keepalive: asyncio.Task | None = None
        self._expiry: asyncio.TimerHandle | None = None
        # The segment colors and scene from before streaming: the lights go back to them.
        self._before_stream: tuple[dict[int, protocol.RGB | None], str | None] | None = None
        self._last_frame: bytes | None = None
        # The colors in the latest streamed frame, for showing the lights on screen.
        self.frame: list[protocol.RGB] | None = None
        self.on_frame: Callable[[], None] | None = None
        self.effect: str | None = None  # name of the running effect, if any
        self._effect_task: asyncio.Task | None = None
        # What the main light showed when Home Assistant last stopped.
        self.effect_before_restart: str | None = None
        self.on_before_restart = False
        self.own: dict[str, Effect] = {}
        # Different looks on different bulbs (see mix.py), when that is what is showing.
        self.layers: list[mix.Layer] = []
        self.on_layers: Callable[[list[mix.Layer]], None] | None = None
        # From before a restart, waiting for the followed light to say the lights are on.
        self.layers_to_restore: list[mix.Layer] = []
        self._layers_before_off: list[mix.Layer] = []
        self._layers_before_stream: list[mix.Layer] = []

    # --- joined strings ------------------------------------------------------------------

    @property
    def light_count(self) -> int:
        """All bulbs, those of joined strings included."""
        return self.lights + sum(count for count, _ in self.joined())

    @property
    def _members(self) -> list[GoveeEavesDevice]:
        return [device for _, device in self.joined() if device]

    def _split[T](self, colors: Sequence[T]) -> tuple[Sequence[T], list[tuple[GoveeEavesDevice, Sequence[T]]]]:
        """Our share of the colors, and that of every running joined string."""
        joined = self.joined()
        if not joined:
            return colors, []
        shares, start = [], self.lights
        for count, device in joined:
            if device and (share := colors[start : start + count]):
                shares.append((device, share))
            start += count
        return colors[: self.lights], shares

    async def async_member_ready(self) -> None:
        """A joined string has started: let it take part in what is showing."""
        if self.power and self.layers:
            try:
                await self.async_show_layers(self.layers)
            except HomeAssistantError as err:
                _LOGGER.debug("The joined string could not join in: %s", err)

    @callback
    def _let_go(self) -> None:
        """Nobody sends frames any more, so the lights will leave streaming mode."""
        if self.sketching:
            return  # a sketch stays until something else is shown
        if self.streaming and not self._keepalive and not self._effect_task and not self._expiry:
            self._expiry = self.hass.loop.call_later(STREAM_EXPIRES, self._stream_expired)

    @property
    def sketching(self) -> bool:
        """Whether bulb-by-bulb pictures go out as sketches instead of a stream."""
        return self.bulb_mode == BULB_MODE_SKETCH

    def _picture_message(self, colors: Sequence[Sequence[int]]) -> bytes:
        """One bulb-by-bulb picture, the way these lights take it."""
        if self.sketching:
            percent = round(self.brightness / 255 * 100)
            return protocol.pt_real_message(protocol.sketch_frames(colors, percent))
        return protocol.razer_message(protocol.razer_frame(colors))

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
        await self._async_cancel_effect()
        for member in self._members:
            member._let_go()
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

    @callback
    def _show_frame(self, colors: Sequence[Sequence[int]]) -> None:
        self.frame = [protocol.clamp_rgb(c) for c in colors]
        if self.on_frame:
            self.on_frame()

    def bulb_colors(self) -> list[protocol.RGB | None]:
        """What each bulb shows, as far as it's known. None where it isn't."""
        colors = self._own_colors()
        for count, device in self.joined():
            colors += device.bulb_colors() if device else [None] * count
        return colors

    def _own_colors(self) -> list[protocol.RGB | None]:
        count = self.lights
        if not self.power:
            return [(0, 0, 0)] * count
        if self.streaming and self.frame:
            return list(self.frame)
        if self.scene:
            return [None] * count
        colors = list(self.segment_colors.values())
        return [colors[i * len(colors) // count] for i in range(count)]

    # --- sending -------------------------------------------------------------------------

    async def _send(self, messages: Sequence[bytes], repeat: int | None = None) -> None:
        if self._transport is None:
            raise HomeAssistantError("Govee Eave Lights is not started")
        self._last_command = self.hass.loop.time()
        async with self._send_lock:
            for _ in range(repeat or self.repeat):
                for message in messages:
                    if self._transport is None:  # stopped meanwhile
                        raise HomeAssistantError("Govee Eave Lights is not started")
                    try:
                        self._transport.sendto(message, (self.host, protocol.COMMAND_PORT))
                    except OSError as err:
                        raise HomeAssistantError(
                            f"Could not send to the Govee lights at {self.host}: {err}"
                        ) from err
                    await asyncio.sleep(SEND_GAP)

    # --- the whole run -------------------------------------------------------------------

    async def async_turn_on(self) -> None:
        if not self.power and self._layers_before_off:
            await self.async_show_layers(self._layers_before_off)
            return
        self._mark_power(True)
        self._notify()
        await self._send([protocol.turn_message(True)])
        for member in self._members:
            await member.async_turn_on()

    async def async_turn_off(self) -> None:
        self._drop_pending()
        before = self.layers or self._layers_before_off
        if self.streaming:
            await self.async_stream_stop(restore=False)
        self._set_layers([])
        self._layers_before_off = before
        self._mark_power(False)
        self._notify()
        await self._send([protocol.turn_message(False)])
        for member in self._members:
            await member.async_turn_off()

    async def async_set_brightness(self, brightness: int) -> None:
        """0-255, on top of whatever is showing."""
        self.brightness = brightness
        self._notify()
        await self._send([protocol.brightness_message(round(brightness / 255 * 100))])
        for member in self._members:
            await member.async_set_brightness(brightness)

    async def async_set_solid(self, rgb: Sequence[int]) -> None:
        self.rgb = protocol.clamp_rgb(rgb)
        await self.async_set_segments(dict.fromkeys(self.segment_colors, self.rgb), wait=True)
        for member in self._members:
            await member.async_set_solid(rgb)

    @callback
    def set_scenes(self, scenes: dict[str, Scene]) -> None:
        self.scenes = scenes
        self._notify()

    @property
    def animations(self) -> list[str]:
        """Names of the animations, the user's own last. They need a bulb count."""
        return [*effects.LABELS.values(), *self.own] if self.light_count else []

    @property
    def animation(self) -> str | None:
        """The animation the whole run shows."""
        if self.power and len(self.layers) == 1 and not self.mixed:
            return self.layers[0]["look"].get("effect")
        return effects.LABELS.get(self.effect or "")

    async def async_set_own(self, mine: Sequence[Effect], changed: Effect | None = None) -> None:
        """The user's own effects. If the ``changed`` one is showing, show how it is now."""
        self.own = {effect["name"]: effect for effect in mine}
        self._notify()
        if not changed or not self.power:
            return
        layers = [
            {**item, "look": {"type": "effect", "effect": changed["name"], "own": changed}}
            if item["look"].get("own", {}).get("id") == changed["id"]
            else item
            for item in self.layers
        ]
        if layers != self.layers:
            await self.async_show_layers(layers)

    async def async_play(self, name: str) -> None:
        """Start a scene or animation by the name in the main light's effect list."""
        if name in self.scenes:
            await self.async_play_scene(name)
            return
        if name not in self.animations and name not in mix.KEYS:
            raise ServiceValidationError(f"These lights have no effect called {name!r}")
        everything = range(1, self.check_stream() + 1)
        look = {"type": "effect", "effect": name}
        await self.async_show_layers([mix.layer(everything, look, self.own)])

    # --- different looks on different bulbs ------------------------------------------------

    @property
    def mixed(self) -> bool:
        """Whether more than one look, or a look on only some bulbs, is showing."""
        if not self.power or not self.layers:
            return False
        return len(self.layers) > 1 or len(self.layers[0]["bulbs"]) < self.light_count

    @callback
    def _set_layers(self, layers: list[mix.Layer]) -> None:
        self._layers_before_off = []
        self._layers_before_stream = []
        waiting, self.layers_to_restore = self.layers_to_restore, []
        if layers != self.layers or waiting:
            self.layers = layers
            if self.on_layers:
                self.on_layers(layers)

    async def async_show_layers(self, layers: Sequence[mix.Layer]) -> None:
        count = self.check_stream()
        layers = mix.tidy(layers, count)
        # Drawn for the frame rate these lights get, so timed effects keep their time.
        interval = self._step_time(mix.interval(layers))
        steps = mix.frames(layers, count, interval)
        if mix.moves(layers):
            whole = len(layers) == 1 and len(layers[0]["bulbs"]) == count
            label = layers[0]["look"]["effect"] if whole else "mix"
            await self.async_start_effect(mix.KEYS.get(label, label), steps, interval)
        else:
            mine, shares = self._split(next(steps))
            await self._show_still(mine)
            for member, share in shares:
                await member._show_still(share)
        self._set_layers(layers)
        self._notify()

    async def _show_still(self, colors: Sequence[protocol.RGB]) -> None:
        """Colors on this controller only, in the way that lasts longest."""
        if segments := mix.as_segments(colors, self.segment_count):
            await self.async_set_segments(segments, wait=True)
        else:
            await self.async_stream(colors, hold=True)

    async def async_paint(self, bulbs: Sequence[int], look: dict) -> None:
        """Change only these bulbs. The rest keeps what it shows, animations included. A Govee
        scene can't go on underneath, because the lights play it on the whole run."""
        layers = list(self.layers) if self.power else []
        if not layers and self.power and not self.scene:
            under: dict[protocol.RGB, list[int]] = {}
            for bulb, color in enumerate(self.bulb_colors(), start=1):
                under.setdefault(color or self.rgb, []).append(bulb)
            layers = [mix.layer(b, {"type": "color", "rgb": c}) for c, b in under.items()]
        await self.async_show_layers([*layers, mix.layer(bulbs, look, self.own)])

    async def async_stop_all(self) -> None:
        """End what is sent from here, for when the bulbs are about to get other numbers."""
        if self.streaming or self.layers:
            await self.async_stream_stop()
        self._layers_before_off = []
        self.layers_to_restore = []

    async def async_stop_showing(self) -> None:
        """Stop streaming, and go back to the mix that was showing before it, if any."""
        before = self._layers_before_stream
        await self.async_stream_stop(restore=not before)
        if before:
            await self.async_show_layers(before)

    async def async_play_scene(self, name: str) -> None:
        """The controller plays these by itself, so there is nothing to keep sending."""
        if (scene := self.scenes.get(name)) is None:
            raise HomeAssistantError(f"These lights have no effect called {name!r}")
        self._drop_pending()
        if self.streaming:
            await self.async_stream_stop(restore=False)
        self._set_layers([])
        self._mark_power(True)
        self.scene = name
        self.segment_colors = dict.fromkeys(self.segment_colors)  # no longer known
        self._notify()
        frames = protocol.scene_frames(scene.code, scene.param)
        await self._send([protocol.turn_message(True), protocol.pt_real_message(frames)])
        for member in self._members:
            if name in member.scenes:
                await member.async_play_scene(name)

    def _mark_power(self, on: bool) -> None:
        """Off shows every segment off; back on, the controller resumes its last look."""
        if on and not self.power and self._before_off is not None:
            self.segment_colors = self._before_off
        elif not on and self.power:
            self._before_off = dict(self.segment_colors)
            self.segment_colors = dict.fromkeys(self.segment_colors, (0, 0, 0))
        if on:
            self._before_off = None
        self.power = on

    def _drop_pending(self) -> None:
        if self._flush_handle:
            self._flush_handle.cancel()
            self._flush_handle = None
        self._pending = {}
        self._pending_turn_on = False

    async def async_reported(
        self, on: bool, brightness: int | None, rgb: Sequence[int] | None
    ) -> None:
        """Take over a state the followed light got from the controller. ``rgb`` is
        only given when the color changed."""
        if waiting := self.layers_to_restore:
            self._set_layers([])
            if on:
                self._mark_power(True)
                self.brightness = brightness or self.brightness
                try:
                    await self.async_show_layers(waiting)
                except (HomeAssistantError, ValueError) as err:
                    _LOGGER.warning("Could not show the last look again: %s", err)
                return
        settled = self.hass.loop.time() - self._last_command > self.follow_settle
        if not on and self.power and self.streaming:
            # Switched off elsewhere: stop animating, without switching anything back on.
            before = self.layers
            await self.async_stream_stop(restore=False)
            self._layers_before_off = before
        if on != self.power:
            self._mark_power(on)
        if on and brightness is not None:
            self.brightness = brightness
        # Black is what "no single color" looks like. While streaming, the report can't
        # describe what's showing.
        if on and rgb and any(rgb) and settled and not self.streaming:
            self.scene = None
            self._set_layers([])
            self.rgb = protocol.clamp_rgb(rgb)
            self.segment_colors = dict.fromkeys(self.segment_colors, self.rgb)
        self._notify()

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
            await self.async_stream_stop(restore=False)
        self.scene = None
        self._set_layers([])
        if turn_on:
            self._mark_power(True)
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
        most = max(self.lights, *(n for n, _ in joined)) if (joined := self.joined()) else lights
        if most > protocol.MAX_STREAM_LIGHTS:  # also under a sketch's limit of 256
            raise HomeAssistantError(
                f"Streaming handles at most {protocol.MAX_STREAM_LIGHTS} lights per controller"
            )
        return lights

    async def async_stream(self, colors: Sequence[Sequence[int]], *, hold: bool) -> None:
        """Show one color per light. ``hold`` resends the frame every few seconds, since the
        controller may drop back to its normal mode when frames stop coming."""
        colors, shares = self._split(colors)
        if self.sketching:
            await self._async_sketch(colors)
            for member, share in shares:
                await member.async_stream(share, hold=hold)
            return
        frame = protocol.razer_frame(colors)
        self._cancel_keepalive()
        await self._async_cancel_effect()
        before = self.layers or self._layers_before_stream
        self._set_layers([])
        self._layers_before_stream = before
        # Enter streaming mode every time, with a few copies since UDP can drop one. The
        # controller leaves the mode by itself when frames stop, or when an app takes over,
        # and then ignores frames. Nothing tells us that it did.
        await self._send([protocol.turn_message(True)])
        await self._send([protocol.razer_message(protocol.RAZER_ON)], repeat=3)
        self._mark_power(True)
        if not self.streaming:
            self._before_stream = (dict(self.segment_colors), self.scene)
        self.streaming = True
        self.scene = None
        self._last_frame = frame
        self._show_frame(colors)
        await self._send([protocol.razer_message(frame)])
        if self._transport is None:  # stopped meanwhile: leave no timers behind
            raise HomeAssistantError("Govee Eave Lights is not started")
        for seg in self.segment_colors:
            self.segment_colors[seg] = None  # segments no longer describe what's showing
        self._notify()
        if hold:
            self._keepalive = self.hass.async_create_background_task(
                self._keep_streaming(), f"govee_eaves stream {self.host}"
            )
        else:
            self._expiry = self.hass.loop.call_later(STREAM_EXPIRES, self._stream_expired)
        for member, share in shares:
            await member.async_stream(share, hold=hold)

    async def _async_sketch(self, colors: Sequence[Sequence[int]]) -> None:
        """Show a still picture as a sketch. The lights keep it without being sent it again,
        so there is no keep-alive and no expiry."""
        message = self._picture_message(colors)  # raise bad input before anything changes
        self._cancel_keepalive()
        await self._async_cancel_effect()
        before = self.layers or self._layers_before_stream
        self._set_layers([])
        self._layers_before_stream = before
        self._mark_power(True)
        if not self.streaming:
            self._before_stream = (dict(self.segment_colors), self.scene)
        self.streaming = True
        self.scene = None
        self._show_frame(colors)
        await self._send([protocol.turn_message(True), message])
        for seg in self.segment_colors:
            self.segment_colors[seg] = None  # segments no longer describe what's showing
        self._notify()

    @callback
    def _stream_expired(self) -> None:
        """The lights have gone back to their normal mode without being told to."""
        self._expiry = None
        self.streaming = False
        self._last_frame = self.frame = None
        self._restore_look()
        self._notify()

    def _restore_look(self) -> None:
        """Seen on a real H705E: after streaming it shows its earlier color again."""
        if self._before_stream:
            self.segment_colors, self.scene = self._before_stream
            self._before_stream = None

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
        if self._expiry:
            self._expiry.cancel()
            self._expiry = None

    # --- effects (a new streamed frame every step) ---------------------------------------

    async def async_start_effect(
        self, name: str, frames: Iterator[Sequence[Sequence[int]]], interval: float
    ) -> None:
        """Show the first frame now, then keep sending one frame per ``interval`` seconds in
        the background until streaming stops, a segment is set or something else streams."""
        first = [protocol.clamp_rgb(c) for c in next(frames)]
        self._picture_message(self._split(first)[0])  # raise bad input here, not later
        interval = self._step_time(interval)
        await self.async_stream(first, hold=False)
        for device in (self, *self._members):
            device._cancel_keepalive()  # the next steps keep it going
        self.effect = name
        self._effect_task = self.hass.async_create_background_task(
            self._run_effect(frames, interval), f"govee_eaves effect {name} {self.host}"
        )
        self._notify()

    def _step_time(self, interval: float) -> float:
        """Seconds per frame: sketches can't follow each other as fast as a stream."""
        slow = self.sketching or any(member.sketching for member in self._members)
        return max(interval, SKETCH_MIN_INTERVAL) if slow else interval

    async def _run_effect(
        self, frames: Iterator[Sequence[Sequence[int]]], interval: float
    ) -> None:
        loop = self.hass.loop
        due = loop.time()
        failures = 0
        try:
            while self.streaming:
                due += interval
                await asyncio.sleep(max(0.0, due - loop.time()))
                if loop.time() - due > interval:
                    due = loop.time()  # fell behind (slow sends): don't try to catch up
                colors, shares = self._split(next(frames))
                try:
                    # All controllers at once, so the strings stay in step.
                    await asyncio.gather(
                        *(m._send_step(share) for m, share in shares if m.streaming),
                        self._send_step(colors),
                    )
                    failures = 0
                except HomeAssistantError as err:
                    failures += 1
                    if failures in (1, 50):
                        _LOGGER.warning("Effect frames are not getting through: %s", err)
        finally:
            self.effect = None

    async def _send_step(self, colors: Sequence[Sequence[int]]) -> None:
        # Once: the next frame follows soon anyway, and repeats would slow it.
        if self.sketching:
            # A sketch stays by itself, so one that doesn't change only goes out twice, and
            # then now and then in case both got lost.
            last, times, sent = self._last_sketch
            message, now = self._picture_message(colors), self.hass.loop.time()
            times = times + 1 if message == last else 1
            if times > 2 and now - sent < STREAM_KEEPALIVE:
                return
            self._last_sketch = (message, times, now)
        await self._send([self._picture_message(colors)], repeat=1)
        self._show_frame(colors)

    async def _async_cancel_effect(self) -> None:
        task, self._effect_task = self._effect_task, None
        if task and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self.effect = None

    async def async_stream_stop(self, *, restore: bool = True) -> None:
        """Stop streaming. ``restore=False`` is for callers that show something new right
        after. It only matters on sketch lights, which never go back by themselves."""
        self._set_layers([])
        self._cancel_keepalive()
        await self._async_cancel_effect()
        self._last_frame = None
        self.frame = None
        was_streaming, self.streaming = self.streaming, False
        before = self._before_stream
        if not self.sketching:
            # If the exit command never arrives the controller stays in streaming mode, so
            # send extra copies of it.
            await self._send([protocol.razer_message(protocol.RAZER_OFF)], repeat=5)
        if was_streaming:
            self._restore_look()
            self._notify()
            if self.sketching and restore and before:
                await self._async_show_again(*before)
            for member in self._members:
                if member.streaming:
                    await member.async_stream_stop(restore=restore)

    async def _async_show_again(
        self, segments: Mapping[int, protocol.RGB | None], scene: str | None
    ) -> None:
        """Sketch lights keep a sketch until told otherwise, so send the look from before
        it: the Govee scene, or the segment colors. Segments that were never set since
        start-up get the whole run's color."""
        if scene and (found := self.scenes.get(scene)):
            frames = protocol.scene_frames(found.code, found.param)
            await self._send([protocol.pt_real_message(frames)])
            return
        colors = {seg: rgb or self.rgb for seg, rgb in segments.items()}
        if not colors:
            return
        self.segment_colors = dict(colors)
        self._notify()
        await self._send(
            [protocol.pt_real_message([f]) for f in protocol.segment_color_frames(colors)]
        )
