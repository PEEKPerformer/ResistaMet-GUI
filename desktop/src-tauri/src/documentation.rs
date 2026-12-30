//! The documentation, in the browser of whoever is at the window. The page
//! names a place in it and the site is fixed here, so that nothing in the
//! window can open any other address.

#[cfg(target_os = "linux")]
use std::ffi::OsString;
use std::process::Command;

const SITE: &str = "https://bfer.land/ResistaMet-GUI/";

/// The address of a page of the documentation, or of a heading on one:
/// `troubleshooting/#the-output-may-still-be-on`. Empty: the first page.
fn address(place: &str) -> Result<String, String> {
    let plain = |c: char| c.is_ascii_lowercase() || c.is_ascii_digit() || "/-_#".contains(c);
    if place.chars().all(plain) {
        Ok(format!("{SITE}{place}"))
    } else {
        Err(format!("this is no place in the documentation: {place}"))
    }
}

/// What this system opens an address with. No shell reads it.
fn browser(address: &str) -> Command {
    let (program, before): (&str, &[&str]) = if cfg!(target_os = "macos") {
        ("/usr/bin/open", &[])
    } else if cfg!(windows) {
        ("rundll32.exe", &["url.dll,FileProtocolHandler"])
    } else {
        ("xdg-open", &[])
    };
    let mut command = Command::new(program);
    command.args(before).arg(address);
    #[cfg(target_os = "linux")]
    leave_the_appimage(&mut command, std::env::vars_os());
    command
}

/// Give a program of the computer the environment it would have outside the
/// AppImage. Inside, it names the app's own libraries first, and a browser
/// that loads those in place of its own may not start. The backend does the
/// same for the file manager (system_utils.host_environment).
#[cfg(target_os = "linux")]
fn leave_the_appimage(command: &mut Command, now: impl Iterator<Item = (OsString, OsString)>) {
    let now: Vec<_> = now.collect();
    let Some(inside) = now.iter().find(|(name, _)| name == "APPDIR").and_then(|(_, value)| value.to_str()) else {
        return;
    };
    // The app itself works in the AppImage, which cannot be let go of while
    // a browser is still in it.
    command.current_dir("/");
    for (name, value) in &now {
        let added = ["APPDIR", "APPIMAGE", "ARGV0", "OWD", "GTK_THEME"].iter().any(|one| name == one);
        let value = value.to_str().unwrap_or_default();
        if !added && !value.contains(inside) {
            continue;
        }
        let kept: Vec<&str> = value.split(':').filter(|part| !part.is_empty() && !part.starts_with(inside)).collect();
        if added || kept.is_empty() {
            command.env_remove(name);
        } else {
            command.env(name, kept.join(":"));
        }
    }
}

pub fn open(place: &str) -> Result<(), String> {
    let mut child = browser(&address(place)?).spawn().map_err(|e| format!("the browser did not open: {e}"))?;
    // On Linux it can be the browser itself, which ends when it is closed.
    std::thread::spawn(move || child.wait());
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_place_is_on_our_site() {
        assert_eq!(address("").unwrap(), "https://bfer.land/ResistaMet-GUI/");
        assert_eq!(
            address("troubleshooting/#the-output-may-still-be-on").unwrap(),
            "https://bfer.land/ResistaMet-GUI/troubleshooting/#the-output-may-still-be-on"
        );
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn a_browser_is_started_without_what_the_appimage_added() {
        // As the AppRun of Tauri's AppImage and its GTK hook set them.
        let now = [
            ("APPDIR", "/tmp/.mount_resistAbCdEf"),
            ("GTK_THEME", "Adwaita:dark"),
            ("LD_LIBRARY_PATH", "/tmp/.mount_resistAbCdEf/usr/lib/:/tmp/.mount_resistAbCdEf/lib/:"),
            ("PATH", "/tmp/.mount_resistAbCdEf/usr/bin/:/usr/bin:/bin"),
            ("HOME", "/home/ada"),
        ];
        let given = |now: &[(&str, &str)]| {
            let mut command = Command::new("xdg-open");
            leave_the_appimage(&mut command, now.iter().map(|(name, value)| (name.into(), value.into())));
            assert_eq!(command.get_current_dir().is_some(), now[0].0 == "APPDIR");
            command
                .get_envs()
                .map(|(name, value)| (name.to_str().unwrap().to_string(), value.map(|v| v.to_str().unwrap().to_string())))
                .collect::<Vec<_>>()
        };
        assert_eq!(
            given(&now),
            [
                ("APPDIR".to_string(), None),
                ("GTK_THEME".to_string(), None),
                ("LD_LIBRARY_PATH".to_string(), None),
                ("PATH".to_string(), Some("/usr/bin:/bin".to_string())),
            ]
        );
        // The .deb has none of it, and what the person has set stays.
        assert!(given(&now[1..2]).is_empty());
    }

    #[test]
    fn anything_that_could_lead_elsewhere_is_refused() {
        for place in ["../../other", "https://example.org", "a b", "a&b", "a\"b", "%2e%2e/", "?q=1"] {
            assert!(address(place).is_err(), "{place}");
        }
    }

    #[test]
    fn the_address_reaches_the_browser_in_one_piece() {
        let command = browser("https://bfer.land/ResistaMet-GUI/api-reference/#prompts");
        assert_eq!(command.get_args().last().unwrap(), "https://bfer.land/ResistaMet-GUI/api-reference/#prompts");
    }
}
