# -*- coding: utf-8 -*-

# Bluemindo: Ergonomic and modern music player designed for audiophiles.
# Copyright (C) 2007-2016  Erwan Briand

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
                               IconSize, ScrolledWindow, VBox, Label)
from gi.repository.Gio import ThemedIcon
from gi.repository.Pango import EllipsizeMode
from os.path import join

from common.functions import Functions
from common.config import ConfigLoader

from models.album import Album

class Filter:
    def __init__(self, widgets, aview):
        self.widgets = widgets

        self.functions = Functions()
        self.userconf = ConfigLoader()

        # GUI
        self.filter_box = self.widgets[1].get_object('box8')
        self.filter_nbook = Notebook()
        self.filter_nbook.set_margin_bottom(2)
        self.filter_box.add(self.filter_nbook)

        self.filter_page_genre = VButtonBox(spacing=5)
        self.filter_page_genre.set_border_width(10)
        icon = ThemedIcon(name='edit-find-replace-symbolic')
        image = Image.new_from_gicon(icon, IconSize.SMALL_TOOLBAR)
        image.set_margin_top(12)
        image.set_margin_bottom(9)
        filter_genre_wdw = ScrolledWindow(expand=False)
        filter_genre_wdw.add(self.filter_page_genre)
        filter_genre_wdw.set_size_request(150, -1)
        filter_genre_wdw.set_hexpand(False)
        filter_genre_wdw.set_vexpand(True)
        self.filter_nbook.append_page(filter_genre_wdw, image)

        self.filter_page_year = VButtonBox(spacing=5)
        self.filter_page_year.set_border_width(10)
        icon = ThemedIcon(name='x-office-calendar-symbolic')
        image = Image.new_from_gicon(icon, IconSize.SMALL_TOOLBAR)
        filter_year_wdw = ScrolledWindow(expand=False)
        filter_year_wdw.add(self.filter_page_year)
        filter_year_wdw.set_size_request(150, -1)
        filter_year_wdw.set_hexpand(False)
        filter_year_wdw.set_vexpand(True)
        self.filter_nbook.append_page(filter_year_wdw, image)

        self.filter_box.show_all()


    def launch(self, albums_tree, songs_tree, aview):
        self.albums_tree = albums_tree
        self.songs_tree = songs_tree
        self.aview = aview

        album_data = {}
        stats_genre = {}
        data_genre = []
        stats_year = {}
        data_year = []

        # Gather data
        for item in self.albums_tree:
            item_artist = item['artist']
            item_album = item['album']

            if item_artist not in album_data.keys():
                album_data[item_artist] = {}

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

        # Populate genre notepad page
        data_genre.sort()
        i = 0
        for genre in data_genre:
            button = ToggleButton(expand=False)
            button.set_size_request(120, -1)
            button_box = VBox()
            label = Label()
            label.set_ellipsize(EllipsizeMode.END)
            label.set_markup('<b>' + genre + '</b>')
            label.set_xalign(0)
            button_box.add(label)

            label = Label()
            stat = _('%d discs' % stats_genre[genre])
            label.set_markup('<small><i>' + stat + '</i></small>')
            label.set_xalign(0)
            button_box.add(label)

            button.connect('clicked', self.on_filter_clicked, 'g', genre)

            button.add(button_box)
            button.show_all()
            self.filter_page_genre.add(button)

            i += 1

        # Populate year notepad page
        data_year.sort()
        i = 0
        for year in data_year:
            button = ToggleButton(expand=False)
            button.set_size_request(120, -1)
            button_box = VBox()
            label = Label()
            label.set_ellipsize(EllipsizeMode.END)
            label.set_markup('<b>' + str(year) + '</b>')
            label.set_xalign(0)
            button_box.add(label)

            label = Label()
            stat = _('%d discs' % stats_year[year])
            label.set_markup('<small><i>' + stat + '</i></small>')
            label.set_xalign(0)
            button_box.add(label)

            button.connect('clicked', self.on_filter_clicked, 'y', year)

            button.add(button_box)
            button.show_all()
            self.filter_page_year.add(button)

            i += 1




        self.aview.generate_filter_data(album_data)

    def on_filter_clicked(self, widget, filter_type, filter_value):
        if filter_type == 'g':
            if widget.get_active():
                self.aview.add_filter_data(filter_value, 'genre')
            else:
                self.aview.remove_filter_data('genre', filter_value)
        elif filter_type == 'y':
            if widget.get_active():
                self.aview.add_filter_data(filter_value, 'year')
            else:
                self.aview.remove_filter_data('year', filter_value)
