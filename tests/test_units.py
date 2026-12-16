"""Tests for the parts of Bluemindo that do not need a display.

They run against an installed tree: PYTHONPATH must point to its
share/bluemindo directory, and BLUEMINDO_GRESOURCE to the built
bluemindo.gresource file (needed by the modules that use templates).
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

GRESOURCE = os.environ.get('BLUEMINDO_GRESOURCE')


def run_python(code, env=None):
    """Run a snippet in its own process, so that the singletons are fresh."""
    environ = os.environ.copy()
    if env is not None:
        environ.update(env)
    return subprocess.run([sys.executable, '-c', code],
                          capture_output=True, text=True, env=environ)


def base_env(tmp):
    return {'HOME': tmp,
            'XDG_CONFIG_HOME': os.path.join(tmp, 'config'),
            'XDG_DATA_HOME': os.path.join(tmp, 'data')}


class ConfigMigrationTest(unittest.TestCase):
    def test_old_dark_theme_is_migrated(self):
        with tempfile.TemporaryDirectory() as tmp:
            confdir = os.path.join(tmp, 'config', 'bluemindo')
            os.makedirs(confdir)
            conffile = os.path.join(confdir, 'bluemindo.cfg')
            with open(conffile, 'w', encoding='utf-8') as file_:
                file_.write('[Window]\ndark_theme = 0\n')

            result = run_python(
                'from bluemindo.common.config import ConfigLoader\n'
                'print(ConfigLoader().config["Window"]["theme"])',
                base_env(tmp))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), 'light')

            with open(conffile, encoding='utf-8') as file_:
                content = file_.read()
            self.assertIn('theme = light', content)
            self.assertNotIn('dark_theme', content)


class PlaylistVisibilityConfigTest(unittest.TestCase):
    def test_default_and_saved_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = ('from bluemindo.common.config import ConfigLoader\n'
                    'print(ConfigLoader().config["Window"]['
                    '"playlist_visible"])')
            env = base_env(tmp)

            result = run_python(code, env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), '1')

            # The stored value is read back on the next launch
            confdir = os.path.join(tmp, 'config', 'bluemindo')
            conffile = os.path.join(confdir, 'bluemindo.cfg')
            with open(conffile, encoding='utf-8') as file_:
                content = file_.read()
            self.assertIn('playlist_visible = 1', content)
            with open(conffile, 'w', encoding='utf-8') as file_:
                file_.write(content.replace('playlist_visible = 1',
                                            'playlist_visible = 0'))

            result = run_python(code, env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), '0')


class LibraryAddedTest(unittest.TestCase):
    def test_old_database_is_migrated_from_file_dates(self):
        with tempfile.TemporaryDirectory() as tmp:
            music = os.path.join(tmp, 'music')
            os.makedirs(music)
            song = os.path.join(music, 'a.flac')
            with open(song, 'wb'):
                pass
            os.utime(song, (1700000000, 1700000000))

            code = r'''
import os
import sqlite3

datadir = os.path.join(os.environ['XDG_DATA_HOME'], 'bluemindo')
os.makedirs(datadir, exist_ok=True)
song = os.environ['TEST_SONG']
cx = sqlite3.connect(os.path.join(datadir, 'dolphin.db'))
cx.execute('create table songs (title text, artist text, album text, '
           'comment text, genre text, year text, track integer, '
           'length integer, filename text unique, discnumber integer)')
cx.execute('insert into songs (title, artist, album, comment, genre, year, '
           'track, length, filename, discnumber) values '
           '(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
           ('A', 'Band', 'Album', '', '', '', 1, 10, song, 1))
cx.commit()
cx.close()

from bluemindo.common.sqlite import SQLite
sql = SQLite()
row = sql.execute('select filename, added from songs').fetchone()
print(row[0] == song, row[1])
sql.close()

# A second connection must not try to migrate again
SQLite().close()
print('ok')
'''
            env = base_env(tmp)
            env['TEST_SONG'] = song
            result = run_python(code, env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.split(), ['True', '1700000000',
                                                     'ok'])

    @unittest.skipUnless(GRESOURCE, 'needs the built GResource')
    def test_scans_keep_addition_dates(self):
        with tempfile.TemporaryDirectory() as tmp:
            music = os.path.join(tmp, 'music')
            os.makedirs(music)
            for name in ('a.flac', 'b.flac'):
                with open(os.path.join(music, name), 'wb'):
                    pass

            code = r'''
import os
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gio

Gio.Resource.load(os.environ['BLUEMINDO_GRESOURCE'])._register()

from bluemindo.common.sqlite import SQLite
from bluemindo.modules.explorer.musicdb import MusicDatabase

# Only the file paths matter in this test: skip the tag reader.
def fake_tags(db, song_files, progress=None, total=None):
    rows = []
    for filename in song_files:
        rows.append((os.path.basename(filename), 'Band', 'Album', '', 'Rock',
                     '2020', 1, 10, filename, 1))
    filenames = [row[8] for row in rows]
    return [rows, [filenames, ['Band'] * len(rows),
                   ['Album'] * len(rows), len(rows), len(rows)]]

MusicDatabase.process_songs_tags = fake_tags

music = os.environ['TEST_MUSIC']
db = MusicDatabase(music)
db.update_db()

sql = SQLite()
print(sql.execute('select count(*) from songs').fetchone()[0])
old = {row[0]: row[1] for row in sql.execute(
    'select filename, added from songs').fetchall()}
print(old[os.path.join(music, 'a.flac')] > 0)
sql.execute('update songs set added=100')

# A new file gets a recent date and the old ones keep theirs.
added = os.path.join(music, 'c.flac')
open(added, 'wb').close()
db.update_db()
rows = {row[0]: row[1] for row in sql.execute(
    'select filename, added from songs').fetchall()}
print(rows[os.path.join(music, 'a.flac')],
      rows[os.path.join(music, 'b.flac')], rows[added] > 100)
sql.close()

# A complete rescan must keep every date as well.
db.scan()
sql = SQLite()
rows = {row[0]: row[1] for row in sql.execute(
    'select filename, added from songs').fetchall()}
print(rows[os.path.join(music, 'a.flac')],
      rows[os.path.join(music, 'b.flac')], rows[added] > 100)
sql.close()
'''
            env = base_env(tmp)
            env['TEST_MUSIC'] = music
            env['BLUEMINDO_GRESOURCE'] = GRESOURCE
            result = run_python(code, env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(), [
                '2', 'True', '100 100 True', '100 100 True'])


class RecentSortTest(unittest.TestCase):
    @unittest.skipUnless(GRESOURCE, 'needs the built GResource')
    def test_sorting_by_recent_scrolls_to_top(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = r'''
import os
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gio, GLib

Gio.Resource.load(os.environ['BLUEMINDO_GRESOURCE'])._register()

from types import SimpleNamespace

from bluemindo.modules.explorer.albumsview import AlbumsView

class Sorter:
    def changed(self, change):
        pass

class SortedModel:
    def get_n_items(self):
        return 2

class AlbumView:
    def __init__(self):
        self.position = None

    def scroll_to(self, position, flags, scroll):
        self.position = position

def run_idle():
    loop = GLib.MainLoop()
    GLib.timeout_add(50, loop.quit)
    loop.run()

view = AlbumsView.__new__(AlbumsView)
view.sort_key = 'artist'
view.albumsorter = Sorter()
view.sorted_model = SortedModel()
view.albumview = AlbumView()

view.set_sort_key('added')
run_idle()
print(view.sort_key, view.albumview.position)

view.albumview.position = 99
view.set_sort_key('artist')
run_idle()
print(view.sort_key, view.albumview.position)

view.sort_key = 'added'
newer = SimpleNamespace(name='New', artist='Band', added=300)
older = SimpleNamespace(name='Old', artist='Band', added=100)
print(AlbumsView.compare_albums(view, newer, older) < 0)
print(AlbumsView.compare_albums(view, older, newer) > 0)
'''
            env = base_env(tmp)
            env['BLUEMINDO_GRESOURCE'] = GRESOURCE
            result = run_python(code, env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(),
                             ['added 0', 'artist 99', 'True', 'True'])


class CompletionOrderTest(unittest.TestCase):
    @unittest.skipUnless(GRESOURCE, 'needs the built GResource')
    def test_best_match_is_last(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = base_env(tmp)
            env['BLUEMINDO_GRESOURCE'] = GRESOURCE
            code = r'''
import os
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gio, Gtk

Gio.Resource.load(os.environ['BLUEMINDO_GRESOURCE'])._register()

from bluemindo.common.functions import Functions
from bluemindo.modules.explorer.search import (
    Search, CompletionEntry, CompletionItem)

search = Search.__new__(Search)
search.functions = Functions()
search.completion_index = [
    CompletionEntry(kind=1, name='Alpha', key='alpha', count=1),
    CompletionEntry(kind=1, name='X alpha', key='x alpha', count=1),
    CompletionEntry(kind=1, name='Xalpha', key='xalpha', count=1),
]
search.completion_model = Gio.ListStore(item_type=CompletionItem)
search.completion_selection = Gtk.SingleSelection(
    model=search.completion_model)

search.refresh_completion('a')
names = [search.completion_model.get_item(i).name
         for i in range(search.completion_model.get_n_items())]
assert names == ['Xalpha', 'X alpha', 'Alpha'], names
assert search.completion_selection.get_selected() == 2
print('ok')
'''
            result = run_python(code, env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('ok', result.stdout)


class CompletionMatchedTest(unittest.TestCase):
    @unittest.skipUnless(GRESOURCE, 'needs the built GResource')
    def test_artist_album_and_song_targets(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = base_env(tmp)
            env['BLUEMINDO_GRESOURCE'] = GRESOURCE
            code = r'''
import os
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gio, Gtk

Gio.Resource.load(os.environ['BLUEMINDO_GRESOURCE'])._register()

from types import SimpleNamespace
import bluemindo.modules.explorer.search as search_module
import bluemindo.modules.explorer.albumsview as albums_module
from bluemindo.modules.explorer.search import Search, CompletionItem
from bluemindo.modules.explorer.albumsview import AlbumsView

events = []

class FakeSong:
    kind = 'song'
    def __init__(self, filename):
        self.filename = filename

class FakeAlbum:
    kind = 'album'
    def __init__(self, artist, name, tree):
        self.artist = artist
        self.name = name

search_module.Song = FakeSong
search_module.Album = FakeAlbum
search_module.exists = lambda path: path.startswith('/music/')

class View:
    matched = False
    def refilter(self):
        pass
    def play(self, item):
        events.append(('play', item.filename))
    def queue(self, item):
        events.append(('queue', item.filename))
    def on_album_matched(self, album):
        events.append(('album', album.name, album.artist))

search = Search.__new__(Search)
search.completion = SimpleNamespace(popdown=lambda: None)
search.aview = View()
search.extensions = SimpleNamespace(load_event=lambda name: None)
search.searchentry = SimpleNamespace(set_text=lambda text: None)
search.songs_tree = {}
search.show_artist_page = lambda name: events.append(('artist', name))

search.matched(CompletionItem('Artist A', '', '', '', None,
                              'blm.!ARTIST!'))
search.matched(CompletionItem('Album A', '', '', '', None,
                              'Album Artist', 'Album Artist'))
search.matched(CompletionItem('Song A', '', '', '', None,
                              '/music/song.flac'))

assert events == [('artist', 'Artist A'),
                  ('album', 'Album A', 'Album Artist'),
                  ('play', '/music/song.flac')], events

# An album matched from the search opens above the search entry.
opened = []

class FakePopover:
    def __init__(self, view, album):
        self.album = album
        self.position = None
        opened.append(self)
    def set_position(self, position):
        self.position = position
    def set_parent(self, widget):
        self.widget = widget
    def connect(self, signal, callback):
        pass
    def popup(self):
        pass

albums_module.AlbumPopover = FakePopover
view = AlbumsView.__new__(AlbumsView)
view.window = SimpleNamespace(
    search_entry=SimpleNamespace(get_root=lambda: object()))
view.albummodel = [SimpleNamespace(artist='Album Artist', name='Album A')]
view.on_album_matched(SimpleNamespace(artist='Album Artist', name='Album A'))

assert len(opened) == 1
assert opened[0].position == Gtk.PositionType.TOP
assert opened[0].widget is view.window.search_entry
print('ok')
'''
            result = run_python(code, env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('ok', result.stdout)


class CurrentSongTest(unittest.TestCase):
    def test_json_and_legacy_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            datadir = os.path.join(tmp, 'data', 'bluemindo')
            os.makedirs(datadir)
            filename = os.path.join(datadir, 'current-playing')
            code = ('from bluemindo.main import read_current_song\n'
                    'print(read_current_song(%r))' % filename)
            env = base_env(tmp)

            with open(filename, 'w', encoding='utf-8') as file_:
                json.dump({'title': 'A - B', 'artist': 'C', 'album': 'D'},
                          file_)
            result = run_python(code, env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("'title': 'A - B'", result.stdout)
            self.assertIn("'album': 'D'", result.stdout)

            with open(filename, 'w', encoding='utf-8') as file_:
                file_.write('Old Title - Old Artist (from: Old Album)')
            result = run_python(code, env)
            self.assertIn("'album': 'Old Album'", result.stdout)

            with open(filename, 'w', encoding='utf-8') as file_:
                file_.write('garbage')
            result = run_python(code, env)
            self.assertIn('None', result.stdout)


class PlaylistTest(unittest.TestCase):
    def test_names_and_atomic_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = base_env(tmp)
            env['BLUEMINDO_GRESOURCE'] = GRESOURCE or ''
            code = r'''
import os
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gio

resource = os.environ.get('BLUEMINDO_GRESOURCE')
if resource:
    Gio.Resource.load(resource)._register()

from types import SimpleNamespace
from bluemindo.modules.playlist.playlists import Playlists

playlists = Playlists()
assert playlists.create_new_playlist('Mix ete')
assert playlists.create_new_playlist('../evil') is False
assert playlists.create_new_playlist('.hidden') is False

playlists.write_playlist('Mix ete',
                         [SimpleNamespace(filename='/music/a.flac')])
assert playlists.load_playlist('Mix ete') == ['/music/a.flac']
assert not [f for f in os.listdir(playlists.datadir) if f.endswith('.tmp')]

playlists.delete_playlist('Mix ete')
assert playlists.get_playlists() == []
print('ok')
'''
            result = run_python(code, env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('ok', result.stdout)


class PlaylistImportTest(unittest.TestCase):
    def test_import_checks_files_and_uses_user_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = base_env(tmp)
            env['BLUEMINDO_GRESOURCE'] = GRESOURCE or ''
            code = r'''
import os
from pathlib import Path
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gio

resource = os.environ.get('BLUEMINDO_GRESOURCE')
if resource:
    Gio.Resource.load(resource)._register()

from bluemindo.modules.playlist.playlists import Playlists

root = os.environ['HOME']
music = os.path.join(root, 'music')
os.makedirs(music)
songs = [os.path.join(music, 'a.flac'),
         os.path.join(music, 'b file.flac'),
         os.path.join(music, 'c song.flac')]
for song in songs:
    open(song, 'w').close()

source = os.path.join(music, 'Soir\u00e9e.m3u8')
with open(source, 'w', encoding='utf-8') as file_:
    file_.write('\ufeff#EXTM3U\n#EXTINF:1,A\n')
    file_.write(songs[0] + '\n')
    file_.write('# a comment\n\n')
    file_.write('b file.flac\n')  # relative to the playlist folder
    file_.write(Path(songs[2]).as_uri() + '\n')

playlists = Playlists()
name, found, missing, already = playlists.import_playlist(source)
assert name == 'Soir\u00e9e', name
assert already is False
assert found == songs, found
assert missing == [], missing

# The imported playlist lives in the user data directory
stored = os.path.join(playlists.datadir, 'Soir\u00e9e.m3u8')
assert os.path.isfile(stored), stored
assert playlists.load_playlist('Soir\u00e9e') == songs
assert os.path.join(os.environ['XDG_DATA_HOME'], 'bluemindo') in stored
assert not [f for f in os.listdir(playlists.datadir) if f.endswith('.tmp')]

# The same file is recognized as already imported: no duplicate is
# created and the existing playlist is left untouched.
name, found, missing, already = playlists.import_playlist(source)
assert name == 'Soir\u00e9e', name
assert already is True
assert sorted(playlists.get_playlists()) == ['Soir\u00e9e']
assert not os.path.exists(os.path.join(playlists.datadir,
                                       'Soir\u00e9e (2).m3u8'))

# A different playlist with the same file name gets a suffix.
other = os.path.join(root, 'other')
os.makedirs(other)
other_source = os.path.join(other, 'Soir\u00e9e.m3u8')
with open(other_source, 'w', encoding='utf-8') as file_:
    file_.write(songs[1] + '\n')

name, found, missing, already = playlists.import_playlist(other_source)
assert name == 'Soir\u00e9e (2)', name
assert already is False
assert playlists.load_playlist('Soir\u00e9e (2)') == [songs[1]]

# Importing this second playlist again is also prevented.
name, found, missing, already = playlists.import_playlist(other_source)
assert name == 'Soir\u00e9e (2)', name
assert already is True
assert sorted(playlists.get_playlists()) == ['Soir\u00e9e',
                                              'Soir\u00e9e (2)']

# A missing file prevents the import: nothing is written
bad = os.path.join(music, 'Bad.m3u8')
missing_song = os.path.join(music, 'missing.flac')
with open(bad, 'w', encoding='utf-8') as file_:
    file_.write(songs[0] + '\n' + missing_song + '\n')

name, found, missing, already = playlists.import_playlist(bad)
assert name is None and already is False
assert missing == [missing_song], missing
assert not os.path.exists(os.path.join(playlists.datadir, 'Bad.m3u8'))

# An empty playlist is not imported either
empty = os.path.join(music, 'Empty.m3u8')
with open(empty, 'w', encoding='utf-8') as file_:
    file_.write('#EXTM3U\n#EXTINF:1,A\n')

name, found, missing, already = playlists.import_playlist(empty)
assert name is None and already is False
assert found == [] and missing == []
assert not os.path.exists(os.path.join(playlists.datadir, 'Empty.m3u8'))
print('ok')
'''
            result = run_python(code, env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('ok', result.stdout)


class CoverArtTest(unittest.TestCase):
    def test_normalization(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = (
                'from bluemindo.common.coverart import cover_key\n'
                'print(cover_key("AC/DC"))\n'
                'print(cover_key("Jane Birkin et Serge Gainsbourg"))\n'
                'print(cover_key("Зара"))\n')
            result = run_python(code, base_env(tmp))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(),
                             ['ac dc', 'jane birkin serge gainsbourg', 'зара'])


class ListeningHistoryTest(unittest.TestCase):
    def test_record_and_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = r'''
from calendar import timegm
from types import SimpleNamespace
from bluemindo.common.history import ListeningHistory

def song(title, artist, album, genre, length):
    return SimpleNamespace(filename='/music/%s.flac' % title, title=title,
                           artist=artist, album=album, genre=genre,
                           year='1999', length=length)

def at(year, month, day=1):
    return timegm((year, month, day, 12, 0, 0))

history = ListeningHistory()
print(history.years())

a = song('A', 'Band', 'First', 'Rock', 200)
b = song('B', 'Band', 'First', 'Rock', 180)
c = song('C', 'Singer', 'Solo', '', 40)
plays = [(a, at(2026, 1), 200), (a, at(2026, 3), 120), (b, at(2026, 3), 10),
         (c, at(2026, 3), 20), (c, at(2026, 12, 31), 25),
         (b, at(2025, 6), 180)]
for item, played_at, listened in plays:
    row = history.start(item, played_at)
    history.update(row, listened)
# A song skipped in 2024 only: not a year with plays
history.update(history.start(a, at(2024, 5)), 5)

print(history.years())
summary = history.summary(2026)
for key in ('plays', 'seconds', 'songs', 'artists', 'albums'):
    print(key, summary[key])
print(summary['top_artists'])
print(summary['top_albums'])
print(summary['top_songs'])
print(summary['top_genres'])
print(summary['months'])
print(history.summary(2023)['plays'], history.summary(2023)['top_songs'])
'''
            env = base_env(tmp)
            env['TZ'] = 'UTC'
            result = run_python(code, env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(), [
                '[]',
                '[2026, 2025]',
                # B heard 10 s only: listening time, but not a play
                'plays 4', 'seconds 375.0', 'songs 2', 'artists 2',
                'albums 2',
                "[('Band', 2, 330.0), ('Singer', 2, 45.0)]",
                "[('First', 'Band', 2, 330.0), ('Solo', 'Singer', 2, 45.0)]",
                "[('A', 'Band', 2, 320.0), ('C', 'Singer', 2, 45.0)]",
                "[('Rock', 2, 330.0)]",
                '[200.0, 0.0, 150.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, '
                '0.0, 25.0]',
                '0 []'])


class DeezerTest(unittest.TestCase):
    def test_artist_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = (
                'from bluemindo.common.deezer import (\n'
                '    deezer_key, artist_alias)\n'
                'print(deezer_key("Brigitte Fontaine & Areski"))\n'
                'print(deezer_key("AC/DC"))\n'
                'print(deezer_key("100% Brigitte Fontaine"))\n'
                'print(deezer_key("Jane Birkin et Serge Gainsbourg"))\n'
                'print(deezer_key("Зара"))\n'
                'print(artist_alias("saez", "damien saez"))\n'
                'print(artist_alias("saez", "damien sargue"))\n')
            result = run_python(code, base_env(tmp))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(),
                             ['brigitte fontaine areski', 'ac dc',
                              '100 brigitte fontaine',
                              'jane birkin serge gainsbourg', 'зара',
                              'True', 'False'])


class LyricsTest(unittest.TestCase):
    def run_lyrics(self, code, tmp):
        result = run_python(code, base_env(tmp))
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    def test_missing_artist_does_not_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = (
                'from bluemindo.modules.player.lyrics import LyricsDownloader\n'
                'print(LyricsDownloader().get_lyrics("Title", "", '
                'no_download=True))\n'
                'print(LyricsDownloader().get_lyrics("", "Artist", '
                'no_download=True))\n')
            self.assertEqual(self.run_lyrics(code, tmp), ['None', 'None'])

    def test_helpers(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = r'''
from bluemindo.modules.player.lyrics import (
    lyrics_key, synced_to_plain, record_lyrics)
print(lyrics_key("Mélodie d'Amour!"))
print(repr(synced_to_plain("[00:01.20] Hello\n[00:03.50]\n[01:02.003]World")))
print(record_lyrics({"instrumental": True, "plainLyrics": None}))
print(record_lyrics({"plainLyrics": " Plain ", "syncedLyrics": "[00:01.00]x"}))
print(record_lyrics({"plainLyrics": None, "syncedLyrics": "[00:01.00] Synced"}))
print(record_lyrics(None))
'''
            self.assertEqual(self.run_lyrics(code, tmp),
                             ['melodie d amour', "'Hello\\n\\nWorld'",
                              'None', 'Plain', 'Synced', 'None'])

    # A fake LRCLIB: urlopen is replaced, the requests are printed
    FAKE_LRCLIB = r'''
import io, json
from urllib.error import HTTPError
from urllib.parse import urlsplit, parse_qs
import bluemindo.modules.player.lyrics as lyrics

ANSWERS = {}

def fake_urlopen(request, timeout=None):
    url = urlsplit(request.full_url)
    endpoint = url.path.rsplit('/', 1)[-1]
    query = {key: value[0] for key, value in parse_qs(url.query).items()}
    print('REQUEST', endpoint, json.dumps(query, sort_keys=True),
          request.get_header('User-agent').startswith('Bluemindo/'))
    answer = ANSWERS.get(endpoint)
    if answer is None:
        raise HTTPError(request.full_url, 404, 'Not Found', {}, None)
    if isinstance(answer, Exception):
        raise answer
    return io.BytesIO(json.dumps(answer).encode('utf-8'))

lyrics.urlopen = fake_urlopen
'''

    def test_get_with_full_signature(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = self.FAKE_LRCLIB + r'''
ANSWERS['get'] = {'trackName': 'Song', 'artistName': 'Band',
                  'plainLyrics': 'La la la', 'syncedLyrics': None}
downloader = lyrics.LyricsDownloader()
print(downloader.get_lyrics('Song', 'Band', album='Album', duration=201.6))
# The lyrics are kept on disk: no new request
ANSWERS.clear()
print(downloader.get_lyrics('Song', 'Band', no_download=True))
print(downloader.get_lyrics('Song', 'Band'))
'''
            self.assertEqual(self.run_lyrics(code, tmp), [
                'REQUEST get {"album_name": "Album", "artist_name": "Band", '
                '"duration": "202", "track_name": "Song"} True',
                # Plain lyrics only: the search may have synced ones
                'REQUEST search {"artist_name": "Band", "track_name": "Song"}'
                ' True',
                'La la la', 'La la la', 'La la la'])

    def test_search_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = self.FAKE_LRCLIB + r'''
ANSWERS['search'] = [
    {'trackName': 'Other song', 'artistName': 'Band', 'duration': 200,
     'plainLyrics': 'Wrong title'},
    {'trackName': 'Song', 'artistName': 'Band', 'duration': 320,
     'plainLyrics': 'Live version'},
    {'trackName': 'Song', 'artistName': 'Band', 'duration': 200,
     'instrumental': True, 'plainLyrics': None},
    {'trackName': 'SONG', 'artistName': 'Bänd', 'duration': 201,
     'plainLyrics': None, 'syncedLyrics': '[00:01.00]Studio version'},
]
print(lyrics.LyricsDownloader().get_lyrics('Song', 'Band', duration=200))
'''
            self.assertEqual(self.run_lyrics(code, tmp), [
                'REQUEST get {"artist_name": "Band", "duration": "200", '
                '"track_name": "Song"} True',
                'REQUEST search {"artist_name": "Band", "track_name": "Song"}'
                ' True',
                'Studio version'])

    def test_not_found_and_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = self.FAKE_LRCLIB + r'''
import os
downloader = lyrics.LyricsDownloader()
ANSWERS['search'] = []
print(downloader.get_lyrics('Song', 'Band', duration=7200))
ANSWERS['get'] = OSError('offline')
ANSWERS['search'] = OSError('offline')
print(downloader.get_lyrics('Song', 'Band'))
# Nothing was saved: the song is looked up again next time
print(os.listdir(os.path.join(downloader.config.datadir, 'modules',
                              'lyrics')))
'''
            out = self.run_lyrics(code, tmp)
            requests = [line for line in out if line.startswith('REQUEST')]
            self.assertEqual(len(requests), 4)
            # A duration out of the range of LRCLIB is not sent
            self.assertNotIn('duration', requests[0])
            self.assertEqual([line for line in out
                              if not line.startswith('REQUEST')],
                             ['None', 'None', '[]'])


class SyncedLyricsTest(unittest.TestCase):
    def run_lyrics(self, code, tmp):
        result = run_python(code, base_env(tmp))
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    def test_parse_and_line_at(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = r'''
from bluemindo.modules.player.lyrics import (
    parse_synced, synced_line_at, record_synced)
lrc = """[ar:Band]
[ti:Song]
[00:12.50]Second
[00:01.2]First [00:30.00]Chorus
[00:20.00][00:40.000]Chorus
[00:25.00]
"""
lines = parse_synced(lrc)
print(lines)
print([synced_line_at(lines, t) for t in (0, 1.2, 12.49, 12.5, 99)])
print(parse_synced("[offset:+500]\n[00:01.00]A\n[00:00.20]B"))
print(parse_synced("Not synced at all"))
print(record_synced({"syncedLyrics": "[00:01.00]x"}))
print(record_synced({"syncedLyrics": "plain text"}))
print(record_synced({"instrumental": True, "syncedLyrics": "[00:01.00]x"}))
'''
            self.assertEqual(self.run_lyrics(code, tmp), [
                "[(1.2, 'First [00:30.00]Chorus'), (12.5, 'Second'), "
                "(20.0, 'Chorus'), (25.0, ''), (40.0, 'Chorus')]",
                '[-1, 0, 0, 1, 4]',
                "[(0.0, 'B'), (0.5, 'A')]",
                '[]', '[00:01.00]x', 'None', 'None'])

    def test_download_keeps_synced_lyrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = LyricsTest.FAKE_LRCLIB + r'''
import os, time
downloader = lyrics.LyricsDownloader()
def files(title):
    return [os.path.exists(path)
            for path in downloader.lyrics_files(title, 'Band')]

ANSWERS['get'] = {'trackName': 'Song', 'artistName': 'Band',
                  'plainLyrics': 'One\nTwo',
                  'syncedLyrics': '[00:01.00]One\n[00:02.50]Two'}
print(downloader.get_synced_lyrics('Song', 'Band'))
print(repr(downloader.get_lyrics('Song', 'Band')))
print(downloader.get_synced_lyrics('Song', 'Band'))
print('CHECK')
print(downloader.get_lyrics('Song', 'Band'))

# Plain lyrics only: looked up again only a day later
ANSWERS['get'] = {'trackName': 'Other', 'artistName': 'Band',
                  'plainLyrics': 'Plain', 'syncedLyrics': None}
print(downloader.get_lyrics('Other', 'Band', duration=100))
print(downloader.get_synced_lyrics('Other', 'Band'), files('Other'))
print('CHECK')
print(downloader.get_lyrics('Other', 'Band', duration=100))
nosync = downloader.lyrics_files('Other', 'Band')[2]
day_ago = time.time() - 25 * 3600
os.utime(nosync, (day_ago, day_ago))
ANSWERS['get'] = {'trackName': 'Other', 'artistName': 'Band',
                  'plainLyrics': 'Plain', 'syncedLyrics': '[00:04.00]Plain'}
print('CHECK')
print(downloader.get_lyrics('Other', 'Band', duration=100))
print(downloader.get_synced_lyrics('Other', 'Band'), files('Other'))

# Lyrics saved by an earlier version (no .lrc file, or an empty one): the
# search finds the synced lyrics that the exact match does not have
for title, empty_lrc in (('Old', False), ('Older', True)):
    lyrics_file, synced_file, _nosync = downloader.lyrics_files(title, 'Band')
    with open(lyrics_file, 'w', encoding='utf-8') as file_:
        file_.write('Old plain')
    if empty_lrc:
        open(synced_file, 'w').close()
    print(downloader.get_lyrics(title, 'Band', no_download=True))
ANSWERS['get'] = OSError('offline')
ANSWERS['search'] = OSError('offline')
print(downloader.get_lyrics('Old', 'Band'), files('Old'))
ANSWERS['get'] = {'trackName': 'Old', 'artistName': 'Band', 'duration': 200,
                  'plainLyrics': 'New plain', 'syncedLyrics': None}
ANSWERS['search'] = [
    {'trackName': 'Old', 'artistName': 'Band', 'duration': 260,
     'plainLyrics': 'Live', 'syncedLyrics': '[00:01.00]Live'},
    {'trackName': 'Old', 'artistName': 'Band', 'duration': 201,
     'plainLyrics': 'New plain', 'syncedLyrics': '[00:03.00]New plain'}]
print(downloader.get_lyrics('Old', 'Band', duration=200))
print(downloader.get_synced_lyrics('Old', 'Band'), files('Old'))
ANSWERS['get']['trackName'] = 'Older'
for record in ANSWERS['search']:
    record['trackName'] = 'Older'
ANSWERS['search'].pop()
print(downloader.get_lyrics('Older', 'Band', duration=200))
print(downloader.get_synced_lyrics('Older', 'Band'), files('Older'))
'''
            lines = self.run_lyrics(code, tmp)
            out = [line for line in lines if not line.startswith('REQUEST')]
            self.assertEqual(out, [
                'None', "'One\\nTwo'", "[(1.0, 'One'), (2.5, 'Two')]",
                'CHECK', 'One', 'Two',
                'Plain', 'None [True, False, True]',
                'CHECK', 'Plain',
                'CHECK', 'Plain',
                "[(4.0, 'Plain')] [True, True, False]",
                'Old plain', 'Old plain',
                'Old plain [True, False, False]',
                'New plain', "[(3.0, 'New plain')] [True, True, False]",
                # Only a live version is synced: the plain lyrics are kept
                'New plain', 'None [True, False, True]'])
            # Right after a CHECK: an answer from the cache, or a request
            after_checks = [lines[index + 1] for index, line
                            in enumerate(lines) if line == 'CHECK']
            self.assertEqual([line.split(' ')[0] for line in after_checks],
                             ['One', 'Plain', 'REQUEST'])


class ReplayGainTest(unittest.TestCase):
    def test_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = r'''
from bluemindo.media.replaygain import parse_gain, ReplayGain
print(parse_gain('-7.50 dB'))
print(parse_gain('0.25'))
print(round(ReplayGain.peak_limited(10.0, 0.5), 2))
gain, peak = ReplayGain.album_values([(-10.0, 0.5, 100.0),
                                      (-10.0, 0.5, 100.0)])
print(round(gain, 1), peak)
'''
            result = run_python(code, base_env(tmp))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.split(),
                             ['-7.5', '0.25', '6.02', '-10.0', '0.5'])

if __name__ == '__main__':
    unittest.main()

class ActivityManagerTest(unittest.TestCase):
    def test_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = r'''
import gi
gi.require_version('GLib', '2.0')
from gi.repository import GLib
from bluemindo.common.activities import ActivityManager

manager = ActivityManager.get_default()
a = manager.start('Task A', 'detail')
print(len(manager.activities))
manager.update(a, detail='50 %', fraction=0.5)
loop = GLib.MainLoop(); GLib.timeout_add(100, loop.quit); loop.run()
print(a.props.detail, a.props.fraction)
manager.finish(a)
loop = GLib.MainLoop(); GLib.timeout_add(100, loop.quit); loop.run()
print(len(manager.activities))
'''
            result = run_python(code, base_env(tmp))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('1', result.stdout.split())
            self.assertIn('50 %', result.stdout)
            self.assertTrue(result.stdout.strip().endswith('0'))
