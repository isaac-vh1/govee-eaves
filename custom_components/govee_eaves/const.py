"""Constants for Govee Eave Lights."""

from __future__ import annotations

DOMAIN = "govee_eaves"
MANUFACTURER = "Govee"

CONF_MODEL = "model"
CONF_SEGMENTS = "segments"
CONF_LIGHTS = "lights"
CONF_SEGMENT_ENTITIES = "segment_entities"
CONF_REPEAT = "repeat"
CONF_GOVEE_ID = "govee_id"  # the controller's own ID, which survives an IP change
CONF_FOLLOW = "follow_entity"
CONF_HIDE_FOLLOWED = "hide_followed"
CONF_BULB_MODE = "bulb_mode"  # how bulb-by-bulb pictures are sent; see BULB_MODES

# Two ways to color single bulbs. Permanent Outdoor Lights 2 take a stream of frames
# ("razer"). On the first generation a streamed frame changed nothing in the one report there
# is, but a picture sent the way the Govee app's sketch tool does it worked.
BULB_MODE_STREAM = "stream"
BULB_MODE_SKETCH = "sketch"
BULB_MODES = (BULB_MODE_STREAM, BULB_MODE_SKETCH)

MATTER_DOMAIN = "matter"
BUILTIN_DOMAIN = "govee_light_local"  # Home Assistant's own "Govee lights local"

DEFAULT_REPEAT = 2  # Govee controllers drop UDP packets; each command goes out this many times
SEND_GAP = 0.04  # seconds between repeats and between packets
COALESCE_DELAY = 0.08  # seconds to gather segment changes (e.g. a light group) into one send
# The built-in integration polls every 30 s. For this long after a command, a color it reports
# is taken as the result of that command, not as a change made somewhere else.
FOLLOW_SETTLE = 45.0
ADDRESS_CHECK = 600  # seconds between checks for a changed IP address or a missing scene list
FOLLOW_SETTLE_MATTER = 5.0  # Matter lights report changes right away
# Seconds between resends of a held stream frame. Without them a real H705E went back to its
# earlier color after about a minute.
STREAM_KEEPALIVE = 2.0
STREAM_EXPIRES = 90.0  # by then the lights have surely left a picture that isn't resent
# A sketch is several frames, and nobody has timed how fast a controller takes them, so
# animations on sketch lights step at most this often.
SKETCH_MIN_INTERVAL = 0.25

# Model -> suggested (segments, lights) and the bulb mode to start with. The H705E (100 ft) is
# confirmed on a real set: 72 bulbs in 18 segments of 4. The others assume the same 4 bulbs
# per segment, which a report on a real H705C and H705A (first generation) also found.
MODELS: dict[str, dict] = {
    "H705D": {"label": "Permanent Outdoor Lights 2, 50 ft", "segments": 9, "lights": 36},
    "H705E": {"label": "Permanent Outdoor Lights 2, 100 ft", "segments": 18, "lights": 72},
    "H705F": {"label": "Permanent Outdoor Lights 2 / Elite, 150 ft", "segments": 27, "lights": 108},
    "H705B": {
        "label": "Permanent Outdoor Lights (1st gen), 50 ft",
        "segments": 9,
        "lights": 36,
        "bulb_mode": BULB_MODE_SKETCH,
    },
    "H705A": {
        "label": "Permanent Outdoor Lights (1st gen), 100 ft",
        "segments": 18,
        "lights": 72,
        "bulb_mode": BULB_MODE_SKETCH,
    },
    "H705C": {
        "label": "Permanent Outdoor Lights (1st gen), 150 ft",
        "segments": 27,
        "lights": 108,
        "bulb_mode": BULB_MODE_SKETCH,
    },
    "OTHER": {"label": "Other Govee model with LAN control", "segments": 15, "lights": 0},
}
DEFAULT_MODEL = "H705F"


def default_bulb_mode(model: str | None) -> str:
    """The bulb mode a model starts with: streaming, unless the model is known to need sketches."""
    return MODELS.get(model or "", {}).get("bulb_mode", BULB_MODE_STREAM)

SERVICE_SET_SEGMENTS = "set_segments"
SERVICE_SET_PATTERN = "set_pattern"
SERVICE_IDENTIFY_SEGMENTS = "identify_segments"
SERVICE_STREAM_LIGHTS = "stream_lights"
SERVICE_STREAM_PATTERN = "stream_pattern"
SERVICE_IDENTIFY_LIGHTS = "identify_lights"
SERVICE_STREAM_STOP = "stream_stop"
SERVICE_SET_LIGHTS = "set_lights"
SERVICE_STREAM_EFFECT = "stream_effect"

ATTR_DEVICE_ID = "device_id"
ATTR_SEGMENTS = "segments"
ATTR_RGB = "rgb_color"
ATTR_COLORS = "colors"
ATTR_BLOCK = "block"
ATTR_BRIGHTNESS = "brightness"
ATTR_HOLD = "hold"
ATTR_GROUP = "group"
ATTR_LIGHTS = "lights"
ATTR_TURN_ON = "turn_on"
ATTR_EFFECT = "effect"
ATTR_SPEED = "speed"
ATTR_REVERSE = "reverse"
