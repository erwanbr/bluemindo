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

from urllib.request import Request, urlopen

# Network timeout, in seconds
TIMEOUT = 15

# Some websites refuse the default user agent of Python
USER_AGENT = 'Bluemindo/2.0'


def open_url(url):
    """Open an URL with the user agent of Bluemindo."""
    request = Request(url, headers={'User-Agent': USER_AGENT})
    return urlopen(request, timeout=TIMEOUT)


class WebServices(object):
    """A base class for the websites Bluemindo downloads data from."""

    def get_html(self, url):
        """This function downloads a file and returns its content."""
        with open_url(url) as req:
            content = req.read()

        return content
