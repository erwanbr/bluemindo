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

"""Year in review: what was heard during a year, from the history.

The player records the listening history (see common/history.py); this
module shows it as a retrospective of a year, built around the album
covers already downloaded for the player.
"""

import logging
from gettext import gettext as _, ngettext
from os.path import isfile, join

from gi.repository import Adw, GLib, Gtk, Pango

from bluemindo.common.config import ConfigLoader
from bluemindo.common.functions import Functions, default_cover, load_texture
from bluemindo.common.history import ListeningHistory
from bluemindo.widgets import CoverPicture

log = logging.getLogger(__name__)

# Covers of the mosaic: the first album is twice as large
MOSAIC_ALBUMS = 9
MOSAIC_SIZE = 96


def human_duration(seconds):
    """Return a listening time: '12 h 05 min', '42 min'."""
    minutes = int(round(seconds / 60))
    hours, minutes = divmod(minutes, 60)
    if hours:
        return _('{0} h {1:02d} min').format(hours, minutes)
    return _('{0} min').format(minutes)


class History:
    def __init__(self, extensionsloader):
        self.extensions = extensionsloader
        self.module = {'name': 'History'}
        self.config = {}

        self.functions = Functions()
        self.userconf = ConfigLoader()
        self.history = ListeningHistory()
        self.window = None

        self.extensions.connect('OnBluemindoStarted', self.on_started)

    def on_started(self, window):
        self.window = window
        window.add_window_action('year-in-review', self.on_open)

    # Dialog

    def on_open(self, *args):
        try:
            years = self.history.years()
        except Exception:
            log.exception('Could not read the listening history')
            years = []

        self.dialog = Adw.Dialog(title=_('Year in Review'),
                                 content_width=560, content_height=720)
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        toolbar.add_top_bar(header)

        self.content = Adw.Bin()
        toolbar.set_content(self.content)
        self.dialog.set_child(toolbar)

        if not years:
            self.content.set_child(Adw.StatusPage(
                icon_name='document-open-recent-symbolic',
                title=_('No Listening History Yet'),
                description=_('The songs you listen to are counted here, '
                              'year by year.')))
        else:
            self.years = years
            selector = Gtk.DropDown(
                model=Gtk.StringList.new([str(year) for year in years]),
                tooltip_text=_('Year'))
            selector.connect('notify::selected', self.on_year_selected)
            header.set_title_widget(selector)
            self.show_year(years[0])

        self.dialog.present(self.window)

    def on_year_selected(self, dropdown, param):
        self.show_year(self.years[dropdown.get_selected()])

    def show_year(self, year):
        try:
            summary = self.history.summary(year)
        except Exception:
            log.exception('Could not read the listening history')
            return

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24,
                      margin_top=18, margin_bottom=24, margin_start=12,
                      margin_end=12)
        box.append(self.create_hero(summary))
        if summary['top_albums']:
            box.append(self.create_mosaic(summary['top_albums']))
        box.append(self.create_months(summary['months']))
        if summary['top_artists']:
            box.append(self.create_ranking(
                _('Top Artists'),
                [(artist, None, plays, seconds)
                 for artist, plays, seconds in summary['top_artists']],
                link_artists=True))
        if summary['top_albums']:
            box.append(self.create_ranking(
                _('Top Albums'), summary['top_albums']))
        if summary['top_songs']:
            box.append(self.create_ranking(
                _('Top Songs'), summary['top_songs']))
        if summary['top_genres']:
            box.append(self.create_ranking(
                _('Top Genres'),
                [(genre, None, plays, seconds)
                 for genre, plays, seconds in summary['top_genres']]))

        clamp = Adw.Clamp(maximum_size=520, child=box)
        self.content.set_child(Gtk.ScrolledWindow(
            child=clamp, hscrollbar_policy=Gtk.PolicyType.NEVER))

    # Parts of the review

    def create_hero(self, summary):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)

        hours = Gtk.Label(label=human_duration(summary['seconds']))
        hours.add_css_class('title-1')
        hours.add_css_class('review-hours')
        box.append(hours)

        caption = Gtk.Label(
            label=_('of music in {0}').format(summary['year']))
        caption.add_css_class('dim-label')
        box.append(caption)

        figures = Gtk.Box(spacing=18, halign=Gtk.Align.CENTER,
                          margin_top=12, homogeneous=True)
        for value, name in (
                (summary['plays'],
                 ngettext('play', 'plays', summary['plays'])),
                (summary['songs'],
                 ngettext('song', 'songs', summary['songs'])),
                (summary['artists'],
                 ngettext('artist', 'artists', summary['artists'])),
                (summary['albums'],
                 ngettext('album', 'albums', summary['albums']))):
            figure = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            number = Gtk.Label(label=str(value))
            number.add_css_class('title-2')
            number.add_css_class('numeric')
            figure.append(number)
            label = Gtk.Label(label=name)
            label.add_css_class('caption')
            label.add_css_class('dim-label')
            figure.append(label)
            figures.append(figure)
        box.append(figures)
        return box

    def cover_texture(self, album, artist, size):
        covers = join(self.userconf.datadir, 'modules', 'player', 'covers')
        cover = join(covers, self.functions.get_hash(album, artist))
        texture = load_texture(cover, size, size) if isfile(cover) else None
        return texture or default_cover()

    def create_mosaic(self, albums):
        """The covers of the albums heard most, the first one larger."""
        grid = Gtk.Grid(row_spacing=6, column_spacing=6,
                        halign=Gtk.Align.CENTER)
        positions = [(0, 0, 2), (2, 0, 1), (3, 0, 1), (2, 1, 1), (3, 1, 1),
                     (0, 2, 1), (1, 2, 1), (2, 2, 1), (3, 2, 1)]

        for (album, artist, plays, seconds), (col, row, span) in zip(
                albums[:MOSAIC_ALBUMS], positions):
            size = MOSAIC_SIZE * span + 6 * (span - 1)
            picture = CoverPicture(
                paintable=self.cover_texture(album, artist, size * 2),
                width_request=size, height_request=size,
                content_fit=Gtk.ContentFit.COVER)
            picture.add_css_class('album-cover')
            label = _('{0} by {1}').format(album, artist)
            picture.set_label(label)
            picture.set_tooltip_text('%s\n%s' % (label, ngettext(
                '{0} play', '{0} plays', plays).format(plays)))
            grid.attach(picture, col, row, span, span)

        return grid

    def create_months(self, months):
        """Listening time of each month, as bars."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.append(self.section_title(_('Month by Month')))

        bars = Gtk.Box(spacing=6, homogeneous=True, height_request=120)
        names = [_('Jan'), _('Feb'), _('Mar'), _('Apr'), _('May'),
                 _('Jun'), _('Jul'), _('Aug'), _('Sep'), _('Oct'),
                 _('Nov'), _('Dec')]
        top = max(months) or 1
        for name, seconds in zip(names, months):
            column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                             spacing=4)
            level = Gtk.LevelBar(orientation=Gtk.Orientation.VERTICAL,
                                 inverted=True, vexpand=True,
                                 halign=Gtk.Align.CENTER,
                                 min_value=0, max_value=top,
                                 value=seconds,
                                 tooltip_text=human_duration(seconds))
            level.add_css_class('review-month')
            # The offsets would color the bars by level: keep one color
            for offset in ('low', 'high', 'full'):
                level.remove_offset_value(offset)
            level.update_property([Gtk.AccessibleProperty.LABEL],
                                  ['%s: %s' % (name,
                                               human_duration(seconds))])
            column.append(level)
            label = Gtk.Label(label=name)
            label.add_css_class('caption')
            label.add_css_class('dim-label')
            column.append(label)
            bars.append(column)
        box.append(bars)
        return box

    def create_ranking(self, title, items, link_artists=False):
        """A ranked list of (name, subtitle, plays, seconds)."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.append(self.section_title(title))

        listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        listbox.add_css_class('boxed-list')
        top = max(item[2] for item in items) or 1

        for rank, (name, subtitle, plays, seconds) in enumerate(items, 1):
            row = Adw.ActionRow(
                title=GLib.markup_escape_text(name or _('Unknown')),
                subtitle=GLib.markup_escape_text(subtitle or ''),
                title_lines=1, subtitle_lines=1)
            number = Gtk.Label(label=str(rank), width_chars=2)
            number.add_css_class('numeric')
            number.add_css_class('dim-label')
            row.add_prefix(number)

            suffix = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                             valign=Gtk.Align.CENTER, spacing=4)
            count = Gtk.Label(
                label=ngettext('{0} play', '{0} plays', plays).format(plays),
                xalign=1, ellipsize=Pango.EllipsizeMode.END)
            count.add_css_class('caption')
            count.add_css_class('numeric')
            suffix.append(count)
            level = Gtk.LevelBar(min_value=0, max_value=top, value=plays,
                                 width_request=80,
                                 tooltip_text=human_duration(seconds))
            for offset in ('low', 'high', 'full'):
                level.remove_offset_value(offset)
            suffix.append(level)
            row.add_suffix(suffix)

            if link_artists and name:
                # Open the page of the artist
                row.set_activatable(True)
                row.set_action_name('win.show-artist')
                row.set_action_target_value(GLib.Variant('s', name))
                row.connect('activated',
                            lambda *args: self.dialog.close())
            listbox.append(row)

        box.append(listbox)
        return box

    @staticmethod
    def section_title(title):
        label = Gtk.Label(label=title, xalign=0)
        label.add_css_class('heading')
        return label
