# Govee Eave Lights

Per-segment and per-bulb control of **Govee Permanent Outdoor Lights 2** in Home Assistant, fully local over your network. No cloud, no API key.

Built for the **H705F** (150 ft, sold at Costco as the "Elite"), and it also covers the H705D (50 ft) and H705E (100 ft).

| What | Status |
|---|---|
| Color any segment or group of segments | Packet format matches Govee app captures on the H705E, byte for byte |
| Light entity per segment (dashboards, groups, scenes, voice) | Works |
| Patterns: red/green alternating, blocks of color | Works |
| One color per **bulb** (streaming mode) | Confirmed on a real H705E, all 72 bulbs |

It runs **alongside** Home Assistant's built-in *Govee lights local* integration, which still handles on/off, whole-run color and state. This integration only sends packets and never listens on UDP port 4002, so the two don't fight over the port.

## Install

**HACS (custom repository)**
1. HACS → ⋮ → *Custom repositories* → add this repo's URL, type **Integration**.
2. Download **Govee Eave Lights**, then restart Home Assistant.

**Manual:** copy `custom_components/govee_eaves` into your Home Assistant `config/custom_components/` folder and restart.

## Set up

1. In the **Govee Home** app, open the lights' settings and switch on **LAN Control**.
2. In your router, give the controller a **fixed IP address**.
3. Home Assistant → *Settings → Devices & services → Add integration → Govee Eave Lights*.
4. Enter the IP, pick the model, and accept the suggested segment and bulb counts.
5. **Check the counts** (next section), then fix them under the integration's *Configure* if needed.

> **Separate IoT network?** Home Assistant has to reach the lights on **UDP port 4003**. Allow that from Home Assistant to the lights. The lights don't need internet for this integration.

## Check the counts

Confirmed on a real 100 ft set (H705E): 72 bulbs in 18 segments of 4. The 50 ft and 150 ft defaults (9 and 27 segments) assume the same 4 bulbs per segment.

**Segments:** run *Developer tools → Actions → Govee Eave Lights: Identify segments*. Segment 1 lights up red, the last one blue, with white and amber bands between.
- Blue right at the far end and no repeats: the count is right.
- Blue partway along, with unlit or odd lights after it: the count is too low.
- No blue at all: the count is too high.

**Bulbs:** set the bulb count (the default is estimated from Govee's 417 mm spacing), then run *Identify lights*. Bulb 1 turns red, the last bulb blue, and the rest dim white. Run *Stop streaming* afterwards.
- Single red and blue bulbs at the very ends: streaming works and the count is right.
- Nothing changes: this model doesn't support streaming. Segments still work.
- Red or blue covers several bulbs, or sits short of the end: adjust the count.

## Use it

Each segment shows up as `light.<name>_segment_<n>`. Group them, add them to scenes, or put them on a dashboard.

**Alternating red and green:**
```yaml
action: govee_eaves.set_pattern
data:
  device_id: <your device>
  colors: [red, green]
```

**Two segments of each color, only on the garage section:**
```yaml
action: govee_eaves.set_pattern
data:
  device_id: <your device>
  colors: ["#ff6600", purple]
  block: 2
  segments: "18-27"
```

**One color on some segments:**
```yaml
action: govee_eaves.set_segments
data:
  device_id: <your device>
  segments: "1-5, 9"
  rgb_color: [255, 0, 0]
```

**Bulb by bulb:**
```yaml
action: govee_eaves.stream_pattern
data:
  device_id: <your device>
  colors: [red, white]
```
Run `govee_eaves.stream_stop` to go back to normal. Setting any segment also ends streaming.

Colors can be `[r, g, b]`, `#rrggbb`, or a name. `green`, `warm white`, `cool white` and `amber` are tuned for lights. Other names follow web colors.

## Things to know

- **State is assumed.** Over LAN the controller can't report segment colors, so the entities show what Home Assistant last sent. Changes made from the Govee app won't show up.
- **Dropped packets.** Govee controllers miss some UDP packets, so every command goes out twice by default. If a segment sometimes doesn't change, raise *Send each command this many times* in the options.
- Segment changes that arrive together, such as a light group turning on, are batched into one packet per color.
- Effects and scenes from the Govee app are overwritten when you set segments.

## Credits

Protocol details come from public community research: the segment frame format and H705E captures from [govee-local-api](https://github.com/Galorhallen/govee-local-api), and the streaming format from community reverse-engineering of Govee's DreamView mode. This code is an independent implementation.

## License

MIT
