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
import re
from collections import Counter
from gettext import gettext as _
from os.path import dirname
from threading import Thread
from random import randrange
from unicodedata import normalize as unicode_normalize

from mutagen import File as mutagen_file

from gi.repository import Adw, GLib, Gtk, Pango

from bluemindo.modules.explorer.musicdb import MusicDatabase, ScanProgress
from bluemindo.modules.explorer.albumsview import AlbumsView
from bluemindo.modules.explorer.search import Search
from bluemindo.modules.explorer.filter import Filter
from bluemindo.modules.explorer.configuration import Configuration

from bluemindo.common.functions import Functions
from bluemindo.common.activities import ActivityManager
from bluemindo.common.config import ConfigLoader

from bluemindo.models.song import Song
from bluemindo.media.replaygain import ReplayGainAnalysis


log = logging.getLogger(__name__)

# "Artist; Guest", "Artist - Guest", "Artist feat. Guest"... but not
# "Simon & Garfunkel", which is a band name.
ARTIST_SPLIT = re.compile(
    r'\s*(?:;|\s+-\s+|\s+feat\.?\s+|\s+featuring\s+|'
    r'\s+with\s+)\s*', re.IGNORECASE)


def artist_tokens(value):
    """Split a credit into individual artist names."""
    return [part.strip() for part in ARTIST_SPLIT.split(value or '')
            if part.strip()]


def artist_key(value):
    """Normalize an artist name for comparisons."""
    value = unicode_normalize('NFKD', value).encode('ascii', 'ignore').decode()
    return ' '.join(value.casefold().split())


def common_artist_tokens(rows):
    """Return the artist names present in every track credit."""
    sets = [{artist_key(token) for token in artist_tokens(row[1])}
            for row in rows]
    sets = [tokens for tokens in sets if tokens]
    return set.intersection(*sets) if sets else set()


def most_common_artist_token(rows, common):
    """Pick the most frequent original spelling of a common token."""
    counts = Counter()
    for row in rows:
        for token in artist_tokens(row[1]):
            if artist_key(token) in common:
                counts[token] += 1
    return counts.most_common(1)[0][0] if counts else ''


def is_various_artists(name):
    """Return True for the album artist used by compilations."""
    if not name:
        return False
    translated = _('Various Artists')
    return (name.casefold() == translated.casefold() or
            name.casefold() == 'various artists')


def read_album_artist(rows):
    """Return the most common albumartist tag of these tracks.

    Only called for folders containing several track artists: for the
    others the track artist is a perfectly good album artist.
    """
    values = Counter()

    for row in rows:
        try:
            tags = mutagen_file(row[8], None, True)
            value = tags.get('albumartist') if tags is not None else None
        except Exception:
            continue

        if not value:
            continue

        if isinstance(value, (list, tuple)):
            value = value[0]

        value = str(value).strip()
        if value:
            values[value] += 1

    if not values:
        return ''

    return values.most_common(1)[0][0]


class LoadingPageProgress(ScanProgress):
    """Show the progress of a scan in the loading page of the window."""

    def __init__(self, window):
        self.window = window
        self.pulsing = False
        self.activity = None
        self.activities = ActivityManager.get_default()

    def set_text(self, text):
        GLib.idle_add(self.window.loading_label.set_text, text)
        if self.activity is not None:
            self.activities.update(self.activity, detail=text)

    def set_fraction(self, fraction):
        GLib.idle_add(self.window.loading_progress.set_fraction, fraction)
        if self.activity is not None:
            self.activities.update(self.activity, fraction=fraction)

    def pulse(self):
        def pb_pulse():
            if self.pulsing:
                self.window.loading_progress.pulse()
            return self.pulsing

        if not self.pulsing:
            self.pulsing = True
            GLib.timeout_add(50, pb_pulse)

    def info(self, markup):
        def show():
            self.window.show_toast(markup)
            # The callback must remove itself: returning the toast would
            # make GLib call it again on every idle, showing it forever.
            return False

        GLib.idle_add(show)

    def error(self, markup):
        def show_details(toast):
            try:
                text = Pango.parse_markup(markup, -1, '\0')[2]
            except GLib.Error:
                text = markup

            dialog = Gtk.AlertDialog(message=_('Some songs were not '
                                               'imported'),
                                     detail=text)
            dialog.show(self.window)

        def show_error():
            toast = Adw.Toast(title=_('Some songs were not imported'),
                              button_label=_('Details'), timeout=10)
            toast.connect('button-clicked', show_details)
            self.window.toast_overlay.add_toast(toast)

        GLib.idle_add(show_error)


class Explorer:
    def __init__(self, extensionsloader):
        self.extensions = extensionsloader
        self.module = {'name': 'Explorer'}
        self.scan_activity = None
        self.update_activity = None
        self.rg_analysis = None
        self.rg_thread = None

        self.functions = Functions()
        self.userconf = ConfigLoader()

        self.songs_tree = {}
        self.albums = {}
        self.database = []
        self.scanning = False

        # Create the Albums view
        def launch_explorer(window):
            self.window = window

            self.aview = AlbumsView(self.window, self.extensions)
            self.search = Search(self.window, self.aview, self.extensions)
            self.filter = Filter(self.window, self.aview, self.extensions)

            # Connect to actions
            def repopulate(*args):
                self.extensions.load_event('OnAbortPlayback')
                self.populate(True)

            self.rescan_action = self.window.add_window_action(
                'rescan', repopulate, ['<primary>F5'])
            self.choose_folder_action = self.window.add_window_action(
                'choose-folder', self.choose_folder)
            self.window.choose_folder_button.connect('clicked',
                                                     self.choose_folder)

            self.config = Configuration(self.window)

            # Populate the view
            self.populate()

        self.extensions.connect('OnBluemindoStarted', launch_explorer)
        self.extensions.connect('AskShuffleSong', self.shuffle_song_asked)
        self.extensions.connect('OnReplayGainEnabled',
                                self.on_replaygain_enabled)

    def choose_folder(self, *args):
        """Ask the user for its music directory."""
        dialog = Gtk.FileDialog(title=_('Open your music directory'),
                                accept_label=_('Select'))

        def on_select(dialog, result):
            try:
                folder = dialog.select_folder_finish(result)
            except GLib.Error:
                # Dialog cancelled
                return

            self.extensions.load_event('OnAbortPlayback')
            self.userconf.update_key('Explorer', 'folder', folder.get_path())
            self.populate(True)

        dialog.select_folder(self.window, None, on_select)

    def set_sensitive(self, sensitive):
        """Freeze or unfreeze the user interface."""
        self.window.player_controls.set_sensitive(sensitive)
        self.window.search_bar.set_sensitive(sensitive)
        self.rescan_action.set_enabled(sensitive)

    def populate(self, force_scan=False):
        # Do we have a working directory or not?
        if self.userconf.config['Explorer']['folder'] == '':
            self.window.main_stack.set_visible_child_name('no-folder')
            self.set_sensitive(False)
            return

        if self.scanning:
            return

        self.stop_replaygain_analysis()

        # Call database
        musicdb = MusicDatabase(self.userconf.config['Explorer']['folder'])

        # On a normal startup, show the library from the existing database
        # immediately and look for changes in the background. This avoids
        # walking the whole music folder before anything is displayed.
        if not force_scan:
            try:
                cached = musicdb.load()
            except Exception:
                log.exception('Could not read the cached library')
                cached = []

            if cached:
                try:
                    self.create_view()
                except Exception as exc:
                    log.exception('Could not build the cached albums view')
                    self.on_scan_failed(exc)
                    return

                self.start_background_update(musicdb)
                return

        # Freeze user interface and help the user waiting for the job
        self.scanning = True
        self.set_sensitive(False)
        self.choose_folder_action.set_enabled(False)

        if force_scan:
            msg = _('Searching for albums')
            info = _('Starting… Thanks for your patience as the dolphin is '
                     'searching for your albums.')
        else:
            msg = _('Checking for new albums')
            info = _('Starting… Thanks for your patience as the dolphin is '
                     'searching for new albums to put in order.')

        # The pages of artists show the old library
        self.window.navigation_view.pop_to_tag('albums')

        self.window.loading_page.set_title(msg)
        self.window.loading_label.set_text(info)
        self.window.loading_progress.set_fraction(0)
        self.window.loading_progress.set_visible(True)
        self.window.main_stack.set_visible_child_name('loading')

        progress = LoadingPageProgress(self.window)
        progress.activity = ActivityManager.get_default().start(
            _('Scanning the music library'), detail=info)
        self.scan_activity = progress.activity

        if not force_scan:
            progress.pulse()

        # Check if there are new files or deleted ones in the music directory.
        def do_scan():
            error = None

            try:
                if force_scan:
                    # Do a complete scanning and create a new database
                    musicdb.scan(progress)
                else:
                    # Do an update on an existing database (faster, at each
                    # startup)
                    musicdb.update_db(progress)
            except Exception as exc:
                # Never leave the window stuck on the loading page: the
                # user must be able to retry, even if the scan failed.
                error = exc
                log.exception('Scan failed')
            finally:
                progress.pulsing = False

            if error is not None:
                GLib.idle_add(self.on_scan_failed, error)
                return

            GLib.idle_add(self.window.loading_page.set_title,
                          _('Constructing user interface'))
            GLib.idle_add(self.window.loading_label.set_text,
                          _('Please wait just a few seconds while we create '
                            'the user interface…'))
            GLib.idle_add(self.finish_view)

        # Daemon thread: quitting Bluemindo while scanning must not wait
        # for the whole library to be processed.
        thread = Thread(group=None, target=do_scan, name='scanning', args=(),
                        daemon=True)
        thread.start()

    def start_background_update(self, musicdb):
        """Update the database after showing the cached library."""
        self.scanning = True
        self.rescan_action.set_enabled(False)
        self.choose_folder_action.set_enabled(False)

        progress = LoadingPageProgress(self.window)
        progress.activity = ActivityManager.get_default().start(
            _('Checking for new albums'),
            detail=_('Looking for changes in your music folder…'))
        self.update_activity = progress.activity

        def do_update():
            error = None

            try:
                musicdb.update_db(progress)
            except Exception as exc:
                error = exc
                log.exception('Background library update failed')

            GLib.idle_add(self.on_background_update_done, musicdb, error)

        thread = Thread(group=None, target=do_update, name='updating',
                        daemon=True)
        thread.start()

    def on_background_update_done(self, musicdb, error):
        """Finish the background update and refresh the view if needed."""
        self.scanning = False
        self.rescan_action.set_enabled(True)
        self.choose_folder_action.set_enabled(True)

        if self.update_activity is not None:
            ActivityManager.get_default().finish(self.update_activity)
            self.update_activity = None

        if error is not None:
            self.window.show_toast(
                _('Could not update your music folder: {0}').format(
                    GLib.markup_escape_text(str(error))), timeout=10)
        else:
            update = getattr(musicdb, 'last_update', {})
            if update.get('added') or update.get('deleted'):
                # Do not leave the user on an artist page built from the
                # previous database while the albums are rebuilt.
                self.window.navigation_view.pop_to_tag('albums')

                try:
                    self.create_view()
                except Exception as exc:
                    log.exception('Could not refresh the albums view')
                    self.window.show_toast(
                        _('Could not refresh the library: {0}').format(
                            GLib.markup_escape_text(str(exc))), timeout=10)

        self.start_replaygain_analysis()
        return False

    def finish_view(self):
        """Create the view, and recover if it cannot be built."""
        try:
            self.create_view()
        except Exception as exc:
            log.exception('Could not build the albums view')
            self.on_scan_failed(exc)
        else:
            if self.scan_activity is not None:
                ActivityManager.get_default().finish(self.scan_activity)
            self.start_replaygain_analysis()

        return False

    def stop_replaygain_analysis(self):
        if self.rg_analysis is not None:
            self.rg_analysis.stop.set()
            self.rg_analysis = None

    def start_replaygain_analysis(self):
        """Measure the ReplayGain of the library, without writing files.

        This runs after the scan, in the background: the gain values are
        stored in the database and applied during playback.
        """
        if not bool(int(self.userconf.config['Player']['replaygain'])):
            return

        if self.rg_thread is not None and self.rg_thread.is_alive():
            # A previous scan is still stopping its analysis: retry soon
            GLib.timeout_add(500, self.retry_replaygain_analysis)
            return

        analysis = ReplayGainAnalysis()
        missing = analysis.missing_count()
        if missing == 0:
            return

        self.rg_analysis = analysis
        activities = ActivityManager.get_default()
        activity = activities.start(
            _('Analysing loudness'), detail='0 / %d' % missing,
            cancel_callback=analysis.stop.set)

        def progress(done, total):
            activities.update(activity, detail='%d / %d' % (done, total),
                              fraction=(done / total) if total else -1)

        def run():
            try:
                analysis.run(progress)
            finally:
                activities.finish(activity)
                self.rg_analysis = None
                self.rg_thread = None

        self.rg_thread = Thread(group=None, target=run, name='replaygain',
                                daemon=True)
        self.rg_thread.start()

    def on_replaygain_enabled(self):
        self.start_replaygain_analysis()

    def retry_replaygain_analysis(self):
        self.start_replaygain_analysis()
        return False

    def on_scan_failed(self, error):
        """Unfreeze the interface after a failed scan."""
        if self.scan_activity is not None:
            ActivityManager.get_default().finish(self.scan_activity)
        self.scanning = False
        self.set_sensitive(True)

        self.window.loading_progress.set_visible(False)
        self.window.loading_page.set_title(_('Unable to read your music '
                                             'folder'))
        self.window.loading_label.set_text(str(error))

        # If a previous library is still displayed, go back to it instead
        # of leaving the user on the loading page.
        if (getattr(self, 'aview', None) is not None and
                self.aview.albummodel.get_n_items() > 0):
            self.window.main_stack.set_visible_child_name('albums')

        if hasattr(self, 'choose_folder_action'):
            self.choose_folder_action.set_enabled(True)

        self.window.show_toast(
            _('Could not scan your music folder: {0}').format(
                GLib.markup_escape_text(str(error))), timeout=10)

        return False

    def create_view(self):
        # Call database
        musicdb = MusicDatabase(self.userconf.config['Explorer']['folder'])
        self.database = musicdb.load()

        self.albums_tree = []
        self.albums = {}

        # A folder is normally one album: group its tracks together even
        # when their artist tags differ (compilations, featurings). Two
        # different albums with the same title are kept apart because the
        # folder is part of this first grouping.
        folder_albums = {}
        for result in self.database:
            folder_albums.setdefault((dirname(result[8]), result[2]),
                                     []).append(result)

        groups = {}
        for (folder, album), rows in folder_albums.items():
            track_artists = {row[1] for row in rows}

            if len(track_artists) > 1:
                # Only a few folders are mixed. Read a handful of tags, then
                # fall back to the artist names common to every track.
                album_artist = read_album_artist(rows[:2])
                if not album_artist:
                    common = common_artist_tokens(rows)
                    album_artist = most_common_artist_token(rows, common)
                if not album_artist:
                    album_artist = _('Various Artists')
            else:
                album_artist = next(iter(track_artists))

            groups[(folder, album)] = {
                'rows': rows,
                'album_artist': album_artist,
                'tokens': {artist_key(token)
                           for row in rows
                           for token in artist_tokens(row[1])},
            }

        # Some albums are split over one folder per featured artist (e.g.
        # Human - Kelt has a folder for each guest). Such folders share a
        # credited artist; merge them, but do not merge two different
        # albums that merely share a title and have no common artist.
        by_title = {}
        for key in groups:
            by_title.setdefault(key[1], []).append(key)

        for album, keys in by_title.items():
            if len(keys) < 2:
                continue

            token_sets = [groups[key]['tokens'] for key in keys]
            common = set.intersection(*token_sets) if token_sets else set()
            common.discard('')
            if not common:
                continue

            rows = [row for key in keys for row in groups[key]['rows']]
            album_artist = most_common_artist_token(rows, common)
            if album_artist:
                for key in keys:
                    groups[key]['album_artist'] = album_artist

        grouped = {}
        cover_artists = {}

        for key, info in groups.items():
            album = key[1]
            album_artist = info['album_artist']

            if is_various_artists(album_artist):
                album_artist = _('Various Artists')

            mkey = (album_artist, album)
            grouped.setdefault(mkey, []).extend(info['rows'])

            cover_artist = album_artist
            if is_various_artists(album_artist):
                # Keep an existing cover even though the display artist is
                # "Various Artists": the usual cover is stored under one of
                # the track artists.
                counts = Counter(row[1] for row in info['rows'])
                cover_artist = counts.most_common(1)[0][0]

            cover_artists.setdefault(mkey, cover_artist)

        songs_tree = {}
        artists = []
        albums = []

        for (album_artist, album), rows in grouped.items():
            songs_tree.setdefault(album_artist, {})[album] = rows
            if album_artist not in artists:
                artists.append(album_artist)
            albums.append((album_artist, album,
                           cover_artists[(album_artist, album)]))

        self.songs_tree = songs_tree

        for album_artist, album, cover_artist in albums:
            # An album is as recent as the newest of its songs.
            added = max((row[10] or 0)
                        for row in grouped[(album_artist, album)])
            self.albums_tree.append({'album': album,
                                     'artist': album_artist,
                                     'cover_artist': cover_artist,
                                     'added': added})

        # Sort everything
        self.albums_tree.sort(key=lambda item: item['album'].lower())
        self.albums_tree.sort(key=lambda item: item['artist'].lower())

        # Send the music tree to all extensions
        self.extensions.load_event('OnSongsTreeCreated', self.songs_tree)

        # Launch explorer GUI
        self.aview.populate_albums(self.albums_tree, self.albums,
                                   self.songs_tree, self.search)
        self.search.generate_autocompletion(artists, albums, self.songs_tree,
                                            self.filter)
        self.filter.launch(self.albums_tree, self.songs_tree, self.aview)
        self.search.update_cleaningbar()

        # Show original GUI
        self.scanning = False
        self.set_sensitive(True)
        self.choose_folder_action.set_enabled(True)
        self.window.main_stack.set_visible_child_name('albums')

        return False

    def shuffle_song_asked(self):
        if len(self.database) > 1:
            index = randrange(len(self.database))
            song_inf = self.database[index]

            song = Song(filename=song_inf[8])
            self.extensions.load_event('OnPlayNewSong', song)
