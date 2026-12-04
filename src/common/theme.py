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

import gi
gi.require_version('Adw', '1')

from gi.repository import Adw

# Values stored in Window.theme, in the order shown by the preferences
THEMES = ('system', 'light', 'dark')

COLOR_SCHEMES = {
    'system': Adw.ColorScheme.DEFAULT,
    'light': Adw.ColorScheme.FORCE_LIGHT,
    'dark': Adw.ColorScheme.FORCE_DARK,
}


def apply_theme(value):
    """Apply the Window.theme preference to the whole application."""
    Adw.StyleManager.get_default().set_color_scheme(
        COLOR_SCHEMES.get(value, Adw.ColorScheme.DEFAULT))
