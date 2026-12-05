import QtQuick
import QtQuick.Layouts
import ".."

/*
 * Weather: the current reading on the left, condition and range beside it,
 * and a forecast along the bottom: by the hour, by the day, or both, as the
 * tile's `forecast` option says.
 *
 * The strips use the tile. Each grows with the room it has, but never wider
 * than the tile, and shrinks a little before it scrolls; boxes that end up
 * narrower than the tile share its width rather than huddling on the left.
 *
 * The glyph table follows open-meteo's WMO code list, with a night variant
 * for the codes where it matters. The labels come from the locale file, so
 * the strings stay in one place.
 */
Item {
    id: root
    property var theme
    readonly property var moduleNames: ["weather"]
    property var payload: null
    property bool compact: false
    property var options: ({})
    /** "hours", "days" or "both", from the tile's options. */
    readonly property string forecast: options && (options.forecast === "days" || options.forecast === "both")
                                       ? options.forecast : "hours"
    readonly property var locale: Qt.locale(bridge.tr("widget.clock.locale"))
    // Its own inset: 16 by 18
    readonly property int padH: 18
    readonly property int padV: 16

    readonly property bool ok: payload && payload.available === true
    property int staleAge: 0

    /*
     * The five signs below carry a variation selector (\uFE0F). Without it Qt
     * picks the monochrome glyph from a text font instead of the colour
     * emoji, so half the strip came out dark.
     */
    readonly property var codeMap: ({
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
    })

    function glyph(code, isDay) {
        var e = codeMap[String(Number(code))]
        if (!e) return "·"
        return isDay ? e.day : e.night
    }
    function label(code) {
        var e = codeMap[String(Number(code))]
        if (!e) return "–"
        return bridge.tr("widget.weather.code." + Number(code))
    }
    function temp(value, unit) {
        if (value === undefined || value === null || isNaN(value)) return "–"
        return Math.round(value) + (unit || "°")
    }
    function hourOf(iso) {
        if (!iso) return ""
        var m = String(iso).match(/T(\d{2}):/)
        return m ? m[1] : iso
    }
    function ageText(seconds) {
        if (seconds < 60)
            return bridge.tr("widget.weather.age_seconds").replace("{value}", seconds)
        if (seconds < 3600)
            return bridge.tr("widget.weather.age_minutes").replace("{value}", Math.round(seconds / 60))
        return bridge.tr("widget.weather.age_hours").replace("{value}", Math.round(seconds / 3600))
    }

    function receive(module, data) {
        payload = data
        hourModel.clear()
        dayModel.clear()
        var widestTemp = "00°"
        var widestDay = "Mon"
        var widestDayTemp = "00°"
        if (!data || data.available !== true) return
        refreshAge()

        var hourly = data.hourly || {}
        var times = hourly.time || []
        var temps = hourly.temperature || []
        var codes = hourly.weather_code || []
        var probs = hourly.precipitation_probability || []
        var unit = (data.units && data.units.temperature) || "°C"

        // Start at the current hour: the forecast reaches back a little.
        anyRain = false
        var now = Date.now()
        var start = 0
        for (var i = 0; i < times.length; i++) {
            var ts = Date.parse(times[i])
            if (!isNaN(ts) && ts >= now - 30 * 60000) { start = i; break }
        }
        // As many hours as the "hours ahead" setting asks for. The module
        // fetches a couple more, so the hour dropped above does not cost one.
        var ahead = Number(data.hours_ahead) > 0 ? Number(data.hours_ahead) : times.length
        for (var j = start; j < times.length && hourModel.count < ahead; j++) {
            hourModel.append({
                "time": hourOf(times[j]),
                "icon": glyph(codes[j], true),
                "temp": temp(temps[j], unit),
                "rain": probs[j] !== undefined && probs[j] !== null && probs[j] > 0
                        ? Math.round(probs[j]) + "%" : ""
            })
            if (probs[j] > 0) anyRain = true
            var shown = hourModel.get(hourModel.count - 1).temp
            if (shown.length > widestTemp.length) widestTemp = shown
        }

        // The days, from today on.
        var daily = data.daily || {}
        var dates = daily.time || []
        var highs = daily.temperature_max || []
        var lows = daily.temperature_min || []
        var dayCodes = daily.weather_code || []
        var dayRain = daily.precipitation_probability_max || []
        var today = new Date()
        today.setHours(0, 0, 0, 0)
        anyDayRain = false
        for (var d = 0; d < dates.length; d++) {
            var parts = String(dates[d]).split("-")
            var date = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]))
            if (isNaN(date.getTime()) || date.getTime() < today.getTime()) continue
            dayModel.append({
                "day": date.getTime() === today.getTime()
                       ? bridge.tr("widget.weather.today")
                       : date.toLocaleDateString(root.locale, "ddd"),
                "icon": glyph(dayCodes[d], true),
                "high": temp(highs[d], unit),
                "low": temp(lows[d], unit),
                "rain": dayRain[d] !== undefined && dayRain[d] !== null && dayRain[d] > 0
                        ? Math.round(dayRain[d]) + "%" : ""
            })
            if (dayRain[d] > 0) anyDayRain = true
            var row = dayModel.get(dayModel.count - 1)
            if (row.day.length > widestDay.length) widestDay = row.day
            if (row.high.length > widestDayTemp.length) widestDayTemp = row.high
            if (row.low.length > widestDayTemp.length) widestDayTemp = row.low
        }
        sizeHourTemp.text = widestTemp
        sizeDayName.text = widestDay
        sizeDayTemp.text = widestDayTemp

        // A model that was cleared can leave the view scrolled where it was.
        hours.positionViewAtBeginning()
        dayStrip.positionViewAtBeginning()
    }

    function refreshAge() {
        if (!payload || !payload.stale || !payload.fetched_at) return
        staleAge = Math.max(0, Math.round(Date.now() / 1000 - payload.fetched_at))
    }

    ListModel { id: hourModel }
    ListModel { id: dayModel }
    /** True as soon as one hour carries a chance of rain: the extra line
        makes every box taller, because they all share one height. */
    property bool anyRain: false
    property bool anyDayRain: false

    /*
     * The strip is as tall as one box needs, measured on real text rather than
     * assumed: a 14 pixel font does not occupy 14 pixels of line, and the sum
     * of the guessed numbers was off by several pixels.
     */
    /*
     * Summed from the texts themselves rather than read off a hidden layout:
     * Qt does not lay out an invisible layout again, so its height stayed at
     * what it was first measured with, and the rain line that came later was
     * cut off. A text keeps its implicit size current even while hidden.
     */
    Item {
        id: sizer
        visible: false
        Text { id: sizeHour; text: "00"; font.pixelSize: 14
               font.family: root.theme ? root.theme["font-mono"] : "monospace" }
        Text { id: sizeTemp; text: "00°C"; font.pixelSize: 16
               font.family: root.theme ? root.theme["font-mono"] : "monospace" }
        Text { id: sizeRain; text: "00%"; font.pixelSize: 13
               font.family: root.theme ? root.theme["font-mono"] : "monospace" }
        Text { id: sizeDay; text: "Mon"; font.pixelSize: 14
               font.family: root.theme ? root.theme["font-ui"] : "sans-serif" }
        // The widest texts the strips hold right now, for their boxes' width.
        Text { id: sizeHourTemp; text: "00°"; font.pixelSize: 16
               font.family: root.theme ? root.theme["font-mono"] : "monospace" }
        Text { id: sizeDayName; text: "Mon"; font.pixelSize: 14
               font.family: root.theme ? root.theme["font-ui"] : "sans-serif" }
        Text { id: sizeDayTemp; text: "00°"; font.pixelSize: 16
               font.family: root.theme ? root.theme["font-mono"] : "monospace" }
    }
    // hour, icon row (24), temperature, the rain line when any hour has one,
    // 2 pixels between them and 6 above and below.
    readonly property int rowHeight: Math.ceil(sizeHour.implicitHeight + 2 + 24 + 2 + sizeTemp.implicitHeight
                                               + (anyRain ? 2 + sizeRain.implicitHeight : 0)) + 12
    /*
     * A day's high and low sit side by side when the tile is wide enough for
     * every day that way at full size, and one over the other when it is not:
     * side by side saves a whole line of height, which is what lets a wide,
     * medium-height tile hold both strips.
     */
    readonly property real dayInlineNatural: Math.max(56, Math.max(sizeDayName.implicitWidth,
                                                                   2 * sizeDayTemp.implicitWidth + 8,
                                                                   anyDayRain ? sizeRain.implicitWidth : 0) + 16)
    readonly property bool dayInline: dayModel.count > 0
                                      && dayModel.count * dayInlineNatural + boxGap * (dayModel.count - 1) <= width
    // weekday, icon row, the high and low (one line or two), the rain line
    // when any day has one.
    readonly property int dayRowHeight: Math.ceil(sizeDay.implicitHeight + 2 + 24 + 2 + sizeTemp.implicitHeight
                                                  + (dayInline ? 0 : 2 + sizeTemp.implicitHeight)
                                                  + (anyDayRain ? 2 + sizeRain.implicitHeight : 0)) + 12
    // One box's width at scale 1: its widest text and 8 pixels either side.
    readonly property real hourNatural: Math.max(48, Math.max(sizeHour.implicitWidth, sizeHourTemp.implicitWidth,
                                                              anyRain ? sizeRain.implicitWidth : 0) + 16)
    readonly property real dayNatural: dayInline
        ? dayInlineNatural
        : Math.max(56, Math.max(sizeDayName.implicitWidth, sizeDayTemp.implicitWidth,
                                anyDayRain ? sizeRain.implicitWidth : 0) + 16)

    /*
     * Which strips show, and at what scale. The room for them is what the
     * tile has below the current reading (less the layout's two gaps around
     * the spacer). Each strip grows to use that room, up to 1.8 times, but
     * no wider than the tile holds all its boxes; to fit, it may also shrink
     * to 0.8 before it scrolls instead.
     *
     * "Both" needs room for two strips. When they do not fit at full size,
     * the location line gives its room to them; if they still do not fit at
     * the smallest size, the tile shows the hours. The sums are made from
     * the parts of the header, not from its height, which depends on
     * whether the location shows.
     */
    readonly property int gap: 10
    readonly property int boxGap: 6
    readonly property real minScale: 0.8
    readonly property real maxScale: 1.8
    readonly property real placeRoom: place.text.length > 0 ? place.implicitHeight + 2 + gap : 0
    readonly property real readingRoom: reading.implicitHeight
                                        + (staleNote.visible ? gap + staleNote.implicitHeight : 0)
    readonly property real roomWithPlace: Math.max(0, height - placeRoom - readingRoom - 2 * gap)
    readonly property real roomWithoutPlace: Math.max(0, height - readingRoom - 2 * gap)
    readonly property bool wantsBoth: !compact && forecast === "both"
    readonly property bool dropPlace: wantsBoth && roomWithPlace < rowHeight + dayRowHeight + gap
    readonly property real stripSpace: dropPlace ? roomWithoutPlace : roomWithPlace
    readonly property bool bothFit: stripSpace >= minScale * (rowHeight + dayRowHeight) + gap
    readonly property bool showHours: !compact && forecast !== "days"
    readonly property bool showDays: !compact && (forecast === "days" || (wantsBoth && bothFit))
    readonly property real stripBase: (showHours ? rowHeight : 0) + (showDays ? dayRowHeight : 0)
    readonly property real heightScale: stripBase > 0
        ? (stripSpace - (showHours && showDays ? gap : 0)) / stripBase : 1
    function fitScale(count, natural) {
        if (count <= 0 || natural <= 0) return maxScale
        return (width - boxGap * (count - 1)) / (count * natural)
    }
    function bounded(value) { return Math.min(maxScale, Math.max(minScale, value)) }
    readonly property real hourScale: bounded(Math.min(heightScale, fitScale(hourModel.count, hourNatural)))
    readonly property real dayScale: bounded(Math.min(heightScale, fitScale(dayModel.count, dayNatural)))
    function hourPx(size) { return Math.round(size * hourScale) }
    function dayPx(size) { return Math.round(size * dayScale) }

    Timer {
        interval: 30000
        // Only while the page is in view (Main.qml hides the others);
        // the first tick on return brings the age up to date.
        running: root.visible
        triggeredOnStart: true
        repeat: true
        onTriggered: root.refreshAge()
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: root.gap

        ColumnLayout {
            id: head
            Layout.fillWidth: true
            spacing: root.gap

            // The location; it gives its line to the strips when "both" needs it
            Text {
                id: place
                visible: text.length > 0 && !root.dropPlace
                text: root.ok && root.payload.location && root.payload.location.name
                      ? String(root.payload.location.name).toUpperCase() : ""
                color: root.theme ? root.theme["fg-muted"] : "#888888"
                font.pixelSize: 15                     // 0.75rem
                font.letterSpacing: 1.8                // 0.12em
                font.family: root.theme ? root.theme["font-ui"] : "sans-serif"
                elide: Text.ElideRight
                Layout.fillWidth: true
                Layout.bottomMargin: 2                 // under the location
            }

            // The current reading
            RowLayout {
                id: reading
                Layout.fillWidth: true
                spacing: 16

                RowLayout {                            // glyph and temperature
                    spacing: 12
                    Text {
                        text: root.ok ? root.glyph(root.payload.current.weather_code,
                                                   root.payload.current.is_day !== false) : "·"
                        color: root.theme ? root.theme["fg"] : "#e0e0e0"
                        font.pixelSize: 64             // 3.2rem
                        lineHeight: 1
                    }
                    Text {
                        text: root.ok ? root.temp(root.payload.current.temperature,
                                                  root.payload.units.temperature) : "–"
                        color: root.theme ? root.theme["accent"] : "#00e0ff"
                        font.pixelSize: 56             // 2.8rem
                        font.weight: Font.Light
                        lineHeight: 1
                        font.family: root.theme ? root.theme["font-mono"] : "monospace"
                    }
                }

                ColumnLayout {                         // condition, felt temperature, range
                    spacing: 2
                    Layout.fillWidth: true
                    Text {
                        text: root.ok ? root.label(root.payload.current.weather_code)
                                      : (root.payload && root.payload.error
                                         ? root.payload.error : bridge.tr("common.unavailable"))
                        color: root.theme ? root.theme["fg"] : "#e0e0e0"
                        font.pixelSize: 20             // 1rem
                        font.family: root.theme ? root.theme["font-ui"] : "sans-serif"
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                    Text {
                        text: {
                            if (!root.ok || root.payload.current.apparent_temperature === null
                                || root.payload.current.apparent_temperature === undefined) return ""
                            return bridge.tr("widget.weather.feels_like").replace(
                                "{temp}", root.temp(root.payload.current.apparent_temperature,
                                                    root.payload.units.temperature))
                        }
                        color: root.theme ? root.theme["fg-muted"] : "#888888"
                        font.pixelSize: 16             // 0.8rem
                        font.family: root.theme ? root.theme["font-mono"] : "monospace"
                    }
                    RowLayout {                        // the day's range
                        spacing: 12
                        Layout.topMargin: 4
                        Text {
                            text: "↑ " + (root.ok && root.payload.daily
                                          ? root.temp(root.payload.daily.temperature_max[0],
                                                      root.payload.units.temperature) : "–")
                            color: root.theme ? root.theme["accent"] : "#00e0ff"
                            font.pixelSize: 17         // 0.85rem
                            font.family: root.theme ? root.theme["font-mono"] : "monospace"
                        }
                        Text {
                            text: "↓ " + (root.ok && root.payload.daily
                                          ? root.temp(root.payload.daily.temperature_min[0],
                                                      root.payload.units.temperature) : "–")
                            color: root.theme ? root.theme["fg-muted"] : "#888888"
                            font.pixelSize: 17
                            font.family: root.theme ? root.theme["font-mono"] : "monospace"
                        }
                    }
                }
            }

            // Shown when the forecast is old
            Text {
                id: staleNote
                visible: root.ok && root.payload.stale === true
                text: bridge.tr("widget.weather.stale") + " " + root.ageText(root.staleAge)
                color: root.theme ? root.theme["warn"] : "#ffaa00"
                font.pixelSize: 14                     // 0.7rem
                font.letterSpacing: 0.7                // 0.05em
                font.family: root.theme ? root.theme["font-ui"] : "sans-serif"
            }
        }

        Item { Layout.fillHeight: true }           // margin-top: auto on the strips

        // The hourly strip, flickable because the panel is a touchscreen
        ListView {
            id: hours
            visible: root.showHours
            model: hourModel
            orientation: ListView.Horizontal
            spacing: root.boxGap
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            Layout.fillWidth: true
            Layout.preferredHeight: Math.ceil(root.rowHeight * root.hourScale)
            /** Each box's width when they all fit: few hours spread over the tile. */
            readonly property real share: count > 0 ? (width - spacing * (count - 1)) / count : 0

            delegate: Rectangle {                  // one hour
                width: Math.max(root.hourNatural * root.hourScale, hours.share)
                height: ListView.view.height
                radius: 6
                color: Qt.rgba(1, 1, 1, 0.025)

                ColumnLayout {
                    id: col
                    anchors.centerIn: parent
                    spacing: 2
                    Text {
                        text: model.time
                        color: root.theme ? root.theme["fg-muted"] : "#888888"
                        font.pixelSize: root.hourPx(14)  // 0.7rem
                        font.family: root.theme ? root.theme["font-mono"] : "monospace"
                        Layout.alignment: Qt.AlignHCenter
                    }
                    Text {
                        text: model.icon
                        color: root.theme ? root.theme["fg"] : "#e0e0e0"
                        font.pixelSize: root.hourPx(24)  // 1.2rem
                        // line-height 1: the row is as tall as the font
                        // whatever the glyph brings with it, so the
                        // temperatures line up.
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        Layout.preferredHeight: root.hourPx(24)
                        Layout.alignment: Qt.AlignHCenter
                    }
                    Text {
                        text: model.temp
                        color: root.theme ? root.theme["fg"] : "#e0e0e0"
                        font.pixelSize: root.hourPx(16)  // 0.8rem
                        font.family: root.theme ? root.theme["font-mono"] : "monospace"
                        Layout.alignment: Qt.AlignHCenter
                    }
                    Text {
                        // Kept, blank, in every box once one hour has rain,
                        // so the hours and temperatures stay in one line.
                        visible: root.anyRain
                        text: model.rain.length > 0 ? model.rain : " "
                        color: root.theme ? root.theme["accent"] : "#00e0ff"
                        font.pixelSize: root.hourPx(13)  // 0.65rem
                        font.family: root.theme ? root.theme["font-mono"] : "monospace"
                        Layout.alignment: Qt.AlignHCenter
                    }
                }
            }
        }

        // The daily strip: today first, then the weekdays
        ListView {
            id: dayStrip
            visible: root.showDays
            model: dayModel
            orientation: ListView.Horizontal
            spacing: root.boxGap
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            Layout.fillWidth: true
            Layout.preferredHeight: Math.ceil(root.dayRowHeight * root.dayScale)
            readonly property real share: count > 0 ? (width - spacing * (count - 1)) / count : 0

            delegate: Rectangle {                  // one day
                width: Math.max(root.dayNatural * root.dayScale, dayStrip.share)
                height: ListView.view.height
                radius: 6
                color: Qt.rgba(1, 1, 1, 0.025)

                ColumnLayout {
                    id: dayCol
                    anchors.centerIn: parent
                    spacing: 2
                    Text {
                        text: model.day
                        color: root.theme ? root.theme["fg-muted"] : "#888888"
                        font.pixelSize: root.dayPx(14)
                        font.family: root.theme ? root.theme["font-ui"] : "sans-serif"
                        Layout.alignment: Qt.AlignHCenter
                    }
                    Text {
                        text: model.icon
                        color: root.theme ? root.theme["fg"] : "#e0e0e0"
                        font.pixelSize: root.dayPx(24)
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        Layout.preferredHeight: root.dayPx(24)
                        Layout.alignment: Qt.AlignHCenter
                    }
                    GridLayout {                   // the high and low: beside or over each other
                        columns: root.dayInline ? 2 : 1
                        columnSpacing: root.dayPx(8)
                        rowSpacing: 2
                        Layout.alignment: Qt.AlignHCenter
                        Text {
                            text: model.high
                            color: root.theme ? root.theme["accent"] : "#00e0ff"
                            font.pixelSize: root.dayPx(16)
                            font.family: root.theme ? root.theme["font-mono"] : "monospace"
                            Layout.alignment: Qt.AlignHCenter
                        }
                        Text {
                            text: model.low
                            color: root.theme ? root.theme["fg-muted"] : "#888888"
                            font.pixelSize: root.dayPx(16)
                            font.family: root.theme ? root.theme["font-mono"] : "monospace"
                            Layout.alignment: Qt.AlignHCenter
                        }
                    }
                    Text {
                        visible: root.anyDayRain     // blank where a day has none, as above
                        text: model.rain.length > 0 ? model.rain : " "
                        color: root.theme ? root.theme["accent"] : "#00e0ff"
                        font.pixelSize: root.dayPx(13)
                        font.family: root.theme ? root.theme["font-mono"] : "monospace"
                        Layout.alignment: Qt.AlignHCenter
                    }
                }
            }
        }
    }
}
