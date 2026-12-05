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
from os.path import join, isfile
from typing import List

from gi.repository import Gio, GObject, Gtk, Pango

from bluemindo.common.functions import Functions, default_cover, load_texture
from bluemindo.common.config import ConfigLoader


FILTER_KINDS = ('genre', 'year', 'artist')


class FilterItem(GObject.Object):
    """A genre, a decade or an artist that can filter albums."""

    __gtype_name__ = 'BluemindoFilterItem'

    def __init__(self, picture, name, count, value, picture_path=None):
        super().__init__()
        self.picture = picture
        self.picture_path = picture_path
        self.name = name
        self.count = count
        self.value = value


class Filter:
    def __init__(self, window, aview, extensions):
        self.window = window
        self.aview = aview
        self.extensions = extensions

        self.functions = Functions()
        self.userconf = ConfigLoader()
        self.pxbf_nopicture = None

        self.list_artist = []
        self.list_year = []
        self.list_genre = []
        self.pause_update = False

        self.selected_elements = {'genre': [],
                                  'year': [],
                                  'artist': []}

        # Draw filter buttons
        self.buttons = {}
        self.models = {}
        self.selections = {}
        self.listviews = {}
        labels = {'genre': _('Genre'), 'year': _('Year'),
                  'artist': _('Artist')}

        for filterkind in FILTER_KINDS:
            button = Gtk.MenuButton(label=labels[filterkind],
                                    always_show_arrow=True)
            button.set_popover(self.create_popover(filterkind))
            # The filters now sit at the bottom of the window: open their
            # list upwards and point the arrow in the same direction.
            # MenuButton.set_popover() resets the popover position, so this
            # must be done after it.
            button.set_direction(Gtk.ArrowType.UP)
            self.window.filter_box.append(button)
            self.buttons[filterkind] = button

        self.extensions.connect('OnFilterAlbumView', self.filter_infos)

    def create_popover(self, filterkind):
        """Create the popover listing the elements of a filter."""
        model = Gio.ListStore(item_type=FilterItem)
        self.models[filterkind] = model

        search = Gtk.SearchEntry(placeholder_text=_('Search'))

        def search_match(item):
            return search.get_text().lower() in item.name.lower()

        search_filter = Gtk.CustomFilter.new(search_match)
        search.connect('search-changed', lambda entry: search_filter.changed(
            Gtk.FilterChange.DIFFERENT))

        filtered = Gtk.FilterListModel(model=model, filter=search_filter)
        selection = Gtk.MultiSelection(model=filtered)
        selection.connect('selection-changed', self.on_selection_changed,
                          filterkind)
        self.selections[filterkind] = selection

        factory = Gtk.SignalListItemFactory()
        factory.connect('setup', self.on_setup_row, filterkind)
        factory.connect('bind', self.on_bind_row)

        # Do not attach the model yet: a hidden ListView still binds
        # rows and loads their pictures. Attach it when the popover is
        # shown, so artist pictures are loaded lazily.
        listview = Gtk.ListView(factory=factory)
        listview.add_css_class('navigation-sidebar')
        self.listviews[filterkind] = listview

        btn_erase = Gtk.Button(label=_('Clear'))
        btn_erase.connect('clicked', self.erase_all_filter, filterkind)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.append(search)
        box.append(Gtk.ScrolledWindow(
            child=listview, vexpand=True,
            hscrollbar_policy=Gtk.PolicyType.NEVER,
            min_content_height=420,
            min_content_width=320 if filterkind == 'artist' else 220))
        box.append(btn_erase)

        popover = Gtk.Popover(child=box)

        def on_show(popover):
            self.listviews[filterkind].set_model(self.selections[filterkind])
            search.grab_focus()

        def on_hide(popover):
            self.listviews[filterkind].set_model(None)

        popover.connect('show', on_show)
        popover.connect('hide', on_hide)
        return popover

    def on_setup_row(self, factory, list_item, filterkind):
        box = Gtk.Box(spacing=12)
        if filterkind == 'artist':
            picture = Gtk.Image(pixel_size=40)
            picture.add_css_class('album-cover')
            box.append(picture)

        label = Gtk.Label(xalign=0, hexpand=True,
                          ellipsize=Pango.EllipsizeMode.END)
        label.add_css_class('heading')
        box.append(label)

        count = Gtk.Label()
        count.add_css_class('dim-label')
        count.add_css_class('numeric')
        box.append(count)

        list_item.set_child(box)

    def on_bind_row(self, factory, list_item):
        item = list_item.get_item()
        widgets = list(list_item.get_child())
        if len(widgets) == 3:
            # Artist pictures are loaded only when the row becomes
            # visible: loading hundreds of them at startup blocked the
            # main thread for about a second.
            picture = item.picture
            if picture is None and item.picture_path is not None:
                if isfile(item.picture_path):
                    picture = load_texture(item.picture_path, 48, 48)
                    if picture is not None:
                        item.picture = picture
            widgets[0].set_from_paintable(picture or self.pxbf_nopicture)
        widgets[-2].set_text(item.name)
        widgets[-1].set_text(str(item.count))

    def on_selection_changed(self, selection, position, n_items, filterkind):
        if self.pause_update:
            return

        # Get the selected elements, including the ones hidden by the search
        visible = selection.get_model()
        visible_values = [visible.get_item(i).value
                          for i in range(visible.get_n_items())]
        selected_values = [value for value in self.selected_values(filterkind)
                           if value not in visible_values]
        for i in range(visible.get_n_items()):
            if selection.is_selected(i):
                selected_values.append(visible.get_item(i).value)

        rows = []
        for element in selected_values:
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

        for item in list(self.selected_elements[filterkind]):
            if item not in rows:
                # Remove this filter from the view
                self.selected_elements[filterkind].remove(item)
                self.aview.remove_filter_data(filterkind, item)
                self.extensions.load_event('OnFilterAlbumView')
            else:
                # Item is already in the filter, ignore it
                rows.remove(item)

        for row in rows:
            # Add the filter to the view
            if row not in self.selected_elements[filterkind]:
                self.selected_elements[filterkind].append(row)
                self.aview.add_filter_data(row, filterkind)
                self.extensions.load_event('OnFilterAlbumView')

    def erase_all_filter(self, widget, filterkind):
        self.pause_update = True
        self.selections[filterkind].unselect_all()
        self.pause_update = False

        for itemtodelete in list(self.aview.filter_data[filterkind]):
            if isinstance(itemtodelete, List):
                for item in itemtodelete:
                    self.selected_elements[filterkind].remove(item)
                    self.aview.remove_filter_data(filterkind, item)
            elif filterkind == 'year':
                self.selected_elements[filterkind] = []
                self.aview.remove_filter_data(filterkind)
            else:
                self.selected_elements[filterkind].remove(itemtodelete)
                self.aview.remove_filter_data(filterkind, itemtodelete)

        self.extensions.load_event('OnFilterAlbumView')
        self.buttons[filterkind].popdown()

    def selected_values(self, filterkind):
        """Return the values selected in a filter list."""
        filt_elem = self.selected_elements[filterkind]

        if filterkind == 'year' and len(filt_elem) > 0:
            y = []
            for ry in self.selected_elements[filterkind][0]:
                ryn = str(ry[0:3]) + '0\'s'
                if ryn not in y:
                    y.append(ryn)
            filt_elem = y

        return filt_elem

    def filter_infos(self):
        # Update buttons and lists when filter management is made
        self.pause_update = True

        for fk in FILTER_KINDS:
            btn = self.buttons[fk]
            selected = self.selected_values(fk)

            if fk == 'year':
                active = (len(self.selected_elements[fk]) > 0 and
                          len(self.selected_elements[fk][0]) > 0)
            else:
                active = len(self.selected_elements[fk]) > 0

            if active:
                btn.add_css_class('accent')
            else:
                btn.remove_css_class('accent')

            # Synchronize the selection of the list
            selection = self.selections[fk]
            visible = selection.get_model()
            for i in range(visible.get_n_items()):
                should_select = visible.get_item(i).value in selected
                if should_select != selection.is_selected(i):
                    if should_select:
                        selection.select_item(i, False)
                    else:
                        selection.unselect_item(i)

        self.pause_update = False

    def launch(self, albums_tree, songs_tree, aview):
        self.albums_tree = albums_tree
        self.songs_tree = songs_tree
        self.aview = aview

        self.list_artist = []
        self.list_year = []
        self.list_genre = []

        album_data = {}

        stats_genre = {}
        data_genre = []

        stats_year = {}
        data_year = []

        stats_artists = {}
        data_artists = []

        pxbf_nopicture = default_cover()
        self.pxbf_nopicture = pxbf_nopicture

        # Gather data
        for album_id, item in enumerate(self.albums_tree):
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

            # Reuse the Album objects built by AlbumsView instead of
            # rebuilding every Song (and hitting SQLite for each) again.
            album = self.aview.albums[album_id]
            album_genre = album.genre
            album_year = album.year

            if album_genre != '':
                if album_genre in stats_genre:
                    stats_genre[album_genre] += 1
                else:
                    stats_genre[album_genre] = 1

            if album_year != '':
                if album_year in stats_year:
                    stats_year[album_year] += 1
                else:
                    stats_year[album_year] = 1

            if album_genre != '' and album_genre not in data_genre:
                data_genre.append(album_genre)

            if album_year != '' and album_year not in data_year:
                data_year.append(album_year)

            album_data[item_artist][item_album]['genre'] = album_genre
            album_data[item_artist][item_album]['year'] = album_year

        # Populate genre page
        data_genre.sort()
        for genre in data_genre:
            self.list_genre.append(FilterItem(pxbf_nopicture, genre,
                                              stats_genre[genre], genre))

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
        for year in sorted_data_time:
            self.list_year.append(FilterItem(pxbf_nopicture, str(year),
                                             sorted_data_stats[year], year))

        # Populate artists page
        data_artists.sort(key=str.lower)
        for artist in data_artists:
            pic = join(self.userconf.datadir, 'modules', 'explorer',
                       'artists', self.functions.get_hash(artist, 'picture'))

            self.list_artist.append(FilterItem(None, artist,
                                               stats_artists[artist], artist,
                                               picture_path=pic))

        self.pause_update = True
        for filterkind, elements in (('genre', self.list_genre),
                                     ('year', self.list_year),
                                     ('artist', self.list_artist)):
            model = self.models[filterkind]
            model.splice(0, model.get_n_items(), elements)
        self.pause_update = False

        self.aview.generate_filter_data(album_data)
        self.extensions.load_event('OnFilterAlbumView')
