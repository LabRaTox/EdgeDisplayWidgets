// Runs inside KWin, see kwin.rs. Plasma 6 names come first, Plasma 5 second.
(function () {
    function isSettings(w) {
        return w && w.normalWindow && String(w.resourceClass) === "edgedash";
    }

    function unload() {
        callDBus("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting",
                 "unloadScript", "edge-dashboard-restart");
    }

    var windows = workspace.windowList ? workspace.windowList() : workspace.clientList();
    var old = null;
    for (var i = 0; i < windows.length; i++) {
        if (isSettings(windows[i])) {
            old = windows[i];
        }
    }
    if (!old) {
        unload();
        return;
    }

    // Copied: the window is gone by the time the values are needed.
    var g = old.frameGeometry;
    var place = { x: g.x, y: g.y, width: g.width, height: g.height };
    var area = workspace.clientArea(KWin.MaximizeArea, old);
    var maximized = g.x === area.x && g.y === area.y
        && g.width === area.width && g.height === area.height;

    var added = workspace.windowAdded || workspace.clientAdded;
    added.connect(function (w) {
        if (!isSettings(w)) {
            return;
        }
        if (maximized) {
            // In its own size onto that screen first: this is what it goes
            // back to when it is no longer maximised.
            var own = w.frameGeometry;
            w.frameGeometry = {
                x: Math.round(area.x + (area.width - own.width) / 2),
                y: Math.round(area.y + (area.height - own.height) / 2),
                width: own.width,
                height: own.height
            };
            w.setMaximize(true, true);
        } else {
            w.frameGeometry = place;
        }
        unload();
    });
})();
