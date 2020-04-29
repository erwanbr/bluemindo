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
from gi.repository.Gtk import (ToggleButton, Notebook, VButtonBox, Image,
                               IconSize, ScrolledWindow, VBox, Label, HBox,
                               STYLE_CLASS_SUGGESTED_ACTION, ButtonBoxStyle,
                               Box, Orientation, ReliefStyle, Toolbar, ToolItem,
                               Button, Builder as gtk_builder, Popover,
                               STYLE_CLASS_SUGGESTED_ACTION, ListStore,
                               CellRendererText, TreeViewColumn, SelectionMode,
                               CellRendererPixbuf)
from gi.repository.Gio import ThemedIcon
from gi.repository.Pango import EllipsizeMode
from gi.repository.GdkPixbuf import Pixbuf
from gi.repository.GLib import Error as GLIBError
from os.path import join, isfile
from typing import List

from common.functions import Functions
from common.config import ConfigLoader

from models.album import Album

class Filter:
    def __init__(self, widgets, aview, extensions):
        self.widgets = widgets
        self.aview = aview
        self.extensions = extensions

        self.functions = Functions()
        self.userconf = ConfigLoader()

        self.max_album_session = None

        self.list_artist = []
        self.list_year = []
        self.list_genre = []
        self.pause_update = False

        self.opened_popup = {'genre': None,
                             'year': None,
                             'artist': None}

        self.selected_elements = {'genre': [],
                                  'year': [],
                                  'artist': []}

        def show_popup_wdw(widget, filterkind):
            if self.opened_popup[filterkind] is not None:
                return

            popup = Popover.new(widget)
            self.opened_popup[filterkind] = popup

            if filterkind == 'artist':
                popup.set_size_request(350, 500)
            else:
                popup.set_size_request(250, 500)

            gtkpla = join(self.functions.datadir, 'glade', 'popupfilter.ui')
            wdwobj = gtk_builder()
            wdwobj.add_from_file(gtkpla)
            box_wdw = wdwobj.get_object('box_wdw')

            def on_tree_selection_changed(tree_selection, filterkind):
                if self.pause_update:
                    return

                rows = []
                tree_model, selected_rows = tree_selection.get_selected_rows()

                if len(selected_rows) > 0:
                    for row in selected_rows:
                        element = tree_model[row][3]

                        if filterkind == 'year':
                            years = []
                            period = element[:3]
                            i = 0
                            while i < 10:
                                years.append(str(period) + str(i))
                                i += 1

                            if len(rows) > 0:
                                for year in years:
                                    rows[0].append(year)
                            else:
                                rows.append(years)
                        else:
                            rows.append(element)

                for item in self.selected_elements[filterkind]:
                    if item not in rows:
                        # Remove this filter from the view
                        self.selected_elements[filterkind].remove(item)
                        self.aview.remove_filter_data(filterkind, item)
                        self.extensions.load_event('OnFilterAlbumView')
                    else:
                        # Item is already in the filter, ignore it
                        rows.remove(item)

                if len(selected_rows) > 0:
                    for row in rows:
                        # Add the filter to the view
                        if row not in self.selected_elements[filterkind]:
                            self.selected_elements[filterkind].append(row)
                            self.aview.add_filter_data(row, filterkind)
                            self.extensions.load_event('OnFilterAlbumView')

            def erase_all_filter(widget, tree_selection, filterkind, popup):
                tree_selection.unselect_all()

                for itemtodelete in self.aview.filter_data[filterkind]:
                    if isinstance(itemtodelete, List):
                        for item in itemtodelete:
                            self.selected_elements[filterkind].remove(item)
                            self.aview.remove_filter_data(filterkind, item)
                    else:
                        self.selected_elements[filterkind].remove(itemtodelete)
                        self.aview.remove_filter_data(filterkind, itemtodelete)

                    self.extensions.load_event('OnFilterAlbumView')
                    self.last_years_list = []

                popup.popdown()

            # Draw popup widgets
            tree_model = ListStore(Pixbuf, str, int, str)
            tree_store = wdwobj.get_object('treeview')
            tree_store.set_model(tree_model)
            tree_store.set_headers_visible(False)
            tree_selection = tree_store.get_selection()
            tree_selection.set_mode(SelectionMode.MULTIPLE)
            tree_selection.connect('changed',
                                    on_tree_selection_changed,
                                    filterkind)
            markupcell1 = CellRendererText()
            markupcell = CellRendererText()
            pixbufcell = CellRendererPixbuf()

            column = TreeViewColumn()
            pixbufcell.set_padding(0, 5)
            column.pack_start(pixbufcell, True)
            column.add_attribute(pixbufcell, 'pixbuf', 0)
            tree_store.append_column(column)

            if filterkind != 'artist':
                column.set_visible(False)

            column = TreeViewColumn()
            markupcell1.set_padding(0, 5)
            column.pack_start(markupcell1, True)
            column.add_attribute(markupcell1, 'markup', 1)

            column.set_expand(True)
            tree_store.append_column(column)

            column = TreeViewColumn()
            markupcell.set_alignment(0.5, 0.5)
            markupcell.set_padding(0, 5)
            column.pack_start(markupcell, False)
            column.add_attribute(markupcell, 'markup', 2)
            column.set_expand(False)
            tree_store.append_column(column)

            self.pause_update = True
            tree_selection = tree_store.get_selection()
            for element in (lambda filterkind:
                                self.list_genre if filterkind == 'genre' else
                               (self.list_year if filterkind == 'year' else
                                self.list_artist))(filterkind):
                eiter = tree_model.append([element[0],
                                           '<b>' + element[1] + '</b>',
                                           element[2], element[3]])

                filt_elem = self.selected_elements[filterkind]

                if filterkind == 'year' and len(filt_elem) > 0:
                    y = []
                    for ry in self.selected_elements[filterkind][0]:
                        ryn = str(ry[0:3]) + '0\'s'
                        if ryn not in y:
                            y.append(ryn)
                    filt_elem = y

                if element[3] in filt_elem:
                    tree_selection.select_iter(eiter)
            self.pause_update = False

            def search_tooltip(smodel, scolumn, skey, siter):
                content = smodel.get_value(siter, scolumn)
                if skey.lower() in content.lower():
                    return False
                else:
                    return True

            tree_store.set_search_column(3)
            tree_store.set_search_equal_func(search_tooltip)

            btn_erase = wdwobj.get_object('btn_erase')
            btn_erase.connect('clicked', erase_all_filter,
                              tree_selection, filterkind, popup)

            def on_popup_close(popover, filterkind):
                self.opened_popup[filterkind] = None

                # Change togglebutton appearnce (to make filters visible)
                btn = (lambda filterkind:
                            self.btn_genre if filterkind == 'genre' else
                           (self.btn_year if filterkind == 'year' else
                            self.btn_artist))(filterkind)

                btn.handler_block(self.btn_handlers[filterkind])
                if len(self.selected_elements[filterkind]) == 0:
                    btn.set_active(False)
                else:
                    btn.set_active(True)
                btn.handler_unblock(self.btn_handlers[filterkind])

            popup.connect('closed', on_popup_close, filterkind)
            popup.add(box_wdw)
            popup.show_all()

        # Draw filter buttons
        self.btn_handlers = {'genre': None, 'year': None, 'artist': None}

        sortwidget = self.widgets[1].get_object('sorting')
        gtkpla = join(self.functions.datadir, 'glade', 'filterbuttons.ui')
        sortwin = gtk_builder()
        sortwin.add_from_file(gtkpla)
        hbox = sortwin.get_object('box-filter')

        self.btn_genre = sortwin.get_object('filter_genre')
        lbl_genre = sortwin.get_object('lblg')
        lbl_genre.set_text(_('Genre'))
        self.btn_handlers['genre'] = self.btn_genre.connect('toggled',
                                                            show_popup_wdw,
                                                            'genre')

        self.btn_year = sortwin.get_object('filter_year')
        lbl_year = sortwin.get_object('lbly')
        lbl_year.set_text(_('Year'))
        self.btn_handlers['year'] = self.btn_year.connect('clicked',
                                                          show_popup_wdw,
                                                          'year')

        self.btn_artist = sortwin.get_object('filter_artists')
        lbl_artist = sortwin.get_object('lbla')
        lbl_artist.set_text(_('Artist'))
        self.btn_handlers['artist'] = self.btn_artist.connect('clicked',
                                                              show_popup_wdw,
                                                              'artist')

        sortwidget.add(hbox)
        self.extensions.connect('OnFilterAlbumView', self.filter_infos)

    def filter_infos(self):
        # Update button sensitivity when filter management is made
        for fk in ['genre', 'year', 'artist']:
            btn = (lambda filterkind:
                        self.btn_genre if filterkind == 'genre' else
                       (self.btn_year if filterkind == 'year' else
                        self.btn_artist))(fk)

            if fk == 'year':
                if (len(self.selected_elements[fk]) > 0 and
                    len(self.selected_elements[fk][0]) > 0):
                    btn.handler_block(self.btn_handlers[fk])
                    btn.set_active(True)
                    btn.handler_unblock(self.btn_handlers[fk])
                else:
                    btn.handler_block(self.btn_handlers[fk])
                    btn.set_active(False)
                    btn.handler_unblock(self.btn_handlers[fk])
                continue

            btn.handler_block(self.btn_handlers[fk])
            if len(self.selected_elements[fk]) > 0:
                btn.set_active(True)
            else:
                btn.set_active(False)
            btn.handler_unblock(self.btn_handlers[fk])

    def launch(self, albums_tree, songs_tree, aview):
        self.albums_tree = albums_tree
        self.songs_tree = songs_tree
        self.aview = aview

        self.widgets_periods = []
        self.widgets_genre = []
        self.widgets_genre_todisable = None

        album_data = {}

        stats_genre = {}
        data_genre = []

        stats_year = {}
        data_year = []

        stats_artists = {}
        data_artists = []

        fnf = join(self.functions.datadir, 'image', 'logo_head_big.png')
        pxbf_nopicture = Pixbuf.new_from_file_at_scale(fnf, 48, 48, True)

        # Gather data
        for item in self.albums_tree:
            item_artist = item['artist']
            item_album = item['album']

            if item_artist not in album_data.keys():
                album_data[item_artist] = {}
                data_artists.append(item_artist)

            if item_artist not in stats_artists:
                stats_artists[item_artist] = 1
            else:
                stats_artists[item_artist] += 1

            album_data[item_artist][item_album] = {}

            album = Album(item_artist, item_album, self.songs_tree)

            album_genre = ''
            album_year = ''

            for sng in album.tracks:
                if album_genre == '':
                    album_genre = sng.genre
                    if sng.genre in stats_genre:
                        stats_genre[sng.genre] += 1
                    else:
                        stats_genre[sng.genre] = 1

                if album_year == '':
                    album_year = sng.year
                    if sng.year in stats_year:
                        stats_year[sng.year] += 1
                    else:
                        stats_year[sng.year] = 1

            if album_genre != '' and album_genre not in data_genre:
                data_genre.append(album_genre)

            if album_year != '' and album_year not in data_year:
                data_year.append(album_year)

            album_data[item_artist][item_album]['genre'] = album_genre
            album_data[item_artist][item_album]['year'] = album_year

        # Populate genre page
        data_genre.sort()
        for genre in data_genre :
            self.list_genre.append([
                pxbf_nopicture,
                self.functions.view_encode(genre),
                stats_genre[genre],
                genre
            ])

        # Process years
        data_year.sort()
        sorted_data_time = []
        sorted_data_stats = {}

        for year in data_year:
            try:
                dec = int(year[:3])
            except ValueError:
                continue

            txt = str(dec) + '0\'s'
            sta = stats_year[year]

            if txt in sorted_data_stats:
                sorted_data_stats[txt] += sta
            else:
                sorted_data_time.append(txt)
                sorted_data_stats[txt] = sta

        # Populate year page
        i = 0
        for year in sorted_data_time:
            self.list_year.append([
                pxbf_nopicture,
                str(year),
                sorted_data_stats[year],
                year
            ])

        # Populate artists page
        data_artists.sort()
        for artist in data_artists :
            pic = join(self.userconf.datadir, 'modules', 'explorer',
                       'artists', self.functions.get_hash(artist, 'picture'))

            try:
                if isfile(pic):
                    pxbf = Pixbuf.new_from_file_at_scale(pic, 48, 48, True)
                else:
                    pxbf = pxbf_nopicture
            except GLIBError:
                pxbf = pxbf_nopicture

            self.list_artist.append([
                pxbf,
                self.functions.view_encode(artist),
                stats_artists[artist],
                artist
            ])

        self.aview.generate_filter_data(album_data)
        self.extensions.load_event('OnFilterAlbumView')
