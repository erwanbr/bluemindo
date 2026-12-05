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
gi.require_version('Gdk', '4.0')
gi.require_version('Graphene', '1.0')
gi.require_version('Gsk', '4.0')
gi.require_version('Gtk', '4.0')
gi.require_version('Pango', '1.0')

from gettext import gettext as _

from gi.repository import Gdk, Graphene, GObject, Gsk, Gtk, Pango

from bluemindo.common.activities import ActivityManager

# Radius of the rounded corners, in pixels (same as the old CSS rule)
COVER_RADIUS = 6.0


class CoverPicture(Gtk.Widget):
    """Draw a paintable with rounded corners.

    Gtk.Picture does not clip its content to the CSS border radius, so the
    corners of the album covers stay square. This widget draws the texture
    itself, inside a Gsk.RoundedRect clip.
    """

    __gtype_name__ = 'BluemindoCoverPicture'

    paintable = GObject.Property(type=Gdk.Paintable, default=None)
    content_fit = GObject.Property(type=Gtk.ContentFit,
                                   default=Gtk.ContentFit.CONTAIN)
    label = GObject.Property(type=str, default='')
    radius = GObject.Property(type=float, default=COVER_RADIUS)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_accessible_role(Gtk.AccessibleRole.IMG)
        self.connect('notify::paintable', lambda *args: self.queue_draw())
        self.connect('notify::content-fit', lambda *args: self.queue_draw())
        self.connect('notify::radius', lambda *args: self.queue_draw())
        self.connect('notify::label',
                     lambda *args: self.update_accessible_label())
        self.update_accessible_label()

    def set_label(self, label):
        self.props.label = label or ''

    def get_label(self):
        return self.props.label

    def update_accessible_label(self):
        self.update_property([Gtk.AccessibleProperty.LABEL],
                             [self.props.label or ''])

    def set_paintable(self, paintable):
        self.props.paintable = paintable

    def get_paintable(self):
        return self.props.paintable

    def do_measure(self, orientation, for_size):
        # The size always comes from the width_request/height_request set by
        # the caller, like the Gtk.Picture it replaces.
        return 0, 0, -1, -1

    def do_snapshot(self, snapshot):
        paintable = self.props.paintable
        if paintable is None:
            return

        width = self.get_width()
        height = self.get_height()
        if width <= 0 or height <= 0:
            return

        intrinsic_width = paintable.get_intrinsic_width()
        intrinsic_height = paintable.get_intrinsic_height()

        if intrinsic_width <= 0 or intrinsic_height <= 0:
            bounds = Graphene.Rect().init(0, 0, width, height)
            clip_width, clip_height = width, height
        elif self.props.content_fit == Gtk.ContentFit.COVER:
            # Fill the whole widget, cropping the overflowing parts
            scale = max(width / intrinsic_width, height / intrinsic_height)
            drawn_width = intrinsic_width * scale
            drawn_height = intrinsic_height * scale
            bounds = Graphene.Rect().init(
                (width - drawn_width) / 2, (height - drawn_height) / 2,
                drawn_width, drawn_height)
            clip_width, clip_height = width, height
        else:
            # Keep the whole picture, with margins on the shorter side
            scale = min(width / intrinsic_width, height / intrinsic_height)
            drawn_width = intrinsic_width * scale
            drawn_height = intrinsic_height * scale
            bounds = Graphene.Rect().init(
                (width - drawn_width) / 2, (height - drawn_height) / 2,
                drawn_width, drawn_height)
            clip_width, clip_height = drawn_width, drawn_height

        radius = min(self.props.radius, clip_width / 2, clip_height / 2)
        rounded = Gsk.RoundedRect()
        rounded.init_from_rect(
            Graphene.Rect().init(bounds.origin.x, bounds.origin.y,
                                 clip_width, clip_height), radius)

        snapshot.push_rounded_clip(rounded)
        if isinstance(paintable, Gdk.Texture):
            snapshot.append_texture(paintable, bounds)
        else:
            snapshot.translate(
                Graphene.Point().init(bounds.origin.x, bounds.origin.y))
            paintable.snapshot(snapshot, bounds.size.width,
                               bounds.size.height)
        snapshot.pop()


def cover_from_template(picture, content_fit=Gtk.ContentFit.CONTAIN):
    """Replace a Gtk.Picture created by a GtkBuilder template.

    The blueprint compiler validates the widget types against the
    introspection data, so a Python-defined widget cannot be used directly
    in a .blp file. The templates keep a Gtk.Picture and it is swapped for
    a CoverPicture when the template is instantiated.
    """
    parent = picture.get_parent()
    width_request, height_request = picture.get_size_request()
    cover = CoverPicture(width_request=width_request,
                         height_request=height_request,
                         content_fit=content_fit)
    cover.add_css_class('album-cover')
    cover.set_halign(picture.get_halign())
    cover.set_valign(picture.get_valign())

    if isinstance(parent, Gtk.Button):
        parent.set_child(cover)
    else:
        previous = picture.get_prev_sibling()
        picture.unparent()
        parent.insert_child_after(cover, previous)

    return cover


class ActivitiesButton(Gtk.MenuButton):
    """Header button listing the background tasks that are running."""

    __gtype_name__ = 'BluemindoActivitiesButton'

    def __init__(self):
        super().__init__()

        self.manager = ActivityManager.get_default()
        self.rows = {}
        self.empty_label = Gtk.Label(label=_('No background task'))
        self.empty_label.add_css_class('dim-label')
        self.empty_label.add_css_class('caption')
        self.empty_label.set_margin_top(6)
        self.empty_label.set_margin_bottom(6)

        self.popover_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                                   spacing=12, margin_top=12,
                                   margin_bottom=12, margin_start=12,
                                   margin_end=12)
        self.popover_box.append(self.empty_label)

        scroll = Gtk.ScrolledWindow(child=self.popover_box,
                                    propagate_natural_height=True,
                                    min_content_width=360,
                                    max_content_height=420,
                                    hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.set_size_request(360, -1)
        popover = Gtk.Popover(child=scroll)
        popover.set_size_request(360, -1)
        self.set_popover(popover)

        self.add_css_class('flat')
        self.set_tooltip_text(_('Background tasks'))

        self.spinner = Gtk.Spinner()
        self.count_label = Gtk.Label()
        box = Gtk.Box(spacing=6)
        box.append(self.spinner)
        box.append(self.count_label)
        self.set_child(box)

        self.manager.connect('activity-added', self.on_activity_added)
        self.manager.connect('activity-removed', self.on_activity_removed)
        self.manager.connect('activity-changed', self.on_activity_changed)

        self.set_visible(False)

    def on_activity_added(self, manager, activity):
        if self.empty_label.get_parent() is not None:
            self.popover_box.remove(self.empty_label)

        row = self.create_row(activity)
        self.popover_box.append(row)
        self.update_indicator()

    def on_activity_removed(self, manager, activity):
        widgets = self.rows.pop(id(activity), None)
        if widgets is not None:
            self.popover_box.remove(widgets[0])

        if not self.manager.activities:
            if self.empty_label.get_parent() is None:
                self.popover_box.append(self.empty_label)

        self.update_indicator()

    def on_activity_changed(self, manager, activity):
        self.update_row(activity)

    def update_indicator(self):
        tasks = self.manager.activities
        self.set_visible(bool(tasks))

        if tasks:
            self.spinner.start()
            self.count_label.set_text(str(len(tasks)))
        else:
            self.spinner.stop()
            self.count_label.set_text('')

    def create_row(self, activity):
        row = Gtk.Box(spacing=8)

        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2,
                       hexpand=True)
        title = Gtk.Label(xalign=0, wrap=True, max_width_chars=30,
                          wrap_mode=Pango.WrapMode.WORD_CHAR)
        title.add_css_class('heading')
        detail = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        detail.add_css_class('dim-label')
        detail.add_css_class('caption')
        progress = Gtk.ProgressBar(margin_top=2)
        text.append(title)
        text.append(detail)
        text.append(progress)
        row.append(text)

        cancel = None
        if activity.cancellable is not None or activity._cancel_callback:
            cancel = Gtk.Button(icon_name='process-stop-symbolic',
                                valign=Gtk.Align.CENTER)
            cancel.add_css_class('flat')
            cancel.set_tooltip_text(_('Cancel'))
            cancel.connect('clicked', self.on_cancel, activity, cancel)
            row.append(cancel)

        self.rows[id(activity)] = (row, title, detail, progress, cancel)
        self.update_row(activity)
        return row

    def update_row(self, activity):
        widgets = self.rows.get(id(activity))
        if widgets is None:
            return

        row, title, detail, progress, cancel = widgets
        title.set_text(activity.props.title)
        detail.set_text(activity.props.detail)

        fraction = activity.props.fraction
        progress.set_visible(fraction >= 0)
        if fraction >= 0:
            progress.set_fraction(fraction)

    def on_cancel(self, button, activity, cancel_button):
        cancel_button.set_sensitive(False)
        self.manager.cancel(activity)
