# Govee Eave Lights

Per-segment and per-bulb control of **Govee Permanent Outdoor Lights 2** in Home Assistant, controlled locally over your network. No account or API key.

Built for the **H705F** (150 ft, sold at Costco as the "Elite"), and it also covers the H705D (50 ft) and H705E (100 ft). The first-generation **Permanent Outdoor Lights** (H705B 50 ft, H705A 100 ft, H705C 150 ft) work too, with a few differences: see [First-generation lights](#first-generation-lights-h705a-h705b-h705c).

| What | Status |
|---|---|
| Color any segment or group of segments | Packet format matches Govee app captures on the H705E, byte for byte |
| One light for the whole run, with animations and scenes as effects | New |
| Govee app scenes, such as Christmas and Sunrise | Christmas confirmed on a real H705E |
| Optional light per segment (dashboards, groups, scenes, voice) | Works |
| Patterns: red/green alternating, blocks of color | Works |
| One color per **bulb** (streaming mode) | Confirmed on a real H705E, all 72 bulbs |
| Animated effects: chase, twinkle, color wipe, candy cane | Built on streaming mode |
| First-generation lights (H705A/B/C): segments | Same packet as above; reported working on a real H705C and H705A |
| First-generation lights: one color per bulb (sketch mode) | Packets match a Govee app capture on an H705C byte for byte; untested here |

It runs **alongside** Home Assistant's built-in *Govee lights local* integration, which still handles on/off, whole-run color and state. It doesn't touch UDP port 4002 while that integration is installed, so the two don't fight over the port.

## Install

**HACS (custom repository)**
1. HACS → ⋮ → *Custom repositories* → add `https://github.com/isaac-vh1/govee-eaves`, type **Integration**.
2. Download **Govee Eave Lights**, then restart Home Assistant.

**Manual:** copy `custom_components/govee_eaves` into your Home Assistant `config/custom_components/` folder and restart.

## Set up

1. In the **Govee Home** app, open the lights' settings and switch on **LAN Control**.
2. Home Assistant → *Settings → Devices & services → Add integration → Govee Eave Lights*.
3. Pick your lights from the list and accept the suggested segment and bulb counts.
4. **Check the counts** (next section), then fix them under the integration's *Configure* if needed.

If your lights aren't found, you can enter their IP address instead. When the address changes later, the integration finds the lights again by their Govee ID, usually within 10 minutes.

> **Separate IoT network?** Lights there usually can't be found automatically, so enter the IP address and give the controller a fixed one in your router. Home Assistant has to reach the lights on **UDP port 4003**. Allow that from Home Assistant to the lights. The lights don't need internet for this integration. Home Assistant needs it only to download the scene list.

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

## The Eave lights page

**Eave lights** in the sidebar shows your house with every bulb as it is now.

- **Lights:** on/off, brightness, a color wheel, animations and Govee scenes. Pick an animation or scene to see it on your house before turning it on. Star your favorites. Govee scenes are grouped by the app's categories. Their colors on screen come from Govee's data, but the movement is an estimate.
- **Calendar:** see and change what the lights do on every day (next section).
- **House setup** (administrators): build the shape of your light run from straight runs, peaks, slopes, corners and gaps, starting at bulb 1. Drag pieces by their dots to reorder them. *Show on my lights* colors each piece on the real lights, so you can match the bulb counts.

### Houses with several sides or strings

In *House setup*, set *Drawing* to **3D** if your lights go around corners. A *House corner* then turns the run to the next side of the house, as an outside or inside corner. Drag the picture sideways, or use its arrows, to walk around the house. The picture on the dashboard card turns too.

**Drag pieces in the picture to build your house.** Under *Add a piece*, drag one onto a straight run and it becomes part of that run, using some of its bulbs. Drop it anywhere else and it stands on its own, for example a second peak above another. A piece on a straight run slides along it; pull it away to put it somewhere else. Pieces snap together when their ends nearly touch. In 3D, a picked piece has two arrows: drag them to move it behind or in front of the others, or use *Forward* and *Back* below the picture. An end that you drop on the end or top of another piece joins it there, also when that is further back.

Tap a piece to change its bulbs and slope, or to untick *Lights* for a part of the house that has none. *All pieces* lists exact numbers and the order the string runs in. Add **New string** where another string on the same controller starts.

#### Several controllers on one house

Each controller is added as its own set of lights first. Then open *House setup* in the page of the one that should come first, and under *Lights on this house* choose **Join** next to the other. Their lengths can differ: bulbs count on from one string to the next. The picture, colors, animations, groups and calendar then cover both, and so does the first one's light entity. Use that entity in automations. *Take out* separates them again.

### Parts, groups and single bulbs

On the lights page, *What to change* is a bar above the *Color*, *Animations* and *Effects* tabs. Pick a piece of your house, a group, or *Pick bulbs*. You can also tap a part in the picture. Colors and animations then change only those bulbs, and the rest stays as it is.

Every piece of the house can be picked right away, and you can name it in *House setup*. For anything else, make a **group** there: any bulbs, several pieces together, or other groups. *Save as a group* does the same for the bulbs you picked.

Home Assistant keeps sending these mixes, and shows them again after it restarts or after the lights were off. Only colors that fit whole segments stay on without Home Assistant. Govee scenes always cover the whole house, so the *Effects* tab is grey while only a part is picked. The ✎ at the end of the bar chooses which parts it lists.

### Your own effects

The *Animations* tab has two kinds, each with *Make your own*.

**Basic** repeats one pattern. Start from an example or from scratch: pick up to 12 colors, then how they move (stay still, move, fill up, twinkle, fade or breathe), how fast and in which direction. Sparkles and fading tails are optional. The picture moves along while you change things.

**Advanced** is a series of steps on a timeline, for saying what every bulb does and when. Each step has its own start and length, in tenths of a second, and can fade in. In a step, pick bulbs by part, in the picture or by number, and give them a color, a pattern (one of your basic animations) or turn them off. The same pattern in the next step simply runs on. After the last step it repeats, stays as it is or goes dark. Play it or drag along the time to see any moment. First-generation lights can only take four pictures a second, so quicker changes are skipped there; the timing stays right.

After saving, the effect works like any other animation: on the whole house or a part, in the calendar, in the light's effect list, and by name in `govee_eaves.set_lights`. The pencil next to it changes or deletes it. These effects are sent by Home Assistant, so moving ones stop when it does.

### Effect groups

*Animations* lists your own and the built-in ones, such as *Rainbow* and *Candy cane scroll*. They work on the whole house or a part of it. *Effects* are in tabs of their own: favorites, your groups, and most of Govee's scene categories. Open a tab and press *Remove tab* to take it out; *+ Group* also brings removed tabs back. **+ Group** makes a tab of your own, such as *Game day*, with any mix of your effects, animations and Govee scenes. Groups also show on the dashboard card, unless you turn that off for a group.

### The calendar

Add **rules**, such as *every day from sunset to 11 PM, warm white*. A rule has:
- **What to show:** one color, an animation or scene, or off, with its own brightness. Parts of the house can show something else.
- **Days:** days of the week, all year or between two dates.
- **Hours:** between two times, sunset or sunrise. Or *whenever the lights are scheduled on*: the rule then only changes the look, like a Christmas theme for all of December.

Where rules overlap, the higher one in the list wins. Drag a rule by its dots to move it. Tap a day in the month to change just that day, or several days in a row. That comes before every rule, and *Back to normal* undoes it. The month shows the result.

The lights change only when the calendar does. A color or scene picked by hand, or set by an automation, stays until the calendar's next change. At the end of a rule's hours the lights go off. Administrators can change the calendar; everyone can see it.

### Sports

On the *Calendar* tab, press *Add a team*, pick a team, then when to show something:

- **On days with a game,** at the hours you set, or as a theme whenever the lights are scheduled on.
- **Before a game,** from as long before as you choose until it starts.
- **During a game,** until the result is in, also when it takes longer than usual.
- **After a win,** for as long as you choose.
- **From before to after a game,** as one stretch. For each end you choose a clock or sun time and a time around the game, and whether the first or the last of the two counts. For example: start at sunset or 60 minutes before the game, whichever is first, and stop at 11 PM or when the game ends, whichever is last.

Search for any team or league that ESPN covers with a schedule: American football, basketball, baseball, hockey, soccer, Australian football, lacrosse and volleyball, also in college. The best-known leagues are in the list without a search. Rugby and cricket teams can't be followed, as ESPN has no schedules for them.

Each moment shows an effect in the team's colors, or any color, animation or scene you pick instead. It becomes a rule above your other rules. From then on they are like any other rule and effect: change, move or switch them off as you like. Dark team colors are made brighter, since lights can't show them.

Games come from ESPN's public address, which isn't an official service. It needs no account and costs nothing, but it can refuse requests. Only the league and the team are sent, and only while a rule follows a team. *Add a team* also sends what you search for. The schedule is read every six hours, more often shortly before a game, and the score every minute while one is being played. Without internet the last known schedule stays in use, but a win can't be noticed.

### Home Assistant's calendars

On the *Calendar* tab, **Add a calendar** works like *Add a team*: choose a calendar, optionally words from the title, and what to show on the days of an event, before, during or after it. *Import from a link* brings in a calendar from elsewhere, by a link in iCal format:

- **Google Calendar:** the calendar's *Secret address in iCal format*, in its settings on a computer.
- **Apple Calendar:** the link of a calendar shared as *Public Calendar*. Anyone with that link can see it.
- **Outlook and others:** the ICS link of a published calendar.

The link is saved in Home Assistant's own Remote Calendar integration, which looks for changes once a day. You can remove the calendar there. For quicker updates from Google, use Home Assistant's Google Calendar integration instead.

There are two switches in *House setup*, both off at first (*Add a calendar* turns on the second) and each usable without the other:

- **Show the light schedule in Home Assistant's Calendar** adds a calendar with what your rules come down to. Automations can use it too. You still change the schedule on the Eave lights page.
- **Let calendar events control the lights** lets a rule follow events in any calendar in Home Assistant, such as Google Calendar or a local one. In a rule, choose *A calendar event*, pick the calendar and type words from the title, such as *Seahawks*. The look then shows during the event, starting earlier or ending later if you like, only before or after it, as one stretch from before to after it, or at set hours on the days of the event. All-day events use the hours you set.

These rules have a priority like any other rule. Events up to about three months ahead are read, a few moments after a calendar changes and at least every 15 minutes. If a calendar can't be reached, the last known events stay in use. Only the times of matching events are stored, not their titles.

**Dashboard card:** edit a dashboard, choose *Add card* and pick *Eave lights*. It shows your house, on/off, brightness and your favorites and effect groups as quick actions. With more than one set of lights, choose one with `entity`:
```yaml
type: custom:govee-eaves-card
entity: light.eave_lights
```

## Use it

You get one light, `light.<name>`: on/off, brightness, color, and an effect list with the animations and Govee's own app scenes.

**Scenes** play on the lights themselves, so they keep running without Home Assistant. The list for your model is downloaded from Govee once (only the model number is sent), saved, and checked for new scenes about once a month. Your own DIY scenes from the app aren't included.

**Keeping its status right:** in the integration's *Configure*, set *Light to follow* to the same lights added through another integration. On/off, brightness and whole-run color then update when something else changes the lights: right away through **Matter**, or within about 30 seconds through *Govee lights local*. The followed light can be hidden so only one shows.

**A light per segment:** switch on *Also create a light for each segment* in *Configure*. They show up as `light.<name>_segment_<n>`. The actions below work either way.

**Alternating red and green:**
```yaml
action: govee_eaves.set_pattern
data:
  device_id: <your device>
  colors: [red, green]
```

**A color or animation on a group, a piece of the house, or bulbs by number:**
```yaml
action: govee_eaves.set_lights
data:
  device_id: <your device>
  group: Peak # or lights: "1-8, 12"
  rgb_color: [255, 0, 0] # or effect: chase, or the name of your own effect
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
Home Assistant keeps resending the picture. With `hold: false` it doesn't, and the lights go back to what they showed before after about a minute.

Run `govee_eaves.stream_stop` to go back to the color from before. Setting any segment also ends streaming.

**Animated effects:** `chase`, `twinkle`, `color_wipe` and `candy_cane` (a scrolling stripe).
```yaml
action: govee_eaves.stream_effect
data:
  device_id: <your device>
  effect: candy_cane
  colors: [red, white]   # optional: each effect has its own defaults
  block: 3               # bulbs per stripe / chase group / wipe step
  speed: 5               # steps per second; one step moves a bulb
  reverse: false
```
For `twinkle`, the first color is the background and the others sparkle. An effect keeps running in Home Assistant until `stream_stop`, a segment change or another streaming action. Starting a new effect replaces the old one, and restarting Home Assistant stops it (animations picked on the page or in the light's effect list start again).

Colors can be `[r, g, b]`, `#rrggbb`, or a name. `green`, `warm white`, `cool white` and `amber` are tuned for lights. Other names follow web colors.

## First-generation lights (H705A, H705B, H705C)

| Model | Length | Bulbs | Segments of 4 |
|---|---|---|---|
| H705B | 50 ft | 36 | 9 |
| H705A | 100 ft | 72 | 18 |
| H705C | 150 ft | 108 | 27 |

These are picked automatically when the lights are found on your network. If you've added or removed light strings, the counts follow the bulbs actually installed: one H705C with 84 bulbs had 21 segments.

- **Segments, scenes, on/off and brightness** work as on the second generation. The segment packet is the same one, and one user reported it working on a real H705C and H705A.
- **Single bulbs** use *sketch* mode instead of streaming. In the only report so far, an H705C ignored the stream that the second generation takes, but showed a picture sent the way the Govee app's sketch tool sends it. The packets here match that capture byte for byte, but nobody has tested this integration on first-generation lights yet.
- A sketch stays on the lights by itself, so *hold* does nothing in sketch mode. *Stop streaming* sends the segment colors or scene from before again, because sketch lights don't go back on their own. Segments that were never set since Home Assistant started get the whole run's color.
- **Animations** are sent as a new sketch every step, at most 4 steps a second. Nobody knows yet how fast the controller takes sketches, so they may look slow or stutter.
- If *Identify lights* shows nothing, open the integration's options and switch *How single bulbs are colored* to *Stream*, then try again. The same switch lets a second-generation set try sketches.

## Things to know

- **State is assumed.** Over LAN the controller can't report segment colors, so the segment lights show what Home Assistant last sent. Following another light catches whole-run changes, but not segment colors or scenes picked in the Govee app.
- **Dropped packets.** Govee controllers miss some UDP packets, so every command goes out twice by default. If a segment sometimes doesn't change, raise *Send each command this many times* in the options.
- Segment changes that arrive together, such as a light group turning on, are batched into one packet per color.
- Effects and scenes from the Govee app are overwritten when you set segments.

## Credits

Protocol details come from public community research: the segment frame format and H705E captures from [govee-local-api](https://github.com/Galorhallen/govee-local-api), the scene format from [govee2mqtt](https://github.com/wez/govee2mqtt) and govee-local-api, the streaming format from community reverse-engineering of Govee's DreamView mode, and the first-generation segment and sketch packets from a report in [ha-liday-show issue 583](https://github.com/gdeboos/ha-liday-show/issues/583). This code is an independent implementation.

## License

MIT
