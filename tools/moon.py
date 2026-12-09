"""The moon's phase, and when it is in the camera's frame after dark. No AI, no extra packages.

Positions use the main terms of Meeus, Astronomical Algorithms, ch. 47 (moon) and ch. 25 (sun,
low precision): about 0.1-0.3 deg, ample for "is it in the picture". The place is Burnaby's city
centre, not the site (the site's coordinates live only in sunset.env), which moves the moon by far
less than that.
"""
import datetime as dt
import math

SITE_LAT, SITE_LON = 49.25, -123.00   # Burnaby city centre, public; not the camera's site
LOCAL = dt.timezone(dt.timedelta(hours=-7), "Vancouver")   # as tools/build_reports.py VAN_TZ
DARK_SUN = -6.0          # deg: civil dusk is over, the moon stands out
MIN_ELEVATION = 1.0      # deg, topocentric: above the far horizon (the towers may still hide it)
STEP_MIN = 5

_SIN, _COS, _RAD, _DEG = math.sin, math.cos, math.radians, math.degrees

# (D, M, M', F, longitude in 1e-6 deg, distance in m)
_LR = ((0, 0, 1, 0, 6288774, -20905355), (2, 0, -1, 0, 1274027, -3699111), (2, 0, 0, 0, 658314, -2955968),
       (0, 0, 2, 0, 213618, -569925), (0, 1, 0, 0, -185116, 48888), (0, 0, 0, 2, -114332, -3149),
       (2, 0, -2, 0, 58793, 246158), (2, -1, -1, 0, 57066, -152138), (2, 0, 1, 0, 53322, -170733),
       (2, -1, 0, 0, 45758, -204586), (0, 1, -1, 0, -40923, -129620), (1, 0, 0, 0, -34720, 108743),
       (0, 1, 1, 0, -30383, 104755), (2, 0, 0, -2, 15327, 10321), (0, 0, 1, 2, -12528, 0),
       (0, 0, 1, -2, 10980, 79661), (4, 0, -1, 0, 10675, -34782), (0, 0, 3, 0, 10034, -23210),
       (4, 0, -2, 0, 8548, -21636), (2, 1, -1, 0, -7888, 24208), (2, 1, 0, 0, -6766, 30824),
       (1, 0, -1, 0, -5163, -8379), (1, 1, 0, 0, 4987, -16675), (2, -1, 1, 0, 4036, -12831),
       (2, 0, 2, 0, 3994, -10445), (4, 0, 0, 0, 3861, -11650), (2, 0, -3, 0, 3665, 14403),
       (0, 1, -2, 0, -2689, -7003), (2, -1, -2, 0, 2390, 10056), (1, 0, 1, 0, -2348, 6322),
       (2, -2, 0, 0, 2236, -9884))
# (D, M, M', F, latitude in 1e-6 deg)
_B = ((0, 0, 0, 1, 5128122), (0, 0, 1, 1, 280602), (0, 0, 1, -1, 277693), (2, 0, 0, -1, 173237),
      (2, 0, -1, 1, 55413), (2, 0, -1, -1, 46271), (2, 0, 0, 1, 32573), (0, 0, 2, 1, 17198),
      (2, 0, 1, -1, 9266), (0, 0, 2, -1, 8822), (2, -1, 0, -1, 8216), (2, 0, -2, -1, 4324),
      (2, 0, 1, 1, 4200))


def _days(t):
    """Days from J2000.0 (UT, near enough to TT here)."""
    return (t - dt.datetime(2000, 1, 1, 12, tzinfo=dt.timezone.utc)).total_seconds() / 86400.0


def ecliptic(t):
    """The moon's geocentric (longitude deg, latitude deg, distance km) at UTC datetime t."""
    T = _days(t) / 36525.0
    Lp = 218.3164477 + 481267.88123421 * T
    args = (297.8501921 + 445267.1114034 * T, 357.5291092 + 35999.0502909 * T,
            134.9633964 + 477198.8675055 * T, 93.2720950 + 483202.0175233 * T)
    E = 1 - 0.002516 * T
    sl = sr = sb = 0.0
    for d, m, mp, f, lon, dist in _LR:
        a = _RAD(d * args[0] + m * args[1] + mp * args[2] + f * args[3])
        e = E ** abs(m)
        sl += lon * e * _SIN(a)
        sr += dist * e * _COS(a)
    for d, m, mp, f, lat in _B:
        sb += lat * E ** abs(m) * _SIN(_RAD(d * args[0] + m * args[1] + mp * args[2] + f * args[3]))
    return (Lp + sl / 1e6) % 360, sb / 1e6, 385000.56 + sr / 1000.0


def sun_longitude(t):
    """The sun's apparent ecliptic longitude, deg (Meeus ch. 25, low precision)."""
    T = _days(t) / 36525.0
    M = _RAD(357.52911 + 35999.05029 * T)
    C = (1.914602 - 0.004817 * T) * _SIN(M) + 0.019993 * _SIN(2 * M) + 0.000289 * _SIN(3 * M)
    omega = _RAD(125.04 - 1934.136 * T)
    return (280.46646 + 36000.76983 * T + C - 0.00569 - 0.00478 * _SIN(omega)) % 360


def _altaz(t, lon_ecl, lat_ecl, lat, lon):
    """(azimuth from north, elevation), deg, geocentric, from ecliptic coordinates."""
    eps = _RAD(23.439291 - 0.0130042 * _days(t) / 36525.0)
    l, b = _RAD(lon_ecl), _RAD(lat_ecl)
    ra = math.atan2(_SIN(l) * _COS(eps) - math.tan(b) * _SIN(eps), _COS(l))
    dec = math.asin(_SIN(b) * _COS(eps) + _COS(b) * _SIN(eps) * _SIN(l))
    lst = _RAD((280.46061837 + 360.98564736629 * _days(t) + lon) % 360)
    h, phi = lst - ra, _RAD(lat)
    el = math.asin(_SIN(phi) * _SIN(dec) + _COS(phi) * _COS(dec) * _COS(h))
    az = math.atan2(_SIN(h), _COS(h) * _SIN(phi) - math.tan(dec) * _COS(phi))
    return (_DEG(az) + 180) % 360, _DEG(el)


def sun_altaz(t, lat=SITE_LAT, lon=SITE_LON):
    """The sun's (azimuth, elevation), deg; elevation without refraction (centre at -0.83 at sunset)."""
    return _altaz(t, sun_longitude(t), 0.0, lat, lon)


def moon_altaz(t, lat=SITE_LAT, lon=SITE_LON):
    """The moon's (azimuth, elevation), deg, as seen from the ground (parallax applied, no refraction)."""
    lon_ecl, lat_ecl, dist = ecliptic(t)
    az, el = _altaz(t, lon_ecl, lat_ecl, lat, lon)
    return az, el - _DEG(math.asin(6378.14 / dist)) * _COS(_RAD(el))


def phase(t):
    """(fraction lit 0-1, waxing, name) at UTC datetime t."""
    lon, lat, dist = ecliptic(t)
    elong = (lon - sun_longitude(t)) % 360
    psi = math.acos(_COS(_RAD(lat)) * _COS(_RAD(elong)))
    i = math.atan2(149.6e6 * math.sin(psi), dist - 149.6e6 * math.cos(psi))
    lit = (1 + math.cos(i)) / 2
    waxing = elong < 180
    if lit < 0.03:
        name = "new moon"
    elif lit > 0.97:
        name = "full moon"
    elif 0.45 <= lit <= 0.55:
        name = "first quarter" if waxing else "last quarter"
    else:
        name = ("waxing " if waxing else "waning ") + ("crescent" if lit < 0.5 else "gibbous")
    return lit, waxing, name


def frame_x(azimuth, cal):
    """The column the bearing falls on with the calibration {cx, f_px, az0_deg}, or None if behind."""
    d = (azimuth - cal["az0_deg"] + 180) % 360 - 180
    if abs(d) >= 89:
        return None
    return cal["cx"] + cal["f_px"] * math.tan(_RAD(d))


def in_view(day, cal, width=4056, lat=SITE_LAT, lon=SITE_LON):
    """[(start, end)] UTC datetimes in local `day` when the moon is in frame, above the horizon, after dark."""
    start = dt.datetime(day.year, day.month, day.day, tzinfo=LOCAL).astimezone(dt.timezone.utc)
    spans, run = [], None
    for k in range(24 * 60 // STEP_MIN):   # to 23:55: midnight belongs to the next day
        t = start + dt.timedelta(minutes=k * STEP_MIN)
        az, el = moon_altaz(t, lat, lon)
        x = frame_x(az, cal)
        ok = (el >= MIN_ELEVATION and x is not None and 0 <= x < width
              and sun_altaz(t, lat, lon)[1] < DARK_SUN)
        if ok:
            run = (run[0], t) if run else (t, t)
        elif run:
            spans.append(run)
            run = None
    if run:
        spans.append(run)
    return spans


def note(lit, waxing, name, spans):
    """One line for the report: phase, and when it is in frame after dark (local times)."""
    text = "Moon: %s, %d%% lit; " % (name, round(lit * 100))
    if not spans:
        return text + "not in frame after dark"
    return text + "in frame after dark " + ", ".join(
        "%s–%s" % (a.astimezone(LOCAL).strftime("%H:%M"), b.astimezone(LOCAL).strftime("%H:%M")) for a, b in spans)
