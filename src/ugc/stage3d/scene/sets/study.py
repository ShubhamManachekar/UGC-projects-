"""The old study: arched window, rain, books, desk, hanging lamp, polished floor."""
from kit import Stage
from study_set import Study

INFO = {
    "name": "Old study at night",
    "about": "Tall window with rain and city lights, books, a desk and a hanging lamp.",
    "words": ["study", "library", "book", "office", "desk", "detective", "case file", "किताब", "लाइब्रेरी",
              "दफ़्तर", "दफ्तर", "जासूस", "फ़ाइल"],
    "light": "lamp",
    "without": ["daylight"],
    "room": {"near": 3.1, "far": 7.4, "side": 1.8, "swing": 30.0, "high": 2.6, "lens": 40.0},
    "look_at": (.2, 1.4, 2.0),
    "tall": 4.6,
}


def build():
    s = Study()

    def tick(t):
        s.rain_at(t)
        s.dust_at(t)

    return Stage(lamps=s.practical, outside=s.moon, tick=tick)
