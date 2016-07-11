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
                               ComboBox, CellRendererText, Frame, ListStore)
from gi.repository.Pango import WrapMode

class Configuration:
    def __init__(self, widgets, scrolledwindow, contentbox):


        # Widgets for random mode
        frame = Frame(label=_('Drunk mode'))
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
        hbox.pack_start(switch, False, False, 0)

        mode_store = ListStore(str, str)
        mode_store.append(['similar', _('Similar songs')])
        mode_store.append(['random', _('Random songs')])

        mode_combo = ComboBox.new_with_model(mode_store)
        renderer_text = CellRendererText()
        mode_combo.pack_start(renderer_text, True)
        mode_combo.add_attribute(renderer_text, 'text', 1)
        framebox.add(mode_combo)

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








