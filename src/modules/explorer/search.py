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
from gi.repository.Gtk import (ListStore, EntryCompletion, CellRendererPixbuf,
                               CellRendererText, Builder as gtk_builder,
                               Popover, SortType, ButtonBox, ButtonBoxStyle,
                               FlowBox, Button, Box, Image, Label, ReliefStyle,
                               Orientation, Revealer, RevealerTransitionType)
from gi.repository.GdkPixbuf import Pixbuf
from gi.repository.GLib import Error as GLIBError
from gi.repository.Pango import EllipsizeMode
from common.sqlite import SQLite
from threading import Thread
from os.path import join, isfile, exists
from typing import List

from common.functions import Functions
from common.config import ConfigLoader
from common.webservices import LastFm

from models.song import Song
from models.album import Album

class Search:
    def __init__(self, widgets, aview, extensions):
        self.widgets = widgets
        self.extensions = extensions

        self.aview = aview
        self.albumview = aview.albumview
        self.albumfilter = aview.albumfilter
        self.matched = aview.matched

        self.functions = Functions()
        self.userconf = ConfigLoader()

        self.filter_class = None
        self.filter_buttons = []

        self.albumview_window = self.aview.wdw_albumview
        self.albumview_current = None

        # Create the autocompletion columns
        self.completion_model = ListStore(Pixbuf, str, str, str, str, str,
                                          str, str)
        ecomplet = EntryCompletion()
        ecomplet.set_model(self.completion_model)

        pixbufcell = CellRendererPixbuf()
        ecomplet.pack_start(pixbufcell, False)
        ecomplet.add_attribute(pixbufcell, 'pixbuf', 0)

        markupcell = CellRendererText()
        markupcell.props.xpad = 10
        ecomplet.pack_start(markupcell, True)
        ecomplet.add_attribute(markupcell, 'markup', 1)

        markupcell = CellRendererText()
        markupcell.props.xpad = 5
        ecomplet.pack_start(markupcell, False)
        ecomplet.add_attribute(markupcell, 'markup', 2)

        pixbufcell = CellRendererPixbuf()
        ecomplet.pack_start(pixbufcell, False)
        ecomplet.add_attribute(pixbufcell, 'icon_name', 3)

        ecomplet.props.text_column = 4

        def matched(widget, model, iter):
            item = model[iter]
            data_a = item[4]
            data_b = item[5]

            self.aview.matched = [data_a, data_b]
            self.albumfilter.refilter()
            self.extensions.load_event('OnFilterAlbumView')

            if data_b == 'blm.!ARTIST!':
                # Matched an artist: show albums
                self.show_artist_page(data_a)
                return False
            elif exists(data_b):
                # Matched a song: queue to playlist
                sng = Song(filename=item[5])
                self.aview.queue(sng)

                # Go back to empty search
                self.aview.matched = False
                searchentry = widget.get_entry()
                searchentry.set_text('')
                return True
            else:
                # Matched an album: load it in a panel
                album = Album(data_b, data_a, self.songs_tree)
                if hasattr(album, 'name'):
                    self.aview.on_album_matched(album)

                    # Go back to empty search
                    self.aview.matched = False
                    searchentry = widget.get_entry()
                    searchentry.set_text('')
                    return True

        ecomplet.connect('match-selected', matched)

        searchentry = self.widgets[1].get_object('searchentry')
        searchentry.set_completion(ecomplet)
        searchentry.grab_focus()

        # Bottom widgets box
        bottomwidget = self.widgets[1].get_object('boxdown')

        # Cleaning button
        gtkpla = join(self.functions.datadir, 'glade', 'cleaningpopover.ui')
        sortwin = gtk_builder()
        sortwin.add_from_file(gtkpla)
        hbox = sortwin.get_object('box-cleaning')

        def on_remove_everything(wdg):
            # First delete all filters
            self.filter_class.selected_elements = {'genre': [],
                                                   'year': [],
                                                   'artist': []}
            self.aview.remove_filter_data()
            self.extensions.load_event('OnFilterAlbumView')

            total_item = len(self.aview.albumview.get_model())
            if self.basic_alb != total_item:
                # It seems there's something in the searchbar, DELETE IT!!!!
                searchentry.set_text('')

            # Job done, updating widgets
            self.update_cleaningbar()

        self.ftr_button = sortwin.get_object('button')
        self.ftr_button.set_tooltip_text(_('Delete all filters'))
        self.ftr_button.connect('clicked', on_remove_everything)

        hbox.set_hexpand(True)

        self.ftr_label = sortwin.get_object('label')
        self.ftr_scroll = sortwin.get_object('scroll')
        self.ftr_scroll.set_hexpand(True)
        self.ftr_flowbox = ButtonBox()
        self.ftr_flowbox.set_layout(ButtonBoxStyle.START)
        self.ftr_scroll.add(self.ftr_flowbox)
        self.basic_alb = False

        def remove_filter(wdg, fk, fv):
            # Remove a filter
            if fk == 'year':
                years = []
                period = fv[:3]
                i = 0
                while i < 10:
                    years.append(str(period) + str(i))
                    i += 1
                fv = years

                for y in fv:
                    self.filter_class.selected_elements[fk][0].remove(y)
                    self.aview.remove_filter_data(fk, y)
                    self.extensions.load_event('OnFilterAlbumView')

                for y in self.filter_class.selected_elements[fk]:
                    if y not in fv:
                        self.aview.add_filter_data(y, fk)
                        self.extensions.load_event('OnFilterAlbumView')

            else:
                self.filter_class.selected_elements[fk].remove(fv)
                self.aview.remove_filter_data(fk, fv)
                self.extensions.load_event('OnFilterAlbumView')

        def update_filter_infos():
            # Update filters
            self.update_cleaningbar()

            # Show every filters selected
            if self.filter_class:
                for wdg in self.filter_buttons:
                    wdg.hide()
                    wdg.destroy()

                lst_genre = self.filter_class.selected_elements['genre']
                lst_year = self.filter_class.selected_elements['year']
                lst_artist = self.filter_class.selected_elements['artist']

                try:
                    y = []
                    for ry in lst_year[0]:
                        ryn = str(ry[0:3]) + '0\'s'
                        if ryn not in y:
                            y.append(ryn)
                    lst_year = y
                except IndexError:
                    pass

                fe = [lst_genre, lst_year, lst_artist]
                filters_enabled = []
                i = 0
                for kd in fe:
                    fk = (lambda i:
                            'genre' if i == 0 else
                           ('year' if i == 1 else
                            'artist'))(i)

                    for fr in kd:
                        # Show buttons
                        gtkflw = join(self.functions.datadir, 'glade', 'flowbutton.ui')
                        flowbutton = gtk_builder()
                        flowbutton.add_from_file(gtkflw)

                        button = flowbutton.get_object('button-element')
                        img = flowbutton.get_object('image-element')
                        label = flowbutton.get_object('label-element')
                        button.set_tooltip_text(_('Remove this filter'))

                        if fk == 'genre':
                            img.set_from_icon_name('folder-symbolic', 1)
                        elif fk == 'year':
                            img.set_from_icon_name('x-office-calendar-symbolic', 1)
                        else:
                            img.set_from_icon_name('face-smile-symbolic', 1)

                        label.set_markup('<small>' + str(fr) + '</small>')
                        self.ftr_flowbox.add(button)
                        self.ftr_flowbox.set_child_non_homogeneous(button, True)
                        button.show_all()
                        button.connect('clicked', remove_filter, fk, str(fr))
                        self.filter_buttons.append(button)

                    i += 1

        # Draw widgets
        update_filter_infos()
        self.extensions.connect('OnFilterAlbumView', update_filter_infos)

        bottomwidget.pack_start(hbox, True, True, 0)

        # Sorting button
        gtkpla = join(self.functions.datadir, 'glade', 'sortingpopover.ui')
        sortwin = gtk_builder()
        sortwin.add_from_file(gtkpla)
        hbox = sortwin.get_object('box-sorting')

        sortwin.get_object('label1').set_text(_('Order by:'))
        sortwin.get_object('label1').set_xalign(0)

        items = ListStore(int, str)
        items.append([0, _('Artist')])
        items.append([1, _('Album')])
        items.append([2, _('Year')])

        combobox = sortwin.get_object('combo1')
        combobox.set_model(items)
        combobox.set_size_request(100, -1)
        renderer_text = CellRendererText()
        renderer_text.props.ellipsize = EllipsizeMode.END
        combobox.pack_start(renderer_text, True)
        combobox.set_entry_text_column(1)
        combobox.add_attribute(renderer_text, 'text', 1)

        def on_combo_changed(widget):
            item_id = widget.get_model()[widget.get_active_iter()][0]

            albummodel = self.albumview.get_model().get_model()

            if item_id == 0:
                # Order by artists (by default)
                albummodel.set_sort_column_id(2, SortType.ASCENDING)
            elif item_id == 1:
                # Order by albums
                albummodel.set_sort_column_id(3, SortType.ASCENDING)
            else:
                # Order by years
                albummodel.set_sort_column_id(7, SortType.ASCENDING)

        combobox.set_active(0)
        combobox.connect('changed', on_combo_changed)

        bottomwidget.pack_start(hbox, False, False, 0)

        def do_filter(widget):
            self.albumfilter.refilter()
            self.update_cleaningbar()
            self.aview.matched = False

        searchentry.connect('changed', do_filter)
        self.searchentry = searchentry

    def update_cleaningbar(self):
        total_item = len(self.aview.albumview.get_model())

        # Update discs number
        self.ftr_label.set_markup(_('{0} discs').format('<b>' +
                       str(total_item) + '</b>'))

        # Activate or deactivate the button that deletes all filters
        if not self.basic_alb:
            self.basic_alb = total_item
            self.ftr_button.set_sensitive(False)
        else:
            if self.basic_alb == total_item:
                self.ftr_button.set_sensitive(False)
            else:
                self.ftr_button.set_sensitive(True)

    def generate_autocompletion(self, artists, albums, songs_tree, ftr):
        self.filter_class = ftr
        self.songs_tree = songs_tree

        albums_without_cover = []
        artists_without_picture = []

        # Launch autocompletion now that the songs tree is generated
        def append_autocompletion(name, kind):#, serialization_model):
            fnf = join(self.functions.datadir, 'image', 'logo_head_big.png')

            if kind == 1:
                # Artist
                icon = 'face-smile-symbolic'

                pic = join(self.userconf.datadir, 'modules', 'explorer',
                           'artists', self.functions.get_hash(name, 'picture'))

                try:
                    if isfile(pic):
                        pxbf = Pixbuf.new_from_file_at_scale(pic, 70, 70, True)
                    else:
                        pxbf = Pixbuf.new_from_file_at_scale(fnf, 70, 70, True)
                        artists_without_picture.append(name)
                except GLIBError:
                    pxbf = Pixbuf.new_from_file_at_scale(fnf, 70, 70, True)

                dname = '<b>' + self.functions.view_encode(name, 99) + '</b>'

                infos = ('<b>' + _('Artist') + '</b>\n' +
                         _('%s albums in collection.' % ('<b>' +
                         str(len(self.songs_tree[name])) + '</b>')))

                add = 'blm.!ARTIST!'
                add_a = ''
                add_b = ''
            elif kind == 2:
                # Album
                icon = 'media-optical-symbolic'

                artist = name[0]
                name = name[1]

                cover = join(self.userconf.datadir, 'modules', 'player',
                             'covers', self.functions.get_hash(name, artist))
                if isfile(cover):
                    pxbf = Pixbuf.new_from_file_at_scale(cover, 70, 70, True)
                else:
                    pxbf = Pixbuf.new_from_file_at_scale(fnf, 70, 70, True)
                    albums_without_cover.append([artist, name])

                dname = ('<b>' + self.functions.view_encode(name, 99) +
                         '</b>\n<i>' + self.functions.view_encode(artist, 99) +
                         '</i>')

                length = 0
                songs = 0
                for song in self.songs_tree[artist][name]:
                    songs += 1
                    length += song[7]

                hlgth = self.functions.human_length(length)
                infos = (_('%s songs' % ('<b>' + str(songs) + '</b>')) + '\n' +
                         _('Total playing time: %s.' % ('<i>' + hlgth + '</i>')
                        ))

                self.cur_pxbf = pxbf

                add = artist
                add_a = ''
                add_b = ''
            elif kind == 3:
                # Song
                icon = 'media-record-symbolic'

                artist = name[1]
                album = name[2]

                add = name[8]
                add_a = artist
                add_b = album

                name = name[0]

                dname = ('<b>' + self.functions.view_encode(name, 99) +
                         '</b>\n<i>' + self.functions.view_encode(artist, 99) +
                         ' - ' + self.functions.view_encode(album, 99) +
                         '</i>')

                infos = '<b>' + _('Song') + '</b>'

                pxbf = self.cur_pxbf

            self.completion_model.append([pxbf, dname, infos, icon, name, add,
                                          add_a, add_b])

        self.completion_model.clear()

        for a in artists:
            append_autocompletion(a, 1)#, serialization_model)

        for a in albums:
            append_autocompletion(a, 2)#, serialization_model)

            for sng in self.songs_tree[a[0]][a[1]]:
                append_autocompletion(sng, 3)#, serialization_model)

        # Retrieve album covers
        lastfm = LastFm()
        thread = Thread(group=None, target=lastfm.get_albums_pictures,
                        name='coverart',
                        kwargs={'albums': albums_without_cover})
        thread.start()

        # Retrieve artist pictures
        thread = Thread(group=None, target=lastfm.get_artists_pictures,
                        name='coverart',
                        kwargs={'artists': artists_without_picture})
        thread.start()

    def show_artist_page(self, artist_name):
        bdisplay = self.widgets[1].get_object('box_display')

        # Check if there's already a page opened
        if self.albumview_current is not None:
            self.albumview_current.hide()
            self.albumview_current.destroy()
            self.albumview_current = None

        # Check if everything is ok
        songs_tree = self.aview.songs_tree
        if artist_name not in songs_tree:
            return False

        # Get the Album objects for every discs of this artist
        art_genre = []
        art_years = []

        albums = {}
        albs = songs_tree[artist_name]
        for alb in albs:
            albobj = Album(artist_name, alb, songs_tree)

            if albobj.year not in albums:
                albums[albobj.year] = []

            albums[albobj.year].append(albobj)

            if albobj.genre not in art_genre:
                art_genre.append(albobj.genre)
            if albobj.year not in art_years:
                art_years.append(albobj.year)

        # Hide current display
        self.albumview_window.hide()

        # Show artist view
        glade_artist = join(self.functions.datadir, 'glade', 'artistview.ui')
        box = gtk_builder()
        box.add_from_file(glade_artist)
        mainbox = box.get_object('artistbox')
        mainbox.set_hexpand(True)

        revealer = Revealer()
        revealer.set_transition_type(RevealerTransitionType.CROSSFADE)
        revealer.set_transition_duration(1000)
        revealer.add(mainbox)
        bdisplay.add(revealer)
        self.albumview_current = mainbox

        album_tree = self.aview.albums_tree

        box.get_object('lbl_artist').set_markup('<span size="xx-large"><b>' +
                                                artist_name + '</b></span>')

        box.get_object('frame_popular_lbl').set_markup('<span size="x-large"><b>' +
                                                       _('Popular songs') +
                                                       '</b></span>')
        box.get_object('frame_similar_lbl').set_markup('<span size="x-large"><b>' +
                                                       _('Similar artists') +
                                                       '</b></span>')

        txt = ''
        for gnr in art_genre:
            txt += '<span size="large"><b>' + gnr + '</b></span>, '
        box.get_object('lbl_genre').set_markup(txt[:-2])

        dcds = []
        txt = ''
        art_years.sort()
        for yr in art_years:
            decade = str(yr[:3]) + '0\'s'
            if decade not in dcds:
                dcds.append(decade)
        for yd in dcds:
            txt += yd + ', '
        box.get_object('lbl_year').set_markup(txt[:-2])

        fnf = join(self.functions.datadir, 'image', 'logo_head_big.png')
        pxbf_nopicture = Pixbuf.new_from_file_at_scale(fnf, 130, 130, True)
        pic = join(self.userconf.datadir, 'modules', 'explorer',
                   'artists', self.functions.get_hash(artist_name, 'picture'))
        try:
            if isfile(pic):
                pxbf = Pixbuf.new_from_file_at_scale(pic, 200, 130, True)
            else:
                pxbf = pxbf_nopicture
        except GLIBError:
            pxbf = pxbf_nopicture

        box.get_object('btn_artist_img').set_from_pixbuf(pxbf)

        # Closing the widget
        def on_close(wdg, parent_wdg):
            parent_wdg.hide()
            parent_wdg.destroy()
            self.albumview_current = None

            self.widgets[1].get_object('searchentry').set_text('')
            self.albumview_window.show()
            self.update_cleaningbar()

        btn_close = box.get_object('btn_close')
        btn_close.set_tooltip_text(_('Exit and go back to albums view'))
        btn_close.connect('clicked', on_close, mainbox)

        # Play every albums
        def on_play_albums(wdg, albums):
            for item in albums:
                self.aview.queue(albums[item][0])

        btn_play = box.get_object('btn_play')
        box.get_object('playlbl').set_text(_('Add all albums to playlist'))
        btn_play.connect('clicked', on_play_albums, albums)

        # Populate popular songs
        sql = SQLite()
        cur_nb = sql.execute('select filename from stats_songs where ' +
                             'artist=:fname order by tracks desc limit 10',
                             {'fname': artist_name})
        songs = cur_nb.fetchall()
        sql.close()

        # Functions to play or add to the playlist
        def play(wdg, sng):
            self.aview.play(sng)

        def queue(wdg, sng):
            self.aview.queue(sng)

        if len(songs) == 0:
            box.get_object('frame_popular').destroy()
        else:
            i = 0
            a = -1
            previous_column = 0

            parentw = box.get_object('frame_popular_box')
            parentw.set_column_spacing(5)

            for sng in songs:
                i += 1
                a += 1
                song = Song(filename=sng[0])

                song_wdg = Box(spacing=0)
                song_btr = Button()
                song_btr.connect('clicked', play, song)
                song_btr.set_relief(ReliefStyle.NONE)
                song_btr_content = Box(spacing=0)
                song_btr.add(song_btr_content)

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

                if i <= len(songs)/2:
                    column = 0
                    previous_column = 0
                    row = a
                else:
                    if previous_column == 0:
                        a = 0
                    column = 1
                    previous_column = 1
                    row = a

                parentw.attach(song_wdg, column, row, 1, 1)

        # Populate albums
        parentw = box.get_object('frame_albums_box')
        albumbox = FlowBox()
        albumbox.set_homogeneous(True)
        parentw.add(albumbox)

        fnf = join(self.functions.datadir, 'image', 'logo_head_big.png')
        pxbf_nopicture = Pixbuf.new_from_file_at_scale(fnf, 150, 150, True)

        issues_nb = 0
        for alb in sorted(albums.keys()):
            years_issues = albums[alb]
            for album in years_issues:
                issues_nb += 1

                pic = join(self.userconf.datadir, 'modules', 'player',
                           'covers', self.functions.get_hash(album.name,
                                                             artist_name))
                try:
                    if isfile(pic):
                        pxbf = Pixbuf.new_from_file_at_scale(pic, 150, 150, True)
                    else:
                        pxbf = pxbf_nopicture
                except GLIBError:
                    pxbf = pxbf_nopicture

                # Album button
                bbox = Box.new(Orientation.VERTICAL, 10)
                img = Image().new_from_pixbuf(pxbf)
                bbox.add(img)

                lbl1 = Label()
                lbl1.set_markup('<b>' + self.functions.view_encode(album.name,
                                                                   25) + '</b>')
                bbox.add(lbl1)

                if album.year != '':
                    lbl2 = Label()
                    lbl2.set_markup('<span foreground="grey"><i>' + album.year +
                                    '</i></span>')
                    bbox.add(lbl2)

                btn = Button.new()
                btn.set_relief(ReliefStyle.NONE)
                btn.add(bbox)
                albumbox.add(btn)

                def on_click(wdg, alb):
                    self.aview.on_selection_changed(self.aview.albumview, alb, wdg)
                btn.connect('clicked', on_click, album)

        box.get_object('frame_albums_lbl').set_markup('<span size="x-large"><b>' +
                                                       _('{0} Albums').format(
                                                       str(issues_nb)
                                                       ) +
                                                       '</b></span>')

        # Populate similar artists
        similar_artists = []

        api = LastFm()
        apiresult = api.get_similar_artists(artist_name)
        for item in apiresult:
            if item in self.songs_tree:
                similar_artists.append(item)

        if len(similar_artists) == 0:
            box.get_object('frame_similar').destroy()
        else:
            parentw = box.get_object('frame_similar_box')
            artistsbox = FlowBox()
            artistsbox.set_homogeneous(True)
            parentw.add(artistsbox)

            fnf = join(self.functions.datadir, 'image', 'logo_head_big.png')
            pxbf_nopicture = Pixbuf.new_from_file_at_scale(fnf, 100, 50, True)

            for similar in similar_artists:
                pic = join(self.userconf.datadir, 'modules', 'explorer',
                           'artists', self.functions.get_hash(similar,
                                                               'picture'))
                try:
                    if isfile(pic):
                        pxbf = Pixbuf.new_from_file_at_scale(pic, 100, 50, True)
                    else:
                        pxbf = pxbf_nopicture
                except GLIBError:
                    pxbf = pxbf_nopicture

                albums_count = len(self.songs_tree[similar])

                # Artist button
                bbox = Box.new(Orientation.VERTICAL, 10)
                img = Image().new_from_pixbuf(pxbf)
                bbox.add(img)

                lbl1 = Label()
                lbl1.set_markup('<b>' + self.functions.view_encode(similar, 15) + '</b>')
                bbox.add(lbl1)

                if album.year != '':
                    lbl2 = Label()
                    lbl2.set_markup('<span foreground="grey"><i>' +
                                    _('{0} albums').format(str(albums_count)) +
                                    '</i></span>')
                    bbox.add(lbl2)

                btn = Button.new()
                btn.set_relief(ReliefStyle.NONE)
                btn.add(bbox)
                artistsbox.add(btn)

                def on_similar_click(wdg, similar_artist):
                    on_close(btn_close, mainbox)
                    self.show_artist_page(similar_artist)

                btn.connect('clicked', on_similar_click, similar)

        # Display everything
        revealer.show_all()
        revealer.set_reveal_child(True)
