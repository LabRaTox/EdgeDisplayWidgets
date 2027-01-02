pragma Singleton
import QtQuick

/*
 * Temperatures for the views: picking one out of the sensors module, and
 * showing it in the unit chosen under System, Display (`display.units`).
 *
 * Modules always report Celsius. A view never writes "°C" itself but goes
 * through `format()` or `unit`, so the whole display follows the one switch,
 * and the backend's history keeps one unit whatever is shown.
 *
 * Hardware readings (processor, graphics card, memory, sensors) go through
 * `formatSystem()`, `convertSystem()` and `systemUnit` instead. They follow
 * `display.system_units`, which is the same as above unless the user fixed
 * it: hardware limits are given in Celsius, so someone reading the weather
 * in Fahrenheit may still want these in Celsius.
 *
 * The readings carry `display_chip` ("CPU", "GPU", "RAM", "NVMe") and a
 * `primary` flag for the one that represents the component. Several DIMMs
 * report separately, so for those the warmest is the interesting one.
 */
QtObject {
    /** True when the display shows Fahrenheit. Bindings follow a change at once. */
    readonly property bool imperial: !!bridge.display && bridge.display.units === "imperial"
    readonly property string unit: imperial ? "°F" : "°C"

    /** The same for hardware readings, see `display.system_units`. */
    readonly property bool systemImperial: {
        var chosen = bridge.display ? bridge.display.system_units : "same"
        return chosen === "imperial" || (chosen !== "metric" && imperial)
    }
    readonly property string systemUnit: systemImperial ? "°F" : "°C"

    function forChip(payload, chip) {
        if (!payload || !payload.available || !payload.readings) return null
        var best = null
        for (var i = 0; i < payload.readings.length; i++) {
            var r = payload.readings[i]
            if ((r.display_chip || "").toUpperCase() !== chip) continue
            if (r.primary) return r.temp_c
            if (best === null || r.temp_c > best) best = r.temp_c
        }
        return best
    }

    /**
     * The name of a reading's sensor. Most are the same in every language; the
     * few that are words have a `sensor.label.<label>` text.
     */
    function labelOf(reading) {
        var label = String(reading.display_label || reading.label || "")
        return label ? bridge.tr("sensor.label." + label.toLowerCase(), label) : ""
    }

    /** A Celsius value in the shown unit, as a number. */
    function convert(celsius) {
        return imperial ? celsius * 9 / 5 + 32 : celsius
    }

    /**
     * A Celsius value as text in the shown unit: `decimals` places (0 when
     * left out), with the unit unless `withUnit` is false.
     */
    function format(celsius, decimals, withUnit) {
        return _text(celsius, decimals, withUnit, imperial)
    }

    /** `convert()` for a hardware reading. */
    function convertSystem(celsius) {
        return systemImperial ? celsius * 9 / 5 + 32 : celsius
    }

    /** `format()` for a hardware reading. */
    function formatSystem(celsius, decimals, withUnit) {
        return _text(celsius, decimals, withUnit, systemImperial)
    }

    function _text(celsius, decimals, withUnit, fahrenheit) {
        if (celsius === null || celsius === undefined || isNaN(celsius)) return "–"
        var value = Number(celsius)
        if (fahrenheit) value = value * 9 / 5 + 32
        var text = decimals > 0 ? value.toFixed(decimals) : String(Math.round(value))
        return withUnit === false ? text : text + (fahrenheit ? "°F" : "°C")
    }
}
