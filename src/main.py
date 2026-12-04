# Bluemindo: Ergonomic and modern music player designed for audiophiles.
# Copyright (C) 2007-2026  Erwan Briand

# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation version 3 of the License.

# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

import json
import logging
import sys
from gettext import gettext as _
from os.path import exists, isfile, join

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gst', '1.0')
gi.require_version('GdkPixbuf', '2.0')

from gi.repository import Adw, Gio, GLib, Gst, Gtk

# Minimum versions required by the interface (see INSTALL)
if Gtk.get_minor_version() < 10:
    sys.exit(_('Bluemindo requires GTK 4.10 or newer.'))
if (Adw.MAJOR_VERSION, Adw.MINOR_VERSION) < (1, 6):
    sys.exit(_('Bluemindo requires libadwaita 1.6 or newer.'))

from bluemindo.common.config import ConfigLoader
from bluemindo.common.functions import Functions
from bluemindo.common.theme import apply_theme
from bluemindo.extensionsloader import ExtensionsLoader

config = ConfigLoader()
functions = Functions()

# Command line options that control a running Bluemindo, and the
# application action each of them triggers in the primary instance.
REMOTE_OPTIONS = {
    'playpause': 'play-pause',
    'play':      'play-pause',
    'pause':     'play-pause',
    'stop':      'stop',
    'previous':  'previous',
    'next':      'next',
    'quit':      'quit',
    'plunge':    'quit',
}

DOLPHIN = r"""                                   __
                               _.-~  )
                    _..--~~~~,'   ,-/     _
                 .-'. . . .'   ,-',''    ,' )
               ,'. . . _   ,--~,-'__..-'  ,'
             ,'. . .  (@)' ---~~~~      ,'
            /. . . . '~~             ,-'
           /. . . . .             ,-'
          ; . . . .  - .        ,'
         : . . . .       _     /
        . . . . .          `-.:
       . . . ./  - .          )
      .  . . |  _____..---.._/ _____⋅~~~~`_
~---~~~~----~~~~             ~~            ~~~~~~"""


class BluemindoApplication(Adw.Application):
    """The Bluemindo application: one instance, one window."""

    def __init__(self, version, application_id):
        super().__init__(application_id=application_id,
                         flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
                         resource_base_path='/fr/erwanbriand/Bluemindo')
        self.version = version
        self.extensions = None
        GLib.set_application_name('Bluemindo')

        self.add_main_option('current', 0, GLib.OptionFlags.NONE,
                             GLib.OptionArg.NONE,
                             _('Show the artist, title and album of the '
                               'current song'), None)
        self.add_main_option('current-cover', 0, GLib.OptionFlags.NONE,
                             GLib.OptionArg.NONE,
                             _('Show the path to the cover of the current '
                               'song'), None)
        self.add_main_option('current-lyrics', 0, GLib.OptionFlags.NONE,
                             GLib.OptionArg.NONE,
                             _('Show the lyrics of the current song'), None)
        self.add_main_option('playpause', 0, GLib.OptionFlags.NONE,
                             GLib.OptionArg.NONE, _('Play or pause'), None)
        self.add_main_option('play', 0, GLib.OptionFlags.HIDDEN,
                             GLib.OptionArg.NONE, _('Play or pause'), None)
        self.add_main_option('pause', 0, GLib.OptionFlags.HIDDEN,
                             GLib.OptionArg.NONE, _('Play or pause'), None)
        self.add_main_option('stop', 0, GLib.OptionFlags.NONE,
                             GLib.OptionArg.NONE, _('Stop playback'), None)
        self.add_main_option('previous', 0, GLib.OptionFlags.NONE,
                             GLib.OptionArg.NONE,
                             _('Jump to the previous song'), None)
        self.add_main_option('next', 0, GLib.OptionFlags.NONE,
                             GLib.OptionArg.NONE,
                             _('Jump to the next song'), None)
        self.add_main_option('quit', 0, GLib.OptionFlags.NONE,
                             GLib.OptionArg.NONE, _('Quit Bluemindo'), None)
        self.add_main_option('plunge', 0, GLib.OptionFlags.HIDDEN,
                             GLib.OptionArg.NONE, _('Quit Bluemindo'), None)
        self.add_main_option('bluemindo', 0, GLib.OptionFlags.HIDDEN,
                             GLib.OptionArg.NONE, '', None)

        self.create_action('about', self.on_about)
        self.create_action('quit', lambda *_args: self.quit_bluemindo(),
                           ['<primary>q'])

    def create_action(self, name, callback, shortcuts=None):
        """Add an application action and its keyboard shortcuts."""
        action = Gio.SimpleAction.new(name, None)
        action.connect('activate', callback)
        self.add_action(action)
        if shortcuts:
            self.set_accels_for_action('app.' + name, shortcuts)
        return action

    def do_handle_local_options(self, options):
        # Do not call options.end() here: GLib owns this VariantDict and
        # may still use it after this virtual method returns.
        known = tuple(REMOTE_OPTIONS) + ('current', 'current-cover',
                                         'current-lyrics', 'bluemindo')
        given = {name for name in known if options.contains(name)}

        if 'bluemindo' in given:
            print(DOLPHIN)
            return 0

        if any(key.startswith('current') for key in given):
            print_current_song(given)
            return 0

        remote = [REMOTE_OPTIONS[key] for key in given
                  if key in REMOTE_OPTIONS]
        if remote:
            # Send the request to the running Bluemindo. Check the name
            # first: register() would run the whole startup of a new
            # instance (modules, theme, GStreamer...) just to print
            # "not running".
            if not self.is_running():
                print(_('Bluemindo is not running.'))
                return 0

            self.register(None)
            if not self.get_is_remote():
                print(_('Bluemindo is not running.'))
                return 0

            self.activate_action(remote[0], None)
            return 0

        return -1

    def is_running(self):
        """Return True if another Bluemindo owns the application name."""
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            result = bus.call_sync(
                'org.freedesktop.DBus', '/org/freedesktop/DBus',
                'org.freedesktop.DBus', 'NameHasOwner',
                GLib.Variant('(s)', (self.get_application_id(),)),
                GLib.VariantType.new('(b)'), Gio.DBusCallFlags.NONE,
                -1, None)
        except GLib.Error:
            return False

        return result.unpack()[0]

    def do_startup(self):
        Adw.Application.do_startup(self)
        Gst.init(None)
        print('The dolphin reaches the surface!')

        # Follow the system theme, or force the light or dark one
        apply_theme(config.config['Window']['theme'])

        # Load Bluemindo modules: they connect themselves to the signals
        self.extensions = ExtensionsLoader()
        self.extensions.load()

        # Playback actions, also used by the command line options
        for name, signal in (('play-pause', 'OnPlayPressed'),
                             ('stop', 'OnStopPressed'),
                             ('previous', 'OnPreviousPressed'),
                             ('next', 'OnNextPressed')):
            self.create_action(name, lambda _action, _param, signal=signal:
                               self.extensions.load_event(signal))

    def do_activate(self):
        window = self.props.active_window
        if window is None:
            from bluemindo.window import BluemindoWindow

            window = BluemindoWindow(application=self,
                                     extensions=self.extensions)

            # Tell extensions that Bluemindo is now launched
            self.extensions.load_event('OnBluemindoStarted', window)

        window.present()

    def do_shutdown(self):
        if self.extensions is not None:
            self.extensions.load_event('OnBluemindoQuitted')

        current_playing = join(config.datadir, 'current-playing')
        if isfile(current_playing):
            from os import remove
            remove(current_playing)

        print('The dolphin has plunged!')
        Adw.Application.do_shutdown(self)

    def quit_bluemindo(self):
        """Close the window (saving its size) and quit Bluemindo."""
        window = self.props.active_window
        if window is not None:
            window.close()
        self.quit()

    def on_about(self, *args):
        about = Adw.AboutDialog(
            application_name='Bluemindo',
            application_icon=self.get_application_id(),
            developer_name='Erwan Briand',
            version=self.version,
            comments=_('Ergonomic and modern music player designed for '
                       'audiophiles.'),
            website='https://github.com/erwanbr/bluemindo',
            developers=['Erwan Briand'],
            artists=['Thomas Julien'],
            copyright='© 2007-2026 Erwan Briand',
            license_type='GPL_3_0_ONLY',
            translator_credits=_('translator-credits'),
        )
        about.present(self.props.active_window)


def read_current_song(filename):
    """Return the current song as a dict, or None if it cannot be read."""
    try:
        with open(filename, encoding='utf-8') as file_:
            data = json.load(file_)

        if isinstance(data, dict) and all(
                key in data for key in ('title', 'artist', 'album')):
            return data
    except (OSError, ValueError):
        pass

    # Older versions wrote "title - artist (from: album)"
    try:
        with open(filename, encoding='utf-8') as file_:
            text = file_.read()

        title_artist, album = text.rsplit(' (from: ', 1)
        title, artist = title_artist.split(' - ', 1)
        if album.endswith(')'):
            album = album[:-1]

        return {'title': title, 'artist': artist, 'album': album}
    except (OSError, ValueError):
        return None


def print_current_song(options):
    """Print information about the song that is currently played."""
    current_playing = join(config.datadir, 'current-playing')
    if not exists(current_playing):
        return

    song = read_current_song(current_playing)
    if song is None:
        return

    if 'current-cover' in options:
        # Send the current playing song album cover
        file_ = join(config.datadir, 'modules', 'player', 'covers',
                     functions.get_hash(song['album'], song['artist']))
        print(file_ if isfile(file_) else _('File not found.'))
    elif 'current-lyrics' in options:
        # Send the current playing song lyrics
        file_ = join(config.datadir, 'modules', 'lyrics',
                     functions.get_hash(song['title'],
                                        song['artist']) + '.lyrics')
        if isfile(file_):
            with open(file_, encoding='utf-8') as lyric:
                print(lyric.read())
        else:
            print(_('File not found.'))
    else:
        # Send the current playing song artist and title
        print('%s - %s (from: %s)' % (song['title'], song['artist'],
                                      song['album']))


def main(version, application_id):
    logging.basicConfig(level=logging.INFO,
                        format='%(levelname)s: %(message)s')
    app = BluemindoApplication(version, application_id)
    return app.run(sys.argv)
