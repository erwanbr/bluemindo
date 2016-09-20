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
                               IconSize, ScrolledWindow, VBox, Label, HBox,
                               STYLE_CLASS_SUGGESTED_ACTION, ButtonBoxStyle,
                               Box, Orientation, ReliefStyle, Toolbar, ToolItem,
                               Button)
from gi.repository.Gio import ThemedIcon
from gi.repository.Pango import EllipsizeMode
from os.path import join

from common.functions import Functions
from common.config import ConfigLoader

from models.album import Album

from modules.explorer.configuration import Configuration

class Filter:
    def __init__(self, widgets, aview, extensions):
        self.widgets = widgets
        self.aview = aview
        self.extensions = extensions

        self.functions = Functions()
        self.userconf = ConfigLoader()

        self.max_album_session = None

        # GUI
        self.filter_box = self.widgets[1].get_object('box8')
        self.filter_nbook = Notebook()
        self.filter_box.add(self.filter_nbook)

        self.filter_page_genre = VButtonBox(spacing=5)
        self.filter_page_genre.set_border_width(10)
        self.filter_page_genre.set_layout(ButtonBoxStyle.START)
        icon = ThemedIcon(name='edit-find-replace-symbolic')
        image = Image.new_from_gicon(icon, IconSize.SMALL_TOOLBAR)
        image.set_margin_top(12)
        image.set_margin_bottom(9)
        filter_genre_wdw = ScrolledWindow(expand=False)
        filter_genre_wdw.add(self.filter_page_genre)
        filter_genre_wdw.set_size_request(170, -1)
        filter_genre_wdw.set_hexpand(False)
        filter_genre_wdw.set_vexpand(True)
        self.filter_nbook.append_page(filter_genre_wdw, image)

        self.filter_page_year = VButtonBox(spacing=5)
        self.filter_page_year.set_border_width(10)
        self.filter_page_year.set_layout(ButtonBoxStyle.START)
        icon = ThemedIcon(name='x-office-calendar-symbolic')
        image = Image.new_from_gicon(icon, IconSize.SMALL_TOOLBAR)
        filter_year_wdw = ScrolledWindow(expand=False)
        filter_year_wdw.add(self.filter_page_year)
        filter_year_wdw.set_size_request(170, -1)
        filter_year_wdw.set_hexpand(False)
        filter_year_wdw.set_vexpand(True)
        self.filter_nbook.append_page(filter_year_wdw, image)

        notepad_config = Box(orientation=Orientation.VERTICAL, spacing=5)
        notepad_config.set_border_width(10)
        icon = ThemedIcon(name='preferences-system-symbolic')
        image = Image.new_from_gicon(icon, IconSize.SMALL_TOOLBAR)
        config_wdw = ScrolledWindow(expand=False)
        config_wdw.add(notepad_config)
        config_wdw.set_size_request(170, -1)
        config_wdw.set_hexpand(False)
        config_wdw.set_vexpand(True)
        self.filter_nbook.append_page(config_wdw, image)

        Configuration(widgets, config_wdw, notepad_config)

        toolbar = Toolbar(expand=False)
        titem = ToolItem()
        ina = 'edit-delete-symbolic'
        self.filter_btn = Button.new_from_icon_name(ina, IconSize.SMALL_TOOLBAR)
        self.filter_btn.set_relief(ReliefStyle.NONE)
        self.filter_btn.set_sensitive(False)
        titem.add(self.filter_btn)
        toolbar.insert(titem, 0)
        titema = ToolItem()
        self.filter_lbl = Label()
        self.filter_lbl.set_xalign(0)
        self.filter_lbl.set_margin_left(10)
        titema.add(self.filter_lbl)
        toolbar.insert(titema, 1)
        self.filter_box.add(toolbar)

        self.filter_box.show_all()

        self.extensions.connect('OnFilterAlbumView', self.filter_infos)

    def filter_infos(self):
        number = '<b>' + str(len(self.aview.albumview.get_model())) + '</b>'
        self.filter_lbl.set_markup(_('{0} discs').format(number))

        self.filter_btn.set_sensitive(False)

        if self.max_album_session is None:
            self.max_album_session = number
        else:
            if number < self.max_album_session:
                self.filter_btn.set_sensitive(True)


    def launch(self, albums_tree, songs_tree, aview):
        self.albums_tree = albums_tree
        self.songs_tree = songs_tree
        self.aview = aview

        self.widgets_periods = []
        self.widgets_genre = []
        self.widgets_genre_todisable = None

        childg = self.filter_page_genre.get_children()
        for wdg in childg:
            self.filter_page_genre.remove(wdg)

        childy = self.filter_page_year.get_children()
        for wdg in childy:
            self.filter_page_year.remove(wdg)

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
            hb = HBox()

            add_button = ToggleButton(expand=False)
            add_button.set_size_request(20, -1)
            add_button.set_relief(ReliefStyle.NONE)
            icon = ThemedIcon(name='list-add-symbolic')
            image = Image.new_from_gicon(icon, IconSize.SMALL_TOOLBAR)
            image.set_margin_top(0)
            image.set_margin_bottom(0)
            image.set_margin_left(0)
            image.set_margin_right(0)
            add_button.set_image(image)
            add_button.get_style_context().add_class(STYLE_CLASS_SUGGESTED_ACTION)

            self.widgets_genre.append(add_button)
            add_button.connect('clicked', self.on_filter_clicked, 'g+', genre)

            button = ToggleButton(expand=False)
            button.set_size_request(120, -1)
            button.set_margin_right(2)
            button.set_relief(ReliefStyle.NONE)
            button_box = VBox()
            label = Label()
            label.set_max_width_chars(13)
            label.set_ellipsize(EllipsizeMode.END)
            egenre = self.functions.view_encode(genre)
            label.set_markup('<span size="medium"><b>' + egenre + '</b></span>')
            label.set_xalign(0)
            button_box.add(label)

            label = Label()
            stat = _('%d discs' % stats_genre[genre])
            label.set_markup('<span size="small"><i>' + stat + '</i></span>')
            label.set_xalign(0)
            button_box.add(label)

            self.widgets_genre.append(button)
            button.connect('clicked', self.on_filter_clicked, 'g-', genre)

            button.add(button_box)

            hb.add(add_button)
            hb.add(button)
            hb.show_all()
            self.filter_page_genre.add(hb)

            i += 1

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

        # Populate year notepad page
        i = 0
        for year in sorted_data_time:
            button = ToggleButton(expand=False)
            button.set_size_request(156, -1)
            button_box = VBox()
            label = Label()
            label.set_ellipsize(EllipsizeMode.END)
            label.set_markup('<span size="medium"><b>' + str(year) + '</b></span>')
            label.set_xalign(0)
            button_box.add(label)

            label = Label()
            stat = _('%d discs' % sorted_data_stats[year])
            label.set_markup('<span size="small"><i>' + stat + '</i></span>')
            label.set_xalign(0)
            button_box.add(label)

            self.widgets_periods.append(button)
            button.connect('clicked', self.on_filter_clicked, 'y', year)

            button.add(button_box)
            button.show_all()
            self.filter_page_year.add(button)

            i += 1

        self.aview.generate_filter_data(album_data)
        self.extensions.load_event('OnFilterAlbumView')

    def on_filter_clicked(self, widget, filter_type, filter_value):
        if filter_type == 'g+':
            # Filter type: multiple genres
            if widget.get_active():
                self.aview.add_filter_data(filter_value, 'genre')
                self.extensions.load_event('OnFilterAlbumView')

                if self.widgets_genre_todisable is not None:
                    self.widgets_genre_todisable.set_active(False)
            else:
                self.aview.remove_filter_data('genre', filter_value)
                self.extensions.load_event('OnFilterAlbumView')
        elif filter_type == 'g-':
            # Filter type: only one genre
            if widget.get_active():
                self.aview.add_filter_data(filter_value, 'genre-onlyone')
                self.extensions.load_event('OnFilterAlbumView')

                self.widgets_genre_todisable = widget
                for wdg in self.widgets_genre:
                    if wdg != widget and wdg.get_active():
                        wdg.set_active(False)
            else:
                self.aview.remove_filter_data('genre', filter_value)
                self.extensions.load_event('OnFilterAlbumView')
        elif filter_type == 'y':
            # Filter type: years
            if widget.get_active():
                years = []
                period = filter_value[:3]
                i = 0
                while i < 10:
                    years.append(str(period) + str(i))
                    i += 1

                for wdg in self.widgets_periods:
                    if wdg != widget and wdg.get_active():
                        wdg.set_active(False)

                self.aview.add_filter_data(years, 'year')
                self.extensions.load_event('OnFilterAlbumView')
            else:
                self.aview.remove_filter_data('year', filter_value)
                self.extensions.load_event('OnFilterAlbumView')
