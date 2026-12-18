import QtQuick
import ".."

/*
 * The course of one reading over a chosen span, from five minutes to a day.
 *
 * Any number a monitoring module reports can be picked: CPU load, a card's
 * temperature or power, a hwmon sensor, the network, the outside temperature.
 * The backend keeps the last day of each (backend/history.py), so the graph
 * is full as soon as the tile appears and survives a layout save. This tile
 * only asks for it: at a pace that matches the span, and not at all while
 * its page is out of view.
 */
MetricWidget {
    id: root
    readonly property var moduleNames: []
    property var payload: null
    property var options: ({})

    readonly property string metric: (options && options.metric) || ""
    /** Seconds. Anything that is not one of the offered spans reads as an hour. */
    readonly property int span: {
        var s = Number(options && options.window)
        return [300, 900, 3600, 21600, 86400].indexOf(s) >= 0 ? s : 3600
    }
    readonly property string customColor: {
        var c = options && options.color
        return (typeof c === "string" && /^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/.test(c)) ? c : ""
    }

    /* Spelt out so every key is a literal the locale test can find. */
    readonly property string spanName: ({
        300: bridge.tr("widget.sensor_history.span_300"),
        900: bridge.tr("widget.sensor_history.span_900"),
        3600: bridge.tr("widget.sensor_history.span_3600"),
        21600: bridge.tr("widget.sensor_history.span_21600"),
        86400: bridge.tr("widget.sensor_history.span_86400")
    })[span]

    property var history: null
    property bool failed: false

    /** Temperatures are kept in Celsius and shown in the unit set under System. */
    readonly property bool celsius: history !== null && history.unit === "°C"
    readonly property var values: history && history.points
                                  ? history.points.map(function (p) { return celsius ? Temperatures.convertSystem(p[1]) : p[1] })
                                  : []
    readonly property string unit: history ? (celsius ? Temperatures.systemUnit : history.unit) : ""
    readonly property real last: values.length ? values[values.length - 1] : NaN

    heading: (options && options.label) || (history ? history.label : bridge.tr("widget.sensor_history.title"))
    bigText: isNaN(last) ? "–" : format(last, true)
    subText: {
        if (metric === "") return bridge.tr("widget.sensor_history.pick")
        if (failed && !history) return bridge.tr("widget.sensor_history.waiting")
        var span = spanName
        if (!values.length) return span
        var low = Math.min.apply(null, values), high = Math.max.apply(null, values)
        return span + " · " + format(low, false) + " – " + format(high, true)
    }

    // Recent samples come every two seconds, minutes once a minute: a slot
    // per sample keeps the newest point at the right edge from the start.
    samples: Math.max(2, Math.min(300, Math.ceil(span / (span <= 900 ? 2 : 60))))
    series: [{ values: values, color: customColor !== "" ? customColor
                                      : (theme ? theme["accent"] : "#00e0ff") }]
    maxValue: {
        if (history && history.max) return history.max
        // No data yet: a plain 0 to 100 rather than an axis of fractions.
        if (!values.length) return 100
        return niceCeiling(Math.max.apply(null, values) * 1.1)
    }
    tickFormat: function (v) { return format(v, false) }

    /** A round number at or above `v`, so the axis reads 50 rather than 47.3. */
    function niceCeiling(v) {
        if (!(v > 0)) return 1
        var step = Math.pow(10, Math.floor(Math.log(v) / Math.LN10))
        var m = v / step
        return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 5 ? 5 : 10) * step
    }

    function format(v, withUnit) {
        var u = unit
        if (u === "B/s") {
            var units = ["B/s", "kB/s", "MB/s", "GB/s"], i = 0
            while (Math.abs(v) >= 1000 && i < units.length - 1) { v /= 1000; i++ }
            var round = v >= 100 || i === 0 || (!withUnit && v >= 10)
            return (round ? Math.round(v) : v.toFixed(1)) + (withUnit ? " " + units[i] : "")
        }
        if (u === "MHz" && v >= 1000)
            return (v / 1000).toFixed(1) + (withUnit ? " GHz" : "")
        // Axis labels stay whole from 10 up; the figure keeps a decimal below 100.
        var whole = Math.abs(v) >= 100 || u === "%" || Number.isInteger(v)
                    || (!withUnit && Math.abs(v) >= 10)
        var text = whole ? Math.round(v) + "" : v.toFixed(1)
        if (!withUnit) return text
        return text + (u === "°C" || u === "°F" ? u : " " + u)
    }

    function fetch() {
        if (metric === "") { history = null; return }
        var xhr = new XMLHttpRequest()
        xhr.open("GET", bridge.api + "/api/history?id=" + encodeURIComponent(metric) + "&window=" + span)
        xhr.onreadystatechange = function () {
            if (xhr.readyState !== XMLHttpRequest.DONE) return
            if (xhr.status === 200) {
                try { history = JSON.parse(xhr.responseText); failed = false; return } catch (e) {}
            }
            // 404 until the module has reported the reading once.
            failed = true
        }
        xhr.send()
    }

    Timer {
        // As often as the graph can change: every sample for short spans,
        // a fraction of a minute for long ones.
        interval: root.span <= 900 ? 2000 : root.span <= 3600 ? 15000 : 60000
        running: root.visible && root.metric !== ""
        repeat: true
        triggeredOnStart: true
        onTriggered: root.fetch()
    }

    onMetricChanged: { history = null; fetch() }
    onSpanChanged: fetch()
}
