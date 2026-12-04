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
from hashlib import md5 as md5_new
from os.path import exists
from xml.sax.saxutils import unescape as xml_unescape

from gi.repository import Gdk, GdkPixbuf
from gi.repository.GLib import Error as GLibError, markup_escape_text

from bluemindo.common.config import ConfigLoader

# File created by Flatpak inside the sandbox
FLATPAK_INFO = '/.flatpak-info'

# GResource paths of the pictures shipped with Bluemindo
RESOURCE_PATH = '/fr/erwanbriand/Bluemindo'
DEFAULT_COVER = RESOURCE_PATH + '/images/default-cover.png'
BLUEMINDO_PICTURE = RESOURCE_PATH + '/images/bluemindo.png'

def is_flatpak(filename=FLATPAK_INFO):
    """Return True when Bluemindo runs inside a Flatpak sandbox."""
    return exists(filename)


def load_texture(filename, width, height):
    """Load a picture scaled to the given size, keeping its aspect ratio.
       Return None if the file cannot be read. This function can be called
       from any thread."""
    try:
        pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(filename, width,
                                                         height, True)
    except GLibError:
        return None

    if pixbuf.get_has_alpha():
        memory_format = Gdk.MemoryFormat.R8G8B8A8
    else:
        memory_format = Gdk.MemoryFormat.R8G8B8

    return Gdk.MemoryTexture.new(pixbuf.get_width(), pixbuf.get_height(),
                                 memory_format, pixbuf.read_pixel_bytes(),
                                 pixbuf.get_rowstride())


def default_cover():
    """Return the picture used when an album has no cover."""
    return Gdk.Texture.new_from_resource(DEFAULT_COVER)


class Functions(object):
    ref = None
    ref2 = None

    def __new__(cls, *args, **kws):
        # Singleton
        if cls.ref is None:
            cls.ref = object.__new__(cls)
        return cls.ref

    def __init__(self):
        if Functions.ref2 is None:
            Functions.ref2 = 42

            self.userconf = ConfigLoader()

    def get_hash(self, str1, str2):
        """Just return the hash for given strings"""
        md5 = md5_new()
        md5.update(str1.encode('utf-8'))
        md5.update(str2.encode('utf-8'))

        return str(md5.hexdigest())

    def view_encode(self, string, limit=25):
        if (len(string)) > limit:
            string = string[:limit] + '…'

        string = markup_escape_text(string)
        return string

    @staticmethod
    def unescape(string):
        """Unescape an escaped string with markup_escape_text."""
        _str = xml_unescape(string, {'&apos;': "'", '&quot;': '"'})

        return _str

    def human_length(self, length, modern=False):
        """Return the length in a human-readable way"""
        if modern:
            days = length // 86400
            hours = length // 3600 % 24
            minutes = length // 60 % 60
            seconds = length % 60

            txt = ''
            if days > 0:
                txt += _('%dd ') % int(days)
            if hours > 0:
                txt += _('%dh ') % int(hours)
            if minutes > 0:
                txt += _('%dm ') % int(minutes)
            if seconds > 0:
                txt += _('%ds ') % int(seconds)

            return txt
        else:
            lg0 = int(length / 60)
            lg1 = int(length % 60)

            if lg0 >= 0 and lg0 < 10:
                lg0 = '0' + str(lg0)

            if lg1 >= 0 and lg1 < 10:
                lg1 = '0' + str(lg1)

            lg = str(lg0) + ':' + str(lg1)
            return lg

    def clear_html(self, text, only_bold=False):
        """Return the text without html"""
        if text.startswith('<b>') and text.endswith('</b>'):
            text = text[3:-4]

        if not only_bold:
            if text.startswith('<span size="small">'):
                text = text[19:-7]

        return text
