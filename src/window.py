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

from gi.repository import Adw, Gdk, Gio, Gtk

from bluemindo.common.config import ConfigLoader
from bluemindo.common.functions import BLUEMINDO_PICTURE
from bluemindo.widgets import ActivitiesButton

config = ConfigLoader()


@Gtk.Template(resource_path='/fr/erwanbriand/Bluemindo/window.ui')
class BluemindoWindow(Adw.ApplicationWindow):
    """The main Bluemindo window. Its widgets are filled by the modules
       when they receive the `OnBluemindoStarted` signal."""

    __gtype_name__ = 'BluemindoWindow'

    toast_overlay = Gtk.Template.Child()
    split_view = Gtk.Template.Child()
    playlist_view = Gtk.Template.Child()
    playlist_header = Gtk.Template.Child()
    header_bar = Gtk.Template.Child()
    back_revealer = Gtk.Template.Child()
    back_button = Gtk.Template.Child()
    show_playlist_button = Gtk.Template.Child()
    player_controls = Gtk.Template.Child()
    play_button = Gtk.Template.Child()
    window_title = Gtk.Template.Child()
    search_bar = Gtk.Template.Child()
    search_entry = Gtk.Template.Child()
    filter_box = Gtk.Template.Child()
    filters_row = Gtk.Template.Child()
    main_stack = Gtk.Template.Child()
    navigation_view = Gtk.Template.Child()
    loading_page = Gtk.Template.Child()
    loading_progress = Gtk.Template.Child()
    loading_label = Gtk.Template.Child()
    choose_folder_button = Gtk.Template.Child()
    albums_box = Gtk.Template.Child()
    bottom_bar = Gtk.Template.Child()
    count_bar = Gtk.Template.Child()

    def __init__(self, extensions, **kwargs):
        super().__init__(**kwargs)
        self.extensions = extensions

        # Restore the last saved size of the window
        self.set_default_size(int(config.config['Window']['width']),
                              int(config.config['Window']['height']))
        if bool(int(config.config['Window']['maximized'])):
            self.maximize()

        # Restore whether the playlist sidebar was expanded. Set the
        # button before connecting to its signal: only user changes are
        # written back to the configuration.
        self.show_playlist_button.set_active(
            bool(int(config.config['Window']['playlist_visible'])))
        self.show_playlist_button.connect(
            'notify::active', self.on_playlist_visibility_changed)

        # Load the application stylesheet from the GResource
        provider = Gtk.CssProvider()
        provider.load_from_resource('/fr/erwanbriand/Bluemindo/style.css')
        display = Gdk.Display.get_default()
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(
                display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.loading_page.set_paintable(
            Gdk.Texture.new_from_resource(BLUEMINDO_PICTURE))

        # Typing anywhere in the window starts a search
        self.search_entry.set_key_capture_widget(self)

        self.activities_button = ActivitiesButton()
        self.header_bar.pack_end(self.activities_button)

        # A page pushed over the albums (an artist page) can be closed
        # with the back button of the header bar.
        self.back_button.connect('clicked', self.on_back_clicked)
        self.navigation_view.connect('pushed', self.on_navigation_changed)
        self.navigation_view.connect('popped', self.on_navigation_changed)

        self.connect('close-request', self.on_close_request)

    def add_window_action(self, name, callback, shortcuts=None):
        """Add an action to this window and its keyboard shortcuts."""
        action = Gio.SimpleAction.new(name, None)
        action.connect('activate', callback)
        self.add_action(action)
        if shortcuts:
            self.get_application().set_accels_for_action('win.' + name,
                                                         shortcuts)
        return action

    def show_toast(self, markup, timeout=5):
        """Show a short message at the bottom of the window."""
        toast = Adw.Toast.new(markup)
        toast.set_use_markup(True)
        toast.set_timeout(timeout)
        self.toast_overlay.add_toast(toast)
        return toast

    def on_playlist_visibility_changed(self, button, param):
        # Remember the sidebar state for the next launch
        config.update_key('Window', 'playlist_visible',
                          str(int(button.get_active())))

    def on_back_clicked(self, button):
        self.navigation_view.pop()

    def on_navigation_changed(self, navigation, *args):
        # The albums are the root page: only an artist page can be closed
        page = navigation.get_visible_page()
        on_albums = page is None or page.get_tag() == 'albums'
        self.back_revealer.set_reveal_child(not on_albums)

    def on_close_request(self, window):
        # Backup window width and height. get_default_size() only returns
        # the size that was set at startup: GTK does not update it when
        # the user resizes the window.
        if self.is_maximized() or self.is_fullscreen():
            # Keep the last normal size, not the maximized one.
            width, height = self.get_default_size()
        else:
            width, height = self.get_width(), self.get_height()
            if width <= 0 or height <= 0:
                width, height = self.get_default_size()
        config.config.set('Window', 'width', str(width))
        config.config.set('Window', 'height', str(height))
        config.config.set('Window', 'maximized',
                          str(int(self.is_maximized())))
        config.save()

        return False
