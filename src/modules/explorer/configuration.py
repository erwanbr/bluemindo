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

from gettext import gettext as _
from threading import Thread

from gi.repository import Adw, Gio, GLib, GObject, Gtk

from bluemindo.media.replaygain import ReplayGain
from bluemindo.common.config import ConfigLoader
from bluemindo.common.theme import THEMES, apply_theme
config = ConfigLoader()

DRUNK_MODES = ['similar', 'random']
REPLAYGAIN_MODES = ['auto', 'album', 'track']


class Configuration:
    def __init__(self, window):
        self.window = window
        self.rgain = ReplayGain()
        self.analyzing = False

        action = Gio.SimpleAction.new('preferences', None)
        action.connect('activate', self.on_open_config)
        app = window.get_application()
        app.add_action(action)
        app.set_accels_for_action('app.preferences', ['<primary>comma'])

    def on_open_config(self, *args):
        dialog = Adw.PreferencesDialog(search_enabled=False)
        page = Adw.PreferencesPage()
        dialog.add(page)

        # Widgets for user interface
        group = Adw.PreferencesGroup(title=_('User interface'))
        page.add(group)

        row = Adw.ComboRow(
            title=_('Theme'),
            model=Gtk.StringList.new([_('Follow system'), _('Light'),
                                      _('Dark')]))
        theme = config.config['Window']['theme']
        row.set_selected(THEMES.index(theme) if theme in THEMES else 0)
        row.connect('notify::selected', self.on_theme_selected)
        group.add(row)

        # Widgets for random mode
        group = Adw.PreferencesGroup(
            title=_('Drunk mode'),
            description=_('Automatic playback when playlist is empty and '
                          'nothing queued. We choose music for you.'))
        page.add(group)

        drunk_row = Adw.SwitchRow(title=_('Activate'))
        drunk_row.set_active(bool(int(config.config['Player']['drunk_mode'])))
        group.add(drunk_row)

        mode_row = Adw.ComboRow(
            title=_('Songs to play'),
            model=Gtk.StringList.new([_('Similar songs'), _('Random songs')]))
        mode_row.set_selected(DRUNK_MODES.index(
            config.config['Player']['drunk_mode_type']))
        mode_row.connect('notify::selected', self.on_combo, 'Player',
                         'drunk_mode_type', DRUNK_MODES)
        drunk_row.bind_property('active', mode_row, 'sensitive',
                                GObject.BindingFlags.SYNC_CREATE)
        drunk_row.connect('notify::active', self.on_switch, 'Player',
                          'drunk_mode')
        group.add(mode_row)

        # Widgets for replaygain
        group = Adw.PreferencesGroup(
            title=_('Normalize loudness'),
            description=_('ReplayGain loudness normalization avoids the '
                          'common problem of having to manually adjust '
                          'volume levels between tracks.'))
        page.add(group)

        rg_row = Adw.SwitchRow(title=_('Activate'))
        rg_row.set_active(bool(int(config.config['Player']['replaygain'])))
        group.add(rg_row)

        mode_row = Adw.ComboRow(
            title=_('Mode'),
            model=Gtk.StringList.new([_('Automatic'), _('Album'),
                                      _('Track')]))
        mode_row.set_selected(REPLAYGAIN_MODES.index(
            config.config['Player']['replaygain_mode']))
        mode_row.connect('notify::selected', self.on_combo, 'Player',
                         'replaygain_mode', REPLAYGAIN_MODES)
        rg_row.bind_property('active', mode_row, 'sensitive',
                             GObject.BindingFlags.SYNC_CREATE)
        rg_row.connect('notify::active', self.on_switch, 'Player',
                       'replaygain')
        group.add(mode_row)

        analysis_row = Adw.ActionRow(
            title=_('Analyze music files'),
            subtitle=_('Compute the ReplayGain tags of the albums that do '
                       'not have them yet.'))
        check_btn = Gtk.Button(label=_('Analyze'), valign=Gtk.Align.CENTER)
        analysis_row.add_suffix(check_btn)
        group.add(analysis_row)

        if self.rgain.has_missing_replaygain_utils():
            check_btn.set_sensitive(False)
            analysis_row.set_subtitle(
                _('⚠ Missing packages. You have to install the following '
                  'packages: metaflac, vorbisgain, mp3gain.'))
        elif self.analyzing:
            check_btn.set_sensitive(False)

        check_btn.connect('clicked', self.on_replaygain_analysis,
                          analysis_row)

        dialog.present(self.window)

    def on_replaygain_analysis(self, widget, row):
        self.analyzing = True
        widget.set_sensitive(False)
        row.set_subtitle(_('Checking files… Please wait.'))

        spinner = Adw.Spinner()
        row.add_suffix(spinner)

        def launch():
            folder = config.config['Explorer']['folder']
            albums_to_process, albums_format = (
                self.rgain.check_albums_needing_process(folder))
            total = len(albums_to_process)

            for album in albums_to_process:
                GLib.idle_add(row.set_subtitle,
                              _('Processing %(count)d albums… Time for a '
                                'coffee!') % {'count': total})
                self.rgain.process_album(album, albums_format)
                total -= 1

            def done():
                self.analyzing = False
                row.remove(spinner)
                row.set_subtitle(_('✔ Files are ready. Listen up!'))
                widget.set_sensitive(True)

            GLib.idle_add(done)

        thread = Thread(group=None, target=launch, name='replaygain',
                        args=(), daemon=True)
        thread.start()

    def on_theme_selected(self, widget, param):
        value = THEMES[widget.get_selected()]

        # Apply the theme right away and save the option
        apply_theme(value)
        config.update_key('Window', 'theme', value)

    def on_switch(self, widget, param, group, key):
        state = widget.get_active()

        # Change key value
        config.update_key(group, key, str(int(state)))

    def on_combo(self, widget, param, group, key, values):
        value = values[widget.get_selected()]

        # Change key value
        config.update_key(group, key, value)

