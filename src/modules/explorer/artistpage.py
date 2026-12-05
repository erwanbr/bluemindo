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

from gettext import gettext as _, ngettext
from os.path import join
from threading import Thread

from gi.repository import Adw, GLib, Gtk, Pango

from bluemindo.common.config import ConfigLoader
from bluemindo.common.functions import Functions
from bluemindo.common.sqlite import SQLite
from bluemindo.common.deezer import Deezer
from bluemindo.modules.explorer.musicdb import MusicDatabase
from bluemindo.models.album import Album
from bluemindo.models.song import Song
from bluemindo.widgets import CoverPicture, cover_from_template


@Gtk.Template(resource_path='/fr/erwanbriand/Bluemindo/modules/explorer/'
                            'artistpage.ui')
class ArtistPage(Adw.NavigationPage):
    """Page of an artist: popular songs, albums and similar artists."""

    __gtype_name__ = 'BluemindoArtistPage'

    picture = Gtk.Template.Child()
    close_button = Gtk.Template.Child()
    name_label = Gtk.Template.Child()
    genres_label = Gtk.Template.Child()
    decades_label = Gtk.Template.Child()
    play_button = Gtk.Template.Child()
    popular_section = Gtk.Template.Child()
    popular_grid = Gtk.Template.Child()
    albums_title = Gtk.Template.Child()
    albums_box = Gtk.Template.Child()
    similar_section = Gtk.Template.Child()
    similar_box = Gtk.Template.Child()

    def __init__(self, search, artist_name):
        super().__init__(title=artist_name, tag='artist:' + artist_name)

        self.search = search
        self.aview = search.aview
        self.artist_name = artist_name

        self.functions = Functions()
        self.userconf = ConfigLoader()

        # The header picture comes from the template as a Gtk.Picture:
        # swap it for the widget that draws rounded corners.
        self.picture = cover_from_template(self.picture, Gtk.ContentFit.COVER)
        self.picture.set_label(artist_name)

        songs_tree = self.aview.songs_tree

        # Get the Album objects for every discs of this artist
        art_genre = []
        art_years = []

        self.albums = {}
        for alb in songs_tree[artist_name]:
            albobj = Album(artist_name, alb, songs_tree)
            self.albums.setdefault(albobj.year, []).append(albobj)

            if albobj.genre and albobj.genre not in art_genre:
                art_genre.append(albobj.genre)
            if albobj.year and albobj.year not in art_years:
                art_years.append(albobj.year)

        # Header
        pic = join(self.userconf.datadir, 'modules', 'explorer', 'artists',
                   self.functions.get_hash(artist_name, 'picture'))
        self.picture.set_paintable(search.get_picture(pic, 140))
        self.name_label.set_text(artist_name)
        self.genres_label.set_text(', '.join(art_genre))

        decades = []
        for year in sorted(art_years):
            decade = str(year[:3]) + '0\'s'
            if decade not in decades:
                decades.append(decade)
        self.decades_label.set_text(', '.join(decades))

        self.play_button.connect('clicked', self.on_play_albums)
        self.close_button.connect('clicked', self.on_close_clicked)

        self.populate_popular_songs()
        self.populate_albums()

        Thread(group=None, target=self.get_similar_artists, name='similar',
               daemon=True).start()

    def on_close_clicked(self, button):
        # Close the artist pages and go back to the albums
        self.search.close_artist_page()

    def on_play_albums(self, button):
        for year in sorted(self.albums):
            for album in self.albums[year]:
                self.aview.queue(album)

    def populate_popular_songs(self):
        sql = SQLite()
        cur_nb = sql.execute('select filename from stats_songs where ' +
                             'artist=:fname order by tracks desc limit 10',
                             {'fname': self.artist_name})
        songs = cur_nb.fetchall()
        sql.close()

        songs = [Song(filename=sng[0]) for sng in songs]
        songs = [song for song in songs if hasattr(song, 'title')]
        if len(songs) == 0:
            return

        for song in songs:
            child = Gtk.FlowBoxChild(child=self.create_song_row(song),
                                     focusable=False)
            self.popular_grid.append(child)

        self.popular_section.set_visible(True)

    def create_song_row(self, song):
        row = Gtk.Box()

        play_btn = Gtk.Button(hexpand=True, tooltip_text=_('Play this song'))
        play_btn.add_css_class('flat')
        play_btn.connect('clicked', lambda wdg: self.aview.play(song))
        content = Gtk.Box(spacing=6)
        play_btn.set_child(content)

        title = Gtk.Label(label=song.title, xalign=0, hexpand=True,
                          ellipsize=Pango.EllipsizeMode.END)
        content.append(title)

        length = Gtk.Label(label=self.functions.human_length(song.length))
        length.add_css_class('dim-label')
        length.add_css_class('numeric')
        content.append(length)
        row.append(play_btn)

        queue_btn = Gtk.Button(icon_name='list-add-symbolic',
                               tooltip_text=_('Add to playlist'),
                               valign=Gtk.Align.CENTER)
        queue_btn.add_css_class('flat')
        queue_btn.connect('clicked', lambda wdg: self.aview.queue(song))
        row.append(queue_btn)

        return row

    def create_tile(self, paintable, size, title, subtitle):
        """Return a flat button with a picture and two lines of text."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)

        img = CoverPicture(paintable=paintable, width_request=size,
                           height_request=size,
                           content_fit=Gtk.ContentFit.COVER,
                           halign=Gtk.Align.CENTER, label=title)
        img.add_css_class('album-cover')
        box.append(img)

        lbl1 = Gtk.Label(label=title, max_width_chars=18,
                         ellipsize=Pango.EllipsizeMode.END)
        lbl1.add_css_class('heading')
        box.append(lbl1)

        if subtitle:
            lbl2 = Gtk.Label(label=subtitle)
            lbl2.add_css_class('dim-label')
            box.append(lbl2)

        button = Gtk.Button(child=box, tooltip_text=title)
        button.add_css_class('flat')
        return button

    def populate_albums(self):
        issues_nb = 0

        for year in sorted(self.albums):
            for album in self.albums[year]:
                issues_nb += 1
                pic = join(self.userconf.datadir, 'modules', 'player',
                           'covers', self.functions.get_hash(
                               album.name, album.cover_artist))

                button = self.create_tile(self.search.get_picture(pic, 150),
                                          150, album.name, album.year)
                button.connect('clicked', lambda wdg, alb=album:
                               self.aview.show_album(alb, wdg))
                self.albums_box.append(button)

        self.albums_title.set_text(ngettext('{0} album', '{0} albums',
                                            issues_nb).format(issues_nb))

    def get_similar_artists(self):
        # Called in a thread: Deezer can be slow
        api = Deezer()
        mdb = MusicDatabase(None)
        songs_tree = self.aview.songs_tree
        similar_artists = []

        for artist in api.get_similar_artists(self.artist_name):
            local = mdb.resolve_artist(artist)
            if (local and local in songs_tree and
                    local != self.artist_name and
                    local not in similar_artists):
                similar_artists.append(local)

        GLib.idle_add(self.show_similar_artists, similar_artists)

    def show_similar_artists(self, similar_artists):
        songs_tree = self.aview.songs_tree

        for similar in similar_artists:
            pic = join(self.userconf.datadir, 'modules', 'explorer',
                       'artists', self.functions.get_hash(similar, 'picture'))

            albums_count = len(songs_tree[similar])
            button = self.create_tile(
                self.search.get_picture(pic, 100), 100, similar,
                ngettext('{0} album', '{0} albums',
                         albums_count).format(albums_count))
            button.connect('clicked', lambda wdg, artist=similar:
                           self.search.show_artist_page(artist))
            self.similar_box.append(button)

        self.similar_section.set_visible(len(similar_artists) > 0)
        return False
