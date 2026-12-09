"""Offline tests for tools/moon.py: the moon's place and phase against published values."""
import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import moon  # noqa: E402

UTC = dt.timezone.utc
CAL = {"cx": 2028, "f_px": 1880.0, "az0_deg": 272.0}   # cm4wide, 3.2 mm lens


def angle_diff(a, b):
    return abs((a - b + 180) % 360 - 180)


class Position(unittest.TestCase):
    def test_meeus_example_47a(self):
        # Meeus, Astronomical Algorithms, example 47.a: 1992 April 12, 0h TD
        lon, lat, dist = moon.ecliptic(dt.datetime(1992, 4, 12, tzinfo=UTC))
        self.assertLess(angle_diff(lon, 133.162655), 0.3)
        self.assertLess(abs(lat - -3.229126), 0.3)
        self.assertLess(abs(dist - 368409.7), 1500)

    def test_sun_at_a_measured_sunset(self):
        # Burnaby, 2026-12-09 00:13:36 UTC: the Pi's NOAA sunset (upper limb with refraction, so the
        # centre is at about -0.83 deg). The Pi's Sun blocks that evening agree with this code to
        # 0.03 deg in bearing (checked against the frames, 2026-12-09): 234.8 deg here.
        az, el = moon.sun_altaz(dt.datetime(2026, 12, 9, 0, 13, 36, tzinfo=UTC), moon.SITE_LAT, moon.SITE_LON)
        self.assertLess(abs(el - -0.83), 0.3)
        self.assertLess(angle_diff(az, 234.8), 0.1)


class Phase(unittest.TestCase):
    def test_full_moon_of_the_january_2000_eclipse(self):
        lit, waxing, name = moon.phase(dt.datetime(2000, 1, 21, 4, 44, tzinfo=UTC))
        self.assertGreater(lit, 0.99)
        self.assertEqual(name, "full moon")

    def test_new_moon(self):
        lit, waxing, name = moon.phase(dt.datetime(2000, 1, 6, 18, 14, tzinfo=UTC))
        self.assertLess(lit, 0.01)
        self.assertEqual(name, "new moon")

    def test_first_quarter_is_half_lit_and_waxing(self):
        lit, waxing, name = moon.phase(dt.datetime(2000, 1, 14, 13, 34, tzinfo=UTC))
        self.assertAlmostEqual(lit, 0.5, delta=0.03)
        self.assertTrue(waxing)
        self.assertEqual(name, "first quarter")

    def test_waning_crescent(self):
        lit, waxing, name = moon.phase(dt.datetime(2000, 1, 3, tzinfo=UTC))
        self.assertFalse(waxing)
        self.assertEqual(name, "waning crescent")


class InView(unittest.TestCase):
    def test_in_view_only_after_dark_above_the_horizon_and_inside_the_frame(self):
        day = dt.date(2026, 12, 9)
        spans = moon.in_view(day, CAL, width=4056)
        start = dt.datetime(2026, 12, 9, 7, tzinfo=UTC)      # local midnight, UTC-7
        for a, b in spans:
            self.assertLessEqual(a, b)
            for t in (a, b):
                self.assertTrue(start <= t <= start + dt.timedelta(days=1))
                az, el = moon.moon_altaz(t, moon.SITE_LAT, moon.SITE_LON)
                self.assertGreaterEqual(el, moon.MIN_ELEVATION - 0.2)
                self.assertLess(moon.sun_altaz(t, moon.SITE_LAT, moon.SITE_LON)[1], moon.DARK_SUN + 0.2)
                self.assertTrue(0 <= moon.frame_x(az, CAL) < 4056)

    def test_out_of_frame_bearing(self):
        self.assertIsNone(moon.frame_x(92.0, CAL))             # behind the camera
        self.assertAlmostEqual(moon.frame_x(272.0, CAL), 2028)


class Note(unittest.TestCase):
    def test_note_text(self):
        when = [(dt.datetime(2026, 12, 9, 4, 10, tzinfo=UTC), dt.datetime(2026, 12, 9, 6, 40, tzinfo=UTC))]
        self.assertEqual(moon.note(0.724, True, "waxing gibbous", when),
                         "Moon: waxing gibbous, 72% lit; in frame after dark 21:10–23:40")
        self.assertEqual(moon.note(0.03, False, "waning crescent", []),
                         "Moon: waning crescent, 3% lit; not in frame after dark")


if __name__ == "__main__":
    unittest.main()
