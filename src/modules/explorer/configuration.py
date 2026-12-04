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

import logging
from gettext import gettext as _
from threading import Thread

from gi.repository import Adw, Gio, GLib, GObject, Gtk

from bluemindo.media.replaygain import ReplayGain
from bluemindo.common.config import ConfigLoader
from bluemindo.common.activities import ActivityManager
from bluemindo.common.functions import is_flatpak
from bluemindo.common.theme import THEMES, apply_theme
config = ConfigLoader()
log = logging.getLogger(__name__)
activities = ActivityManager.get_default()

DRUNK_MODES = ['similar', 'random']
REPLAYGAIN_MODES = ['auto', 'album', 'track']


class Configuration:
    def __init__(self, window):
        self.window = window
        self.rgain = ReplayGain()
        self.analyzing = False
        self.analysis_stop = False
        self.analysis_text = ''
        self.rg_activity = None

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
                          'volume levels between tracks. For MP3 files, the '
                          'gain is applied to the file itself (mp3gain), not '
                          'only stored in tags.'))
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

        if is_flatpak():
            check_btn.set_sensitive(False)
            analysis_row.set_subtitle(
                _('ReplayGain analysis is not available in the Flatpak '
                  'build: it needs to write to the music folder, which is '
                  'mounted read-only in the sandbox.'))
        elif self.rgain.has_missing_replaygain_utils():
            check_btn.set_sensitive(False)
            analysis_row.set_subtitle(
                _('⚠ Missing packages. You have to install the following '
                  'packages: metaflac, vorbisgain, mp3gain.'))
        elif self.analyzing:
            check_btn.set_sensitive(False)
            analysis_row.set_subtitle(self.analysis_text or
                                      _('Analysis in progress…'))

        check_btn.connect('clicked', self.on_replaygain_analysis,
                          analysis_row)

        dialog.present(self.window)

    def on_replaygain_analysis(self, widget, row):
        if self.analyzing:
            return

        self.analyzing = True
        self.analysis_stop = False
        self.analysis_text = _('Checking files… Please wait.')
        self.rg_activity = activities.start(
            _('Analysing loudness'), detail=self.analysis_text,
            cancel_callback=self.request_stop_analysis)
        widget.set_sensitive(False)
        row.set_subtitle(self.analysis_text)

        spinner = Adw.Spinner()
        row.add_suffix(spinner)

        stop_btn = Gtk.Button(label=_('Stop'), valign=Gtk.Align.CENTER)
        row.add_suffix(stop_btn)

        # The preferences dialog can be closed while the analysis is
        # running: the thread must never touch destroyed widgets.
        alive = {'value': True}

        def detach(*args):
            alive['value'] = False

        dialog = row.get_ancestor(Adw.PreferencesDialog)
        if dialog is not None:
            dialog.connect('closed', detach)

        def stop_analysis(*args):
            self.analysis_stop = True
            stop_btn.set_sensitive(False)

        stop_btn.connect('clicked', stop_analysis)

        def update_subtitle(text):
            self.analysis_text = text
            activities.update(self.rg_activity, detail=text)
            if alive['value']:
                row.set_subtitle(text)
            return False

        def set_text(text):
            # Called from the analysis thread: go through the main loop.
            GLib.idle_add(update_subtitle, text)

        def done(failures):
            self.analyzing = False
            if self.rg_activity is not None:
                activities.finish(self.rg_activity)
                self.rg_activity = None
            if not alive['value']:
                return False

            row.remove(spinner)
            row.remove(stop_btn)
            widget.set_sensitive(True)

            if failures:
                row.set_subtitle(_('⚠ Some albums could not be analysed. '
                                   'Check the logs for details.'))
            else:
                row.set_subtitle(_('✔ Files are ready. Listen up!'))

            return False

        def launch():
            failures = 0

            try:
                folder = config.config['Explorer']['folder']
                albums_to_process, albums_format = (
                    self.rgain.check_albums_needing_process(folder))
                total = len(albums_to_process)
                initial = total

                for album in albums_to_process:
                    if self.analysis_stop:
                        break

                    set_text(_('Processing %(count)d albums… Time for a '
                               'coffee!') % {'count': total})
                    ok, details = self.rgain.process_album(album,
                                                           albums_format)
                    if not ok:
                        failures += 1
                        log.error('[REPLAYGAIN] %s: %s', album, details)
                    total -= 1
                    activities.update(
                        self.rg_activity,
                        fraction=((initial - total) / initial) if initial else -1)
            except Exception:
                log.exception('ReplayGain analysis failed')
                failures = failures or 1
            finally:
                GLib.idle_add(done, failures)

        thread = Thread(group=None, target=launch, name='replaygain',
                        args=(), daemon=True)
        thread.start()

    def on_theme_selected(self, widget, param):
        value = THEMES[widget.get_selected()]

        # Apply the theme right away and save the option
        apply_theme(value)
        config.update_key('Window', 'theme', value)

    def request_stop_analysis(self):
        self.analysis_stop = True

    def on_switch(self, widget, param, group, key):
        state = widget.get_active()

        # Change key value
        config.update_key(group, key, str(int(state)))

    def on_combo(self, widget, param, group, key, values):
        value = values[widget.get_selected()]

        # Change key value
        config.update_key(group, key, value)

