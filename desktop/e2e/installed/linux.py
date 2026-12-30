#!/usr/bin/env python3
"""linux.py PACKAGE DRIVER PICTURES [--wayland] [--machine]: what a person gets who downloads the
Linux app. The .deb or the AppImage is installed, started, used without an
instrument, closed in a run, killed in a run, and removed.

The page is held through DRIVER, the WebKitWebDriver of the WebKitGTK that the
app draws with: the distribution's for the .deb, the build machine's for the
AppImage, which has that one inside. The backend is the frozen one, and nothing
here stands in for the shell. Only the standard library, so that it runs on any
distribution as it is.

It installs and removes the app of whoever runs it, so only on GitHub. The
caller gives it a screen: X11 with a window manager, or with --wayland, sway.
With --machine this is a whole computer and not a container: it has udev and
logind, and the means to imitate a GPIB adapter on USB (linux.sh).
"""
import base64
import json
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HOME = Path.home()
DATA = HOME / 'Documents' / 'ResistaMet'
KEPT = HOME / '.local' / 'share' / 'edu.uconn.adamson.resistamet'
#: There for as long as the output of the practice instrument may be on
#: (resistamet_gui/output_marker.py).
OUTPUT_ON = HOME / '.resistamet' / 'output' / 'simulated'
VIEWS = ('Resistance', 'Voltage source', 'Current source', 'Four-point probe', 'I-V sweep', 'van der Pauw', 'Results')
DIALOG = '[role=dialog], [role=alertdialog]'
RUN_BAR = 'header[aria-label=Run]'
RAIL = 'nav[aria-label=Measurements]'
RESULT = 'main section[aria-label=Result]'
AS_ROOT = [] if os.geteuid() == 0 else ['sudo']
RULE = Path('udev/rules.d/60-ni-gpib-usb.rules')


def until(what, happened, seconds=20.0):
    """Wait for ``happened`` to give something, and give it back."""
    deadline = time.monotonic() + seconds
    while True:
        found = happened()
        if found:
            return found
        if time.monotonic() > deadline:
            raise AssertionError(f'{what}: not within {seconds:.0f} s')
        time.sleep(0.2)


def processes():
    """``{pid: name}`` of the window, its backend and what draws its page."""
    found = {}
    for entry in Path('/proc').iterdir():
        try:
            state = (entry / 'stat').read_text().rpartition(')')[2].split()[0]
            name = (entry / 'cmdline').read_bytes().split(b'\0')[0].decode().rpartition('/')[2]
        except (OSError, ValueError, IndexError):
            continue
        if state != 'Z' and name in ('resistamet-desktop', 'resistamet-api', 'WebKitWebProcess', 'WebKitNetworkProcess'):
            found[int(entry.name)] = name
    return found


def pid_of(name):
    return next((pid for pid, found in processes().items() if found == name), None)


def nothing_left(seconds=60.0):
    try:
        until('the app and its backend are gone', lambda: not processes(), seconds)
    except AssertionError as late:
        raise AssertionError(f'{late}: {processes()}') from None


def picture_size(path):
    """[width, height], from the header of a PNG."""
    return list(struct.unpack('>II', path.read_bytes()[16:24]))


def files(ending='.csv'):
    return sorted(DATA.rglob(f'*{ending}'))


def complete(path):
    return '# --- run completed ---' in path.read_text(encoding='utf-8')


class Adapter:
    """An imitation of NI's GPIB-USB-HS: on USB with its numbers, and it never
    answers. The kernel's test gadget is plugged in over the network."""

    def plug_in(self):
        subprocess.run(['sudo', 'usbip', 'attach', '-r', '127.0.0.1', '-d', 'usbip-vudc.0'], check=True)
        until('the adapter is on USB', self.node)
        subprocess.run(['sudo', 'udevadm', 'settle'], check=True)

    def unplug(self):
        subprocess.run(['sudo', 'usbip', 'detach', '-p', '0'], check=True)
        until('the adapter is gone', lambda: self.node() is None)

    def node(self):
        for vendor in Path('/sys/bus/usb/devices').glob('*/idVendor'):
            if vendor.read_text().strip() == '3923':
                bus, device = (int((vendor.parent / name).read_text()) for name in ('busnum', 'devnum'))
                return Path(f'/dev/bus/usb/{bus:03d}/{device:03d}')
        return None

    def is_for_the_person_here(self):
        """The node belongs to the group, and logind is told to give it to
        whoever sits at the computer, which nobody does here."""
        node = self.node()
        known = subprocess.run(['udevadm', 'info', str(node)], capture_output=True, text=True, check=True).stdout
        assert (node.group(), oct(node.stat().st_mode & 0o777)) == ('plugdev', '0o660'), subprocess.run(['ls', '-l', node])
        assert re.search('TAGS=.*:uaccess:', known), known


class Window:
    """The app, started and held by WebKitWebDriver."""

    URL = 'http://127.0.0.1:4444'
    ELEMENT = 'element-6066-11e4-a52e-4f735466cecf'

    def __init__(self, program, driver):
        self.driver = subprocess.Popen([*driver, '--port=4444'],
                                       env=dict(os.environ, TAURI_WEBVIEW_AUTOMATION='true'))
        until('WebKitWebDriver is up', self._is_up)
        session = self._call('POST', '/session', {'capabilities': {'alwaysMatch': {
            'webkitgtk:browserOptions': {'binary': str(program), 'args': []}}}})
        self.at = '/session/' + session['sessionId']

    def _is_up(self):
        try:
            return self._call('GET', '/status')['ready']
        except urllib.error.URLError:
            return False

    def _call(self, method, path, body=None):
        request = urllib.request.Request(self.URL + path, method=method,
                                         data=None if body is None else json.dumps(body).encode(),
                                         headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(request, timeout=180) as reply:
                return json.load(reply)['value']
        except urllib.error.HTTPError as refused:
            raise AssertionError(f'{method} {path}: {refused.read().decode()[:800]}') from None

    def script(self, body, *args):
        return self._call('POST', self.at + '/execute/sync', {'script': body, 'args': list(args)})

    def says(self, where):
        """The text of what ``where`` selects; empty when there is none."""
        return self.script('''return [...document.querySelectorAll(arguments[0])]
            .map((e) => e.textContent.replace(/\\s+/g, " ")).join("\\n")''', where)

    def sees(self, where, text, seconds=20.0):
        try:
            until(text, lambda: re.search(text, self.says(where)), seconds)
        except AssertionError as late:
            raise AssertionError(f'{late}. {where} says: {self.says(where)!r}') from None

    def find(self, what, name, seconds=20.0):
        """An element that can be used, by what it is called, scrolled to where
        it is seen: the driver does not do that in a list that scrolls."""
        return until(f'{what} called {name}', lambda: self.script('''
            const called = (e) => (e.getAttribute("aria-label") ?? e.labels?.[0]?.textContent ?? e.textContent).trim();
            const found = [...document.querySelectorAll(arguments[0])]
              .find((e) => e.getClientRects().length > 0 && !e.disabled && e.getAttribute("aria-disabled") !== "true"
                && new RegExp(arguments[1]).test(called(e))) ?? null;
            found?.scrollIntoView({ block: "nearest", behavior: "instant" });
            return found;
        ''', what, name), seconds)[self.ELEMENT]

    def press(self, name, within='', kind='button'):
        self._call('POST', f'{self.at}/element/{self.find(f"{within} {kind}", name)}/click', {})

    def type(self, text, into=None):
        """Into a field, or into what has the focus."""
        element = into or self._call('GET', self.at + '/element/active')[self.ELEMENT]
        self._call('POST', f'{self.at}/element/{element}/value', {'text': text})

    def readings(self):
        """How many the screen says it has."""
        return self.script('''
            const count = /\\breading (\\d[\\d\\s]*)|(\\d[\\d\\s]*) (?:readings|samples)/;
            const said = [...document.querySelectorAll("main *")]
              .find((e) => count.test(e.textContent) && ![...e.children].some((c) => count.test(c.textContent)));
            const [, before, after] = count.exec(said?.textContent ?? "") ?? [];
            return Number((before ?? after ?? "").replace(/\\s/g, ""));
        ''')

    def picture(self, path):
        path.write_bytes(base64.b64decode(self._call('GET', self.at + '/screenshot')))

    def let_go(self):
        self.driver.terminate()
        self.driver.wait(10)


class Check:
    def __init__(self, package, driver, pictures, wayland, machine):
        self.package, self.pictures, self.wayland = package, pictures, wayland
        self.driver = [str(driver)]
        self.adapter = Adapter() if machine else None
        self.deb = package.suffix == '.deb'
        self.program = Path('/usr/bin/resistamet-desktop') if self.deb else HOME / 'Applications' / package.name
        self.runs = 0
        self.count = 0

    # --- the desktop --------------------------------------------------------

    def screen(self, name):
        """Take a picture of the whole screen, and see that the window is not
        empty: its page can be there for the driver and not for the eye."""
        self.count += 1
        path = self.pictures / f'{self.count:02d}-{name}.png'
        subprocess.run(['grim', path] if self.wayland else ['import', '-window', 'root', path], check=True)
        # A frame with nothing in it makes 3 kB, the emptiest page of the app 90.
        assert path.stat().st_size > 30_000, f'nothing is drawn: {path.name} has {path.stat().st_size} bytes'
        return path

    def has_window(self, title):
        """Whether there is one of that title, and it is known as the program of the entry in the menu."""
        listed = subprocess.run(['swaymsg', '-t', 'get_tree'] if self.wayland else ['wmctrl', '-l', '-x'],
                                capture_output=True, text=True).stdout
        return title in listed and 'resistamet-desktop' in listed

    def close_window(self, title='ResistaMet'):
        """The window's own close button, not a kill."""
        subprocess.run(['swaymsg', f'[title="^{title}$"] kill'] if self.wayland
                       else ['wmctrl', '-F', '-c', title], check=True)

    def make_dark(self):
        """Whether the desktop then says so to a program that asks. What stands
        in for one here does not everywhere."""
        subprocess.run(['gsettings', 'set', 'org.gnome.desktop.interface', 'color-scheme', 'prefer-dark'], check=True)
        said = subprocess.run(['gdbus', 'call', '--session', '--dest', 'org.freedesktop.portal.Desktop',
                               '--object-path', '/org/freedesktop/portal/desktop',
                               '--method', 'org.freedesktop.portal.Settings.Read', 'org.freedesktop.appearance', 'color-scheme'],
                              capture_output=True, text=True)
        print('asked whether it is dark, the desktop says', said.stdout.strip() or said.stderr.strip(), flush=True)
        return 'uint32 1' in said.stdout

    def kept_awake(self):
        """Whether logind has been asked to keep the computer awake."""
        return 'ResistaMet' in subprocess.run(['systemd-inhibit', '--list'], capture_output=True, text=True).stdout

    # --- what is done -------------------------------------------------------

    def install(self):
        if self.adapter:
            self.adapter.plug_in()
        if self.deb:
            subprocess.run([*AS_ROOT, 'apt-get', 'install', '-y', '-q', str(self.package)], check=True)
            assert ('/usr/lib' / RULE).is_file(), 'no udev rule'
            if self.adapter:
                # It was plugged in before the package came.
                self.adapter.is_for_the_person_here()
                self.adapter.unplug()
            entry = Path('/usr/share/applications/resistamet.desktop').read_text()
            assert 'Name=ResistaMet' in entry and '{{' not in entry, entry
            assert list(Path('/usr/share/icons/hicolor').rglob('resistamet-desktop.png')), 'no icon'
        else:
            self.program.parent.mkdir(exist_ok=True)
            shutil.copy(self.package, self.program)
            self.program.chmod(0o755)
            # The driver was built with the libraries that are in the AppImage.
            # By the loader and not by a variable, which the app would inherit.
            apart = self.program.parent / 'apart'
            apart.mkdir()
            subprocess.run([str(self.program), '--appimage-extract'], cwd=apart, check=True, stdout=subprocess.DEVNULL)
            self.driver = ['/lib64/ld-linux-x86-64.so.2', '--library-path', str(apart / 'squashfs-root/usr/lib'), *self.driver]

    def start(self, greeting, seconds=150.0):
        window = Window(self.program, self.driver)
        window.sees(DIALOG, greeting, seconds)
        window.sees(RUN_BAR, '.')
        assert not re.search('Connecting|no contact', window.says(RUN_BAR)), window.says(RUN_BAR)
        return window

    def first_start(self):
        window = self.start('Who is measuring?')
        window.sees(DIALOG, re.escape(f'Files go to {DATA}'))
        # The window asks for more than the smallest screens have.
        first = self.screen('first-start')
        screen = window.script('return [screen.width, screen.height]')
        assert screen == picture_size(first), f'the app takes the screen for {screen}, and it is {picture_size(first)}'
        over = window.script('return [screenX + outerWidth - screen.availWidth, screenY + outerHeight - screen.availHeight]')
        assert max(over) <= 0, f'{over} pixels of the window are off the screen'
        # The cursor is in the field already.
        window.type('Ada\ue007')
        until('the question is answered', lambda: not window.says(DIALOG))
        window.type('film 3', into=window.find('main input', '^(Next sample|Sample)'))
        if self.adapter and not self.deb:
            window.sees(RUN_BAR, 'No permission to open GPIB0::24::INSTR', 60)
            self.screen('no-permission')
            self.adapter.unplug()
            page = (Path(__file__).parents[3] / 'resistamet_gui' / 'gpib_usb' / 'README.md').read_text(encoding='utf-8')
            subprocess.run(['sh', '-ex'], input='\n'.join(re.findall(r'^echo .*sudo tee.*$|^sudo udevadm .*$', page, re.M)),
                           text=True, check=True)
            self.adapter.plug_in()
            self.adapter.is_for_the_person_here()
            self.adapter.unplug()
            window.press('Connect$', RUN_BAR)
        window.sees(RUN_BAR, 'No GPIB adapter found', 60)
        self.screen('no-instrument')
        window.press('^Settings$', RAIL)
        window.press('^About$', 'nav[aria-label=Settings]')
        window.sees('main', r'2\.\d+\.\d+')
        window.sees('main', re.escape(str(KEPT / 'logs')))
        self.screen('about')
        window.press('^Instrument$', 'nav[aria-label=Settings]')
        window.press('^Practice without an instrument$', 'main')
        window.sees(RAIL, 'Simulated')
        return window

    def begin(self, window, readings=5):
        window.press('^Resistance$', RAIL)
        window.press('^Start', 'main')
        until('the output of the practice instrument is on', lambda: list(OUTPUT_ON.glob('*.json')))
        until(f'{readings} readings', lambda: window.readings() >= readings)
        self.runs += 1

    def measure(self, window):
        self.begin(window, 20)
        window.picture(self.pictures / 'running.png')
        if self.adapter:
            assert self.kept_awake(), 'nothing keeps the computer awake during a run'
        window.press('^Stop and turn the output off$', RUN_BAR)
        window.sees(RESULT, 'Ω')
        self.screen('result')
        self.output_is_off()
        assert len(files()) == self.runs and complete(files()[-1]), files()
        assert not (self.adapter and self.kept_awake()), 'the computer is still kept awake after the run'

    def output_is_off(self):
        until('the output has been read back as off', lambda: not list(OUTPUT_ON.glob('*.json')))

    def stand_in(self, name, kind):
        """A program of the computer for ``kind``. It writes down what it is
        given, and what of the app's own is in its environment."""
        seen = self.pictures / f'{name}.txt'
        program = HOME / '.local' / 'bin' / name
        program.parent.mkdir(parents=True, exist_ok=True)
        program.write_text(f'#!/bin/sh\n(echo "opened $1"; env) > {seen}.new\nmv {seen}.new {seen}\n')
        program.chmod(0o755)
        (HOME / '.config').mkdir(exist_ok=True)     # or xdg-mime has nowhere to write
        entries = HOME / '.local' / 'share' / 'applications'
        entries.mkdir(parents=True, exist_ok=True)
        (entries / f'{name}.desktop').write_text(
            f'[Desktop Entry]\nType=Application\nName={name}\nExec={program} %u\nMimeType={kind};\n')
        subprocess.run(['xdg-mime', 'default', f'{name}.desktop', kind], check=True)

        def opened():
            until(f'the {name} is started', seen.is_file)
            what, *env = seen.read_text().splitlines()
            ours = [line for line in env if re.search(r'_internal|\.mount_|^APPDIR|^GTK_THEME', line) and not line.startswith('_=')]
            assert not ours, f'the {name} was given {ours}'
            return what
        return opened

    def open_folder(self, window):
        opened = self.stand_in('file-manager', 'inode/directory')
        window.press('^Open folder$', RESULT)
        assert str(files()[-1].parent) in opened()

    def open_documentation(self, window):
        opened = self.stand_in('browser', 'x-scheme-handler/https')
        window.press('^Settings$', RAIL)
        window.press('^About$', 'nav[aria-label=Settings]')
        window.press('^Documentation$', 'main', 'a')
        assert opened() == 'opened https://bfer.land/ResistaMet-GUI/'

    def folder_dialog(self, window):
        """The system's dialog for a folder opens, and closing it changes nothing."""
        window.press('^Settings$', RAIL)
        window.press('^Data folder$', 'nav[aria-label=Settings]')
        window.press('^Browse$', 'main')
        until('the dialog is open', lambda: self.has_window('Data folder'))
        time.sleep(1)       # it is drawn after it is there
        self.screen('folder-dialog')
        self.close_window('Data folder')
        until('the dialog is closed', lambda: not self.has_window('Data folder'))
        assert window.script('return document.querySelector("main input").value') == str(DATA)

    def every_screen(self, window):
        for view in VIEWS:
            window.press(f'^{view}$', RAIL)
            window.sees('main', '.')
            window.picture(self.pictures / f'view-{view.lower().replace(" ", "-")}.png')

    def close_in_a_run(self, window):
        self.begin(window)
        self.close_window()
        window.sees(DIALOG, r'Stop the Resistance run and exit\?')
        self.screen('closing')
        window.press('^Stop and exit$', DIALOG)
        nothing_left()
        window.let_go()
        self.output_is_off()
        assert len(files()) == self.runs and complete(files()[-1]), files()

    def kill_in_a_run(self):
        """A crash of the window: the backend finds out and ends in order. And
        a desktop that was made dark since the last start."""
        dark = self.adapter and self.make_dark()
        window = self.start('Ada')
        if dark:
            until('the app is dark, as the desktop is', lambda: window.script('return document.documentElement.dataset.theme') == 'dark')
            self.screen('dark')
        window.type('\ue007')
        until('the question is answered', lambda: not window.says(DIALOG))
        window.press('^Settings$', RAIL)
        window.press('^Instrument$', 'nav[aria-label=Settings]')
        window.press('^Practice without an instrument$', 'main')
        window.sees(RAIL, 'Simulated')
        window.press('^Resistance$', RAIL)
        window.type('film 4', into=window.find('main input', '^(Next sample|Sample)'))
        self.begin(window)
        assert pid_of('resistamet-api'), processes()
        os.kill(pid_of('resistamet-desktop'), signal.SIGKILL)
        nothing_left()
        window.let_go()
        self.output_is_off()
        assert len(files()) == self.runs and complete(files()[-1]), files()
        assert not (self.adapter and self.kept_awake()), 'the computer is still kept awake'
        until('the AppImage is unmounted', lambda: '.mount_' not in Path('/proc/mounts').read_text())

    def start_like_a_person(self):
        """From the menu, or by a click on the AppImage: with nobody holding the
        page. Closed without a run, it closes without a question."""
        command = ['gio', 'launch', '/usr/share/applications/resistamet.desktop'] if self.deb else [str(self.program)]
        subprocess.Popen(command, start_new_session=True)
        until('the window and its backend are there',
              lambda: {'resistamet-desktop', 'resistamet-api'} <= set(processes().values()), 60)
        until('its window is there', lambda: self.has_window('ResistaMet'))
        time.sleep(10)      # nothing says from outside that the page is drawn
        self.screen('second-start')
        self.close_window()
        nothing_left()

    def remove(self):
        if self.deb:
            subprocess.run([*AS_ROOT, 'apt-get', 'remove', '-y', '-q', 'resistamet'], check=True)
            for path in ('/usr/bin/resistamet-desktop', '/usr/lib/resistamet', '/usr/share/applications/resistamet.desktop', '/usr/lib' / RULE):
                assert not Path(path).exists(), f'{path} is still there'
        else:
            self.program.unlink()
        assert len(files()) == self.runs, files()
        assert (KEPT / 'config.json').is_file(), 'the settings are gone'

    def all(self):
        step('install', self.install)
        window = step('first start, a name, and no instrument', self.first_start)
        step('a run in practice, to its file', self.measure, window)
        step('its folder', self.open_folder, window)
        step('the documentation, in a browser', self.open_documentation, window)
        step('the dialog for a folder', self.folder_dialog, window)
        step('every screen', self.every_screen, window)
        step('closed in the middle of a run', self.close_in_a_run, window)
        step('started from the menu', self.start_like_a_person)
        step('killed in the middle of a run', self.kill_in_a_run)
        step('removed, it leaves the data and the settings', self.remove)


def step(name, do, *args):
    began = time.monotonic()
    print(f'{name} ...', flush=True)
    result = do(*args)
    print(f'{name}: ok, {time.monotonic() - began:.0f} s', flush=True)
    return result


def main():
    if not os.environ.get('CI'):
        sys.exit('only on GitHub')
    package, driver, pictures = (Path(argument).resolve() for argument in sys.argv[1:4])
    pictures.mkdir(parents=True, exist_ok=True)
    check = Check(package, driver, pictures, '--wayland' in sys.argv, '--machine' in sys.argv)
    try:
        check.all()
    except BaseException:
        print('running:', processes(), flush=True)
        check.screen('failed')
        raise
    finally:
        # The backend's own account of it, for whoever reads why this failed.
        if (KEPT / 'logs').is_dir():
            shutil.copytree(KEPT / 'logs', pictures / 'logs', dirs_exist_ok=True)


if __name__ == '__main__':
    main()
