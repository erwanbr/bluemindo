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
from gi.repository.Gtk import (Label, Switch, ListBoxRow, Box, Orientation,
                               ComboBox, CellRendererText, Frame, ListStore,
                               Settings)
from gi.repository.Pango import WrapMode

from common.config import ConfigLoader
config = ConfigLoader()

class Configuration:
    def __init__(self, widgets, scrolledwindow, contentbox):
        # Widgets for user interface
        frame = Frame(label=_('User interface'))
        contentbox.add(frame)

        framebox = Box(orientation=Orientation.VERTICAL, spacing=5)
        framebox.set_margin_top(2)
        framebox.set_margin_left(5)
        framebox.set_margin_right(5)
        framebox.set_margin_bottom(5)
        frame.add(framebox)

        hbox = Box(orientation=Orientation.HORIZONTAL, spacing=5)
        framebox.add(hbox)
        lbl = Label(xalign=0)
        lbl.set_markup('<small>' + _('Dark mode:') + '</small>')
        lbl.set_line_wrap_mode(WrapMode.WORD)
        lbl.set_line_wrap(True)
        hbox.pack_start(lbl, True, True, 0)

        switch = Switch()
        switch.set_vexpand(False)
        switch.connect('notify::active', self.on_darkmode_activate)

        useroption = bool(int(config.config['Window']['dark_theme']))
        switch.set_active(useroption)

        hbox.pack_start(switch, False, False, 0)

        # Widgets for random mode
        frame = Frame(label=_('Drunk mode'))
        frame.set_margin_top(10)
        contentbox.add(frame)

        framebox = Box(orientation=Orientation.VERTICAL, spacing=5)
        framebox.set_margin_top(2)
        framebox.set_margin_left(5)
        framebox.set_margin_right(5)
        framebox.set_margin_bottom(5)
        frame.add(framebox)

        lbl = Label(xalign=0)
        lbl.set_markup('<small><b>' + _('Automatic playback when playlist is empty and nothing queued. We choose music for you.') + '</b></small>')
        lbl.set_line_wrap_mode(WrapMode.WORD)
        lbl.set_line_wrap(True)
        framebox.add(lbl)

        hbox = Box(orientation=Orientation.HORIZONTAL, spacing=5)
        framebox.add(hbox)
        lbl = Label(xalign=0)
        lbl.set_markup('<small>' + _('Mode:') + '</small>')
        lbl.set_line_wrap_mode(WrapMode.WORD)
        lbl.set_line_wrap(True)
        hbox.pack_start(lbl, True, True, 0)

        switch = Switch()
        switch.set_vexpand(False)

        useroption = bool(int(config.config['Player']['drunk_mode']))
        switch.set_active(useroption)

        hbox.pack_start(switch, False, False, 0)

        mode_store = ListStore(str, str)
        mode_store.append(['similar', _('Similar songs')])
        mode_store.append(['random', _('Random songs')])

        mode_combo = ComboBox.new_with_model(mode_store)
        renderer_text = CellRendererText()
        mode_combo.pack_start(renderer_text, True)
        mode_combo.add_attribute(renderer_text, 'text', 1)
        framebox.add(mode_combo)

        useroption = config.config['Player']['drunk_mode_type']
        #mode_combo.set_active(mode_store[useroption].get_path()[0])

        # Widgets for replaygain
        frame = Frame(label=_('ReplayGain'))
        frame.set_margin_top(10)
        contentbox.add(frame)

        framebox = Box(orientation=Orientation.VERTICAL, spacing=5)
        framebox.set_margin_top(2)
        framebox.set_margin_left(5)
        framebox.set_margin_right(5)
        framebox.set_margin_bottom(5)
        frame.add(framebox)

        lbl = Label(xalign=0)
        lbl.set_markup('<small><b>' + _('Normalize loudness (avoids the common problem of having to manually adjust volume levels between tracks).') + '</b></small>')
        lbl.set_line_wrap_mode(WrapMode.WORD)
        lbl.set_line_wrap(True)
        framebox.add(lbl)

        hbox = Box(orientation=Orientation.HORIZONTAL, spacing=5)
        framebox.add(hbox)
        lbl = Label(xalign=0)
        lbl.set_markup('<small>' + _('Mode:') + '</small>')
        lbl.set_line_wrap_mode(WrapMode.WORD)
        lbl.set_line_wrap(True)
        hbox.pack_start(lbl, True, True, 0)

        switch = Switch()
        switch.set_vexpand(False)
        hbox.pack_start(switch, False, False, 0)

        mode_store = ListStore(str, str)
        mode_store.append(['auto', _('Automatic')])
        mode_store.append(['album', _('Album')])
        mode_store.append(['track', _('Track')])

        mode_combo = ComboBox.new_with_model(mode_store)
        renderer_text = CellRendererText()
        mode_combo.pack_start(renderer_text, True)
        mode_combo.add_attribute(renderer_text, 'text', 1)
        framebox.add(mode_combo)



    def on_darkmode_activate(self, widget, event):
        state = widget.get_active()

        # Choose a dark or light theme
        settings = Settings.get_default()
        settings.set_property('gtk-application-prefer-dark-theme', state)

        # Save option
        config.update_key('Window', 'dark_theme', str(int(state)))

