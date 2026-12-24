import QtQuick
import QtMultimedia

/*
 * The film a theme lays behind the pages, without sound and in a loop.
 *
 * A file of its own, loaded only when a theme has a film: every other theme
 * neither opens a decoder nor redraws the window for it. While `playing` is
 * false the last frame stays and nothing is decoded.
 */
VideoOutput {
    id: film
    property url source
    property bool playing: true

    fillMode: VideoOutput.PreserveAspectCrop

    function apply() {
        if (playing) player.play()
        else player.pause()
    }
    onPlayingChanged: apply()
    Component.onCompleted: apply()

    MediaPlayer {
        id: player
        source: film.source
        videoOutput: film
        loops: MediaPlayer.Infinite
        onErrorOccurred: (error, message) => console.warn("background video:", message)
    }
}
