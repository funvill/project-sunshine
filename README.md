# Project Sunset

A five-year time-lapse of the western sky from a tower window in Burnaby, BC, looking toward
downtown Vancouver. **Sunset is the subject.** Real capture starts on the winter solstice,
**2026-12-21**. Until then a pilot runs on one Raspberry Pi CM4 with two cameras, to tune the cameras, the sync and the
daily video.

This README is the handoff: it says what exists, what state it is in, and where to start. The full
brief, with every decision and the reason for it, is [`CLAUDE.md`](CLAUDE.md). Changes are listed by
date in [`changelog.md`](changelog.md). Where this file and `CLAUDE.md` disagree, `CLAUDE.md` is
more likely to be current.

## How it works

1. **Capture (Pi):** a frame every 5 minutes, day and night, plus one a minute around sunset, on
   each camera. Each frame is a JPEG and a JSON metadata file (no DNG since 2026-11-16); a long night
   frame is added when it is dark. Frames are written to the Pi's own storage first.
2. **Sync (Pi to NAS):** frames are copied to an SMB share on the NAS and deleted from the SD card
   only once the copy is confirmed, so a NAS or network outage loses nothing.
3. **Alert (Home Assistant):** reads the frames on the NAS and warns when a camera's newest frame is
   more than about an hour old, when a frame reports a problem (undervoltage, heat, a full disk, a
   sync backlog), when the NAS is low on space, when the Pi is on battery, and when a sunset scores
   60 or more ([what it does and doesn't catch](#running-unattended)).
4. **Daily video (PC):** `tools/build_video.py` turns a day's frames into a vertical video for
   Instagram ([how](#building-a-days-video-by-hand)). It posts nothing. Only good sunsets are posted,
   by hand: a deterministic sky score (0 to 100, no AI) rates each day, and days scoring 60 or more
   are worth posting.

Frame layout on the NAS, with UTC names:

```
project_sunshine/<camera>/YYYY/MM/DD/<camera>_<UTC>.{jpg,json}   (+ _night.*, and _ev0.* / _ev-2.* at sunset)
```

`<camera>` is `cm4wide` (3.2 mm lens, from 2026-11-12) or `cm4city` (6 mm lens, from 2026-11-17).
`wide` holds the retired Pi 3's frames (to 2026-11-17).

Each `.json` holds the camera settings, a `Sun` block (azimuth, elevation, minutes from sunset), a
`Capture` block (how and why the frame was taken) and a `System` block (temperature, disk, checksums).
A `system.json` in each day folder holds what rarely changes.

## Current state

One CM4 (`sunshine`) runs two cameras: `cm4wide` (3.2 mm, the five-year series) and `cm4city`
(6 mm, downtown). Each takes a frame every 5 minutes, adds one a minute around sunset, and brackets
the sunset (ev+0 and ev-2). The Pi is on wired Ethernet (from 2026-11-24), with the USB Wi-Fi dongle
kept as a fallback, and runs from a UPS. Frames sync to the NAS, Home Assistant alerts, and the PC
rebuilds the daily report every night. The real run starts on the winter solstice, 2026-12-21.

As of 2026-11-29 the scripts on the Pi match `main`, apt's automatic updates are masked, and the only
experiment timer still running is the hourly weather log.

What is decided and current is in [`CLAUDE.md`](CLAUDE.md). Open work is in the
[issues](https://github.com/funvill/project-sunshine/issues). Every event and change, with dates,
is in [`changelog.md`](changelog.md).

## Running unattended

From the final install the system is meant to run for weeks with nobody touching it. This is what
looks after itself, what tells you when it can't, and what stays silent.

**Recovers by itself**
- A capture that fails is retried on the next slot, 5 minutes later; a hung camera call is killed after
  60 s. Locks are `flock`s, so a crash leaves none behind, and half-written frames are recovered.
- **Cameras:** 3 failed captures of one camera within 60 minutes reboot the Pi (`CAMWATCH`), and that
  includes a camera that has dropped off the bus.
- **Network:** 10 minutes without the gateway over both Ethernet and Wi-Fi resets the dongle; 30 minutes
  reboots (`NETWATCH`). Each check reboots at most once every 6 hours, so neither can loop.
- **Hard freeze:** the 15 s hardware watchdog reboots it.
- **NAS down:** frames wait on the Pi and sync, oldest first, when the share returns.
- **Power cut:** the UPS keeps the Pi running (at least 2 h 27 min measured). If a cell falls under
  3.3 V, capture and sync pause, and start again when mains returns. The Pi is never halted.
- The Pi's logs that grow with every capture or sync (`capture.log`, `sync.log`, `kernel.log`, `ups.log`,
  the watchdog logs) are size-capped; `sky.log` adds one line a day; the system journal is in RAM.

**Alerts (Home Assistant, to the phone)**
- A camera's newest frame on the NAS is more than about 70 minutes old. This is the catch-all: a dead
  Pi, camera, network, sync or NAS mount all end up here.
- A frame's own health: undervoltage or throttling, temperature, disk use, more than 150 frames waiting to
  sync, a tiny or repeated JPEG.
- NAS free space under 100 GB (about a month of frames).
- The Pi on battery.
- A sunset scoring 60 or more: the cue to build and post that day's video.

**Silent: nothing tells you**
- **Home Assistant itself down**, or its phone notifier broken. There is no outside heartbeat (#22).
  If the phone has been quiet for a long time, open HA and look.
- **Lost sunset frames while the 5-minute frames carry on.** Alerts watch the newest 5-minute frame
  only. Failed dense and night captures count toward the camera watchdog's reboot, but dense frames
  that are never attempted (the sun script failing logs only a `WARN dense` line) and failed bracket
  shots show only in `capture.log` or in the report's frame count.
- **The daily report failing** (the PC off or logged out, the NAS share not mounted, a push refused).
  Every failure is logged in `../project-sunshine-reports.log`, but nothing sends it anywhere: the
  report just stops getting new days. The camera check flags a report more than a day behind.
- **A cold boot with the internet down.** The RTC has no coin cell yet, so after a power cut long
  enough to empty the UPS the Pi won't capture until NTP answers. The frame-age alert fires, but
  nothing on the Pi can fix it.

**Limits**
- **NAS outage:** the eMMC had 26 GB free on 2026-11-29, and both cameras make about 3.6 GB a day
  (late November). Space is given up in order of importance: `cm4city` stops at 50% full, the sunset
  bracket at 80%, the night frames at 95%, and every capture under 100 MB free. `cm4wide`'s 5-minute
  and dense frames, the five-year series, last about 12 days; nothing at all is lost for about the
  first 3.
- **Power cut:** at least 2 h 27 min on the UPS (measured in November).

**Known limits, left as they are** (found in the 2026-11-29 review, not checked against the code
and not fixed, by Steven's choice, for `v1.0.0`)
- If the router loses power in a cut, the network watchdog reboots the Pi on battery after 30 minutes.
- If the UPS board's USB link doesn't come back after a cut, capture and sync stay paused until a
  reboot. The frame-age alert is the only sign.
- No alert when an evening has too few sunset frames (above).
- The capture unit's 300 s limit is shorter than the worst case of several shots hanging in a row
  (about 390 s); such a run would lose its bracket or night frame.

**When an alert comes**
1. Run the camera check (`python tools/camera_check.py --hours 24`, or ask Claude to "check the
   cameras"). It reads the Pi and the NAS and changes nothing.
2. Look up the matching case in [docs/setup.md](docs/setup.md): the safeguards, the watchdog, the UPS,
   and "Rebuild a Pi" for a dead eMMC.
3. Record any gap or event in [`changelog.md`](changelog.md), with UTC and Vancouver times.

**Before leaving it** (Steven): save a frozen eMMC image and fill in the table at the end of
[docs/setup.md](docs/setup.md); fit the RTC coin cell; freeze the settings on Dec 14 (`PROFILE_ID`); and
check that the phone gets a test alert.

## Version

The git tag `v1.0.0` (2026-11-29) marks the version for the final install. On that day every
file deployed on the Pi matched it: the scripts in `~/sunset`, the systemd units (apart from the
user name and paths `install.sh` writes), the watchdog config and the experiment scripts. A change
deployed to the Pi after that needs a new tag and a `changelog.md` entry, so the tag always says
what is running. To check the Pi against the repo, compare `sha256sum ~/sunset/*` with the files in `pi/`.

## Layout

| Folder | What is in it | Read |
|---|---|---|
| `pi/` | Everything that runs on the Pi: capture, sync, metadata, sun position, the evening sky score for the good-sunset notification, self-test, diagnostics page with focus peaking, systemd units. Copied flat into `~/sunset` | [Pi setup guide](docs/setup.md) |
| `nas/` | The daily sunset video job (Python + ffmpeg), run on the PC by `tools/build_video.py`, and the camera's `crop.cm4wide.json` | [nas/README.md](nas/README.md) |
| `experiments/` | Pilot experiment runner and the hourly weather log. Not part of production capture | Issue #3 |
| `tools/` | PC-side helpers, no AI: `camera_check.py` (read-only health check of the Pi, cameras and NAS), `build_video.py` (builds one day's Instagram video and prints its sky score), `fuse_sunset.py` (merges the sunset bracket so the sunset isn't blown out), `build_reports.py` and `daily_reports.py` (the daily report, and the nightly job that rebuilds and pushes it), `issue_blur.py` (blurs the nearby buildings in images posted to issues), `fog_scan.py` (measures how clear each frame is, to find fog or condensation, #33; measuring only, no alert), `moon.py` (the moon's phase and when it is in frame, for the report), `frames.py` (the frame-name helper they share) | [Building a video](#building-a-days-video-by-hand) |
| `reports/` | A page of every day of the wide camera: the sunset point as a 100 px thumbnail, the sky score (with an SVG graph), frames taken and missed, the forecast at sunset, the Pi's health, the moon and the day's events. Made by `tools/build_reports.py`, rebuilt and pushed every night by `tools/daily_reports.py` | [Reports](#reports) |
| `homeassistant/` | The alerts (frame age, health, NAS space, UPS, good sunset), copied into Home Assistant by hand | [Pi setup guide](docs/setup.md#home-assistant-alert) |
| `tests/` | Offline tests with a stubbed camera and NAS | Below |
| `docs/` | Pi setup guide and hardware notes | [hardware notes](docs/hardware/README.md) |

## Getting started

**To work on the code:** no Pi or NAS is needed. Run the tests:

```bash
bash tests/run.sh            # all; or name some: bash tests/run.sh 17_ dense test_ups
```

```bash
python3 tests/test_daily.py
```

```bash
python3 tests/test_fuse_sunset.py
```

They need bash, coreutils and Python 3. The video tests also need ffmpeg and are skipped without it.
Write a failing test first, then the change.

**To set up a Pi:** follow [docs/setup.md](docs/setup.md). For the CM4, start `~/sunset/sunset.env` from
`pi/hosts/cm4.env` (the live settings; `pi/sunset.env.example` documents every setting but leaves the
watchdogs and the bracket off) and set the real site coordinates there. On the pilot Pi,
`./sunset-selftest.sh` checks the camera, clock, disk, memory, capture time, IR-cut filter and NAS.

**To build a day's video:** run `tools/build_video.py` on the PC ([below](#building-a-days-video-by-hand));
the job's settings are in [nas/README.md](nas/README.md). Nothing schedules it: build the video when
Home Assistant says a sunset scored 60 or more.

### Building a day's video by hand

`tools/build_video.py` builds one day's video on a PC, with no AI and no tokens. It runs the daily
job (`nas/sunset-daily.py`) for a chosen sunset date, reads the frames from the NAS share and posts nothing:

```bash
python tools/build_video.py --camera cm4wide --date 2026-11-17 --start 07:30 --redo --crop nas/crop.cm4wide.json --fuse-production
```

Set `SUNSET_NAS` once on the PC to the `project_sunshine` folder on the share (for example `//<nas-host>/camera/project_sunshine`; the host is kept out of this repo), or pass `--nas`. It needs ffmpeg, and numpy and OpenCV for `--fuse-production`. It prints the video path and the **sky score**
(0 to 100, from how much of the sky is lit warm around sunset; provisional, see
[nas/README.md](nas/README.md#sky-score)). `--start 07:30` starts at that local time, `--fuse-production` merges the sunset bracket (the
`_ev0`/`_ev-2` frames that `BRACKET=1` saves beside each sunset frame, #10) first and blends each sunset
minute with its neighbours (1:2:1, to calm the cloud flicker; `--no-blend` to skip it), and `--redo` builds a day again. Optional fixes, off unless asked for: `--dusk-gains R,B`
re-colours the frames after sunset as if shot with fixed colour gains (on `cm4wide` its night gains
`2.20,2.80`, which turn auto white balance's teal dusk blue), coming in over `--dusk-ramp` minutes (5,15);
`--deflicker MIN` steadies the brightness of the 1-a-minute frames area by area over that many minutes
either side (3 calmed Nov 12's glow from a 147-164-146 swing to 152-154). The merge fades out 5 to 12
minutes after sunset. Changing any of them on a day already built needs `--redo`. The Nov 12
video with both: `--dusk-gains 2.20,2.80 --deflicker 3`. The camera's `crop.json`
(calibration, tighter view, tower blur) is `nas/crop.cm4wide.json`.

### Reports

`reports/index.html` is rebuilt by `tools/build_reports.py`, with no AI, every night (below) and by hand
when needed. It reads the frames on the NAS (the `nas` line of the git-ignored
`tools/camera_check.hosts`, or `--frames`) and only redoes new days and the last two:

```bash
python tools/build_reports.py            # --camera cm4wide by default; --redo rebuilds every day
```

**Every day, with no AI:** Task Scheduler on the PC runs `tools/daily_reports.py` at 01:30 (task
`Project Sunset daily report`). It works in its own detached worktree beside this checkout
(`../project-sunshine-reports`, moved to `origin/main` each run), rebuilds `reports/`, and if anything
changed commits only `reports/` as SWS-Chipkin and pushes it straight to `main` with the `funvill` gh
token. Log: `../project-sunshine-reports.log`. `--dry-run` builds without committing. The task runs only
while Steven is logged on, so it can reach the NAS share.

One row a day, newest first: a 100 x 100 thumbnail of the point where the sun meets the horizon, from the
frame nearest sunset whatever the weather (its column from the calibration in `nas/crop.cm4wide.json`, its
row from `HORIZON_Y` in the script, the tower blur applied first), the sky score by the NAS job's own
functions, the sunset time and bearing, frames taken and missed, the Open-Meteo forecast at sunset, the
Pi's health from the frames' `System` blocks, the moon (its phase at 17:00, and the local times it is in
the camera's frame after dark, from `tools/moon.py`: worked out, not seen, so cloud may hide it), and the
`**Event:**` entries of that day in `changelog.md`.
`reports/sky-scores.svg` is the score graph. A new camera position needs its horizon row added to
`HORIZON_Y`, or its days get no thumbnail. Open the page through a local server
(`python -m http.server --directory reports`) or a browser; GitHub shows HTML as source.

## Rules

- **Never commit frames, `sunset.env` or credentials.** The repo is public. `sunset.env` holds the
  real coordinates, and the NAS login lives only in a root-only file on the Pi.
- **Frame files carry no site coordinates**, in case they are ever published. The caption carries no
  coordinates or location either. The video itself shows the city and the view direction, at Steven's
  request (2026-11-13), and the near towers get a light blur.
- **Filenames are UTC.** The frame layout doesn't change.
- **Change `SETUP_ID` in `sunset.env`** whenever the camera, lens, focus, mount or hood changes.
- **Add a `changelog.md` entry with every change**, including changes made only on the Pi.
- **Commits by an AI agent** are authored as `SWS-Chipkin <sws-dev@chipkin.com>`.
- Capture-schedule and camera-setting changes on the Pi are production changes: ask the owner first.

## Hardware

Two cameras, both IMX477, on one CM4 on a MyPi board: `cm4wide`, an Arducam B0240E with a 3.2 mm lens
(about 93° estimated, likely wider; sold as 120°), and `cm4city`, an Arducam UC-517 with the Pi 6 mm CS lens.
Both sit loose behind the glass under a black foam hood. The plan for the real run is a 3D-printed keyed
mount stuck to the glass. Details and the shopping list are in `CLAUDE.md` and
[docs/hardware/README.md](docs/hardware/README.md).
