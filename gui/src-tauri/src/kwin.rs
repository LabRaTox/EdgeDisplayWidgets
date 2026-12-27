//! Keeps the settings window in its place when it starts itself again.
//!
//! An update restarts the kiosk first and this window right after. The kiosk
//! takes the focus as it appears, which makes the Edge the active screen of
//! KDE Plasma, and Plasma opens new windows on the active screen: the settings
//! window came back on top of the dashboard. Under Wayland a window can
//! neither read nor choose its position, so KWin is given a small script. It
//! notes where the window is, puts the next one there and unloads itself.

use std::path::PathBuf;
use std::process::Command;

const NAME: &str = "edge-dashboard-restart";
const SCRIPT: &str = include_str!("keep_place.js");

/// Ask KWin to open the next settings window where this one is.
///
/// Returns once KWin has noted the place. Without KWin, or when it refuses,
/// nothing happens and the window opens wherever the desktop puts it.
pub fn keep_place() {
    let desktop = std::env::var("XDG_CURRENT_DESKTOP").unwrap_or_default();
    if !is_plasma(&desktop) {
        return;
    }
    let Some(dir) = std::env::var_os("XDG_RUNTIME_DIR") else {
        return;
    };
    let path = PathBuf::from(dir).join(format!("{NAME}.js"));
    if std::fs::write(&path, SCRIPT).is_err() {
        return;
    }
    let path = path.to_string_lossy();
    // One left over from a restart that brought no window would make KWin
    // refuse the name.
    scripting("unloadScript", &["s", NAME]);
    let Some(id) = scripting("loadScript", &["ss", &path, NAME]).and_then(|out| script_id(&out))
    else {
        return;
    };
    // Plasma 6, then Plasma 5. `run` answers when the script has run.
    for object in [format!("/Scripting/Script{id}"), format!("/{id}")] {
        if call(&object, "org.kde.kwin.Script", "run", &[]).is_some() {
            return;
        }
    }
}

fn is_plasma(desktop: &str) -> bool {
    desktop.split(':').any(|name| name.eq_ignore_ascii_case("kde"))
}

/// The number in busctl's answer, "i 3". KWin answers -1 when it refuses.
fn script_id(answer: &str) -> Option<u32> {
    answer.trim().strip_prefix("i ")?.parse().ok()
}

fn scripting(method: &str, args: &[&str]) -> Option<String> {
    call("/Scripting", "org.kde.kwin.Scripting", method, args)
}

fn call(object: &str, interface: &str, method: &str, args: &[&str]) -> Option<String> {
    let out = Command::new("busctl")
        .args(["--user", "--timeout=2", "call", "org.kde.KWin", object, interface, method])
        .args(args)
        .output()
        .ok()?;
    out.status
        .success()
        .then(|| String::from_utf8_lossy(&out.stdout).into_owned())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn plasma_is_recognised() {
        assert!(is_plasma("KDE"));
        assert!(is_plasma("ubuntu:KDE"));
        assert!(!is_plasma("GNOME"));
        assert!(!is_plasma(""));
    }

    #[test]
    fn script_id_from_busctl() {
        assert_eq!(script_id("i 3\n"), Some(3));
        assert_eq!(script_id("i -1\n"), None);
        assert_eq!(script_id(""), None);
    }
}
