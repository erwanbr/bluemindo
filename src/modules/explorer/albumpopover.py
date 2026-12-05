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
from os.path import isfile, join

from gi.repository import GLib, Gtk, Pango
from gi.repository.GLib import markup_escape_text

from bluemindo.common.config import ConfigLoader
from bluemindo.common.functions import Functions, default_cover, load_texture
from bluemindo.widgets import cover_from_template


@Gtk.Template(resource_path='/fr/erwanbriand/Bluemindo/modules/explorer/'
                            'albumpopover.ui')
class AlbumPopover(Gtk.Popover):
    """Popover showing an album: its cover, information and songs."""

    __gtype_name__ = 'BluemindoAlbumPopover'

    cover_button = Gtk.Template.Child()
    cover_picture = Gtk.Template.Child()
    album_label = Gtk.Template.Child()
    artist_button = Gtk.Template.Child()
    artist_label = Gtk.Template.Child()
    details_label = Gtk.Template.Child()
    play_button = Gtk.Template.Child()
    queue_button = Gtk.Template.Child()
    discs_box = Gtk.Template.Child()

    def __init__(self, albumsview, album_obj, **kwargs):
        super().__init__(**kwargs)
        self.albumsview = albumsview
        self.album = album_obj

        self.functions = Functions()
        self.userconf = ConfigLoader()

        # The template holds a Gtk.Picture: swap it for the widget that
        # draws the cover with rounded corners.
        self.cover_picture = cover_from_template(self.cover_picture)

        album = album_obj.name
        artist = album_obj.artist
        self.cover_picture.set_label(album)
        year = album_obj.year
        genre = album_obj.genre

        length = 0
        for item in album_obj.tracks:
            length += item.length
        total_time = self.functions.human_length(length, True)

        self.album_label.set_text(album)
        self.artist_label.set_text(artist)
        self.artist_button.set_action_target_value(GLib.Variant('s', artist))
        self.artist_button.connect('clicked', lambda wdg: self.popdown())

        details = [markup_escape_text(info) for info in (year, genre) if info]
        details.append('<i>' + total_time.strip() + '</i>')
        self.details_label.set_markup(' · '.join(details))

        self.update_cover()

        self.play_button.connect('clicked',
                                 lambda wdg: self.albumsview.play(album_obj))
        self.queue_button.connect('clicked',
                                  lambda wdg: self.albumsview.queue(album_obj))
        self.cover_button.connect('clicked', self.change_cover)

        # Songs, grouped by disc
        discs = {}
        for sng in album_obj.tracks:
            discnumber = album_obj.disc_of(sng)

            if discnumber not in discs:
                discs[discnumber] = []

            discs[discnumber].append(sng)

        for album_disc in sorted(discs):
            if len(discs) > 1:
                lbl = Gtk.Label(xalign=0)
                lbl.set_markup('<b>' + _('Disc {0}').format(str(album_disc)) +
                               '</b>')
                lbl.add_css_class('heading')
                self.discs_box.append(lbl)

            grid_songs = Gtk.Grid(column_spacing=12, row_spacing=2,
                                  column_homogeneous=True)
            self.discs_box.append(grid_songs)

            songs = discs[album_disc]
            half = (len(songs) + 1) // 2
            for i, song in enumerate(songs):
                column, row = (0, i) if i < half else (1, i - half)
                grid_songs.attach(self.create_song_row(song), column, row,
                                  1, 1)

    def create_song_row(self, song):
        song_wdg = Gtk.Box(spacing=0)

        song_btr = Gtk.Button(hexpand=True)
        song_btr.add_css_class('flat')
        song_btr.set_tooltip_text(_('Play this song'))
        song_btr.connect('clicked', lambda wdg: self.albumsview.play(song))
        song_btr_content = Gtk.Box(spacing=6)
        song_btr.set_child(song_btr_content)

        song_tr = Gtk.Label(label=str(song.track).split('/')[0],
                            width_chars=3, xalign=1)
        song_tr.add_css_class('dim-label')
        song_tr.add_css_class('numeric')
        song_btr_content.append(song_tr)

        song_ti = Gtk.Label(label=song.title, xalign=0, hexpand=True,
                            ellipsize=Pango.EllipsizeMode.END,
                            max_width_chars=28)
        song_ti.set_tooltip_text(song.title)
        song_btr_content.append(song_ti)

        song_le = Gtk.Label(label=self.functions.human_length(song.length))
        song_le.add_css_class('dim-label')
        song_le.add_css_class('numeric')
        song_btr_content.append(song_le)

        song_wdg.append(song_btr)

        song_add = Gtk.Button.new_from_icon_name('list-add-symbolic')
        song_add.add_css_class('flat')
        song_add.set_valign(Gtk.Align.CENTER)
        song_add.set_tooltip_text(_('Add to playlist'))
        song_add.connect('clicked', lambda wdg: self.albumsview.queue(song))
        song_wdg.append(song_add)

        return song_wdg

    def cover_file(self):
        bdir = join(self.userconf.datadir, 'modules', 'player', 'covers')
        return join(bdir, self.functions.get_hash(self.album.name,
                                                  self.album.cover_artist))

    def update_cover(self):
        cover = self.cover_file()
        texture = load_texture(cover, 180, 180) if isfile(cover) else None
        self.cover_picture.set_paintable(texture or default_cover())

    def change_cover(self, widget):
        image_filter = Gtk.FileFilter(name=_('Pictures'))
        image_filter.add_pixbuf_formats()

        dialog = Gtk.FileDialog(
            title=_('Change the cover picture of this album'),
            default_filter=image_filter)

        def on_open(dialog, result):
            try:
                gfile = dialog.open_finish(result)
            except Exception:
                # Dialog cancelled
                return

            self.albumsview.set_album_cover(self.album, gfile.get_path())
            self.update_cover()

        self.popdown()
        dialog.open(self.get_root(), None, on_open)
