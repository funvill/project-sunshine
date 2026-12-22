"""One time-lapse of every recorded day of a camera: every frame, so the sunset hour runs at 1 a minute.

    python tools/build_timelapse.py --camera cm4wide --fuse     # SUNSET_NAS set to the share's project_sunshine folder
    python tools/build_timelapse.py --camera cm4wide --from 2026-11-20 --to 2026-12-08 --fps 30

Takes every regular frame, the dense 1-a-minute ones around sunset included, so the sunset plays
five times slower than the rest of the day; a 5-minute slot with a long night frame (_night) shows
only that frame, which shows the city (no flicker between short and long exposures at dusk; a slot
without one between two that have one is left out). Each frame is scaled to 1920 wide, cut to 16:9
from near the top (the sky), and stamped with the local date and time. Private use: no tower blur.

--fuse treats each evening the way tools/build_video.py --fuse-production --dusk-gains does
(tools/fuse_sunset.py): the ev+0 and ev-2 bracket merged, the frames after sunset re-coloured to fixed
colour gains (--dusk-gains, cm4wide's NIGHT_AWB by default; it fixes the teal dusk), then each sunset
minute blended 1:2:1 with its neighbours (and --deflicker if asked for). Evenings without a bracket get
the dusk colour only. Needs numpy and OpenCV.

Cached, so a later run only does what changed: each day is encoded on its own into
<cache>/<camera>/<date>[_fused].mp4 (about 10 MB; --cache, by default project_sunshine_timelapse on the
share beside project_sunshine), made again only when that day's frames, its evening's frames and
brackets, or the settings change. The fused frames themselves are not kept (about 600 MB an evening
at full size): they are made on this PC in <out>/<camera>/timelapse-work/<date>/ and deleted once the
day is encoded. The video is the segments joined without re-encoding:
<out>/<camera>_<first>_<last>[_fused].mp4. --no-cache makes every segment again.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import frames  # noqa: E402

TZ = ZoneInfo("America/Vancouver")
W, H = 1920, 1080
TOP = 40            # rows cut from the top of the 1920x1440 frame; the rest of the cut is from the bottom
SLOT = 300          # seconds
FONTS = ("C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
RENDER_VERSION = 1  # bump when render() changes, so cached segments are made again
FUSE_VERSION = 1    # bump when the evening's treatment changes, so cached fused frames are made again


def scan_day(camera_dir, day):
    """(folder, {name: (size, mtime)}) of a UTC day folder (one listing, no per-file stat over SMB)."""
    folder = Path(camera_dir, "%04d" % day.year, "%02d" % day.month, "%02d" % day.day)
    try:
        with os.scandir(folder) as it:
            return folder, {e.name: (e.stat().st_size, int(e.stat().st_mtime)) for e in it}
    except OSError:
        return folder, {}


def pick_frames(camera_dir, first, last):
    """([(utc, path)] oldest first, {path: (size, mtime)}): every regular frame, or just the night
    frame in a 5-minute slot that has one."""
    slots, stats = {}, {}
    day = first - timedelta(days=1)   # the folders are UTC days; local days start 7-8 h later
    while day <= last + timedelta(days=1):
        folder, files = scan_day(camera_dir, day)
        for name, stat in files.items():
            parsed = frames.parse(name)
            if not parsed or parsed[2] not in (None, "night") or stat[0] == 0:
                continue
            when = parsed[1]
            if not first <= when.astimezone(TZ).date() <= last:
                continue
            path = folder / name
            stats[path] = stat
            key = int(when.timestamp()) // SLOT
            regular, night = slots.get(key, ({}, None))
            if parsed[2] == "night":
                night = night or (when, path)
            else:
                regular.setdefault(int(when.timestamp()) // 60, (when, path))   # one a minute
            slots[key] = (regular, night)
        day += timedelta(days=1)
    out = []
    for key in sorted(slots):
        regular, night = slots[key]
        if not regular:
            continue
        if night is None and all(slots.get(k, ({}, None))[1] for k in (key - 1, key + 1)):
            continue   # a short exposure between two night frames flashes dark: leave the slot out
        shots = sorted(regular.values())
        if night is not None:   # stamped with the slot's own time; the night frame is taken just after it
            out.append((shots[0][0], night[1]))
        else:
            out.extend(shots)
    return out, stats


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]


def evening_inputs(camera_dir, window):
    """What an evening's fused frames depend on: the names and sizes of its frames, brackets and JSON."""
    start, end = window
    seen = []
    day = start.date()
    while day <= end.date():
        _, files = scan_day(camera_dir, day)
        for name, (size, _) in files.items():
            parsed = frames.parse(name) or frames.parse(name[:-5] + ".jpg")
            if parsed and parsed[2] in (None, "ev0", "ev-2") and start <= parsed[1] <= end:
                seen.append((name, size))
        day += timedelta(days=1)
    return sorted(seen)


def load_fuse():
    spec = importlib.util.spec_from_file_location("fuse_sunset", HERE / "fuse_sunset.py")
    fuse = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fuse)   # needs numpy and OpenCV, so only loaded when asked for
    return fuse


def fuse_evening(fuse, camera_dir, day, out, settings):
    """Treat one evening into out (emptied first) and return {frame file name: fused path}."""
    if out.exists():
        shutil.rmtree(out)   # only this tool's own working folder
    out.mkdir(parents=True)
    cam, window = str(camera_dir), fuse.evening_window(day)
    brackets = fuse.production_bracket(cam, *window)
    made = fuse.fuse_bracket(brackets, cam, str(out), force=True)
    if settings["dusk_gains"]:
        fuse.dusk_colour(cam, str(out), window[0], window[1], settings["dusk_gains"], settings["dusk_ramp"])
    if made:
        fuse.blend_bracket(brackets[0], cam, str(out))
    if settings["deflicker"]:
        fuse.deflicker_minutes(cam, str(out), window[0], window[1], settings["deflicker"])
    swap = {}
    for name in os.listdir(out):
        parsed = frames.parse(name)
        if parsed and parsed[2] is None:
            swap[name] = out / name
    return swap


def render(item, font):
    when, path = item
    try:
        im = Image.open(path)
        im.draft("RGB", (W, H))   # decode at half size: much faster for a 4056-wide JPEG
        im = im.convert("RGB").resize((W, W * im.height // im.width), Image.LANCZOS)
    except OSError as e:
        print("skipped %s: %s" % (path.name, e), file=sys.stderr)
        return None
    im = im.crop((0, TOP, W, TOP + H))
    text = when.astimezone(TZ).strftime("%Y-%b-%d  %H:%M")
    draw = ImageDraw.Draw(im)
    draw.text((40, H - 90), text, font=font, fill="white", stroke_width=3, stroke_fill="black")
    return im.tobytes()


def encode(items, video, fps, crf, font, workers):
    """Render items into one H.264 file (written beside, then moved into place). Returns frames written."""
    tmp = video.with_suffix(".part.mp4")
    ffmpeg = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H),
         "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
         "-pix_fmt", "yuv420p", str(tmp)],
        stdin=subprocess.PIPE)
    written = 0
    with ThreadPoolExecutor(workers) as pool:
        batch = workers * 4   # map submits everything at once: batches keep memory to a few hundred MB
        for start in range(0, len(items), batch):
            for raw in pool.map(lambda item: render(item, font), items[start:start + batch]):   # keeps the order
                if raw is not None:
                    ffmpeg.stdin.write(raw)
                    written += 1
    ffmpeg.stdin.close()
    if ffmpeg.wait() or not written:
        tmp.unlink(missing_ok=True)
        return 0
    os.replace(tmp, video)
    return written


def parse_pair(text):
    if text.lower() in ("", "none", "off"):
        return None
    r, b = (float(v) for v in text.split(","))
    return (r, b)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--camera", default="cm4wide")
    ap.add_argument("--nas", default=os.environ.get("SUNSET_NAS"), help="the share's project_sunshine folder")
    ap.add_argument("--from", dest="first", type=date.fromisoformat, help="first local date (default: the first frame)")
    ap.add_argument("--to", dest="last", type=date.fromisoformat, help="last local date (default: yesterday)")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--crf", type=int, default=20)
    ap.add_argument("--out", default=str(Path.home() / "Documents" / "sunset-daily-out"))
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--fuse", action="store_true", help="treat each evening as the daily video does (see above)")
    ap.add_argument("--dusk-gains", type=parse_pair, default=(2.20, 2.80), metavar="R,B",
                    help="with --fuse: colour gains after sunset (default 2.20,2.80, cm4wide's NIGHT_AWB; 'none' for off)")
    ap.add_argument("--dusk-ramp", type=parse_pair, default=(5.0, 15.0), metavar="FROM,TO",
                    help="minutes after sunset over which --dusk-gains comes in (default 5,15)")
    ap.add_argument("--deflicker", type=int, default=0, metavar="MIN",
                    help="with --fuse: steady the 1-a-minute frames over this many minutes either side (off by default)")
    ap.add_argument("--cache", help="where the day segments are kept (default: project_sunshine_timelapse beside --nas)")
    ap.add_argument("--no-cache", action="store_true", help="make every fused evening and day segment again")
    args = ap.parse_args()
    if not args.nas:
        ap.error("set SUNSET_NAS (or pass --nas)")
    camera_dir = Path(args.nas) / args.camera
    if args.first is None:
        y = min(os.listdir(camera_dir))
        m = min(os.listdir(camera_dir / y))
        d = min(os.listdir(camera_dir / y / m))
        args.first = date(int(y), int(m), int(d))
    args.last = args.last or date.today() - timedelta(days=1)
    cache = Path(args.out) / args.camera   # the working folder for fused frames (local: fast, deleted after)
    seg_dir = Path(args.cache) if args.cache else Path(args.nas).parent / "project_sunshine_timelapse"
    seg_dir = seg_dir / args.camera
    use_cache = not args.no_cache

    items, stats = pick_frames(camera_dir, args.first, args.last)
    if not items:
        sys.exit("no frames between %s and %s" % (args.first, args.last))
    days = sorted({when.astimezone(TZ).date() for when, _ in items})
    first, last = days[0], days[-1]
    video = Path(args.out) / ("%s_%s_%s%s.mp4" % (args.camera, first, last, "_fused" if args.fuse else ""))
    print("%d frames, %s to %s, %.1f min at %d fps -> %s"
          % (len(items), first, last, len(items) / args.fps / 60, args.fps, video), flush=True)

    font = ImageFont.truetype(next(f for f in FONTS if os.path.exists(f)), 48)
    seg_dir.mkdir(parents=True, exist_ok=True)
    settings = {"render": {"version": RENDER_VERSION, "w": W, "h": H, "top": TOP, "fps": args.fps, "crf": args.crf}}
    fuse = None
    if args.fuse:
        settings["fuse"] = {"version": FUSE_VERSION, "dusk_gains": args.dusk_gains, "dusk_ramp": args.dusk_ramp,
                            "deflicker": args.deflicker}
        fuse = load_fuse()

    jobs, segments = [], []
    for day in days:
        day_items = [(w, p) for w, p in items if w.astimezone(TZ).date() == day]
        inputs = {"frames": [(w.isoformat(), p.name, stats[p]) for w, p in day_items], "settings": settings}
        if fuse:
            inputs["evening"] = evening_inputs(camera_dir, fuse.evening_window(day))
        key = digest(inputs)
        # one segment per day and kind, so a fused and a plain run don't overwrite each other
        seg = seg_dir / ("%s%s.mp4" % (day, "_fused" if args.fuse else ""))
        try:
            cached = use_cache and seg.exists() and json.loads(seg.with_suffix(".json").read_text())["key"] == key
        except (OSError, ValueError, KeyError):
            cached = False
        if not cached:
            jobs.append((day, day_items, seg, key))
        segments.append(seg)

    def one(job):
        day, day_items, seg, key = job
        work = cache / "timelapse-work" / day.isoformat()
        try:
            if fuse:
                swap = fuse_evening(fuse, camera_dir, day, work, settings["fuse"])
                day_items = [(w, swap.get(p.name, p)) for w, p in day_items]
            n = encode(day_items, seg, args.fps, args.crf, font, max(2, args.workers // 2))
        finally:
            shutil.rmtree(work, ignore_errors=True)
        if n:
            seg.with_suffix(".json").write_text(json.dumps({"key": key, "frames": n}))
        return day, n, sum(1 for _, p in day_items if work in p.parents)

    print("%d of %d days to make, %d from the cache" % (len(jobs), len(days), len(days) - len(jobs)), flush=True)
    with ThreadPoolExecutor(max(1, args.workers // 4) if fuse else 1) as pool:
        for day, n, fused in pool.map(one, jobs):
            print("day %s: %d frames encoded%s" % (day, n, ", %d fused or re-coloured" % fused if fuse else ""),
                  flush=True)
            if not n:
                sys.exit("day %s: nothing encoded" % day)

    listing = seg_dir / "concat.txt"
    listing.write_text("".join("file '%s'\n" % s.as_posix() for s in segments))
    tmp = video.with_suffix(".part.mp4")
    rc = subprocess.call(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
                          "-c", "copy", "-movflags", "+faststart", str(tmp)])
    if rc:
        tmp.unlink(missing_ok=True)
        sys.exit("ffmpeg concat failed")
    os.replace(tmp, video)
    print("video: %s" % video)


if __name__ == "__main__":
    main()
