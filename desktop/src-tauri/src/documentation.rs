//! The documentation, in the browser of whoever is at the window. The page
//! names a place in it and the site is fixed here, so that nothing in the
//! window can open any other address.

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
    command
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
