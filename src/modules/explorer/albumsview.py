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

from concurrent.futures import ThreadPoolExecutor
from hashlib import md5
from os.path import join, isfile
from shutil import copyfile
from time import monotonic

from gi.repository import Gdk, Gio, GLib, GObject, Gtk, Pango

from bluemindo.common.functions import Functions, default_cover, load_texture
from bluemindo.common.config import ConfigLoader
from bluemindo.modules.explorer.albumpopover import AlbumPopover
from bluemindo.widgets import CoverPicture

from bluemindo.models.album import Album

COVER_SIZE = 150

# Textures kept in memory for the covers that are not visible
COVER_CACHE_SIZE = 256


class AlbumItem(GObject.Object):
    """An album shown in the albums view."""

    __gtype_name__ = 'BluemindoAlbumItem'

    name = GObject.Property(type=str, default='')
    artist = GObject.Property(type=str, default='')
    album_id = GObject.Property(type=int, default=0)
    genre = GObject.Property(type=str, default='')
    year = GObject.Property(type=str, default='')
    added = GObject.Property(type=int, default=0)
    paintable = GObject.Property(type=Gdk.Paintable)
    cover_file = GObject.Property(type=str, default='')
    cover_loaded = GObject.Property(type=bool, default=False)


class AlbumsView:
    def __init__(self, window, extensions):
        self.window = window
        self.extensions = extensions

        self.functions = Functions()
        self.userconf = ConfigLoader()
        self.double_clicked = 0
        self.cells = {}
        self.albums = {}
        self.album_nf = []
        self.sort_key = 'artist'
        self.cover_loader = ThreadPoolExecutor(max_workers=4)
        self.cover_cache = {}

        # Create the albums model, filtered and sorted
        self.albummodel = Gio.ListStore(item_type=AlbumItem)
        self.albumfilter = Gtk.CustomFilter.new(self.filter_visible)
        filtered = Gtk.FilterListModel(model=self.albummodel,
                                       filter=self.albumfilter)
        self.albumsorter = Gtk.CustomSorter.new(self.compare_albums)
        self.sorted_model = Gtk.SortListModel(model=filtered,
                                              sorter=self.albumsorter)

        self.remove_filter_data()
        self.matched = False

        # Create the GridView
        factory = Gtk.SignalListItemFactory()
        factory.connect('setup', self.on_setup_cell)
        factory.connect('bind', self.on_bind_cell)
        factory.connect('unbind', self.on_unbind_cell)

        self.albumview = Gtk.GridView(
            model=Gtk.NoSelection(model=self.sorted_model),
            factory=factory, max_columns=30, min_columns=1,
            single_click_activate=False)
        self.albumview.add_css_class('albums-view')
        self.albumview.connect('activate', self.on_activate)

        self.wdw_albumview = Gtk.ScrolledWindow(
            child=self.albumview, vexpand=True,
            hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.window.albums_box.append(self.wdw_albumview)

    def filter_visible(self, item):
        usrf = self.window.search_entry.get_text()
        search_a = item.name
        search_b = item.artist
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
        if len(fdg) > 0 and not item.genre in fdg:
            pre_result = False

        # Filter results by years
        if len(fdy) > 0 and not item.year in fdy:
            pre_result = False

        # Filter results by artists
        if len(fda) > 0 and not item.artist in fda:
            pre_result = False

        # Return the final result
        return pre_result

    def compare_albums(self, item_a, item_b, data=None):
        if self.sort_key == 'album':
            key_a = (item_a.name.lower(), item_a.artist.lower())
            key_b = (item_b.name.lower(), item_b.artist.lower())
        elif self.sort_key == 'year':
            key_a = (item_a.year, item_a.artist.lower(), item_a.name.lower())
            key_b = (item_b.year, item_b.artist.lower(), item_b.name.lower())
        elif self.sort_key == 'added':
            key_a = (-item_a.added, item_a.artist.lower(),
                     item_a.name.lower())
            key_b = (-item_b.added, item_b.artist.lower(),
                     item_b.name.lower())
        else:
            key_a = (item_a.artist.lower(), item_a.name.lower())
            key_b = (item_b.artist.lower(), item_b.name.lower())

        return (key_a > key_b) - (key_a < key_b)

    def set_sort_key(self, sort_key):
        """Order albums by `artist`, `album`, `year` or `added`."""
        self.sort_key = sort_key
        self.albumsorter.changed(Gtk.SorterChange.DIFFERENT)
        if sort_key == 'added':
            # Sorting keeps the anchor album visible. Wait for the reorder,
            # then scroll to the first album, i.e. the newest one.
            GLib.idle_add(self.scroll_albums_to_top)

    def scroll_albums_to_top(self):
        """Move the album wall to its first (newest) album."""
        if self.sort_key == 'added' and self.sorted_model.get_n_items():
            self.albumview.scroll_to(0, Gtk.ListScrollFlags.NONE, None)
        return False

    def refilter(self):
        self.albumfilter.changed(Gtk.FilterChange.DIFFERENT)

    def get_visible_count(self):
        return self.sorted_model.get_n_items()

    def on_setup_cell(self, factory, list_item):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                      margin_top=6, margin_bottom=6, margin_start=6,
                      margin_end=6)
        picture = CoverPicture(width_request=COVER_SIZE,
                               height_request=COVER_SIZE)
        picture.add_css_class('album-cover')
        box.append(picture)

        title = Gtk.Label(ellipsize=Pango.EllipsizeMode.END,
                          max_width_chars=18, width_chars=18)
        title.add_css_class('heading')
        box.append(title)

        artist = Gtk.Label(ellipsize=Pango.EllipsizeMode.END,
                           max_width_chars=18, width_chars=18)
        artist.add_css_class('dim-label')
        box.append(artist)

        # A single click shows the album, a double click plays it
        click = Gtk.GestureClick()
        click.connect('pressed', self.on_cell_pressed, list_item)
        box.add_controller(click)

        list_item.set_child(box)

    def on_bind_cell(self, factory, list_item):
        item = list_item.get_item()
        box = list_item.get_child()
        picture, title, artist = list(box)

        title.set_text(item.name)
        artist.set_text(item.artist)
        picture.set_label(item.name + ' — ' + item.artist)
        box.set_tooltip_text(item.name + '\n' + item.artist)
        list_item.binding = item.bind_property(
            'paintable', picture, 'paintable',
            GObject.BindingFlags.SYNC_CREATE)
        self.cells[item.album_id] = box

        if not item.cover_loaded and item.cover_file:
            self.load_cover(item, item.cover_file)

    def on_unbind_cell(self, factory, list_item):
        item = list_item.get_item()
        list_item.binding.unbind()

        # Release the texture of the cells that leave the screen: the
        # cache keeps the most recent ones, so scrolling back is cheap.
        if item.cover_file:
            item.paintable = None
            item.cover_loaded = False

        if self.cells.get(item.album_id) is list_item.get_child():
            del self.cells[item.album_id]

    def on_cell_pressed(self, gesture, n_press, x, y, list_item):
        item = list_item.get_item()
        if item is None:
            return

        album_obj = self.albums[item.album_id]
        if n_press == 2:
            # Handle double clicks
            self.double_clicked = monotonic()
            self.play(album_obj)
        elif n_press == 1:
            box = list_item.get_child()
            settings = Gtk.Settings.get_default()
            delay = settings.props.gtk_double_click_time

            def show_album():
                # Do not show the album if it was double clicked
                if (monotonic() - self.double_clicked > delay / 1000 and
                        list_item.get_item() is item):
                    self.show_album(album_obj, box)
                return False

            GLib.timeout_add(delay, show_album)

    def on_activate(self, gridview, position):
        # The keyboard activation shows the album
        if monotonic() - self.double_clicked < 1:
            return

        item = self.sorted_model.get_item(position)
        self.show_album(self.albums[item.album_id],
                        self.cells.get(item.album_id, self.albumview))

    def populate_albums(self, albums_tree, albums, songs_tree, search):
        self.albums_tree = albums_tree
        self.albums = albums
        self.songs_tree = songs_tree
        self.search = search

        # Clear the model first
        self.album_nf = []
        self.cover_loader.shutdown(wait=False, cancel_futures=True)
        self.cover_loader = ThreadPoolExecutor(max_workers=4)
        self.cover_cache = {}

        album_id = 0
        items = []
        nocover = default_cover()
        bdir = join(self.userconf.datadir, 'modules', 'player', 'covers')

        # Show albums in the main explorer view
        for alb in self.albums_tree:
            album = alb['album']
            artist = alb['artist']

            self.albums[album_id] = Album(
                artist, album, self.songs_tree,
                cover_artist=alb.get('cover_artist', artist))

            item = AlbumItem(name=album, artist=artist, album_id=album_id,
                             year=self.albums[album_id].year,
                             genre=self.albums[album_id].genre,
                             added=alb.get('added', 0))
            items.append(item)

            cover = join(bdir, self.functions.get_hash(
                album, self.albums[album_id].cover_artist))
            if isfile(cover):
                # Decoded when the cell is bound, so that a large library
                # does not load every cover at startup.
                item.cover_file = cover
            else:
                item.paintable = nocover
                item.cover_loaded = True
                self.album_nf.append([cover, item, None])

            album_id += 1

        self.albummodel.splice(0, self.albummodel.get_n_items(), items)

        # Check if we have to regenerate thumbnail (cover not found at startup)
        if len(self.album_nf) > 0:
            def regenerate_thumb():
                new_album = []

                for alb in self.album_nf:
                    if isfile(alb[0]):
                        with open(alb[0], 'rb') as cover_file:
                            cover_md5 = md5(cover_file.read()).hexdigest()

                        if alb[2] == None or alb[2] != cover_md5:
                            self.load_cover(alb[1], alb[0])
                            alb[2] = cover_md5
                            new_album.append(alb)
                    else:
                        new_album.append(alb)

                if len(new_album) > 0:
                    self.album_nf = new_album
                    return True

                return False

            GLib.timeout_add_seconds(15, regenerate_thumb)

    def load_cover(self, item, cover):
        """Load the cover of an album in a thread, then show it."""
        cached = self.cover_cache.get(cover)
        if cached is not None:
            self.set_item_cover(item, cover, cached)
            return

        def load():
            texture = load_texture(cover, COVER_SIZE, COVER_SIZE)
            GLib.idle_add(self.set_item_cover, item, cover, texture)

        self.cover_loader.submit(load)

    def set_item_cover(self, item, cover, texture):
        """Show a loaded cover and remember it for the next cells."""
        item.cover_file = cover
        item.paintable = texture or default_cover()
        item.cover_loaded = True

        if texture is not None:
            self.cover_cache[cover] = texture
            if len(self.cover_cache) > COVER_CACHE_SIZE:
                self.cover_cache.pop(next(iter(self.cover_cache)))

        return False

    def set_album_cover(self, album_obj, filename):
        """Use a picture file as the cover of an album."""
        datadir = self.userconf.datadir
        hash_a = self.functions.get_hash(album_obj.name,
                                          album_obj.cover_artist)
        album_file = join(datadir, 'modules', 'player', 'covers', hash_a)

        copyfile(filename, album_file)
        self.cover_cache.pop(album_file, None)

        if getattr(self, 'search', None) is not None:
            self.search.invalidate_picture(album_file)

        for item in self.albummodel:
            if item.artist == album_obj.artist and item.name == album_obj.name:
                self.load_cover(item, album_file)

    def on_album_matched(self, album):
        for item in self.albummodel:
            if item.artist == album.artist and item.name == album.name:
                # The search entry is at the bottom of the window: open the
                # album above it, where the completion popover was.
                self.show_album(album, self.window.search_entry,
                                Gtk.PositionType.TOP)

    def show_album(self, album_obj, widget, position=None):
        """Show the album in a popover, pointing to the given widget."""
        if widget is None or widget.get_root() is None:
            # The widget left the window (e.g. the view was rebuilt)
            return

        popup = AlbumPopover(self, album_obj)
        if position is not None:
            popup.set_position(position)
        popup.set_parent(widget)

        def on_closed(popover):
            GLib.idle_add(popover.unparent)

        popup.connect('closed', on_closed)
        popup.popup()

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
            artist = element.artist
            album = element.name

            datalb = album_data[artist][album]
            element.genre = datalb['genre']
            element.year = datalb['year']

    def add_filter_data(self, value, field):
        if field == 'year':
            self.filter_data[field] = value
        else:
            self.filter_data[field].append(value)

        self.refilter()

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

        if hasattr(self, 'albumfilter'):
            self.refilter()
