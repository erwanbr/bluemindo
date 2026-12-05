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

from urllib.parse import quote as urllib_quote
from html import unescape as html_unescape
from re import search as re_search, sub as re_sub
from os.path import isfile, join
from unicodedata import normalize

from bluemindo.common.webservices import WebServices
from bluemindo.common.functions import Functions
from bluemindo.common.config import ConfigLoader

functions = Functions()

def clean_txt(txt):
    txt = txt.replace(' & ', ' ')
    txt = txt.replace('!', '')
    return txt

class LyricsDownloader:
    """A class to handles many lyrics websites."""

    def __init__(self):
        self.config = ConfigLoader()

    def get_lyrics(self, title, artist, no_download=False):
        """Return lyrics for a song."""
        title = (title or '').strip()
        artist = (artist or '').strip()

        # Some files have no artist tag. Do not build a lyrics URL from an
        # empty name: that used to raise IndexError in the lyrics thread.
        if not title or not artist:
            return None

        song_hash = functions.get_hash(title, artist)
        lyrics_file = join(self.config.datadir, 'modules', 'lyrics',
                                                '%s.lyrics' % song_hash)
        lyrics = None

        if isfile(lyrics_file):
            # The lyrics already exists, return them
            with open(lyrics_file) as file_:
                lyrics = file_.read()
        elif not isfile(lyrics_file) and not no_download:
            # We need to download lyrics for this song
            lyricsmode = LyricsMode()
            lyrics = lyricsmode.get_lyrics(title, artist)
            if lyrics is None:
                azlyrics = AZLyrics()
                lyrics = azlyrics.get_lyrics(title, artist)

            # Save the lyrics
            if lyrics is not None:
                with open(lyrics_file, 'w') as file_:
                    file_.write(lyrics)

        # Return the lyrics
        return lyrics

def html_to_text(html):
    """Return the text of a piece of HTML, with its line breaks."""
    # The line breaks are the <br> tags, not the ones of the HTML source
    text = re_sub(r'\s+', ' ', html)
    text = re_sub(r'(?i)<br\s*/?>', '\n', text)
    text = re_sub(r'(?s)<.*?>', '', text)
    text = re_sub(r'[ \t\xa0]+', ' ', html_unescape(text))
    # Remove the spaces at the start of the lines, then the blank lines
    # around the lyrics
    text = '\n'.join(line.strip() for line in text.split('\n'))
    return re_sub(r'\n{3,}', '\n\n', text).strip()


def url_name(txt, separator):
    """Return a name as written in the URLs of the lyrics websites."""
    txt = clean_txt(txt).lower()
    # The websites drop the leading "The" of the bands
    if txt.startswith('the ') and len(txt) > 4:
        txt = txt[4:]
    txt = normalize('NFD', txt).encode('ascii', 'ignore').decode('ascii')
    return urllib_quote(txt.replace(' ', separator))


class LyricsWebsite(WebServices):
    """A website that gives lyrics in a block of its pages."""

    # Regular expression matching the block of lyrics
    lyrics_block = None

    def get_url(self, title, artist):
        raise NotImplementedError

    def get_lyrics(self, title, artist):
        url = self.get_url(title, artist)
        if not url:
            return None

        try:
            page = self.get_html(url)
        except OSError:
            # Not found (HTTP 404 included) or network error
            return None

        page = page.decode('utf-8', 'replace')
        match = re_search(self.lyrics_block, page)
        if match is None:
            return None

        lyrics = html_to_text(match.group(1))
        return lyrics if lyrics != '' else None


class LyricsMode(LyricsWebsite):
    """Wrapper for LyricsMode.com."""

    lyrics_block = r'(?s)<div[^>]*\bid="lyrics_text"[^>]*>(.*?)</div>'

    def get_url(self, title, artist):
        artist = url_name(artist, '_')
        if not artist or not title:
            return None
        return 'https://www.lyricsmode.com/lyrics/%s/%s/%s.html' % (
            artist[0], artist, url_name(title, '_'))


class AZLyrics(LyricsWebsite):
    """Wrapper for AZLyrics.com"""

    lyrics_block = (r'(?s)<!-- Usage of azlyrics\.com content by any '
                    r'third-party lyrics provider is prohibited by our '
                    r'licensing agreement\. Sorry about that\. -->(.*?)</div>')

    def get_url(self, title, artist):
        artist = url_name(artist, '')

        if not artist or not title:
            return None

        # Only letters and digits in the URLs
        artist = re_sub('[^a-z0-9]', '', artist)
        title = re_sub('[^a-z0-9]', '', url_name(title, ''))
        return 'https://www.azlyrics.com/lyrics/%s/%s.html' % (artist, title)
