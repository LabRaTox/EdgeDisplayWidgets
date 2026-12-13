.pragma library

/*
 * Open-Meteo's weather codes as emoji, by day and by night. Shared by the
 * weather tile and its item in the heartbeat strip, so both draw a condition
 * the same way.
 *
 * The five signs with a variation selector (\uFE0F) need it: without it Qt
 * picks the monochrome glyph from a text font instead of the colour emoji,
 * so half the strip came out dark.
 */
var map = {
    "0":  { day: "☀\uFE0F",  night: "🌙" },
    "1":  { day: "🌤", night: "🌙" },
    "2":  { day: "⛅\uFE0F", night: "☁\uFE0F"  },
    "3":  { day: "☁\uFE0F",  night: "☁\uFE0F"  },
    "45": { day: "🌫", night: "🌫" },
    "48": { day: "🌫", night: "🌫" },
    "51": { day: "🌦", night: "🌧" },
    "53": { day: "🌦", night: "🌧" },
    "55": { day: "🌧", night: "🌧" },
    "56": { day: "🌨", night: "🌨" },
    "57": { day: "🌨", night: "🌨" },
    "61": { day: "🌦", night: "🌧" },
    "63": { day: "🌧", night: "🌧" },
    "65": { day: "🌧", night: "🌧" },
    "66": { day: "🌨", night: "🌨" },
    "67": { day: "🌨", night: "🌨" },
    "71": { day: "🌨", night: "🌨" },
    "73": { day: "❄\uFE0F",  night: "❄\uFE0F"  },
    "75": { day: "❄\uFE0F",  night: "❄\uFE0F"  },
    "77": { day: "🌨", night: "🌨" },
    "80": { day: "🌦", night: "🌧" },
    "81": { day: "🌧", night: "🌧" },
    "82": { day: "⛈\uFE0F", night: "⛈\uFE0F"  },
    "85": { day: "🌨", night: "🌨" },
    "86": { day: "❄\uFE0F",  night: "❄\uFE0F"  },
    "95": { day: "⛈\uFE0F", night: "⛈\uFE0F"  },
    "96": { day: "⛈\uFE0F", night: "⛈\uFE0F"  },
    "99": { day: "⛈\uFE0F", night: "⛈\uFE0F"  }
};

function glyph(code, isDay) {
    var e = map[String(Number(code))]
    if (!e) return "·"
    return isDay ? e.day : e.night
}
