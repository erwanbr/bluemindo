# -*- coding: utf-8 -*-

# Bluemindo: Ergonomic and modern music player designed for audiophiles.
# Copyright (C) 2007-2020  Erwan Briand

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
from gi.repository.Gtk import (ListStore, FileChooserDialog, ResponseType,
                               Builder as gtk_builder, Box, Label, Button,
                               ReliefStyle, Popover, Spinner, InfoBar,
                               MessageType, Grid)
from gi.repository.Gdk import Display, threads_enter, threads_leave
from gi.repository.GdkPixbuf import Pixbuf
from gi.repository.GObject import timeout_add, idle_add
from threading import Thread
from os.path import join, isfile
from shutil import copyfile
from hashlib import md5
from typing import List

from common.functions import Functions
from common.config import ConfigLoader
from common.webservices import LastFm

from models.album import Album

class AlbumsView:
    def __init__(self, widgets, extensions):
        self.widgets = widgets
        self.extensions = extensions

        self.functions = Functions()
        self.userconf = ConfigLoader()
        self.dblclick = None

        # Create the IconView
        self.wdw_albumview = self.widgets[1].get_object('scrolledwindow1')
        self.albumview = self.widgets[1].get_object('albumview')
        self.albummodel = ListStore(Pixbuf, str, str, str, int, str, str, str)

        self.albumview.set_pixbuf_column(0)
        self.albumview.set_markup_column(1)

        self.albumview.set_column_spacing(0)
        self.albumview.set_spacing(0)
        self.albumview.set_item_width(120)
        self.albumview.set_item_padding(10)
        self.albumview.set_property('activate-on-single-click', False)

        self.albumview.set_hexpand(True)
        self.albumview.set_size_request(-1, -1)

        # Add a filter to the ListStore model
        self.albumfilter = self.albummodel.filter_new(None)
        self.remove_filter_data()
        self.matched = False

        def filter_visible(model, iter, data):
            usrf = self.widgets[1].get_object('searchentry').get_text()
            search_a = model.get_value(iter, 3)
            search_b = model.get_value(iter, 2)
            pre_result = False

            if self.matched:
                usrf_a = self.matched[0]
                usrf_b = self.matched[1]

                if usrf_b == 'blm.!ARTIST!':
                    if usrf_a.lower() == search_b.lower():
                        # Matched an artist
                        pre_result = True
                else:
                    if (usrf_a.lower() == search_a.lower() and
                        usrf_b.lower() == search_b.lower()):
                        # Matched an album
                        pre_result = True
            else:
                if len(model) > 0:
                    if (usrf.lower() in search_a.lower() or
                        usrf.lower() in search_b.lower()):
                        # Found an element (artist or album name is close)
                        pre_result = True
                    else:
                        # No element founded at all, return False anyway
                        return False

            # Apply filters
            fdg = self.filter_data['genre']
            fdy = self.filter_data['year']
            fda = self.filter_data['artist']

            # Filter results by genres
            if len(fdg) > 0 and not model.get_value(iter, 5) in fdg:
                pre_result = False

            # Filter results by years
            if len(fdy) > 0 and not model.get_value(iter, 6) in fdy:
                pre_result = False

            # Filter results by artists
            if len(fda) > 0 and not model.get_value(iter, 2) in fda:
                pre_result = False

            # Return the final result
            return pre_result


        self.albumfilter.set_visible_func(filter_visible)
        self.albumview.set_model(self.albumfilter)

        # Connect to signals
        def grab_entry_focus(widget, event):
            key = event.string
            if (key.lower() in 'a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,r,s,t,u,v,w,'
                               'x,y,z,0,1,2,3,4,5,6,7,8,9'.split(',')):
                self.widgets[1].get_object('searchentry').grab_focus()
                self.widgets[1].get_object('searchentry').set_text(key)
                self.widgets[1].get_object('searchentry').set_position(-1)

        self.albumview.connect('key-press-event', grab_entry_focus)
        self.albumview.connect('selection_changed', self.on_selection_changed)


    def populate_albums(self, albums_tree, albums, songs_tree, search):
        threads_enter()

        self.albums_tree = albums_tree
        self.albums = albums
        self.songs_tree = songs_tree
        self.search_entry = search.searchentry

        # Clear the tree model first
        self.albummodel.clear()
        self.album_nf = []

        self.albumview.freeze_child_notify()
        self.albumview.set_model(None)
        self.albumview.hide()

        album_id = 0
        albums = []

        # Show albums in the main explorer view
        for alb in self.albums_tree:
            bdir = join(self.userconf.datadir, 'modules', 'player', 'covers')
            album = alb['album']
            artist = alb['artist']

            cover = join(bdir, self.functions.get_hash(album, artist))
            if isfile(cover):
                cover_px = Pixbuf.new_from_file_at_scale(cover, 150, 150, True)
            else:
                cover_px = Pixbuf.new_from_file(join(self.functions.datadir,
                                                'image', 'logo_head_big.png'))

            self.albums[album_id] = Album(artist, album, self.songs_tree)

            ap = self.albummodel.append([cover_px, '<b>' +
                                        self.functions.view_encode(album) +
                                        '</b>\n<span foreground="grey">' +
                                        self.functions.view_encode(artist) +
                                        '</span>',
                                        artist, album, album_id, '', '',
                                        self.albums[album_id].year])

            album_id += 1

            if not isfile(cover):
                self.album_nf.append([cover, ap, None])

        self.albumview.show()
        self.albumview.set_model(self.albumfilter)
        self.albumview.thaw_child_notify()

        # Check if we have to regenerate thumbnail (cover not found at startup)
        if len(self.album_nf) > 0:
            def regenerate_thumb():
                new_album = []

                for alb in self.album_nf:
                    if isfile(alb[0]):
                        item_iter = alb[1]

                        cover_md5 = md5(open(alb[0], 'rb').read()).hexdigest()

                        if alb[2] == None or alb[2] != cover_md5:
                            cover_px = Pixbuf.new_from_file_at_scale(alb[0],
                                                                     150, 150,
                                                                     True)
                            self.albummodel.set_value(item_iter, 0, cover_px)
                            alb[2] = cover_md5
                            new_album.append(alb)
                    else:
                        new_album.append(alb)

                if len(new_album) > 0:
                    self.album_nf = new_album
                    return True

            timeout_add(15000, regenerate_thumb)

    def on_album_matched(self, album):
        for item in self.albummodel:
            if item[2] == album.artist and item[3] == album.name:
                self.on_selection_changed(self.albumview, album)


    def on_selection_changed(self, icon_view, album=None, art=False):
        popup = Popover.new(self.albumview)

        if album is None:
            selection = icon_view.get_selected_items()
            if len(selection) != 1:
                return

            path = selection[0]
            treeiter = self.albumfilter.get_iter(path)

            isset, path, cell = icon_view.get_cursor()
            isset, rect = icon_view.get_cell_rect(path, cell)
            popup.set_pointing_to(rect)

            album_id = self.albumfilter.get_value(treeiter, 4)
            album_obj = self.albums[album_id]
        else:
            if not art:
                album_obj = album
                popup.set_relative_to(self.search_entry)
            else:
                album_obj = album
                popup.set_relative_to(art)

        # Handle double clicks
        def empty_dblclick():
            self.dblclick = None

        if self.dblclick is None:
            self.dblclick = album_obj
            timeout_add(1000, empty_dblclick)
        elif self.dblclick == album_obj:
            self.play(album_obj)
            return

        album = album_obj.name
        artist = album_obj.artist
        year = album_obj.year
        genre = album_obj.genre

        length = 0
        for item in album_obj.tracks:
            length += item.length
        total_time = self.functions.human_length(length, True)

        glade_album = join(self.functions.datadir, 'glade', 'albumview.ui')
        box = gtk_builder()
        box.set_translation_domain('bluemindo')
        box.add_from_file(glade_album)
        popup.add(box.get_object('box1'))

        box.get_object('label_album').set_text(album)
        box.get_object('label_artist').set_text(artist)
        box.get_object('lbl_year').set_markup('<small>' + year + ' - <i>' +
                                              total_time + '</i></small>')
        box.get_object('lbl_genre').set_markup('<small><b>' + genre +
                                               '</b></small>')

        bdir = join(self.userconf.datadir, 'modules', 'player', 'covers')
        cover = join(bdir, self.functions.get_hash(album, artist))
        if isfile(cover):
            cover_px = Pixbuf.new_from_file_at_scale(cover, 180, 180, True)
        else:
            cover_px = Pixbuf.new_from_file(join(self.functions.datadir,
                                            'image', 'logo_head_big.png'))

        box.get_object('album_cover').set_from_pixbuf(cover_px)

        def play_album(wdg, album):
            self.play(album)

        def queue_album(wdg, album):
            self.queue(album)

        def change_cover(wdg, ka, album):
            artist_name = album.artist
            album_name = album.name

            fcdialog = FileChooserDialog(
                        title=_('Change the cover picture for this album'),
                        buttons=(_('Select'), ResponseType.OK))

            fcdialog.set_transient_for(self.widgets[0][11])
            response = fcdialog.run()
            if response == ResponseType.OK:
                filename = fcdialog.get_filename()

                datadir = self.userconf.datadir
                hash_a = self.functions.get_hash(album_name, artist_name)
                pictures_dir = join(datadir, 'modules', 'player', 'covers')
                album_file = join(pictures_dir, hash_a)

                copyfile(filename, album_file)

                new = Pixbuf.new_from_file_at_scale(album_file, 180, 180, True)
                box.get_object('album_cover').set_from_pixbuf(new)

            fcdialog.destroy()

        box.get_object('button_play').connect('clicked', play_album, album_obj)

        box.get_object('button_add').connect('clicked', queue_album, album_obj)

        box.get_object('coverevent').connect('button-press-event',
                                             change_cover, album_obj)

        discs = {}
        for sng in album_obj.tracks:
            if sng.discnumber == '':    discnumber = 1
            else:                       discnumber = int(sng.discnumber)

            if discnumber not in discs:
                discs[discnumber] = []

            discs[discnumber].append(sng)

        for album_disc in discs:
            i = 0
            a = -1
            previous_column = 0

            grid_parent = box.get_object('grid_parent')

            if 2 in discs:
                popup.set_size_request(860, 480)

                lbl = Label()
                lbl.set_xalign(0)
                lbl.set_margin_top(10)
                lbl.set_margin_left(5)
                lbl.set_margin_bottom(5)
                lbl.set_markup('<span size="large"><b>' +
                               _('Disc {0}').format(str(album_disc)) +
                               '</b></span>')

                grid_parent.add(lbl)
            else:
                popup.set_size_request(860, 240)

            grid_songs = Grid()
            grid_songs.set_column_spacing(5)
            grid_parent.add(grid_songs)

            try:
                kids = grid_songs.get_children()
                for kid in kids:
                    grid_songs.remove(kid)
            except IndexError:
                pass

            for song in discs[album_disc]:
                i += 1
                a += 1

                def queue(wdg, song):
                    self.queue(song)

                def play(wdg, song):
                    self.play(song)

                song_wdg = Box(spacing=0)
                song_btr = Button()
                song_btr.connect('clicked', play, song)
                song_btr.set_relief(ReliefStyle.NONE)
                song_btr_content = Box(spacing=0)
                song_btr.add(song_btr_content)

                song_tr = Label()
                song_tr.set_markup('<span foreground="grey">' + str(song.track)
                                   + '</span>')
                song_tr.set_width_chars(3)
                song_btr_content.pack_start(song_tr, False, True, 0)
                song_ti = Label()
                song_ti.set_markup('<b>' + self.functions.view_encode(song.title, 22)
                                   + '</b>')
                song_ti.set_alignment(0.0, 0.5)
                song_ti.set_size_request(190, -1)
                song_btr_content.pack_start(song_ti, False, False, 0)

                length = self.functions.human_length(song.length)
                song_le = Label()
                song_le.set_markup('<span foreground="grey">' + length
                                   + '</span>')
                song_le.set_width_chars(5)
                song_btr_content.pack_start(song_le, False, True, 0)

                song_wdg.pack_start(song_btr, False, False, 0)

                song_add = Button.new_from_icon_name('list-add-symbolic', 0)
                song_add.set_property('relief', 2)
                song_add.set_size_request(14, 14)
                song_add.connect('clicked', queue, song)
                song_wdg.pack_start(song_add, False, False, 0)

                if i <= len(discs[album_disc])/2:
                    column = 0
                    previous_column = 0
                    row = a
                else:
                    if previous_column == 0:
                        a = 0
                    column = 1
                    previous_column = 1
                    row = a

                grid_songs.attach(song_wdg, column, row, 1, 1)
        popup.popup()
        popup.show_all()


    def play(self, usrobject):
        kind = usrobject.kind

        if kind == 'album':
            self.extensions.load_event('OnPlayNewAlbum', usrobject)
        else:
            self.extensions.load_event('OnPlayNewSong', usrobject)

    def queue(self, usrobject):
        kind = usrobject.kind

        if kind == 'album':
            self.extensions.load_event('OnAlbumQueued', usrobject)
        else:
            self.extensions.load_event('OnSongQueued', usrobject)

    def generate_filter_data(self, album_data):
        for element in self.albummodel:
            artist = element[2]
            album = element[3]

            datalb = album_data[artist][album]
            datalb_genre = datalb['genre']
            datalb_year = datalb['year']

            element[5] = datalb_genre
            element[6] = datalb_year

    def add_filter_data(self, value, field):
        if field == 'year':
            self.filter_data[field] = value
        else:
            self.filter_data[field].append(value)

        self.albumfilter.refilter()

    def remove_filter_data(self, cmb=None, value=None):
        if cmb is None:
            self.filter_data = {'genre': [], 'year': [], 'artist': []}
        elif cmb == 'year':
            self.filter_data[cmb] = []
        else:
            try:
                self.filter_data[cmb].remove(value)
            except ValueError:
                self.filter_data[cmb] = []

        self.albumfilter.refilter()
