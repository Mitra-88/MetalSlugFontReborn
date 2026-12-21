from types import MethodType

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt

from editor import AdvancedEditorDialog
from image_generation import get_font_charset


def make_params(tmp_path):
    return {
        "text": "HI!",
        "font": 1,
        "color": "Blue",
        "save_path": str(tmp_path),
        "compress_level": 0,
        "scale": 1,
    }


class _FakeRelease:
    def __init__(self, modifiers):
        self._modifiers = modifiers

    def modifiers(self):
        return self._modifiers


def make_dialog(tmp_path, worker_renders=False):
    dialog = AdvancedEditorDialog(None, make_params(tmp_path), get_font_charset(1))
    dialog._prompt_save_location = lambda: None
    if not worker_renders:
        for item in dialog.items:
            item._dispatcher = None
    return dialog


def test_editor_reports_visible_items_and_canvas(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        assert dialog._has_visible_items()
        assert "Canvas:" in dialog.status_canvas_label.text()
        assert dialog.canvas_size[0] > 0
        for item in dialog.items:
            item.setVisible(False)
        assert not dialog._has_visible_items()
    finally:
        dialog.close()


def test_editor_blocks_export_with_nothing_visible(qapp, tmp_path, monkeypatch):
    warnings = []
    dialog = make_dialog(tmp_path)
    monkeypatch.setattr(
        dialog, "_warn_nothing_to_export", lambda: warnings.append(True)
    )
    try:
        for item in dialog.items:
            item.setVisible(False)
        assert dialog.export_image() is False
        assert len(warnings) == 1
    finally:
        dialog.close()


def test_editor_export_saves_single_png(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        assert dialog.export_image() is True
        saved = list(tmp_path.iterdir())
        assert len(saved) == 1
        assert saved[0].suffix == ".png"
        assert saved[0].stat().st_size > 0
        assert "Saved" in dialog.status_dirty_label.text()
    finally:
        dialog.close()


def test_editor_undo_restores_deleted_character(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        target = dialog.items[0]
        dialog._delete_items([target])
        assert not target.isVisible()
        assert dialog.undo_stack.can_undo()
        assert dialog._dirty is True
        dialog._undo()
        assert target.isVisible()
        assert dialog._dirty is False
    finally:
        dialog._dirty = False
        dialog.close()


def test_editor_selection_preserves_click_order(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        assert len(dialog.items) >= 3
        second, first, third = dialog.items[1], dialog.items[0], dialog.items[2]
        second.setSelected(True)
        first.setSelected(True)
        third.setSelected(True)
        assert dialog._selected() == [second, first, third]
        first.setSelected(False)
        assert dialog._selected() == [second, third]
    finally:
        dialog._dirty = False
        dialog.close()


def test_editor_binds_save_shortcut(qapp, tmp_path):
    from PySide6.QtGui import QKeySequence, QShortcut

    dialog = make_dialog(tmp_path)
    try:
        save_shortcuts = [
            shortcut
            for shortcut in dialog.findChildren(QShortcut)
            if shortcut.key() == QKeySequence(QKeySequence.StandardKey.Save)
        ]
        assert save_shortcuts
    finally:
        dialog.close()


def test_layout_undo_restores_canvas_size(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        before = dialog.canvas_size
        dialog.letter_spacing_spin.setValue(30)
        grown = dialog.canvas_size
        assert grown[0] > before[0]
        dialog._undo()
        assert dialog.canvas_size == before
        assert str(before[0]) in dialog.status_canvas_label.text()
    finally:
        dialog._dirty = False
        dialog.close()


def test_slider_release_prunes_item_cache(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        dialog._begin_slider_undo()
        dialog.scale_slider.setValue(250)
        assert item.scale_pct == 250
        dialog._end_slider_undo()
        assert list(item._pix_cache.keys()) == [
            (250, 0, 100, 100, False, False, 100, 0, 100, 100, 100)
        ]
    finally:
        dialog._dirty = False
        dialog.close()


def test_layout_undo_restores_spacing_controls(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    canvas_before = dialog.canvas_size
    dialog.letter_spacing_spin.setValue(20)
    assert dialog.letter_spacing == 20
    dialog._undo()
    assert dialog.letter_spacing_spin.value() == 0
    assert dialog.letter_spacing == 0
    assert dialog.canvas_size == canvas_before
    dialog._dirty = False
    dialog.close()


def test_replace_with_string_advances_by_scaled_width(qapp, tmp_path):
    from editor import render_character

    dialog = make_dialog(tmp_path)
    item = dialog.items[0]
    item.scale_pct = 200
    dialog._replace_with_string(item, ["a", "b"])
    replacements = [i for i in dialog.items if not i.layout_anchored]
    assert [i.char for i in replacements] == ["a", "b"]
    rendered_width = render_character(replacements[0].sprite, 200, 0).width
    assert (
        replacements[1].base_x
        == replacements[0].base_x + rendered_width + dialog.letter_spacing
    )
    dialog._dirty = False
    dialog.close()


def test_scale_slider_seeds_pix_cache(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    item = dialog.items[0]
    item.setSelected(True)
    dialog._begin_slider_undo()
    dialog.scale_slider.setValue(180)
    dialog._end_slider_undo()
    assert item.scale_pct == 180
    assert list(item._pix_cache.keys()) == [
        (180, 0, 100, 100, False, False, 100, 0, 100, 100, 100)
    ]
    dialog._dirty = False
    dialog.close()


def test_character_controls_gate_on_selection(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        assert not dialog.offset_x_spin.isEnabled()
        assert not dialog.rotation_quality.isEnabled()
        assert all(not btn.isEnabled() for btn in dialog._transform_buttons)

        dialog.items[0].setSelected(True)
        assert dialog.offset_x_spin.isEnabled()
        assert dialog.rotation_quality.isEnabled()
        assert all(btn.isEnabled() for btn in dialog._transform_buttons)
    finally:
        dialog.close()


def test_select_all_only_selects_visible(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        dialog.items[0].setVisible(False)
        dialog._select_all()
        assert len(dialog._selected()) == len(dialog.items) - 1
    finally:
        dialog.close()


def test_render_character_stretches_per_axis(qapp, tmp_path):
    from PIL import Image

    from editor import QUALITY_ROTSPRITE, render_character

    sprite = Image.new("RGBA", (10, 6), (255, 0, 0, 255))
    assert render_character(sprite, 100, 0, QUALITY_ROTSPRITE, 200, 50).size == (
        20,
        3,
    )
    assert render_character(sprite, 150, 0, QUALITY_ROTSPRITE, 100, 100).size == (
        15,
        9,
    )
    assert render_character(sprite, 100, 0, QUALITY_ROTSPRITE, 100, 100).size == (
        10,
        6,
    )


def test_stretch_updates_item_and_undo_restores(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        base_w = item.pixmap().width()
        dialog.items[0].setSelected(True)
        dialog.stretch_x_spin.setValue(200)
        assert item.stretch_x == 200
        assert item.pixmap().width() == base_w * 2
        assert dialog.undo_stack.can_undo()
        dialog._undo()
        assert item.stretch_x == 100
        assert item.pixmap().width() == base_w
    finally:
        dialog.close()


def test_stretch_survives_capture_apply_roundtrip(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.stretch_x = 150
        item.stretch_y = 250
        item.apply_state(item.capture_state())
        assert (item.stretch_x, item.stretch_y) == (150, 250)
    finally:
        dialog.close()


def test_flip_renders_mirrored_pixels(qapp, tmp_path):
    from PIL import Image

    from editor import QUALITY_ROTSPRITE, render_character

    sprite = Image.new("RGBA", (3, 1))
    sprite.putpixel((0, 0), (255, 0, 0, 255))
    sprite.putpixel((2, 0), (0, 255, 0, 255))
    out = render_character(
        sprite, 100, 0, QUALITY_ROTSPRITE, 100, 100, True, False
    )
    assert out.getpixel((0, 0)) == (0, 255, 0, 255)
    assert out.getpixel((2, 0)) == (255, 0, 0, 255)
    both = render_character(
        sprite, 100, 0, QUALITY_ROTSPRITE, 100, 100, True, True
    )
    assert both.getpixel((0, 0)) == (0, 255, 0, 255)


def test_flip_toggles_and_undoes(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        before = bytes(item.pixmap().toImage().constBits())
        dialog._flip_selection("h")
        assert item.flip_h is True
        assert bytes(item.pixmap().toImage().constBits()) != before
        dialog._undo()
        assert item.flip_h is False
        assert bytes(item.pixmap().toImage().constBits()) == before
    finally:
        dialog._dirty = False
        dialog.close()


def test_rotate_ninety_button_uses_padded_canvas(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        base_w, base_h = item.sprite.width, item.sprite.height
        dialog._rotate_selection_90(1)
        assert item.rotation == 90
        assert item.pixmap().width() == base_h + 1
        assert item.pixmap().height() == base_w + 1
        dialog._rotate_selection_90(-1)
        assert item.rotation == 0
        assert item.pixmap().width() == base_w
        assert item.pixmap().height() == base_h
    finally:
        dialog._dirty = False
        dialog.close()


def test_reset_transform_restores_defaults(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.scale_pct = 250
        item.stretch_x = 200
        item.rotation = 45
        item.flip_h = True
        item.dx = 40
        item.dy = 12
        item.opacity = 30
        item.hue_shift = 90
        item._place()
        dialog._reset_to_original()
        assert (
            item.scale_pct,
            item.stretch_x,
            item.stretch_y,
            item.rotation,
            item.flip_h,
            item.flip_v,
            item.opacity,
            item.hue_shift,
        ) == (100, 100, 100, 0, False, False, 100, 0)
        assert (item.dx, item.dy) == (0, 0)
        assert dialog.undo_stack.can_undo()
        dialog._undo()
        assert item.scale_pct == 250
        assert (item.dx, item.dy) == (40, 12)
    finally:
        dialog._dirty = False
        dialog.close()


def test_transform_box_hit_zones(qapp, tmp_path):
    from PySide6.QtCore import QPointF

    dialog = make_dialog(tmp_path)
    try:
        dialog.items[0].setSelected(True)
        box = dialog.scene.transform_box
        rect = dialog.scene._item_scene_rect(dialog.items[0])
        assert box.hit(rect.topLeft()) == ("scale", "nw")
        assert box.hit(QPointF(rect.center().x(), rect.top())) == ("stretch", "n")
        outside = rect.topLeft() + QPointF(8, -8)
        assert box.hit(outside) == ("rotate", "nw")
        far = rect.center() + QPointF(rect.width(), rect.height())
        assert box.hit(far) is None
    finally:
        dialog._dirty = False
        dialog.close()


def test_transform_box_scale_gesture(qapp, tmp_path):
    from PySide6.QtCore import QPointF
    from PySide6.QtCore import Qt as QtCore

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        box = dialog.scene.transform_box
        rect = dialog.scene._item_scene_rect(item)
        anchor = rect.topLeft()
        start = rect.bottomRight()
        box.start("scale", "se", start)
        end = anchor + (start - anchor) * 1.5
        box.update(QPointF(end), QtCore.KeyboardModifier.NoModifier)
        box.commit()
        assert item.scale_pct == 100
        assert item.stretch_x == 150
        assert item.stretch_y == 150
        assert box._gesture is None
        assert dialog.undo_stack.can_undo()
        dialog._undo()
        assert item.stretch_x == 100
        assert item.stretch_y == 100
    finally:
        dialog._dirty = False
        dialog.close()


def test_transform_box_stretch_gesture(qapp, tmp_path):
    from PySide6.QtCore import QPointF
    from PySide6.QtCore import Qt as QtCore

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        box = dialog.scene.transform_box
        rect = dialog.scene._item_scene_rect(item)
        box.start("stretch", "e", QPointF(rect.right(), rect.center().y()))
        span = rect.right() - rect.left()
        box.update(
            QPointF(rect.left() + span * 2, rect.center().y()),
            QtCore.KeyboardModifier.NoModifier,
        )
        box.commit()
        assert item.stretch_x == 200
        assert item.stretch_y == 100
        dialog._undo()
        assert item.stretch_x == 100
    finally:
        dialog._dirty = False
        dialog.close()


def test_transform_box_rotate_gesture_snaps_with_shift(qapp, tmp_path):
    from PySide6.QtCore import QPointF
    from PySide6.QtCore import Qt as QtCore

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        box = dialog.scene.transform_box
        rect = dialog.scene._item_scene_rect(item)
        center = rect.center()
        radius = rect.width()
        box.start("rotate", "se", center + QPointF(radius, 0))
        box.update(center + QPointF(0, radius), QtCore.KeyboardModifier.ShiftModifier)
        box.commit()
        assert item.rotation == 90
        dialog._undo()
        assert item.rotation == 0
    finally:
        dialog._dirty = False
        dialog.close()


def test_transform_box_multi_selection_scales_together(qapp, tmp_path):
    from PySide6.QtCore import QPointF
    from PySide6.QtCore import Qt as QtCore

    dialog = make_dialog(tmp_path)
    try:
        a, b = dialog.items[0], dialog.items[1]
        a.setSelected(True)
        b.setSelected(True)
        box = dialog.scene.transform_box
        assert box._multi
        assert box._rect_item.isVisible()
        union = box._rect_item.rect()
        assert box.hit(QPointF(union.center().x(), union.top())) == (
            "stretch", "n"
        )
        assert box.hit(union.topRight()) == ("scale", "ne")
        anchor = union.topLeft()
        start = union.bottomRight()
        box.start("scale", "se", start)
        box.update(
            QPointF(anchor + (start - anchor) * 1.5),
            QtCore.KeyboardModifier.NoModifier,
        )
        box.commit()
        assert a.stretch_x == 150
        assert a.stretch_y == 150
        assert b.stretch_x == 150
        assert b.stretch_y == 150
        assert a.scale_pct == 100
        assert b.scale_pct == 100
        dialog._undo()
        assert a.stretch_x == 100
        assert b.stretch_x == 100
    finally:
        dialog._dirty = False
        dialog.close()


def test_transform_box_multi_selection_stretches_edges(qapp, tmp_path):
    from PySide6.QtCore import QPointF
    from PySide6.QtCore import Qt as QtCore

    dialog = make_dialog(tmp_path)
    try:
        a, b = dialog.items[0], dialog.items[1]
        a.setSelected(True)
        b.setSelected(True)
        box = dialog.scene.transform_box
        union = box._rect_item.rect()
        assert box._multi
        assert box._handles["e"].isVisible()
        assert not box._rotate_zones["se"].isVisible()

        box.start("stretch", "e", QPointF(union.right(), union.center().y()))
        span = union.right() - union.left()
        box.update(
            QPointF(union.left() + span * 2, union.center().y()),
            QtCore.KeyboardModifier.NoModifier,
        )
        box.commit()
        assert a.stretch_x == 200
        assert b.stretch_x == 200
        assert a.stretch_y == 100
        assert b.stretch_y == 100
        dialog._undo()
        assert a.stretch_x == 100
        assert b.stretch_x == 100

        box.start("stretch", "n", QPointF(union.center().x(), union.top()))
        span = union.bottom() - union.top()
        box.update(
            QPointF(union.center().x(), union.bottom() - span * 0.5),
            QtCore.KeyboardModifier.NoModifier,
        )
        box.commit()
        assert a.stretch_y == 50
        assert b.stretch_y == 50
        assert a.stretch_x == 100
    finally:
        dialog._dirty = False
        dialog.close()


def test_multi_selection_uses_one_shared_bounding_box(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        scene = dialog.scene
        a, b, c = dialog.items[:3]
        box = scene.transform_box

        a.setSelected(True)
        assert not box._multi
        assert box._rect_item.rect() == scene._item_scene_rect(a)
        assert all(zone.isVisible() for zone in box._rotate_zones.values())

        b.setSelected(True)
        c.setSelected(True)
        union = (
            scene._item_scene_rect(a)
            .united(scene._item_scene_rect(b))
            .united(scene._item_scene_rect(c))
        )
        assert box._multi
        assert box._rect_item.isVisible()
        assert box._rect_item.rect() == union
        assert not any(zone.isVisible() for zone in box._rotate_zones.values())
        inside = QPointF(
            union.center().x() + union.width() / 4, union.center().y()
        )
        assert box.hit(inside) is None

        b.dx += 30
        b._place()
        box.refresh()
        moved = (
            scene._item_scene_rect(a)
            .united(scene._item_scene_rect(b))
            .united(scene._item_scene_rect(c))
        )
        assert moved.right() > union.right()
        assert box._rect_item.rect() == moved

        c.setSelected(False)
        assert dialog._selected() == [a, b]
        assert box._rect_item.rect() == scene._item_scene_rect(a).united(
            scene._item_scene_rect(b)
        )

        a.setSelected(False)
        assert dialog._selected() == [b]
        assert not box._multi
        assert box._rect_item.rect() == scene._item_scene_rect(b)
        assert all(zone.isVisible() for zone in box._rotate_zones.values())
        dialog._apply_char_property("opacity", 40)
        assert b.opacity == 40
        assert a.opacity == 100 and c.opacity == 100
    finally:
        dialog._dirty = False
        dialog.close()


def test_panel_width_tracks_content(qapp, tmp_path):
    from PySide6.QtCore import Qt

    dialog = make_dialog(tmp_path)
    try:
        scroll = dialog.panel_scroll
        content = scroll.widget()
        assert scroll.minimumWidth() >= content.sizeHint().width()
        assert (
            scroll.horizontalScrollBarPolicy()
            == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
    finally:
        dialog._dirty = False
        dialog.close()


def test_spacing_group_starts_collapsed(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        assert dialog.character_group.isChecked()
        assert not dialog.global_group.isChecked()
        assert dialog.letter_spacing_spin.isHidden()
        assert not dialog.offset_x_spin.isHidden()
        dialog.global_group.setChecked(True)
        assert dialog.global_group.isChecked()
        assert not dialog.letter_spacing_spin.isHidden()
    finally:
        dialog._dirty = False
        dialog.close()


def test_transparency_grid_starts_at_one_and_a_half_image_size(qapp, tmp_path):
    from math import ceil

    from editor import TRANSPARENCY_GRID_SCALE

    dialog = make_dialog(tmp_path)
    try:
        scene = dialog.scene
        canvas_w, canvas_h = dialog.canvas_size
        grid = scene._background_bounds()
        assert grid.width() == ceil(canvas_w * TRANSPARENCY_GRID_SCALE)
        assert grid.height() == ceil(canvas_h * TRANSPARENCY_GRID_SCALE)
        assert abs(grid.center().x() - canvas_w / 2) <= 0.5
        assert abs(grid.center().y() - canvas_h / 2) <= 0.5
        assert grid.contains(QRectF(0, 0, canvas_w, canvas_h))
    finally:
        dialog._dirty = False
        dialog.close()


def test_transparency_grid_does_not_expand_with_image_or_content(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        scene = dialog.scene
        canvas_w, canvas_h = dialog.canvas_size
        grid = scene._background_bounds()

        item = dialog.items[-1]
        item.dx += canvas_w + 50
        item.dy += canvas_h + 40
        item._place()
        assert scene._background_bounds() == grid

        item.scale_pct = 300
        item.update_pixmap()
        assert scene._background_bounds() == grid

        item.setVisible(False)
        assert scene._background_bounds() == grid
        item.setVisible(True)
        assert scene._background_bounds() == grid

        dialog._set_canvas_size(round(canvas_w) + 200, round(canvas_h) + 150)
        assert scene._background_bounds() == grid
    finally:
        dialog._dirty = False
        dialog.close()


def test_extend_grid_button_expands_workspace_only(qapp, tmp_path):
    from editor import TRANSPARENCY_GRID_EXTEND_STEP

    dialog = make_dialog(tmp_path)
    try:
        scene = dialog.scene
        grid = scene._background_bounds()
        canvas_size = dialog.canvas_size
        positions = [item.pos() for item in dialog.items]
        assert not dialog.undo_stack.can_undo()

        dialog.extend_grid_btn.click()
        grown = scene._background_bounds()
        assert grown == grid.adjusted(
            -TRANSPARENCY_GRID_EXTEND_STEP,
            -TRANSPARENCY_GRID_EXTEND_STEP,
            TRANSPARENCY_GRID_EXTEND_STEP,
            TRANSPARENCY_GRID_EXTEND_STEP,
        )
        assert dialog.canvas_size == canvas_size
        assert [item.pos() for item in dialog.items] == positions
        assert not dialog.undo_stack.can_undo()
        assert not dialog._dirty
        assert scene.sceneRect().contains(grown)

        dialog.extend_grid_btn.click()
        assert scene._background_bounds() == grown.adjusted(
            -TRANSPARENCY_GRID_EXTEND_STEP,
            -TRANSPARENCY_GRID_EXTEND_STEP,
            TRANSPARENCY_GRID_EXTEND_STEP,
            TRANSPARENCY_GRID_EXTEND_STEP,
        )
    finally:
        dialog._dirty = False
        dialog.close()


def test_transform_updates_coalesce_until_commit(qapp, tmp_path):
    from PySide6.QtCore import QPointF
    from PySide6.QtCore import Qt as QtCore

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        box = dialog.scene.transform_box
        rect = dialog.scene._item_scene_rect(item)
        anchor = rect.topLeft()
        start = rect.bottomRight()
        box.start("scale", "se", start)
        box.update(QPointF(anchor + (start - anchor) * 1.5), QtCore.KeyboardModifier.NoModifier)
        assert item.stretch_x == 100
        assert box._pending is not None
        assert box._update_timer.isActive()
        box._flush_update()
        assert item.stretch_x == 150
        assert box._pending is None
        box.commit()
        assert item.stretch_x == 150
        dialog._undo()
        assert item.stretch_x == 100
    finally:
        dialog._dirty = False
        dialog.close()


def test_multi_scale_clamps_as_one(qapp, tmp_path):
    from PySide6.QtCore import QPointF
    from PySide6.QtCore import Qt as QtCore

    dialog = make_dialog(tmp_path)
    try:
        a, b = dialog.items[0], dialog.items[1]
        b.stretch_x = 300
        b.stretch_y = 300
        b.update_pixmap()
        a.setSelected(True)
        b.setSelected(True)
        box = dialog.scene.transform_box
        union = box._rect_item.rect()
        anchor = union.topLeft()
        start = union.bottomRight()
        box.start("scale", "se", start)
        box.update(
            QPointF(anchor + (start - anchor) * 1.5),
            QtCore.KeyboardModifier.NoModifier,
        )
        box.commit()
        limit = 400 / 300
        assert b.stretch_x == 400
        assert a.stretch_x == round(100 * limit)
        for item in (a, b):
            assert item.pos().x() == int(item.pos().x())
            assert item.pos().y() == int(item.pos().y())
        dialog._undo()
        assert a.stretch_x == 100
        assert b.stretch_x == 300
        assert b.scale_pct == 100
    finally:
        dialog._dirty = False
        dialog.close()


def test_multi_stretch_clamps_as_one(qapp, tmp_path):
    from PySide6.QtCore import QPointF
    from PySide6.QtCore import Qt as QtCore

    dialog = make_dialog(tmp_path)
    try:
        a, b = dialog.items[0], dialog.items[1]
        b.stretch_x = 390
        b.update_pixmap()
        a.setSelected(True)
        b.setSelected(True)
        box = dialog.scene.transform_box
        union = box._rect_item.rect()
        box.start("stretch", "e", QPointF(union.right(), union.center().y()))
        span = union.right() - union.left()
        box.update(
            QPointF(union.left() + span * 2, union.center().y()),
            QtCore.KeyboardModifier.NoModifier,
        )
        box.commit()
        assert b.stretch_x == 400
        assert a.stretch_x == round(100 * (400 / 390))
        assert a.stretch_y == 100
        assert b.stretch_y == 100
    finally:
        dialog._dirty = False
        dialog.close()


def test_scene_rect_grows_with_content(qapp, tmp_path):
    from editor import SCENE_PADDING

    dialog = make_dialog(tmp_path)
    try:
        scene = dialog.scene
        canvas_w, _canvas_h = dialog.canvas_size
        assert scene.sceneRect().width() >= canvas_w + 2 * SCENE_PADDING
        item = dialog.items[-1]
        item.dx += canvas_w + 200 - (item.base_x + item.dx)
        item._place()
        dialog._update_scene_rect()
        assert scene.sceneRect().right() >= item.pos().x() + item.pixmap().width()
        assert scene.sceneRect().contains(item.sceneBoundingRect())
    finally:
        dialog._dirty = False
        dialog.close()


def test_replace_inherits_transform(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.stretch_x = 150
        item.flip_h = True
        item.update_pixmap()
        before = dialog._replace_with_string(item, ["H", "I"])
        dialog._push(before)
        replacements = [
            i for i in dialog.items if not i.layout_anchored and i.isVisible()
        ]
        assert len(replacements) == 2
        for ni in replacements:
            assert (ni.stretch_x, ni.flip_h) == (150, True)
        first, second = replacements
        assert second.base_x > first.base_x
        dialog._undo()
        assert item.isVisible()
        assert all(
            not i.isVisible() for i in dialog.items if not i.layout_anchored
        )
    finally:
        dialog._dirty = False
        dialog.close()


def test_replace_inherits_tone_and_z_order(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.saturation = 40
        item.brightness = 130
        item.contrast = 160
        item.setZValue(3)
        dialog._replace_with_string(item, ["H", "I"])
        replacements = [
            i for i in dialog.items if not i.layout_anchored and i.isVisible()
        ]
        assert len(replacements) == 2
        for ni in replacements:
            assert (ni.saturation, ni.brightness, ni.contrast) == (
                40,
                130,
                160,
            )
            assert ni.zValue() == 3
    finally:
        dialog._dirty = False
        dialog.close()


def test_scale_slider_positions_use_stretched_size(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.stretch_y = 300
        item.update_pixmap()
        stretched_h = item.pixmap().height()
        dialog._begin_slider_undo()
        dialog.scale_slider.setValue(200)
        dialog._end_slider_undo()
        assert item.scale_pct == 200
        assert item.pixmap().height() == stretched_h * 2
        assert item.pos().y() == int(item.pos().y())
        dialog._undo()
        assert item.scale_pct == 100
    finally:
        dialog._dirty = False
        dialog.close()


def test_non_quarter_rotation_renders_clockwise(qapp, tmp_path):
    from PIL import Image

    from editor import QUALITY_ROTSPRITE, render_character

    sprite = Image.new("RGBA", (20, 20))
    for y in range(8):
        for x in range(8):
            sprite.putpixel((x, y), (255, 0, 0, 255))
    out = render_character(sprite, 100, 45, QUALITY_ROTSPRITE)
    red = [
        (x, y)
        for y in range(out.height)
        for x in range(out.width)
        if out.getpixel((x, y))[3] == 255
    ]
    assert red
    center_x = (out.width - 1) / 2
    center_y = (out.height - 1) / 2
    mean_x = sum(x for x, _ in red) / len(red)
    mean_y = sum(y for _, y in red) / len(red)
    assert mean_x >= center_x
    assert mean_y <= center_y


def test_scene_rect_tracks_nudged_items(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        for _ in range(40):
            dialog._nudge(10, 0)
        dialog._sync_panel()
        right = item.pos().x() + item.pixmap().width()
        assert dialog.scene.sceneRect().right() >= right
    finally:
        dialog._dirty = False
        dialog.close()


def test_middle_button_centers_selection_on_canvas(qapp, tmp_path):

    dialog = make_dialog(tmp_path)
    try:
        a, b = dialog.items[0], dialog.items[1]
        b.dx += 120
        b._place()
        a.setSelected(True)
        b.setSelected(True)
        union = QRectF(a.sceneBoundingRect()).united(b.sceneBoundingRect())
        canvas_w, canvas_h = dialog.canvas_size
        dialog._center_selection_on_canvas()
        new_union = QRectF(a.sceneBoundingRect()).united(b.sceneBoundingRect())
        assert abs(new_union.center().x() - canvas_w / 2) <= 1
        assert abs(new_union.center().y() - canvas_h / 2) <= 1
        for item in (a, b):
            assert item.pos().x() == int(item.pos().x())
            assert item.pos().y() == int(item.pos().y())
        dialog._undo()
        restored = QRectF(a.sceneBoundingRect()).united(b.sceneBoundingRect())
        assert restored.topLeft() == union.topLeft()
    finally:
        dialog._dirty = False
        dialog.close()


def test_undo_blocked_during_slider_gesture(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        dialog._begin_slider_undo()
        dialog.scale_slider.setValue(250)
        dialog._undo()
        assert item.scale_pct == 250
        dialog._end_slider_undo()
        assert item.scale_pct == 250
        dialog._undo()
        assert item.scale_pct == 100
    finally:
        dialog._dirty = False
        dialog.close()


def test_view_zoom_steps_through_aseprite_ladder(qapp, tmp_path):
    from editor import ZOOM_SCALES

    dialog = make_dialog(tmp_path)
    try:
        view = dialog.view
        view.zoom_to(1.0)
        view.zoom_in()
        assert view.transform().m11() == 2.0
        view.zoom_out()
        assert view.transform().m11() == 1.0
        for _ in range(40):
            view.zoom_out()
        assert view.transform().m11() == ZOOM_SCALES[0]
        for _ in range(80):
            view.zoom_in()
        assert view.transform().m11() == ZOOM_SCALES[-1]
    finally:
        dialog._dirty = False
        dialog.close()


def test_zoom_entry_snaps_input_to_nearest_preset(qapp, tmp_path):
    from editor import ZOOM_SCALES

    dialog = make_dialog(tmp_path)
    try:
        entry = dialog.zoom_entry
        entry.setText("33")
        entry._commit()
        assert abs(dialog.view.transform().m11() - ZOOM_SCALES[10]) < 1e-9
        entry.setText("9999")
        entry._commit()
        assert dialog.view.transform().m11() == ZOOM_SCALES[-1]
        entry.setText("nonsense")
        entry._commit()
        assert entry.text() == str(round(ZOOM_SCALES[-1] * 100))
    finally:
        dialog._dirty = False
        dialog.close()


def test_escape_clears_selection_before_closing(qapp, tmp_path, monkeypatch):
    dialog = make_dialog(tmp_path)
    try:
        dialog.items[0].setSelected(True)
        rejects = []
        monkeypatch.setattr(dialog, "reject", lambda: rejects.append(True))
        dialog._escape_pressed()
        assert rejects == []
        assert not dialog.items[0].isSelected()
        dialog._escape_pressed()
        assert rejects == [True]
    finally:
        dialog._dirty = False
        dialog.close()


def test_icon_only_buttons_have_accessible_names(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        assert dialog.zoom_in_btn.accessibleName() == "Zoom in"
        assert dialog.zoom_out_btn.accessibleName() == "Zoom out"
        assert dialog.help_btn.accessibleName() == "Editor help"
    finally:
        dialog._dirty = False
        dialog.close()


def test_rotated_render_runs_on_worker_thread(qapp, tmp_path, monkeypatch):
    import threading

    import editor as editor_module

    dialog = make_dialog(tmp_path, worker_renders=True)
    try:
        threads = []
        original = editor_module.render_character

        def spy(*args, **kwargs):
            threads.append(threading.get_ident())
            return original(*args, **kwargs)

        monkeypatch.setattr(editor_module, "render_character", spy)
        item = dialog.items[0]
        item.rotation = 45
        item.update_pixmap()
        assert item._pix_cache.get(item._cache_key()) is None
        assert not item.pixmap().isNull()
        for _ in range(500):
            if item._pix_cache.get(item._cache_key()) is not None:
                break
            qapp.processEvents()
        assert item._pix_cache.get(item._cache_key()) is not None
        assert any(t != threading.get_ident() for t in threads)
    finally:
        dialog._dirty = False
        dialog.close()


def test_dialog_destroy_under_pending_renders_does_not_abort(qapp, tmp_path):
    import gc

    dialog = make_dialog(tmp_path)
    for item in dialog.items:
        item.rotation = 217
        item.update_pixmap()
    dialog._dirty = False
    dialog.close()
    del dialog
    gc.collect()
    qapp.processEvents()


def test_space_drag_pans_the_view(qapp, tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    dialog = make_dialog(tmp_path)
    try:
        view = dialog.view
        view.zoom_to(4.0)
        h0 = view.horizontalScrollBar().value()
        v0 = view.verticalScrollBar().value()
        QTest.keyPress(view, Qt.Key_Space)
        assert view._space_pan
        QTest.mousePress(view.viewport(), Qt.LeftButton, pos=QPoint(300, 300))
        assert view._pan_start is not None
        QTest.mouseMove(view.viewport(), QPoint(200, 200))
        QTest.mouseRelease(
            view.viewport(), Qt.LeftButton, pos=QPoint(200, 200)
        )
        QTest.keyRelease(view, Qt.Key_Space)
        assert not view._space_pan
        assert view._pan_start is None
        assert view.horizontalScrollBar().value() == h0 + 100
        assert view.verticalScrollBar().value() == v0 + 100
    finally:
        dialog._dirty = False
        dialog.close()


def test_undo_redo_buttons_colored_only_when_available(qapp, tmp_path):
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QApplication

    dialog = make_dialog(tmp_path)
    try:
        assert not dialog.undo_btn.isEnabled()
        assert not dialog.undo_btn.font().bold()
        assert not dialog.redo_btn.isEnabled()
        assert not dialog.redo_btn.font().bold()
        dialog.items[0].setSelected(True)
        dialog._nudge(2, 0)
        assert dialog.undo_btn.isEnabled()
        assert dialog.undo_btn.font().bold()
        expected = QApplication.palette().color(
            QPalette.ColorGroup.Active, QPalette.ColorRole.Link
        )
        assert (
            dialog.undo_btn.palette().color(
                QPalette.ColorGroup.Active, QPalette.ColorRole.ButtonText
            )
            == expected
        )
        assert not dialog.redo_btn.font().bold()
        dialog._undo()
        assert not dialog.undo_btn.isEnabled()
        assert not dialog.undo_btn.font().bold()
        assert dialog.redo_btn.isEnabled()
        assert dialog.redo_btn.font().bold()
    finally:
        dialog._dirty = False
        dialog.close()


def test_checker_brush_is_cached_and_scene_anchored(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        brush = dialog.scene._checker_brush(2.0)
        assert brush is dialog.scene._checker_brush(2.0)
        assert dialog.scene._checker_brush(4.0) is not brush
    finally:
        dialog._dirty = False
        dialog.close()


def test_render_character_opacity_scales_alpha():
    from PIL import Image

    from editor import render_character

    sprite = Image.new("RGBA", (2, 2), (255, 0, 0, 200))
    out = render_character(sprite, opacity=50)
    assert out.getpixel((0, 0)) == (255, 0, 0, 100)
    assert render_character(sprite).getpixel((0, 0)) == (255, 0, 0, 200)
    assert sprite.getpixel((0, 0)) == (255, 0, 0, 200)


def test_shift_sprite_hue_rotates_colors_and_keeps_neutrals():
    import colorsys

    from PIL import Image

    from editor import shift_sprite_hue

    sprite = Image.new("RGBA", (3, 1))
    sprite.putpixel((0, 0), (255, 0, 0, 255))
    sprite.putpixel((1, 0), (248, 248, 248, 255))
    sprite.putpixel((2, 0), (0, 0, 0, 255))
    out = shift_sprite_hue(sprite, 120)
    assert out.getpixel((1, 0)) == (248, 248, 248, 255)
    assert out.getpixel((2, 0)) == (0, 0, 0, 255)
    r, g, b = out.getpixel((0, 0))[:3]
    hue = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)[0] * 360
    assert abs(hue - 120) <= 2
    assert sprite.getpixel((0, 0)) == (255, 0, 0, 255)


def test_cache_key_includes_opacity_and_hue(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        key = item._cache_key()
        assert len(key) == 11
        assert key[6] == 100 and key[7] == 0
        item.opacity = 50
        item.hue_shift = 90
        assert item._cache_key() != key
        assert item.tinted_sprite(compute=True) is not item.sprite
        assert item.tinted_sprite() is item.tinted_sprite(compute=True)
        item.hue_shift = 0
        assert item.tinted_sprite() is item.sprite
    finally:
        dialog._dirty = False
        dialog.close()


def test_opacity_and_hue_apply_slider_sync_and_undo(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        dialog.opacity_spin.setValue(40)
        assert item.opacity == 40
        assert dialog.opacity_slider.value() == 40
        dialog.hue_spin.setValue(120)
        assert item.hue_shift == 120
        assert dialog.hue_slider.value() == 120
        dialog._undo()
        assert item.hue_shift == 0 and item.opacity == 40
        dialog._undo()
        assert item.opacity == 100
        dialog.opacity_spin.setValue(30)
        dialog._reset_to_original()
        assert item.opacity == 100 and item.hue_shift == 0
    finally:
        dialog._dirty = False
        dialog.close()


def test_duplicate_selection_copies_transforms_and_undo_hides(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.scale_pct = 150
        item.opacity = 60
        item.hue_shift = 45
        item.saturation = 40
        item.brightness = 130
        item.contrast = 160
        item.setZValue(3)
        item.rotation = 30
        count = len(dialog.items)
        dialog._duplicate_selection()
        assert len(dialog.items) == count + 1
        ni = dialog.items[-1]
        assert ni.char == item.char
        assert ni.scale_pct == 150
        assert ni.opacity == 60
        assert ni.hue_shift == 45
        assert (ni.saturation, ni.brightness, ni.contrast) == (40, 130, 160)
        assert ni.zValue() == 3
        assert ni.rotation == 30
        assert ni.isVisible()
        assert ni.isSelected()
        dialog._undo()
        assert not ni.isVisible()
        dialog._redo()
        assert ni.isVisible()
    finally:
        dialog._dirty = False
        dialog.close()


def test_z_order_front_back_with_undo_and_export(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        first, second = dialog.items[0], dialog.items[1]
        first.setSelected(True)
        dialog._reorder_selection(True)
        assert first.zValue() > second.zValue()
        order = [
            id(item) for item in sorted(dialog.items, key=lambda e: e.zValue())
        ]
        assert order[-1] == id(first)
        dialog._undo()
        assert first.zValue() == 0.0 and second.zValue() == 0.0
        dialog._reorder_selection(False)
        assert first.zValue() < second.zValue()
        order = [
            id(item) for item in sorted(dialog.items, key=lambda e: e.zValue())
        ]
        assert order[0] == id(first)
        dialog._undo()
        second.dx = first.dx + 5
        second.dy = first.dy + 5
        assert dialog.export_image() is True
    finally:
        dialog._dirty = False
        dialog.close()


def _rotated_offset(angle_deg, dx, dy):
    import math

    rad = math.radians(angle_deg)
    return QPointF(
        dx * math.cos(rad) - dy * math.sin(rad),
        dx * math.sin(rad) + dy * math.cos(rad),
    )


def test_transform_box_hit_works_rotated(qapp, tmp_path):

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.rotation = 90
        item.update_pixmap()
        box = dialog.scene.transform_box
        rect = box._rect_item.rect()
        center = rect.center()
        corner = center + _rotated_offset(90, -rect.width() / 2, -rect.height() / 2)
        assert box.hit(corner) == ("scale", "nw")
        edge = center + _rotated_offset(90, 0, -rect.height() / 2)
        assert box.hit(edge) == ("stretch", "n")
    finally:
        dialog._dirty = False
        dialog.close()


def test_stretch_on_rotated_item_follows_item_axes(qapp, tmp_path):

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.rotation = 90
        item.update_pixmap()
        box = dialog.scene.transform_box
        rect = box._rect_item.rect()
        center = rect.center()
        anchor = center + _rotated_offset(90, -rect.width() / 2, 0)
        start = center + _rotated_offset(90, rect.width() / 2, 0)
        box.start("stretch", "e", start)
        box.update(
            center + _rotated_offset(90, rect.width() * 1.5, 0), Qt.NoModifier
        )
        box.commit()
        assert item.stretch_x == 200
        new_rect = box._rect_item.rect()
        new_anchor = new_rect.center() + _rotated_offset(
            90, -new_rect.width() / 2, 0
        )
        assert abs(new_anchor.x() - anchor.x()) <= 1
        assert abs(new_anchor.y() - anchor.y()) <= 1
    finally:
        dialog._dirty = False
        dialog.close()


def test_scale_on_rotated_item_pins_opposite_corner(qapp, tmp_path):

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.rotation = 90
        item.update_pixmap()
        box = dialog.scene.transform_box
        rect = box._rect_item.rect()
        center = rect.center()
        anchor = center + _rotated_offset(90, -rect.width() / 2, -rect.height() / 2)
        start = center + _rotated_offset(90, rect.width() / 2, rect.height() / 2)
        box.start("scale", "se", start)
        box.update(
            center + _rotated_offset(90, rect.width() * 1.5, rect.height() * 1.5),
            Qt.NoModifier,
        )
        box.commit()
        assert item.scale_pct == 100
        assert item.stretch_x == 200
        assert item.stretch_y == 200
        new_rect = dialog.scene._item_scene_rect(item)
        old_dist = ((center.x() - anchor.x()) ** 2 + (center.y() - anchor.y()) ** 2) ** 0.5
        new_center = new_rect.center()
        new_dist = (
            (new_center.x() - anchor.x()) ** 2 + (new_center.y() - anchor.y()) ** 2
        ) ** 0.5
        assert abs(new_dist - 2 * old_dist) <= 1.5
    finally:
        dialog._dirty = False
        dialog.close()


def test_marquee_selects_intersecting_characters(qapp, tmp_path):
    from PySide6.QtTest import QTest

    dialog = make_dialog(tmp_path)
    try:
        view = dialog.view
        first, second = dialog.items[0], dialog.items[1]
        second.dx += 200
        second._place()
        band_rect = first.sceneBoundingRect()
        press_at = view.mapFromScene(
            band_rect.topLeft() - QPointF(5, 5)
        )
        release_at = view.mapFromScene(band_rect.bottomRight() + QPointF(5, 5))
        QTest.mousePress(
            view.viewport(), Qt.LeftButton, pos=press_at
        )
        assert dialog.scene._band_start is not None
        QTest.mouseMove(view.viewport(), release_at)
        QTest.mouseRelease(view.viewport(), Qt.LeftButton, pos=release_at)
        assert first.isSelected()
        assert not second.isSelected()
    finally:
        dialog._dirty = False
        dialog.close()


def test_marquee_shift_adds_and_alt_subtracts(qapp, tmp_path):
    from PySide6.QtTest import QTest

    dialog = make_dialog(tmp_path)
    try:
        view = dialog.view
        first, second = dialog.items[0], dialog.items[1]
        second.dx += 200
        second._place()
        first.setSelected(True)

        def drag_over(item, modifiers):
            band = item.sceneBoundingRect()
            press_at = view.mapFromScene(band.topLeft() - QPointF(5, 5))
            release_at = view.mapFromScene(band.bottomRight() + QPointF(5, 5))
            QTest.mousePress(view.viewport(), Qt.LeftButton, pos=press_at)
            QTest.mouseMove(view.viewport(), release_at)
            QTest.mouseRelease(view.viewport(), Qt.LeftButton, modifiers, release_at)

        drag_over(second, Qt.KeyboardModifier.ShiftModifier)
        assert first.isSelected() and second.isSelected()
        drag_over(second, Qt.KeyboardModifier.AltModifier)
        assert first.isSelected() and not second.isSelected()
    finally:
        dialog._dirty = False
        dialog.close()


def test_marquee_plain_click_clears_and_escape_cancels(qapp, tmp_path):
    from PySide6.QtTest import QTest

    dialog = make_dialog(tmp_path)
    try:
        view = dialog.view
        dialog.items[0].setSelected(True)
        empty = QPointF(
            dialog.scene._background_bounds().left() - 80,
            dialog.scene._background_bounds().center().y(),
        )
        pos = view.mapFromScene(empty)
        QTest.mousePress(view.viewport(), Qt.LeftButton, pos=pos)
        assert dialog.scene._band_start is not None
        dialog._escape_pressed()
        assert dialog.scene._band_start is None
        QTest.mouseRelease(view.viewport(), Qt.LeftButton, pos=pos)
        QTest.mousePress(view.viewport(), Qt.LeftButton, pos=pos)
        QTest.mouseRelease(view.viewport(), Qt.LeftButton, pos=pos)
        assert not dialog.items[0].isSelected()
    finally:
        dialog._dirty = False
        dialog.close()


def test_sync_panel_clamps_huge_offsets_into_spin_range(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.dx = 2_470_000_000
        item.dy = -2_470_000_000
        dialog._sync_panel()
        assert dialog.offset_x_spin.value() == dialog.offset_x_spin.maximum()
        assert dialog.offset_y_spin.value() == dialog.offset_y_spin.minimum()
    finally:
        dialog._dirty = False
        dialog.close()


def test_corner_scale_is_free_per_axis(qapp, tmp_path):
    from PySide6.QtCore import QPointF
    from PySide6.QtCore import Qt as QtCore

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        box = dialog.scene.transform_box
        rect = dialog.scene._item_scene_rect(item)
        anchor = rect.topLeft()
        start = rect.bottomRight()
        box.start("scale", "se", start)
        end = QPointF(
            anchor.x() + (start.x() - anchor.x()) * 1.5,
            anchor.y() + (start.y() - anchor.y()) * 1.25,
        )
        box.update(end, QtCore.KeyboardModifier.NoModifier)
        box.commit()
        assert item.stretch_x == 150
        assert item.stretch_y == 125
        new_rect = dialog.scene._item_scene_rect(item)
        assert abs(new_rect.topLeft().x() - anchor.x()) <= 1
        assert abs(new_rect.topLeft().y() - anchor.y()) <= 1
    finally:
        dialog._dirty = False
        dialog.close()


def test_corner_scale_with_shift_keeps_aspect_ratio(qapp, tmp_path):
    from PySide6.QtCore import QPointF
    from PySide6.QtCore import Qt as QtCore

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        box = dialog.scene.transform_box
        rect = dialog.scene._item_scene_rect(item)
        anchor = rect.topLeft()
        start = rect.bottomRight()
        box.start("scale", "se", start)
        end = QPointF(
            anchor.x() + (start.x() - anchor.x()) * 1.5,
            anchor.y() + (start.y() - anchor.y()) * 1.5,
        )
        box.update(end, QtCore.KeyboardModifier.ShiftModifier)
        box.commit()
        assert item.stretch_x == item.stretch_y
        assert item.stretch_x != 100
    finally:
        dialog._dirty = False
        dialog.close()


def test_export_refuses_absurd_compositions_with_warning(qapp, tmp_path, monkeypatch):
    warnings = []
    monkeypatch.setattr(
        "editor.QMessageBox.warning",
        lambda parent, title, text: warnings.append((title, text)),
    )
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.dx = 100000
        item.dy = 100000
        assert dialog.export_image() is False
        assert len(warnings) == 1
        assert warnings[0][0] == "Export Too Large"
        assert not list(tmp_path.iterdir())
    finally:
        dialog._dirty = False
        dialog.close()


def test_zoom_entry_stays_compact_and_grows_with_text(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        entry = dialog.zoom_entry
        metrics = entry.fontMetrics()
        base = entry.minimumWidth()
        assert base == metrics.horizontalAdvance("100") + 20
        entry.set_zoom(2.0)
        assert entry.minimumWidth() == max(
            metrics.horizontalAdvance("100"), metrics.horizontalAdvance("200")
        ) + 20
        assert entry.text() == "200"
        entry.set_zoom(64.0)
        assert entry.minimumWidth() > base
        assert entry.minimumWidth() == max(
            metrics.horizontalAdvance("100"), metrics.horizontalAdvance("6400")
        ) + 20
        assert entry.text() == "6400"
        entry.set_zoom(1.0)
        assert entry.minimumWidth() == base
    finally:
        dialog._dirty = False
        dialog.close()


def test_font_color_combo_recolors_every_character(qapp, tmp_path):
    from image_generation import get_font_colors

    dialog = make_dialog(tmp_path)
    try:
        colors = get_font_colors(1)
        if len(colors) < 2:
            return
        item = dialog.items[0]
        before = set(item.sprite.get_flattened_data())
        target = next(color for color in colors if color != "Blue")
        dialog.font_color_combo.setCurrentText(target)
        after = set(item.sprite.get_flattened_data())
        assert dialog.params["color"] == target
        assert before != after
        dialog.font_color_combo.setCurrentText("Blue")
        assert set(item.sprite.get_flattened_data()) == before
    finally:
        dialog._dirty = False
        dialog.close()


def test_marquee_previews_selection_while_dragging(qapp, tmp_path):
    from PySide6.QtTest import QTest

    dialog = make_dialog(tmp_path)
    try:
        view = dialog.view
        first, second = dialog.items[0], dialog.items[1]
        second.dx += 200
        second._place()
        band = first.sceneBoundingRect()
        press_at = view.mapFromScene(band.topLeft() - QPointF(5, 5))
        release_at = view.mapFromScene(band.bottomRight() + QPointF(5, 5))
        QTest.mousePress(view.viewport(), Qt.LeftButton, pos=press_at)
        dialog.scene._update_marquee(
            view.mapToScene(release_at), Qt.NoModifier
        )
        previews = [
            item
            for item in dialog.scene._preview_pool
            if item.isVisible()
        ]
        assert len(previews) == 1
        assert previews[0].rect() == first.sceneBoundingRect()
        assert not first.isSelected()
        dialog.scene._finish_marquee(
            _FakeRelease(Qt.NoModifier)
        )
        assert first.isSelected()
    finally:
        dialog._dirty = False
        dialog.close()


def test_marquee_preview_respects_shift_and_alt(qapp, tmp_path):
    from PySide6.QtTest import QTest

    dialog = make_dialog(tmp_path)
    try:
        view = dialog.view
        first, second = dialog.items[0], dialog.items[1]
        second.dx += 200
        second._place()
        first.setSelected(True)

        band = second.sceneBoundingRect()
        press_at = view.mapFromScene(band.topLeft() - QPointF(5, 5))
        release_at = view.mapFromScene(band.bottomRight() + QPointF(5, 5))
        QTest.mousePress(view.viewport(), Qt.LeftButton, pos=press_at)
        dialog.scene._update_marquee(
            view.mapToScene(release_at), Qt.KeyboardModifier.ShiftModifier
        )
        visible = [
            item for item in dialog.scene._preview_pool if item.isVisible()
        ]
        assert len(visible) == 2
        dialog.scene._update_marquee(
            view.mapToScene(release_at), Qt.KeyboardModifier.AltModifier
        )
        visible = [
            item for item in dialog.scene._preview_pool if item.isVisible()
        ]
        assert len(visible) == 1
        assert visible[0].rect() == first.sceneBoundingRect()
        dialog.scene.cancel_marquee()
        assert not any(
            item.isVisible() for item in dialog.scene._preview_pool
        )
        assert first.isSelected()
    finally:
        dialog._dirty = False
        dialog.close()


def test_transform_box_hides_while_marquee_drag_active(qapp, tmp_path):
    from PySide6.QtTest import QTest

    dialog = make_dialog(tmp_path)
    try:
        view = dialog.view
        first = dialog.items[0]
        first.setSelected(True)
        dialog.scene.transform_box.refresh()
        assert dialog.scene.transform_box._rect_item.isVisible()
        band = first.sceneBoundingRect()
        pos = view.mapFromScene(band.center() + QPointF(60, 0))
        QTest.mousePress(view.viewport(), Qt.LeftButton, pos=pos)
        assert dialog.scene._band_start is not None
        assert not dialog.scene.transform_box._rect_item.isVisible()
        dialog.scene.cancel_marquee()
        dialog.scene.transform_box.refresh()
        assert dialog.scene.transform_box._rect_item.isVisible()
    finally:
        dialog._dirty = False
        dialog.close()


def test_dragging_selected_item_moves_instead_of_marquee(qapp, tmp_path):
    from PySide6.QtTest import QTest

    dialog = make_dialog(tmp_path)
    try:
        view = dialog.view
        item = dialog.items[1]
        item.setSelected(True)
        dialog.scene.transform_box.refresh()
        center = dialog.scene._item_scene_rect(item).center()
        start = view.mapFromScene(center)
        end = view.mapFromScene(center + QPointF(20, 0))
        QTest.mousePress(view.viewport(), Qt.LeftButton, pos=start)
        assert dialog.scene._band_start is None
        QTest.mouseMove(view.viewport(), end)
        QTest.mouseRelease(view.viewport(), Qt.LeftButton, pos=end)
        assert item.pos().x() != 34
        assert dialog.scene._band_start is None
        assert dialog._dirty
        moved = item.capture_state()
        dialog._undo()
        assert item.pos().x() == 34
        assert not dialog._dirty
        dialog._redo()
        assert item.capture_state() == moved
        assert dialog._dirty
    finally:
        dialog._dirty = False
        dialog.close()


def test_per_character_color_variant(qapp, tmp_path):
    from image_generation import get_font_colors

    dialog = make_dialog(tmp_path)
    try:
        colors = get_font_colors(1)
        if len(colors) < 2:
            return
        a, b = dialog.items[0], dialog.items[1]
        target = next(color for color in colors if color != "Blue")
        b.setSelected(True)
        dialog.item_color_combo.setCurrentText(target)
        assert b.color_variant == target
        assert a.color_variant == "Blue"
        before_b = set(b.sprite.get_flattened_data())
        assert before_b != set(a.sprite.get_flattened_data())
        dialog._undo()
        assert b.color_variant == "Blue"
        assert set(b.sprite.get_flattened_data()) == set(
            a.sprite.get_flattened_data()
        )
        b.setSelected(True)
        dialog.item_color_combo.setCurrentText(target)
        dialog._duplicate_selection()
        duplicate = dialog.items[-1]
        assert duplicate.color_variant == target
        dialog._undo()
    finally:
        dialog._dirty = False
        dialog.close()


def test_view_bounds_track_content_while_grid_stays_fixed(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        scene = dialog.scene
        item = dialog.items[-1]
        grid = scene._background_bounds()
        initial = scene._content_bounds()
        assert scene._content_bounds() == initial
        item.dx += 200
        item._place()
        assert scene._background_bounds() == grid
        grown = scene._content_bounds()
        assert grown.right() > initial.right()
        item.setVisible(False)
        shrunk = scene._content_bounds()
        assert shrunk.right() < grown.right()
        item.setVisible(True)
        assert scene._content_bounds().right() == grown.right()
        old_size = (item.scale_pct, item.stretch_x)
        item.scale_pct = 400
        item.stretch_x = 400
        item.update_pixmap()
        assert scene._content_bounds().right() > grown.right()
        assert scene._background_bounds() == grid
        item.scale_pct, item.stretch_x = old_size
        item.update_pixmap()
        dialog._update_scene_rect()
    finally:
        dialog._dirty = False
        dialog.close()


def test_slider_gesture_commit_keeps_panel_and_scene_consistent(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        dialog._begin_slider_undo()
        dialog.scale_slider.setValue(180)
        assert item.scale_pct == 180
        assert dialog.undo_stack.can_undo() is False
        dialog._end_slider_undo()
        assert dialog.undo_stack.can_undo()
        assert dialog.scale_spin.value() == 180
        rect_after = dialog.scene._item_scene_rect(item)
        assert rect_after.width() > item.pixmap().width() - 1
        dialog._undo()
        assert item.scale_pct == 100
        assert dialog.scene._item_scene_rect(item).width() < rect_after.width()
    finally:
        dialog._dirty = False
        dialog.close()


def test_drag_keeps_grid_fixed_but_view_bounds_fresh(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        scene = dialog.scene
        item = dialog.items[-1]
        grid = scene._background_bounds()
        before = scene._content_bounds()
        item.setPos(item.pos().x() + 300, item.pos().y())
        assert scene._background_bounds() == grid
        assert scene._content_bounds().right() > before.right()
        item.moveBy(100, 0)
        assert scene._background_bounds() == grid
        assert scene._content_bounds().right() > before.right() + 100
        dialog._update_scene_rect()
        assert scene.sceneRect().contains(item.sceneBoundingRect())
    finally:
        dialog._dirty = False
        dialog.close()


def test_zoom_entry_updates_while_focused_until_user_types(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        dialog.show()
        qapp.processEvents()
        entry = dialog.zoom_entry
        entry.setFocus()
        qapp.processEvents()
        entry.hasFocus = lambda: True
        entry.set_zoom(4.0)
        assert entry.text() == "400"
        entry.setText("900")
        entry.setModified(True)
        entry.set_zoom(2.0)
        assert entry.text() == "900"
        entry._commit()
        assert dialog.view.transform().m11() == 8.0
        assert entry.text() == "800"
        assert not entry.isModified()
        entry.setText("nonsense")
        entry.setModified(True)
        entry._commit()
        assert entry.text() == "800"
    finally:
        dialog._dirty = False
        dialog.close()


def test_canvas_size_apply_and_crop_to_content(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        canvas_w, canvas_h = (round(value) for value in dialog.canvas_size)
        item = dialog.items[0]
        item.setSelected(True)
        item.dx += 60
        item.dy += 40
        item._place()
        dialog._crop_to_content()
        crop_w, crop_h = dialog.canvas_size
        assert crop_w < canvas_w or crop_h < canvas_h
        assert crop_w >= 1 and crop_h >= 1
        rect = dialog.scene._item_scene_rect(item)
        assert rect.left() >= -1 and rect.top() >= -1
        assert dialog.canvas_w_spin.value() == crop_w
        assert dialog.canvas_h_spin.value() == crop_h
        dialog._undo()
        assert tuple(dialog.canvas_size) == (canvas_w, canvas_h)
        assert item.dx == 60 and item.dy == 40
        dialog.canvas_w_spin.setValue(canvas_w + 50)
        assert tuple(dialog.canvas_size) == (canvas_w + 50, canvas_h)
        dialog.canvas_h_spin.setValue(canvas_h + 25)
        assert tuple(dialog.canvas_size) == (canvas_w + 50, canvas_h + 25)
        dialog._undo()
        assert tuple(dialog.canvas_size) == (canvas_w + 50, canvas_h)
        dialog._undo()
        assert tuple(dialog.canvas_size) == (canvas_w, canvas_h)
    finally:
        dialog._dirty = False
        dialog.close()


class _RecordingDispatcher:
    def __init__(self):
        self.requests = []

    def request(self, item, key):
        self.requests.append((item, key))


def test_scale_slider_defers_render_to_worker(qapp, tmp_path, monkeypatch):
    import threading

    import editor as editor_module

    dialog = make_dialog(tmp_path, worker_renders=True)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        gui_threads = []
        original = editor_module.render_character

        def spy(*args, **kwargs):
            gui_threads.append(threading.get_ident())
            return original(*args, **kwargs)

        monkeypatch.setattr(editor_module, "render_character", spy)
        center_before = item.sceneBoundingRect().center()
        dialog._begin_slider_undo()
        dialog.scale_slider.setValue(200)
        assert item.scale_pct == 200
        assert threading.get_ident() not in gui_threads
        assert item._pix_cache.get(item._cache_key()) is None
        dialog._end_slider_undo()
        rendered = original(item.sprite, 200, 0)
        item.apply_rendered(item.sprite, item._cache_key(), rendered)
        assert item.pixmap().width() == rendered.width
        assert item._pending_center is None
        center_after = item.sceneBoundingRect().center()
        assert abs(center_after.x() - center_before.x()) <= 1
        assert abs(center_after.y() - center_before.y()) <= 1
    finally:
        dialog._dirty = False
        dialog.close()


def test_scale_slider_recenters_rotated_item_on_render(qapp, tmp_path):
    from editor import render_character

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.rotation = 45
        dispatcher = _RecordingDispatcher()
        item._dispatcher = dispatcher
        dialog._apply_char_property("scale_pct", 200)
        assert len(dispatcher.requests) == 1
        assert item._pending_center is not None
        pending = QPointF(item._pending_center)
        rendered = render_character(item.sprite, 200, 45)
        item.apply_rendered(item.sprite, item._cache_key(), rendered)
        assert item._pending_center is None
        center = item.sceneBoundingRect().center()
        assert abs(center.x() - pending.x()) <= 1
        assert abs(center.y() - pending.y()) <= 1
    finally:
        dialog._dirty = False
        dialog.close()


def test_scale_drag_keeps_rotated_item_center_while_renders_pend(
    qapp, tmp_path
):
    from editor import render_character

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.rotation = 45
        item.update_pixmap()
        item._dispatcher = _RecordingDispatcher()
        center_before = item.sceneBoundingRect().center()
        dialog._begin_slider_undo()
        dialog.scale_slider.setValue(150)
        item.apply_rendered(
            item.sprite, item._cache_key(), render_character(item.sprite, 150, 45)
        )
        for value in (200, 250, 300):
            dialog.scale_slider.setValue(value)
        dialog._end_slider_undo()
        rendered = render_character(item.sprite, 300, 45)
        item.apply_rendered(item.sprite, item._cache_key(), rendered)
        center_after = item.sceneBoundingRect().center()
        assert abs(center_after.x() - center_before.x()) <= 1
        assert abs(center_after.y() - center_before.y()) <= 1
    finally:
        dialog._dirty = False
        dialog.close()


def test_scale_ticks_keep_rotated_item_center_while_renders_pend(
    qapp, tmp_path
):
    from editor import render_character

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.rotation = 45
        item.update_pixmap()
        item._dispatcher = _RecordingDispatcher()
        center_before = item.sceneBoundingRect().center()
        for value in (150, 200, 250, 300):
            dialog._apply_char_property("scale_pct", value, push=False)
        rendered = render_character(item.sprite, 300, 45)
        item.apply_rendered(item.sprite, item._cache_key(), rendered)
        center_after = item.sceneBoundingRect().center()
        assert abs(center_after.x() - center_before.x()) <= 1
        assert abs(center_after.y() - center_before.y()) <= 1
    finally:
        dialog._dirty = False
        dialog.close()


def test_stale_scale_render_is_cached_but_not_shown(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        dispatcher = _RecordingDispatcher()
        item._dispatcher = dispatcher
        dialog._apply_char_property("scale_pct", 200)
        stale_key = item._cache_key()
        dialog._apply_char_property("scale_pct", 250)
        height_before = item.pixmap().height()
        item.apply_rendered(item.sprite, stale_key, item.sprite.copy())
        assert stale_key in item._pix_cache
        assert item._cache_key() != stale_key
        assert item.pixmap().height() == height_before
    finally:
        dialog._dirty = False
        dialog.close()


def test_scale_render_cache_revisits_are_synchronous(qapp, tmp_path):
    from editor import render_character

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        dispatcher = _RecordingDispatcher()
        item._dispatcher = dispatcher
        dialog._apply_char_property("scale_pct", 250)
        assert len(dispatcher.requests) == 1
        rendered = render_character(item.sprite, 250, 0)
        item.apply_rendered(item.sprite, item._cache_key(), rendered)
        assert item.pixmap().width() == rendered.width
        dialog._apply_char_property("scale_pct", 100)
        assert item._pending_center is None
        dialog._apply_char_property("scale_pct", 250)
        assert len(dispatcher.requests) == 1
        assert item._pending_center is None
        assert item.pixmap().width() == rendered.width
    finally:
        dialog._dirty = False
        dialog.close()


def test_scene_rect_growth_repaints_background(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        dialog.show()
        qapp.processEvents()
        dialog.view.zoom_to(12.0)
        scene = dialog.scene
        before = QRectF(scene.sceneRect())
        regions = []
        scene.changed.connect(regions.append)
        item = dialog.items[0]
        item.moveBy(before.width(), 0)
        dialog._update_scene_rect()
        qapp.processEvents()
        after = scene.sceneRect()
        assert after.right() > before.right()
        assert regions
        assert any(
            region.right() > before.right()
            for batch in regions
            for region in batch
        )
    finally:
        dialog._dirty = False
        dialog.close()


class _FakeStandardButtons:
    Yes = 1
    No = 2


class _FakeMessageBox:
    StandardButton = _FakeStandardButtons
    next_result = _FakeStandardButtons.No
    autocheck = False
    last_instance = None

    def __init__(self, parent):
        self.checkbox = None
        _FakeMessageBox.last_instance = self

    def setWindowTitle(self, title):
        self.title = title

    def setText(self, text):
        self.text = text

    def setStandardButtons(self, buttons):
        self.buttons = buttons

    def setDefaultButton(self, button):
        self.default = button

    def setCheckBox(self, checkbox):
        self.checkbox = checkbox
        if _FakeMessageBox.autocheck:
            checkbox.setChecked(True)

    def exec(self):
        return _FakeMessageBox.next_result


def test_editor_save_prompt_offers_folder_and_remembers(qapp, tmp_path, monkeypatch):
    import editor as editor_module

    dialog = make_dialog(tmp_path)
    try:
        dialog._prompt_save_location = MethodType(
            editor_module.AdvancedEditorDialog._prompt_save_location, dialog
        )
        saved = []
        monkeypatch.setattr(
            editor_module, "load_config", lambda key, fallback=False: False
        )
        monkeypatch.setattr(
            editor_module, "save_config", lambda key, value: saved.append(value)
        )
        monkeypatch.setattr(editor_module, "QMessageBox", _FakeMessageBox)

        dialog._prompt_save_location()
        assert _FakeMessageBox.last_instance is not None
        assert dialog.params["save_path"] == str(tmp_path)
        assert saved == []

        _FakeMessageBox.next_result = _FakeStandardButtons.Yes
        monkeypatch.setattr(
            editor_module.QFileDialog,
            "getExistingDirectory",
            lambda *args, **kwargs: str(tmp_path / "chosen"),
        )
        dialog._prompt_save_location()
        assert dialog.params["save_path"] == str(tmp_path / "chosen")
        assert saved == []

        _FakeMessageBox.autocheck = True
        dialog._prompt_save_location()
        assert saved == [True]
    finally:
        dialog._dirty = False
        dialog.close()


def test_editor_save_prompt_respects_skip_flag(qapp, tmp_path, monkeypatch):
    import editor as editor_module

    dialog = make_dialog(tmp_path)
    try:
        dialog._prompt_save_location = MethodType(
            editor_module.AdvancedEditorDialog._prompt_save_location, dialog
        )
        monkeypatch.setattr(
            editor_module, "load_config", lambda key, fallback=False: True
        )
        _FakeMessageBox.last_instance = None
        dialog._prompt_save_location()
        assert _FakeMessageBox.last_instance is None
    finally:
        dialog._dirty = False
        dialog.close()


def test_help_text_has_html_sections():
    from editor import AdvancedEditorDialog

    assert AdvancedEditorDialog.HELP_TEXT.count("<h3>") == 3
    assert "<b>Marquee:</b>" in AdvancedEditorDialog.HELP_TEXT
    assert "<b>Ctrl+S</b>" in AdvancedEditorDialog.HELP_TEXT


def test_editor_window_allows_maximizing(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        flags = dialog.windowFlags()
        assert flags & Qt.WindowType.Window
        assert flags & Qt.WindowType.WindowMaximizeButtonHint
        assert flags & Qt.WindowType.WindowMinimizeButtonHint
    finally:
        dialog._dirty = False
        dialog.close()


def test_scale_positions_survive_lagged_renders(qapp, tmp_path):
    from editor import render_character

    dialog = make_dialog(tmp_path)
    try:
        first, second = dialog.items[0], dialog.items[1]
        for item in (first, second):
            item.setSelected(True)
        dispatcher = _RecordingDispatcher()
        for item in (first, second):
            item._dispatcher = dispatcher

        def model(item):
            (w, h), _ = dialog._item_size(item)
            return (
                item.base_x + item.dx + w / 2,
                item.base_y + item.dy + h / 2,
                w,
                h,
            )

        start = {item: model(item) for item in (first, second)}
        union_cx = (
            min(start[i][0] - start[i][2] / 2 for i in start)
            + max(start[i][0] + start[i][2] / 2 for i in start)
        ) / 2
        union_cy = (
            min(start[i][1] - start[i][3] / 2 for i in start)
            + max(start[i][1] + start[i][3] / 2 for i in start)
        ) / 2

        dialog._begin_slider_undo()
        for value in (400, 10, 250, 400):
            dialog.scale_slider.setValue(value)
        dialog._end_slider_undo()
        for item in (first, second):
            rendered = render_character(
                item.sprite, 400, item.rotation, item.rotation_quality
            )
            item.apply_rendered(item.sprite, item._cache_key(), rendered)

        for item in (first, second):
            mx, my = model(item)[:2]
            expected_cx = union_cx + (start[item][0] - union_cx) * 4
            expected_cy = union_cy + (start[item][1] - union_cy) * 4
            assert abs(mx - expected_cx) <= 1
            assert abs(my - expected_cy) <= 1
            assert item._pending_center is None
    finally:
        dialog._dirty = False
        dialog.close()


def test_enter_key_does_not_close_the_editor(qapp, tmp_path):
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QPushButton

    dialog = make_dialog(tmp_path)
    try:
        dialog.show()
        qapp.processEvents()
        assert dialog.isVisible()
        for button in dialog.findChildren(QPushButton):
            assert not button.autoDefault()
        QTest.keyClick(dialog, Qt.Key_Return)
        qapp.processEvents()
        assert dialog.isVisible()
        QTest.keyClick(dialog, Qt.Key_Enter)
        qapp.processEvents()
        assert dialog.isVisible()
    finally:
        dialog._dirty = False
        dialog.close()


def test_appearance_sliders_render_on_worker(qapp, tmp_path):
    from editor import render_character, render_job

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        dispatcher = _RecordingDispatcher()
        item._dispatcher = dispatcher
        dialog._on_appearance_slider_changed("contrast", 200)
        dialog._flush_all_debounced()
        assert len(dispatcher.requests) == 1
        requested_key = dispatcher.requests[0][1]
        assert requested_key[10] == 200
        assert requested_key[8] == 100 and requested_key[9] == 100
        rendered = render_job(item.sprite, requested_key, item.rotation_quality)
        item.apply_rendered(item.sprite, requested_key, rendered)
        assert not item.pixmap().isNull()
        neutral = render_character(item.sprite, 100, 0)
        assert rendered.tobytes() != neutral.tobytes()
    finally:
        dialog._dirty = False
        dialog.close()


def test_render_job_appearance_is_neutral_when_defaults(qapp, tmp_path):
    from editor import render_character, render_job

    dialog = make_dialog(tmp_path)
    item = dialog.items[0]
    key = (100, 0, 100, 100, False, False, 100, 0, 100, 100, 100)
    assert (
        render_job(item.sprite, key, item.rotation_quality).tobytes()
        == render_character(item.sprite, 100, 0).tobytes()
    )
    dialog._dirty = False
    dialog.close()


def test_desaturation_changes_rendered_pixels(qapp, tmp_path):
    from editor import render_character, render_job

    dialog = make_dialog(tmp_path)
    item = dialog.items[0]
    colored = item.sprite.convert("RGBA")
    gray_key = (100, 0, 100, 100, False, False, 100, 0, 0, 100, 100)
    gray = render_job(colored, gray_key, item.rotation_quality)
    normal = render_character(colored, 100, 0)
    assert gray.tobytes() != normal.tobytes()
    dialog._dirty = False
    dialog.close()


def test_appearance_changes_undo(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        dialog._on_appearance_spin_changed("brightness", 150)
        assert item.brightness == 150
        dialog._undo()
        assert item.brightness == 100
    finally:
        dialog._dirty = False
        dialog.close()


def test_zoom_and_canvas_indicators_hug_bottom_right(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        dialog.resize(1280, 800)
        dialog.show()
        qapp.processEvents()
        corner = dialog.zoom_suffix_label.mapTo(dialog, QPointF(1, 1))
        assert corner.x() >= dialog.width() - 20
        assert corner.y() >= dialog.height() - 30
        entry_left = dialog.zoom_entry.mapTo(dialog, QPointF(0, 0)).x()
        label = dialog.status_canvas_label
        canvas_right = label.mapTo(dialog, QPointF(label.width(), 0)).x()
        assert 0 < entry_left - canvas_right <= 15
    finally:
        dialog._dirty = False
        dialog.close()


def test_duplicate_after_export_marks_dirty(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        assert dialog.export_image() is True
        assert not dialog._dirty
        item = dialog.items[0]
        item.setSelected(True)
        dialog._duplicate_selection()
        assert dialog._dirty
        assert dialog.status_dirty_label.text() == "Unsaved edits"
        dialog._undo()
        assert not dialog._dirty
    finally:
        dialog._dirty = False
        dialog.close()


def test_font_color_change_is_dirty_and_undoable(qapp, tmp_path):
    from image_generation import get_font_colors

    dialog = make_dialog(tmp_path)
    try:
        colors = get_font_colors(1)
        if len(colors) < 2:
            return
        item = dialog.items[0]
        original = item.color_variant
        target = next(color for color in colors if color != original)
        before_pixels = set(item.sprite.get_flattened_data())
        dialog.font_color_combo.setCurrentText(target)
        assert dialog._dirty
        assert dialog.undo_stack.can_undo()
        assert item.color_variant == target
        dialog._undo()
        assert item.color_variant == original
        assert dialog.params["color"] == original
        assert dialog.font_color_combo.currentText() == original
        assert set(item.sprite.get_flattened_data()) == before_pixels
        assert not dialog._dirty
        dialog._redo()
        assert item.color_variant == target
        assert dialog.params["color"] == target
        assert dialog._dirty
    finally:
        dialog._dirty = False
        dialog.close()


def test_rotation_quality_change_rerenders_and_undoes(qapp, tmp_path):
    from editor import QUALITY_NEAREST_ROTATION as QUALITY_NEAREST
    from editor import QUALITY_ROTSPRITE, render_character

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.rotation = 17
        item.rotation_quality = QUALITY_ROTSPRITE
        item.update_pixmap()
        assert dialog.export_image() is True
        before_pixels = bytes(item.pixmap().toImage().constBits())
        nearest = render_character(item.sprite, 100, 17, QUALITY_NEAREST)
        rot = render_character(item.sprite, 100, 17, QUALITY_ROTSPRITE)
        assert nearest.tobytes() != rot.tobytes()

        dialog.rotation_quality.setCurrentText(QUALITY_NEAREST)
        assert item.rotation_quality == QUALITY_NEAREST
        assert bytes(item.pixmap().toImage().constBits()) != before_pixels
        assert item._pix_cache[item._cache_key()].tobytes() == nearest.tobytes()
        assert dialog._dirty
        assert dialog.undo_stack.can_undo()

        dialog._undo()
        assert item.rotation_quality == QUALITY_ROTSPRITE
        assert dialog.rotation_quality.currentText() == QUALITY_ROTSPRITE
        assert bytes(item.pixmap().toImage().constBits()) == before_pixels
        assert not dialog._dirty

        dialog._redo()
        assert item.rotation_quality == QUALITY_NEAREST
        assert dialog._dirty
    finally:
        dialog._dirty = False
        dialog.close()


def test_stale_rotation_quality_render_is_ignored(qapp, tmp_path):
    from editor import QUALITY_NEAREST_ROTATION as QUALITY_NEAREST
    from editor import QUALITY_ROTSPRITE, render_character

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.rotation = 17
        item.rotation_quality = QUALITY_NEAREST
        item.update_pixmap()
        before_pixels = bytes(item.pixmap().toImage().constBits())
        item._pix_cache.clear()
        stale = render_character(item.sprite, 100, 17, QUALITY_ROTSPRITE)
        item.apply_rendered(item.sprite, item._cache_key(), stale, QUALITY_ROTSPRITE)
        assert bytes(item.pixmap().toImage().constBits()) == before_pixels
        assert item._pix_cache.get(item._cache_key()) is None
    finally:
        dialog._dirty = False
        dialog.close()


def test_rotation_controls_keep_character_center(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        scene = dialog.scene
        item = dialog.items[1]
        item.setSelected(True)
        center = scene._item_scene_rect(item).center()

        def near(point):
            return (
                abs(point.x() - center.x()) <= 0.51
                and abs(point.y() - center.y()) <= 0.51
            )

        dialog.rotation_spin.setValue(90)
        assert near(scene._item_scene_rect(item).center())
        dialog._undo()
        assert item.rotation == 0
        assert near(scene._item_scene_rect(item).center())

        dialog.rotation_slider.setValue(45)
        dialog._flush_all_debounced()
        assert near(scene._item_scene_rect(item).center())

        dialog._rotate_selection_90(1)
        assert near(scene._item_scene_rect(item).center())

        dialog._reset_item(item, "rotation")
        assert item.rotation == 0
        assert near(scene._item_scene_rect(item).center())
    finally:
        dialog._dirty = False
        dialog.close()


def test_replace_with_string_uses_item_color_variant(qapp, tmp_path):
    from image_generation import get_font_colors

    dialog = make_dialog(tmp_path)
    try:
        colors = get_font_colors(1)
        if len(colors) < 2:
            return
        item = dialog.items[0]
        target = next(color for color in colors if color != item.color_variant)
        item.setSelected(True)
        dialog.item_color_combo.setCurrentText(target)
        before = dialog._replace_with_string(item, ["a", "b"])
        dialog._push(before)
        replacements = [
            entry
            for entry in dialog.items
            if not entry.layout_anchored and entry.isVisible()
        ]
        assert len(replacements) == 2
        for ni in replacements:
            assert ni.color_variant == target
            assert ni.sprite.tobytes() == dialog._sprite_for(
                ni.char, target
            ).tobytes()
    finally:
        dialog._dirty = False
        dialog.close()


def test_crop_to_content_includes_negative_offsets(qapp, tmp_path):
    from math import ceil, floor

    dialog = make_dialog(tmp_path)
    try:
        scene = dialog.scene
        for item in dialog.items:
            item.dx -= 50
            item.dy -= 30
            item._place()
        union = scene._item_scene_rect(dialog.items[0])
        for item in dialog.items[1:]:
            union = union.united(scene._item_scene_rect(item))
        assert union.left() < 0 and union.top() < 0
        expected_left = floor(union.left())
        expected_top = floor(union.top())
        expected_w = ceil(union.right()) - expected_left
        expected_h = ceil(union.bottom()) - expected_top
        dialog._crop_to_content()
        assert tuple(round(value) for value in dialog.canvas_size) == (
            expected_w,
            expected_h,
        )
        for item in dialog.items:
            rect = scene._item_scene_rect(item)
            assert rect.left() >= 0 and rect.right() <= expected_w
            assert rect.top() >= 0 and rect.bottom() <= expected_h
    finally:
        dialog._dirty = False
        dialog.close()


def test_rotated_transform_box_hit_matches_drawn_handles(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.rotation = 45
        item.update_pixmap()
        box = dialog.scene.transform_box
        box.refresh()
        handle = box._handles["se"].rect()
        assert box.hit(handle.center() + QPointF(4, 4)) == ("scale", "se")
        zone = box._rotate_zones["nw"].rect()
        assert box.hit(zone.center() + QPointF(10, -10)) == ("rotate", "nw")
    finally:
        dialog._dirty = False
        dialog.close()


def test_shift_scale_clamps_uniformly_with_mixed_stretch(qapp, tmp_path):
    from PySide6.QtCore import Qt as QtCore

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.stretch_x = 100
        item.stretch_y = 200
        item.update_pixmap()
        box = dialog.scene.transform_box
        box.refresh()
        rect = box._rect_item.rect()
        anchor = rect.topLeft()
        start = rect.bottomRight()
        box.start("scale", "se", start)
        box.update(anchor + (start - anchor) * 3, QtCore.KeyboardModifier.ShiftModifier)
        box.commit()
        assert (item.stretch_x, item.stretch_y) == (200, 400)
    finally:
        dialog._dirty = False
        dialog.close()


def test_multi_stretch_keeps_rotated_item_axis(qapp, tmp_path):
    from PySide6.QtCore import Qt as QtCore

    dialog = make_dialog(tmp_path)
    try:
        a, b = dialog.items[0], dialog.items[1]
        b.rotation = 90
        b.update_pixmap()
        a.setSelected(True)
        b.setSelected(True)
        scene = dialog.scene
        box = scene.transform_box
        box.refresh()
        union = QRectF(box._rect_item.rect())
        initial = scene._item_scene_rect(b)
        box.start("stretch", "e", QPointF(union.right(), union.center().y()))
        box.update(
            QPointF(union.left() + union.width() * 2, union.center().y()),
            QtCore.KeyboardModifier.NoModifier,
        )
        box.commit()
        assert b.stretch_y == 200
        assert b.stretch_x == 100
        now = scene._item_scene_rect(b)
        assert abs(now.width() - initial.width() * 2) <= 2
        assert abs(now.height() - initial.height()) <= 1
        expected_left = union.left() + (initial.left() - union.left()) * 2
        assert abs(now.left() - expected_left) <= 1
    finally:
        dialog._dirty = False
        dialog.close()


def test_fractional_stretch_pins_opposite_edge(qapp, tmp_path):
    from PySide6.QtCore import Qt as QtCore

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.stretch_x = 105
        item.update_pixmap()
        scene = dialog.scene
        box = scene.transform_box
        box.refresh()
        initial = scene._item_scene_rect(item)
        rect = box._rect_item.rect()
        start = QPointF(rect.left(), rect.center().y())
        box.start("stretch", "w", start)
        box.update(
            QPointF(rect.left() - rect.width() * 10, start.y()),
            QtCore.KeyboardModifier.NoModifier,
        )
        box.commit()
        assert item.stretch_x == 400
        now = scene._item_scene_rect(item)
        assert now.right() == initial.right()
    finally:
        dialog._dirty = False
        dialog.close()


def test_subpixel_drag_snaps_back_to_model(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        dialog._on_drag_started()
        start = QPointF(item.base_x + item.dx, item.base_y + item.dy)
        item.setPos(start + QPointF(0.25, 0.25))
        dialog._on_drag_finished()
        assert item.pos() == start
        assert (item.dx, item.dy) == (0, 0)
        assert not dialog._dirty
        assert not dialog.undo_stack.can_undo()
    finally:
        dialog._dirty = False
        dialog.close()


def test_drag_dirty_reflects_return_to_saved_state(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        start = QPointF(item.base_x + item.dx, item.base_y + item.dy)

        def drag_by(dx, dy):
            dialog._on_drag_started()
            item.setPos(item.pos() + QPointF(dx, dy))
            dialog._on_drag_finished()

        drag_by(17, 0)
        assert dialog._dirty
        drag_by(-17, 0)
        assert item.pos() == start
        assert not dialog._dirty

        assert dialog.export_image() is True
        drag_by(17, 0)
        assert dialog._dirty
        drag_by(-17, 0)
        assert item.pos() == start
        assert not dialog._dirty
        assert dialog.status_dirty_label.text() == dialog._export_summary
    finally:
        dialog._dirty = False
        dialog.close()


def test_duplicate_redo_before_export_marks_dirty(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        dialog._duplicate_selection()
        assert dialog._dirty
        dialog._undo()
        assert not dialog._dirty
        dialog._redo()
        assert dialog._dirty
        assert dialog.status_dirty_label.text() == "Unsaved edits"
    finally:
        dialog._dirty = False
        dialog.close()


def test_canvas_and_layout_edits_mark_dirty(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        original_width = dialog.canvas_size[0]
        dialog.canvas_w_spin.setValue(300)
        assert dialog.canvas_size[0] == 300
        assert dialog._dirty
        dialog._undo()
        assert dialog.canvas_size[0] == original_width
        assert not dialog._dirty

        assert dialog.export_image() is True
        assert not dialog._dirty
        dialog.canvas_w_spin.setValue(300)
        assert dialog._dirty
        dialog._undo()
        assert not dialog._dirty

        spacing = dialog.line_spacing_spin.value()
        dialog.line_spacing_spin.setValue(spacing + 10)
        assert dialog._dirty
        dialog._undo()
        assert dialog.line_spacing_spin.value() == spacing
        assert not dialog._dirty
    finally:
        dialog._dirty = False
        dialog.close()


def test_reverting_property_before_export_is_clean(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        dialog.opacity_spin.setValue(40)
        assert dialog._dirty
        dialog.opacity_spin.setValue(100)
        assert item.opacity == 100
        assert not dialog._dirty
        assert dialog.status_dirty_label.text() == ""
    finally:
        dialog._dirty = False
        dialog.close()


def test_slider_release_syncs_panel_offsets(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[1]
        item.setSelected(True)
        dialog._begin_slider_undo()
        dialog.scale_slider.setValue(200)
        dialog._end_slider_undo()
        assert dialog.offset_x_spin.value() == round(item.dx)
        assert dialog.offset_y_spin.value() == round(item.dy)
    finally:
        dialog._dirty = False
        dialog.close()


def test_layout_and_crop_refresh_transform_box(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        scene = dialog.scene
        item = dialog.items[1]
        item.setSelected(True)
        box = scene.transform_box
        box.refresh()
        dialog.letter_spacing_spin.setValue(80)
        assert box._rect_item.rect() == scene._item_scene_rect(item)
        for entry in dialog.items:
            entry.dx -= 50
            entry.dy -= 30
            entry._place()
        box.refresh()
        dialog._crop_to_content()
        assert box._rect_item.rect() == scene._item_scene_rect(item)
    finally:
        dialog._dirty = False
        dialog.close()


def test_reset_after_crop_keeps_layout_frame(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[1]
        item.setSelected(True)
        for entry in dialog.items:
            entry.dx -= 40
            entry.dy -= 10
            entry._place()
        dialog._crop_to_content()
        cropped_base = (item.base_x, item.base_y)
        item.dx = 10
        item._place()
        dialog._sync_panel()
        dialog._reset_to_original()
        assert (item.base_x, item.base_y) == cropped_base
        assert (item.dx, item.dy) == (0, 0)
    finally:
        dialog._dirty = False
        dialog.close()


def test_debounce_applies_to_originally_selected_item(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        a, b = dialog.items[0], dialog.items[1]
        a.setSelected(True)
        dialog.scale_slider.setValue(150)
        a.setSelected(False)
        b.setSelected(True)
        assert a.scale_pct == 100
        assert b.scale_pct == 100
        dialog._flush_all_debounced()
        assert a.scale_pct == 150
        assert b.scale_pct == 100
    finally:
        dialog._dirty = False
        dialog.close()


def test_undo_flushes_pending_debounce_first(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        dialog.scale_slider.setValue(150)
        dialog._undo()
        assert item.scale_pct == 100
        assert not dialog._dirty
        assert not dialog.undo_stack.can_undo()
        assert dialog.undo_stack.can_redo()
        assert not dialog._debounced_properties
        assert not dialog._debounce_timers["scale_pct"].isActive()
    finally:
        dialog._dirty = False
        dialog.close()


def test_async_render_expands_scene_rect(qapp, tmp_path):
    from editor import render_character

    dialog = make_dialog(tmp_path)
    try:
        scene = dialog.scene
        item = dialog.items[-1]
        item.setSelected(True)
        item._dispatcher = _RecordingDispatcher()
        dialog._apply_char_property("scale_pct", 400)
        item.dx += 200
        item._place()
        dialog._update_scene_rect()
        before = QRectF(scene.sceneRect())
        rendered = render_character(item.sprite, 400, 0)
        item.apply_rendered(item.sprite, item._cache_key(), rendered)
        assert QRectF(scene.sceneRect()).contains(scene._content_bounds())
        assert QRectF(scene.sceneRect()) != before
    finally:
        dialog._dirty = False
        dialog.close()


def test_rotation_quality_combo_restored_without_selection(qapp, tmp_path):
    from editor import QUALITY_NEAREST_ROTATION as QUALITY_NEAREST
    from editor import QUALITY_ROTSPRITE

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        dialog.rotation_quality.setCurrentText(QUALITY_NEAREST)
        item.setSelected(False)
        dialog._undo()
        assert all(
            entry.rotation_quality == QUALITY_ROTSPRITE for entry in dialog.items
        )
        assert dialog.rotation_quality.currentText() == QUALITY_ROTSPRITE
    finally:
        dialog._dirty = False
        dialog.close()


def test_export_summary_persists_across_selection(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        assert dialog.export_image() is True
        summary = dialog.status_dirty_label.text()
        assert "Saved" in summary
        dialog.items[0].setSelected(True)
        assert dialog.status_dirty_label.text() == summary
        assert not dialog._dirty
    finally:
        dialog._dirty = False
        dialog.close()


def test_fit_view_resizes_transform_handles(qapp, tmp_path):
    from editor import HANDLE_PX

    dialog = make_dialog(tmp_path)
    try:
        dialog.show()
        qapp.processEvents()
        item = dialog.items[0]
        item.setSelected(True)
        dialog.view.zoom_to(4.0)
        qapp.processEvents()
        dialog._fit_view()
        zoom = dialog.view.transform().m11()
        width = dialog.scene.transform_box._handles["nw"].rect().width()
        assert abs(width - HANDLE_PX / zoom) <= 1e-6
    finally:
        dialog._dirty = False
        dialog.close()


def test_cancel_marquee_restores_transform_box(qapp, tmp_path):
    from PySide6.QtTest import QTest

    dialog = make_dialog(tmp_path)
    try:
        view = dialog.view
        item = dialog.items[0]
        item.setSelected(True)
        box = dialog.scene.transform_box
        assert box._rect_item.isVisible()
        empty = QPointF(
            dialog.scene._background_bounds().left() - 80,
            dialog.scene._background_bounds().center().y(),
        )
        pos = view.mapFromScene(empty)
        QTest.mousePress(view.viewport(), Qt.LeftButton, pos=pos)
        assert dialog.scene._band_start is not None
        assert not box._rect_item.isVisible()
        dialog._escape_pressed()
        assert dialog.scene._band_start is None
        assert item.isSelected()
        assert box._rect_item.isVisible()
        assert box._items == [item]
        QTest.mouseRelease(view.viewport(), Qt.LeftButton, pos=pos)
    finally:
        dialog._dirty = False
        dialog.close()


def test_space_pan_clears_on_focus_out(qapp, tmp_path):
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QFocusEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    dialog = make_dialog(tmp_path)
    try:
        view = dialog.view
        QTest.keyPress(view, Qt.Key_Space)
        assert view._space_pan
        QApplication.sendEvent(view, QFocusEvent(QEvent.Type.FocusOut))
        assert not view._space_pan
        assert view.cursor().shape() == Qt.CursorShape.ArrowCursor
    finally:
        dialog._dirty = False
        dialog.close()


def test_undo_and_select_all_ignore_active_gesture(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        box = dialog.scene.transform_box
        box.refresh()
        rect = box._rect_item.rect()
        center = rect.center()
        start = QPointF(rect.right(), center.y())
        box.start("rotate", "se", start)
        dialog._escape_pressed()
        assert item.isSelected()
        assert box._gesture is not None
        dialog._select_all()
        assert dialog._selected() == [item]
        box.update(
            QPointF(center.x(), rect.bottom()),
            Qt.KeyboardModifier.ShiftModifier,
        )
        box._flush_update()
        assert item.rotation == 90
        box.commit()
    finally:
        dialog._dirty = False
        dialog.close()


def test_rotation_quality_change_keeps_pending_render(qapp, tmp_path):
    from editor import QUALITY_NEAREST_ROTATION as QUALITY_NEAREST
    from editor import QUALITY_ROTSPRITE, render_character

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        dispatcher = _RecordingDispatcher()
        item._dispatcher = dispatcher
        dialog._apply_char_property("scale_pct", 200)
        assert len(dispatcher.requests) == 1
        key = dispatcher.requests[0][1]
        rendered = render_character(item.sprite, 200, 0)
        dialog.rotation_quality.setCurrentText(QUALITY_NEAREST)
        assert item.rotation_quality == QUALITY_NEAREST
        item.apply_rendered(item.sprite, key, rendered, QUALITY_ROTSPRITE)
        assert item.pixmap().width() == rendered.width
        assert item._pix_cache.get(key) is rendered
    finally:
        dialog._dirty = False
        dialog.close()


def test_pending_scale_center_follows_nudge(qapp, tmp_path):
    from editor import render_character

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.rotation = 45
        item.update_pixmap()
        item._dispatcher = _RecordingDispatcher()
        before = item.sceneBoundingRect().center()
        dialog._apply_char_property("scale_pct", 300)
        assert item._pending_center is not None
        dialog._nudge(10, 5)
        rendered = render_character(item.sprite, 300, 45)
        item.apply_rendered(item.sprite, item._cache_key(), rendered)
        assert item._pending_center is None
        after = item.sceneBoundingRect().center()
        assert abs(after.x() - (before.x() + 10)) <= 1
        assert abs(after.y() - (before.y() + 5)) <= 1
    finally:
        dialog._dirty = False
        dialog.close()


def test_pending_scale_center_cleared_by_crop(qapp, tmp_path):
    from editor import render_character

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.rotation = 45
        item.update_pixmap()
        item._dispatcher = _RecordingDispatcher()
        dialog._apply_char_property("scale_pct", 200)
        assert item._pending_center is not None
        for entry in dialog.items:
            entry.dx -= 40
            entry.dy -= 10
            entry._place()
        dialog._crop_to_content()
        assert item._pending_center is None
        expected_x = item.base_x + item.dx
        expected_y = item.base_y + item.dy
        rendered = render_character(item.sprite, 200, 45)
        item.apply_rendered(item.sprite, item._cache_key(), rendered)
        assert abs(item.pos().x() - expected_x) <= 0.01
        assert abs(item.pos().y() - expected_y) <= 0.01
    finally:
        dialog._dirty = False
        dialog.close()


def test_rotation_after_pending_scale_keeps_center(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.rotation = 45
        item.update_pixmap()
        item._dispatcher = _RecordingDispatcher()
        before = item.sceneBoundingRect().center()
        dialog._apply_char_property("scale_pct", 300)
        assert item._pending_center is not None
        dialog._apply_char_property("rotation", 90)
        assert item._pending_center is None
        after = item.sceneBoundingRect().center()
        assert abs(after.x() - before.x()) <= 1
        assert abs(after.y() - before.y()) <= 1
    finally:
        dialog._dirty = False
        dialog.close()


def test_rotation_after_nudged_pending_scale_keeps_center(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.rotation = 45
        item.update_pixmap()
        item._dispatcher = _RecordingDispatcher()
        before = item.sceneBoundingRect().center()
        dialog._apply_char_property("scale_pct", 400)
        assert item._pending_center is not None
        dialog._nudge(10, 5)
        dialog._apply_char_property("rotation", 90)
        after = item.sceneBoundingRect().center()
        assert abs(after.x() - (before.x() + 10)) <= 0.5
        assert abs(after.y() - (before.y() + 5)) <= 0.5
    finally:
        dialog._dirty = False
        dialog.close()


def test_quarter_rotated_pending_scale_rotation_keeps_center(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.rotation = 90
        item.update_pixmap()
        dispatcher = _RecordingDispatcher()
        item._dispatcher = dispatcher
        before = item.sceneBoundingRect().center()
        dialog._apply_char_property("scale_pct", 400)
        assert dispatcher.requests
        assert item._pending_center is None
        dialog._apply_char_property("rotation", 180)
        after = item.sceneBoundingRect().center()
        assert abs(after.x() - before.x()) <= 0.5
        assert abs(after.y() - before.y()) <= 0.5
    finally:
        dialog._dirty = False
        dialog.close()


def test_render_during_drag_clears_pending_and_bounds(qapp, tmp_path):
    from editor import render_character

    dialog = make_dialog(tmp_path)
    try:
        scene = dialog.scene
        item = dialog.items[0]
        item.setSelected(True)
        item.rotation = 45
        item.update_pixmap()
        item._dispatcher = _RecordingDispatcher()
        dialog._apply_char_property("scale_pct", 200)
        assert item._pending_center is not None
        dialog._on_drag_started()
        rendered = render_character(item.sprite, 200, 45)
        scene._bounds_cache = QRectF(0, 0, 1, 1)
        item.apply_rendered(item.sprite, item._cache_key(), rendered)
        assert item._pending_center is None
        assert scene._bounds_cache is None
        dialog._on_drag_finished()
        assert item.pixmap().width() == rendered.width
    finally:
        dialog._dirty = False
        dialog.close()


def test_apply_rendered_without_scene_does_not_crash(qapp, tmp_path):
    from editor import render_character

    dialog = make_dialog(tmp_path)
    item = dialog.items[0]
    item.scale_pct = 200
    key = item._cache_key()
    rendered = render_character(item.sprite, 200, 0)
    dialog.scene.removeItem(item)
    dialog.items.remove(item)
    dialog._dirty = False
    dialog.close()
    item.apply_rendered(item.sprite, key, rendered)
    assert item._pix_cache.get(key) is rendered


def test_set_character_failure_leaves_item_unchanged(qapp, tmp_path):
    import pytest

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        old_char = item.char
        old_sprite = item.sprite

        def fail(*args):
            raise FileNotFoundError("missing asset")

        item._sprite_provider = fail
        with pytest.raises(FileNotFoundError):
            item.set_character("Ω")
        assert item.char == old_char
        assert item.sprite is old_sprite
        assert item.capture_state()[7] == old_char
    finally:
        dialog._dirty = False
        dialog.close()


def test_font_color_failure_leaves_document_unchanged(qapp, tmp_path):
    import pytest

    from image_generation import get_font_colors

    dialog = make_dialog(tmp_path)
    try:
        colors = get_font_colors(1)
        if len(colors) < 2:
            return
        original = dialog.params["color"]
        target = next(color for color in colors if color != original)

        def fail(*args):
            raise FileNotFoundError("missing asset")

        dialog._sprite_for = fail
        with pytest.raises(FileNotFoundError):
            dialog._on_font_color_changed(target)
        assert dialog.params["color"] == original
        assert dialog.font_paths == dialog._color_paths[original]
    finally:
        dialog._dirty = False
        dialog.close()


def test_unrotated_render_size_matches_render_character(qapp, tmp_path):
    from PIL import Image

    from editor import QUALITY_ROTSPRITE, render_character, unrotated_render_size

    sprite = Image.new("RGBA", (30, 50), (255, 0, 0, 255))
    assert unrotated_render_size(sprite, 125, 328, 100)[0] == 122
    rendered = render_character(
        sprite, 125, 0, QUALITY_ROTSPRITE, stretch_x=328, stretch_y=100
    )
    assert rendered.width == unrotated_render_size(sprite, 125, 328, 100)[0]
    assert rendered.height == unrotated_render_size(sprite, 125, 328, 100)[1]


def test_render_size_quarter_turns_match_render_character(qapp, tmp_path):
    from PIL import Image

    from editor import QUALITY_ROTSPRITE, _render_size, render_character

    sprite = Image.new("RGBA", (30, 50), (255, 0, 0, 255))
    for rotation in (0, 90, 180, 270, -90):
        rendered = render_character(
            sprite, 125, rotation, QUALITY_ROTSPRITE, stretch_x=150, stretch_y=200
        )
        assert _render_size(sprite, 125, rotation, 150, 200) == rendered.size


def test_appearance_pending_keeps_previous_pixmap(qapp, tmp_path):
    from editor import render_job

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        dispatcher = _RecordingDispatcher()
        item._dispatcher = dispatcher
        dialog._on_appearance_slider_changed("contrast", 200)
        dialog._flush_all_debounced()
        assert len(dispatcher.requests) == 1
        key1 = dispatcher.requests[-1][1]
        rendered1 = render_job(item.sprite, key1, item.rotation_quality)
        item.apply_rendered(item.sprite, key1, rendered1)
        first_bits = bytes(item.pixmap().toImage().constBits())

        dialog._on_appearance_slider_changed("contrast", 250)
        dialog._flush_all_debounced()
        assert len(dispatcher.requests) == 2
        assert bytes(item.pixmap().toImage().constBits()) == first_bits
    finally:
        dialog._dirty = False
        dialog.close()


def test_opacity_zero_character_is_clickable(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.opacity = 0
        item.update_pixmap()
        assert not item.shape().isEmpty()
        center = item.sceneBoundingRect().center()
        assert any(found is item for found in dialog.scene.items(center))
    finally:
        dialog._dirty = False
        dialog.close()


def test_checker_brush_cache_includes_zoom(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        scene = dialog.scene
        scene._checker_brush(1.29)
        brush = scene._checker_brush(1.30)
        assert abs(brush.transform().m11() - 1 / 1.30) < 1e-9
    finally:
        dialog._dirty = False
        dialog.close()


def test_zoom_entry_commit_skips_unchanged_text(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        entry = dialog.zoom_entry
        emitted = []
        entry.zoom_committed.connect(emitted.append)
        entry.set_zoom(1.357664)
        shown = entry.text()
        entry._commit()
        assert emitted == []
        assert entry.text() == shown
        entry.setText("100")
        entry._commit()
        assert emitted == [1.0]
    finally:
        dialog._dirty = False
        dialog.close()


def test_pan_accumulates_fractional_deltas(qapp, tmp_path):
    class FakeEvent:
        def __init__(self, button=None, pos=None):
            self._button = button
            self._pos = pos

        def button(self):
            return self._button

        def position(self):
            return self._pos

        def accept(self):
            pass

    dialog = make_dialog(tmp_path)
    try:
        view = dialog.view
        bar = view.horizontalScrollBar()
        bar.setRange(0, 2000)
        bar.setValue(1000)
        view.mousePressEvent(FakeEvent(Qt.MiddleButton, QPointF(100.4, 100.4)))
        view.mouseMoveEvent(FakeEvent(pos=QPointF(101.2, 100.4)))
        view.mouseMoveEvent(FakeEvent(pos=QPointF(102.0, 100.4)))
        assert bar.value() == 998
        view.mouseReleaseEvent(FakeEvent(Qt.MiddleButton, QPointF(102.0, 100.4)))
    finally:
        dialog._dirty = False
        dialog.close()


def test_zero_thickness_marquee_selects(qapp, tmp_path):
    from PySide6.QtTest import QTest

    dialog = make_dialog(tmp_path)
    try:
        view = dialog.view
        item = dialog.items[0]
        item.setSelected(False)
        rect = item.sceneBoundingRect()
        press = view.mapFromScene(QPointF(rect.left() - 10, rect.center().y()))
        release = view.mapFromScene(QPointF(rect.right() + 10, rect.center().y()))
        assert press.y() == release.y()
        QTest.mousePress(view.viewport(), Qt.LeftButton, pos=press)
        QTest.mouseMove(view.viewport(), release)
        assert dialog.scene._band.rect().height() == 0
        QTest.mouseRelease(view.viewport(), Qt.LeftButton, pos=release)
        assert item.isSelected()
    finally:
        dialog._dirty = False
        dialog.close()


def test_context_menu_click_replaces_selection_and_deletes(qapp, tmp_path, monkeypatch):
    import editor as editor_module

    dialog = make_dialog(tmp_path)
    try:
        scene = dialog.scene
        first, second = dialog.items[0], dialog.items[1]
        first.setSelected(True)
        sprite = second.sprite
        local = None
        for y in range(sprite.height):
            for x in range(sprite.width):
                if sprite.getpixel((x, y))[3]:
                    local = QPointF(x + 0.5, y + 0.5)
                    break
            if local is not None:
                break
        scene_pos = second.pos() + local

        class FakeMenu:
            def __init__(self):
                self.actions = {}

            def addAction(self, label, callback):
                self.actions[label] = callback

            def exec(self, *args):
                pass

        menu = FakeMenu()
        monkeypatch.setattr(editor_module, "QMenu", lambda: menu)

        class FakeEvent:
            def scenePos(self):
                return scene_pos

            def screenPos(self):
                return QPoint(0, 0)

        scene.contextMenuEvent(FakeEvent())
        assert second.isSelected()
        assert not first.isSelected()
        menu.actions["Delete"]()
        assert not second.isVisible()
        assert first.isVisible()
    finally:
        dialog._dirty = False
        dialog.close()


def test_escape_shortcut_clears_selection_from_panel_focus(qapp, tmp_path):
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    dialog = make_dialog(tmp_path)
    try:
        dialog.show()
        qapp.processEvents()
        item = dialog.items[0]
        item.setSelected(True)
        dialog.zoom_entry.setFocus()
        QApplication.processEvents()
        QTest.keyClick(dialog.zoom_entry, Qt.Key_Escape)
        QApplication.processEvents()
        assert dialog.isVisible()
        assert not item.isSelected()
    finally:
        dialog._dirty = False
        dialog.close()


def test_dispatcher_ignores_results_after_shutdown(qapp, tmp_path):
    from editor import render_character

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        dispatcher = dialog._render_dispatcher
        dispatcher.shutdown()
        item.scale_pct = 200
        key = item._cache_key()
        rendered = render_character(item.sprite, 200, 0)
        dispatcher._on_rendered(
            item, item.sprite, key, rendered, item.rotation_quality
        )
        assert key not in item._pix_cache
    finally:
        dialog._dirty = False
        dialog.close()


def test_ctrl_shift_z_redo_shortcut(qapp, tmp_path):
    import platform

    from PySide6.QtGui import QKeySequence
    from PySide6.QtTest import QTest

    dialog = make_dialog(tmp_path)
    try:
        dialog.show()
        qapp.processEvents()
        item = dialog.items[0]
        item.setSelected(True)
        dialog.opacity_spin.setValue(40)
        dialog._undo()
        assert item.opacity == 100
        bindings = (
            [QKeySequence("Ctrl+Y"), QKeySequence("Ctrl+Shift+Z")]
            if platform.system() == "Windows"
            else [QKeySequence(QKeySequence.StandardKey.Redo)]
        )
        for binding in bindings:
            if item.opacity == 40:
                dialog._undo()
            assert item.opacity == 100
            QTest.keySequence(dialog, binding)
            qapp.processEvents()
            assert item.opacity == 40
    finally:
        dialog._dirty = False
        dialog.close()


def test_save_prompt_updates_parent_window(qapp, tmp_path, monkeypatch):
    from pathlib import Path

    from PySide6.QtWidgets import QWidget

    import editor as editor_module

    class FakeParent(QWidget):
        def __init__(self):
            super().__init__()
            self.save_path = Path(tmp_path) / "old"
            self.updated = False

        def update_save_location_display(self):
            self.updated = True

    monkeypatch.setattr(
        editor_module, "load_config", lambda key, fallback=False: False
    )
    monkeypatch.setattr(editor_module, "save_config", lambda key, value: None)
    monkeypatch.setattr(editor_module, "QMessageBox", _FakeMessageBox)
    _FakeMessageBox.autocheck = False
    _FakeMessageBox.next_result = _FakeStandardButtons.Yes
    chosen = tmp_path / "chosen"
    monkeypatch.setattr(
        editor_module.QFileDialog,
        "getExistingDirectory",
        lambda *args, **kwargs: str(chosen),
    )
    parent = FakeParent()
    dialog = AdvancedEditorDialog(parent, make_params(tmp_path), get_font_charset(1))
    try:
        dialog._prompt_save_location()
        assert dialog.params["save_path"] == str(chosen)
        assert parent.save_path == chosen
        assert parent.updated
    finally:
        dialog._dirty = False
        dialog.close()


def test_reset_selection_property_applies_to_selection(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        a, b = dialog.items[0], dialog.items[1]
        a.setSelected(True)
        b.setSelected(True)
        dialog._apply_char_property("scale_pct", 150)
        dialog._apply_char_property("rotation", 45)
        dialog._reset_selection_property("scale_pct")
        assert a.scale_pct == 100 and b.scale_pct == 100
        assert a.rotation == 45 and b.rotation == 45
        dialog._reset_selection_property("rotation")
        assert a.rotation == 0 and b.rotation == 0
    finally:
        dialog._dirty = False
        dialog.close()


def test_rotation_quality_change_clears_all_cached_angles(qapp, tmp_path):
    from editor import QUALITY_NEAREST_ROTATION as QUALITY_NEAREST
    from editor import QUALITY_ROTSPRITE, render_character

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.set_rotation_centered(45)
        item.rotation_quality = QUALITY_ROTSPRITE
        item.update_pixmap()
        item.set_rotation_centered(90)
        dialog.rotation_quality.setCurrentText(QUALITY_NEAREST)
        item.set_rotation_centered(45)
        expected = render_character(
            item.sprite, item.scale_pct, 45, QUALITY_NEAREST
        )
        assert item._pix_cache[item._cache_key()].tobytes() == expected.tobytes()
    finally:
        dialog._dirty = False
        dialog.close()


def test_stale_quality_render_rejected_by_requested_angle(qapp, tmp_path):
    from editor import QUALITY_NEAREST_ROTATION as QUALITY_NEAREST
    from editor import QUALITY_ROTSPRITE, render_character

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        key = (100, 17, 100, 100, False, False, 100, 0, 100, 100, 100)
        item.rotation = 90
        item.rotation_quality = QUALITY_NEAREST
        rendered = render_character(item.sprite, 100, 17, QUALITY_ROTSPRITE)
        item.apply_rendered(item.sprite, key, rendered, QUALITY_ROTSPRITE)
        assert key not in item._pix_cache
    finally:
        dialog._dirty = False
        dialog.close()


def test_stale_snap_start_cannot_move_items_after_drag(qapp, tmp_path):
    from PySide6.QtCore import QPointF

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        dialog._on_drag_started()
        item.setPos(item.pos() + QPointF(5, 0))
        dialog._on_drag_finished()
        assert not dialog.scene._snap_start

        class _Event:
            def scenePos(self):
                return QPointF(0, 0)

            def accept(self):
                pass

        dialog.scene._start_marquee(_Event())
        dialog.scene.cancel_marquee()
        before = QPointF(item.pos())
        dialog.scene._apply_object_snap(
            Qt.KeyboardModifier.NoModifier, QPointF(11, 7)
        )
        assert item.pos() == before
    finally:
        dialog._dirty = False
        dialog.close()


def test_collapsible_groups_skip_combo_popups_and_refit_panel(qapp, tmp_path):
    from PySide6.QtWidgets import QApplication

    dialog = make_dialog(tmp_path)
    try:
        dialog.show()
        qapp.processEvents()
        before = dialog.panel_scroll.minimumWidth()
        dialog.global_group.setChecked(True)
        qapp.processEvents()
        assert QApplication.activePopupWidget() is None
        assert dialog.panel_scroll.minimumWidth() > before
        content_width = dialog.panel_scroll.widget().sizeHint().width()
        assert dialog.panel_scroll.minimumWidth() >= content_width
        scroll = dialog.panel_scroll
        assert scroll.viewport().width() >= content_width, (
            scroll.width(),
            scroll.viewport().width(),
            content_width,
            scroll.minimumWidth(),
            scroll.frameWidth(),
            scroll.verticalScrollBar().sizeHint().width(),
            scroll.verticalScrollBar().width(),
        )
        for group in (dialog.global_group, dialog.character_group):
            group.setChecked(False)
            qapp.processEvents()
            assert QApplication.activePopupWidget() is None
            group.setChecked(True)
            qapp.processEvents()
            assert QApplication.activePopupWidget() is None
    finally:
        dialog._dirty = False
        dialog.close()


def test_layout_rerun_uses_current_font_color_glyph_sizes(qapp, tmp_path):
    from image_generation import (
        create_character_image,
        get_font_colors,
        get_font_paths,
        layout_characters,
    )

    font = 2
    colors = get_font_colors(font)
    pair = None
    for first_color in colors:
        for second_color in colors:
            if first_color == second_color:
                continue
            first_size = create_character_image(
                "1", get_font_paths(font, first_color)
            ).size
            second_size = create_character_image(
                "1", get_font_paths(font, second_color)
            ).size
            if first_size != second_size:
                pair = (first_color, second_color)
                break
        if pair is not None:
            break
    assert pair is not None
    first_color, second_color = pair
    params = make_params(tmp_path)
    params["font"] = font
    params["color"] = first_color
    params["text"] = "11"
    dialog = AdvancedEditorDialog(None, params, get_font_charset(font))
    dialog._prompt_save_location = lambda: None
    for item in dialog.items:
        item._dispatcher = None
    try:
        dialog.font_color_combo.setCurrentText(second_color)
        dialog.letter_spacing_spin.setValue(10)
        placements, canvas = layout_characters(
            "11", get_font_paths(font, second_color), letter_spacing=10
        )
        assert dialog.items[1].base_x == placements[1][2]
        assert tuple(dialog.canvas_size) == canvas
    finally:
        dialog._dirty = False
        dialog.close()


def test_single_character_replacement_updates_layout_metrics(
    qapp, tmp_path, monkeypatch
):
    import editor as editor_module
    from image_generation import get_font_paths, layout_characters

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        monkeypatch.setattr(
            editor_module.QInputDialog,
            "getText",
            lambda *args, **kwargs: ("i", True),
        )
        monkeypatch.setattr(dialog, "_confirm_replace", lambda old, new: True)
        dialog._edit_character(item)
        assert item.char == "i"
        dialog.letter_spacing_spin.setValue(10)
        placements, canvas = layout_characters(
            "iI!", get_font_paths(1, "Blue"), letter_spacing=10
        )
        assert [entry.char for entry in dialog.items] == [
            placement[0] for placement in placements
        ]
        assert dialog.items[1].base_x == placements[1][2]
        assert tuple(dialog.canvas_size) == canvas
    finally:
        dialog._dirty = False
        dialog.close()


def test_rotation_drag_normalizes_branch_cut(qapp, tmp_path):
    import math

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        box = dialog.scene.transform_box
        box.refresh()
        rect = box._rect_item.rect()
        center = rect.center()
        radius = rect.width()
        start = center + QPointF(
            radius * math.cos(math.radians(170)),
            radius * math.sin(math.radians(170)),
        )
        end = center + QPointF(
            radius * math.cos(math.radians(190)),
            radius * math.sin(math.radians(190)),
        )
        box.start("rotate", "se", start)
        box._update_rotation(end, Qt.KeyboardModifier.NoModifier)
        assert abs(item.rotation - 20) <= 1
        box._gesture = None
    finally:
        dialog._dirty = False
        dialog.close()


def test_multi_stretch_limits_swapped_axes_independently(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        a, b = dialog.items[0], dialog.items[1]
        b.rotation = 90
        b.stretch_x = 390
        b.stretch_y = 100
        b.update_pixmap()
        a.setSelected(True)
        b.setSelected(True)
        box = dialog.scene.transform_box
        box.refresh()
        union = box._rect_item.rect()
        box.start("stretch", "e", QPointF(union.right(), union.center().y()))
        box.update(
            QPointF(union.left() + union.width() * 2, union.center().y()),
            Qt.KeyboardModifier.NoModifier,
        )
        box.commit()
        assert abs(a.stretch_x - 200) <= 1
        assert abs(b.stretch_y - 200) <= 1
    finally:
        dialog._dirty = False
        dialog.close()


def test_rotated_item_keeps_pivot_in_multi_stretch(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        a, b = dialog.items[0], dialog.items[1]
        b.rotation = 45
        b.update_pixmap()
        a.setSelected(True)
        b.setSelected(True)
        box = dialog.scene.transform_box
        box.refresh()
        union = box._rect_item.rect()
        before = dialog.scene._item_scene_rect(b)
        box.start("stretch", "w", QPointF(union.left(), union.center().y()))
        box.update(
            QPointF(union.left() - union.width() * 1.5, union.center().y()),
            Qt.KeyboardModifier.NoModifier,
        )
        box.commit()
        after = dialog.scene._item_scene_rect(b)
        assert before.right() == union.right()
        assert abs(after.right() - union.right()) <= 1
        assert after.width() > before.width()
    finally:
        dialog._dirty = False
        dialog.close()


def test_multi_stretch_uses_rounded_ratio_for_rotated_item(qapp, tmp_path):
    from PySide6.QtCore import Qt as QtCore

    dialog = make_dialog(tmp_path)
    try:
        a, b = dialog.items[0], dialog.items[1]
        a.stretch_x = 10
        b.stretch_x = 10
        b.rotation = 45
        b.dx += 200
        a.update_pixmap()
        b.update_pixmap()
        b._place()
        a.setSelected(True)
        b.setSelected(True)
        box = dialog.scene.transform_box
        box.refresh()
        union = box._rect_item.rect()
        before = dialog.scene._item_scene_rect(b)
        start = QPointF(union.right(), union.center().y())
        box.start("stretch", "e", start)
        box.update(
            start + QPointF(union.width() * 0.16, 0),
            QtCore.KeyboardModifier.NoModifier,
        )
        box.commit()
        assert b.stretch_x == 12
        after = dialog.scene._item_scene_rect(b)
        expected_left = union.left() + (before.left() - union.left()) * 1.2
        assert abs(after.left() - expected_left) <= 1
    finally:
        dialog._dirty = False
        dialog.close()


def test_grid_snap_leaves_aligned_box_still(qapp, tmp_path):
    from editor import SnapEngine

    engine = SnapEngine()
    engine.set_statics([], 1000, 1000)
    dx, dy, _guides = engine.find_snap(QRectF(20, 100, 12, 10), 8, 10)
    assert (dx, dy) == (0, 0)


def test_rotated_scale_positions_are_exact_before_render(qapp, tmp_path):
    from editor import render_character

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.set_rotation_centered(30)
        item._pix_cache.clear()
        item.update_pixmap()
        item._dispatcher = _RecordingDispatcher()
        dialog._apply_char_property("scale_pct", 400)
        assert item._pending_center is not None
        rendered = render_character(item.sprite, 400, 30, item.rotation_quality)
        assert dialog._item_size(item)[0] == rendered.size
        dx, dy = item.dx, item.dy
        after_state = dialog.undo_stack._undo[-1][1][0][item]
        assert (after_state[0], after_state[1]) == (dx, dy)
        assert dialog.export_image()
        assert dialog._exported_signature == dialog._capture_all()
        item.apply_rendered(item.sprite, item._cache_key(), rendered)
        assert (item.dx, item.dy) == (dx, dy)
        assert dialog._exported_signature == dialog._capture_all()
        assert not dialog._dirty
        dialog._undo()
        dialog._redo()
        assert (item.dx, item.dy) == (dx, dy)
    finally:
        dialog._dirty = False
        dialog.close()


def test_export_flushes_pending_slider_debounce(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        dialog.scale_slider.setValue(150)
        assert item.scale_pct == 100
        assert dialog._debounced_properties
        assert dialog.export_image()
        assert item.scale_pct == 150
        assert not dialog._debounced_properties
        assert not dialog._dirty
    finally:
        dialog._dirty = False
        dialog.close()


def test_duplicate_and_delete_flush_pending_slider_debounce(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        dialog.scale_slider.setValue(150)
        dialog._duplicate_selection()
        duplicate = dialog.items[-1]
        assert item.scale_pct == 150
        assert duplicate.scale_pct == 150
        dialog.scene.clearSelection()
        item.setSelected(True)
        dialog.scale_slider.setValue(180)
        dialog._delete_selected()
        assert item.scale_pct == 180
        assert not item.isVisible()
        assert not dialog._debounced_properties
    finally:
        dialog._dirty = False
        dialog.close()


def test_zoom_entry_commits_invalid_text_on_enter(qapp, tmp_path):
    from PySide6.QtTest import QTest

    from editor import ZOOM_SCALES

    dialog = make_dialog(tmp_path)
    try:
        dialog.show()
        qapp.processEvents()
        entry = dialog.zoom_entry
        entry.setText("7000")
        QTest.keyClick(entry, Qt.Key_Return)
        qapp.processEvents()
        assert dialog.view.transform().m11() == ZOOM_SCALES[-1]
        assert entry.text() == str(round(ZOOM_SCALES[-1] * 100))
        entry.setText("nonsense")
        QTest.keyClick(entry, Qt.Key_Return)
        qapp.processEvents()
        assert entry.text() == str(round(ZOOM_SCALES[-1] * 100))
        entry.setFocus()
        qapp.processEvents()
        entry.setText("50")
        dialog.help_btn.setFocus()
        qapp.processEvents()
        assert dialog.view.transform().m11() == ZOOM_SCALES[11]
    finally:
        dialog._dirty = False
        dialog.close()


def test_zoom_entry_bounds_long_input_and_clamps_without_overflow(qapp, tmp_path):
    from editor import ZOOM_SCALES

    dialog = make_dialog(tmp_path)
    try:
        entry = dialog.zoom_entry
        metrics = entry.fontMetrics()
        max_text = str(round(ZOOM_SCALES[-1] * 100))
        assert entry.maxLength() == len(max_text)
        entry.setText("9" * 400)
        assert entry.text() == "9" * len(max_text)
        assert entry.minimumWidth() == max(
            metrics.horizontalAdvance("100"), metrics.horizontalAdvance(max_text)
        ) + 20
        entry._commit()
        assert dialog.view.transform().m11() == ZOOM_SCALES[-1]
        assert entry.text() == max_text
        entry.setText("-" + "9" * 400)
        entry._commit()
        assert dialog.view.transform().m11() == ZOOM_SCALES[0]
        assert entry.text() == str(round(ZOOM_SCALES[0] * 100))
    finally:
        dialog._dirty = False
        dialog.close()


def test_discard_confirmation_flushes_pending_debounce(
    qapp, tmp_path, monkeypatch
):
    import editor as editor_module

    dialog = make_dialog(tmp_path)
    item = dialog.items[0]
    item.setSelected(True)
    dialog.scale_slider.setValue(150)
    choices = []
    buttons = {}

    class _Box:
        ButtonRole = editor_module.QMessageBox.ButtonRole

        def __init__(self, parent):
            buttons.clear()
            self.clicked = None

        def setWindowTitle(self, title):
            pass

        def setText(self, text):
            pass

        def addButton(self, label, role):
            button = object()
            buttons[role] = button
            return button

        def setDefaultButton(self, button):
            pass

        def exec(self):
            self.clicked = buttons[choices[0]]

        def clickedButton(self):
            return self.clicked

    monkeypatch.setattr(editor_module, "QMessageBox", _Box)
    try:
        choices.append(_Box.ButtonRole.RejectRole)
        assert not dialog._confirm_discard()
        assert item.scale_pct == 150
        assert dialog._dirty
        assert not dialog._debounced_properties
        choices[0] = _Box.ButtonRole.DestructiveRole
        assert dialog._confirm_discard()
        assert not dialog._dirty
    finally:
        dialog._dirty = False
        dialog.close()


def test_slider_gesture_blocks_export(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        dialog.items[0].setSelected(True)
        dialog._begin_slider_undo()
        assert dialog._in_slider_gesture()
        assert not dialog.export_image()
        assert not list(tmp_path.iterdir())
        dialog._end_slider_undo()
    finally:
        dialog._dirty = False
        dialog.close()


def test_modifier_click_keeps_transform_box(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        box = dialog.scene.transform_box
        box.refresh()

        class _Event:
            def __init__(self, modifiers=Qt.KeyboardModifier.NoModifier):
                self._modifiers = modifiers

            def scenePos(self):
                return QPointF(400, 400)

            def modifiers(self):
                return self._modifiers

            def accept(self):
                pass

        class _Press(_Event):
            def button(self):
                return Qt.MouseButton.LeftButton

        dialog.scene._start_marquee(_Press())
        assert not box._rect_item.isVisible()
        dialog.scene._finish_marquee(_Event(Qt.KeyboardModifier.ShiftModifier))
        assert box._rect_item.isVisible()
        assert item.isSelected()
    finally:
        dialog._dirty = False
        dialog.close()


def test_stale_guide_lines_hide_when_count_drops(qapp, tmp_path):
    from editor import GuideStyle

    dialog = make_dialog(tmp_path)
    try:
        scene = dialog.scene
        scene._render_guides(
            [
                (True, 10.0, GuideStyle.EDGE),
                (False, 20.0, GuideStyle.EDGE),
            ]
        )
        assert all(line.isVisible() for line in scene._guide_pool[:2])
        scene._render_guides([(True, 10.0, GuideStyle.EDGE)])
        assert scene._guide_pool[0].isVisible()
        assert not scene._guide_pool[1].isVisible()
    finally:
        dialog._dirty = False
        dialog.close()


def test_appearance_spins_start_at_default(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        for attr in ("brightness", "saturation", "contrast"):
            assert getattr(dialog, f"{attr}_slider").value() == 100
            assert getattr(dialog, f"{attr}_spin").value() == 100
    finally:
        dialog._dirty = False
        dialog.close()


def test_apply_state_places_pending_appearance_immediately(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item._hue_cache.clear()
        item._dispatcher = _RecordingDispatcher()
        state = list(item.capture_state())
        state[0] = 50
        state[17] = 150
        item.apply_state(tuple(state))
        assert item.dx == 50
        assert item.pos().x() == item.base_x + 50
    finally:
        dialog._dirty = False
        dialog.close()


def test_low_zoom_handle_hit_picks_nearest_handle(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        box = dialog.scene.transform_box
        dialog.view.zoom_to(1 / 8)
        box.refresh()
        rect = box._rect_item.rect()
        se_center = box._anchor_scene(rect, "se", rect.center(), box._angle())
        assert box.hit(se_center) == ("scale", "se")
    finally:
        dialog._dirty = False
        dialog.close()


def test_stretch_snap_skips_fixed_axis(qapp, tmp_path):
    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        item.setSelected(True)
        item.stretch_x = 97
        item.update_pixmap()
        box = dialog.scene.transform_box
        box.refresh()
        rect = box._rect_item.rect()
        box.start("stretch", "n", QPointF(rect.center().x(), rect.top()))
        box.update(
            QPointF(rect.center().x(), rect.top() - 15),
            Qt.KeyboardModifier.NoModifier,
        )
        box.commit()
        assert item.stretch_x == 97
        assert item.stretch_y > 100
    finally:
        dialog._dirty = False
        dialog.close()


def test_replace_with_string_keeps_equal_z_stacking_order(qapp, tmp_path):
    from editor import CharItem

    dialog = make_dialog(tmp_path)
    try:
        dialog._replace_with_string(dialog.items[0], ["X", "Y"])
        assert [item.char for item in dialog.items] == ["H", "X", "Y", "I", "!"]
        visible = [item.char for item in dialog.items if item.isVisible()]
        assert visible == ["X", "Y", "I", "!"]
        scene_order = [
            item.char
            for item in dialog.scene.items()
            if isinstance(item, CharItem) and item.isVisible()
        ]
        assert scene_order == ["!", "I", "Y", "X"]
    finally:
        dialog._dirty = False
        dialog.close()


def test_export_png_respects_z_order_crop_and_scale(qapp, tmp_path, monkeypatch):
    from PIL import Image

    import editor as editor_module
    from image_generation import get_font_charset

    sprites = {
        "a": Image.new("RGBA", (4, 4), (255, 0, 0, 255)),
        "b": Image.new("RGBA", (4, 4), (0, 0, 255, 255)),
    }
    monkeypatch.setattr(
        editor_module,
        "create_character_image",
        lambda char, _paths: sprites[char],
    )
    params = make_params(tmp_path)
    params["text"] = "ab"
    dialog = AdvancedEditorDialog(None, params, get_font_charset(1))
    dialog._prompt_save_location = lambda: None
    for item in dialog.items:
        item._dispatcher = None
    try:
        first, second = dialog.items
        second.dx = -2
        second.dy = 0
        second.setZValue(1)
        second._place()
        before = set(tmp_path.glob("*.png"))
        assert dialog.export_image() is True
        created = set(tmp_path.glob("*.png")) - before
        assert len(created) == 1
        with Image.open(next(iter(created))) as saved:
            image = saved.convert("RGBA")
        assert image.size == (6, 4)
        assert image.getpixel((0, 0)) == (255, 0, 0, 255)
        assert image.getpixel((2, 0)) == (0, 0, 255, 255)
        assert image.getpixel((5, 0)) == (0, 0, 255, 255)

        before = set(tmp_path.glob("*.png"))
        dialog.params["scale"] = 2
        assert dialog.export_image() is True
        created = set(tmp_path.glob("*.png")) - before
        assert len(created) == 1
        with Image.open(next(iter(created))) as saved:
            scaled = saved.convert("RGBA")
        assert scaled.size == (12, 8)
        assert scaled.getpixel((0, 0)) == (255, 0, 0, 255)
        assert scaled.getpixel((3, 7)) == (255, 0, 0, 255)
        assert scaled.getpixel((4, 4)) == (0, 0, 255, 255)
        assert scaled.getpixel((11, 7)) == (0, 0, 255, 255)
        assert first.base_x == 0
    finally:
        dialog._dirty = False
        dialog.close()


def test_export_crops_transparent_sprite_margins(qapp, tmp_path, monkeypatch):
    from PIL import Image

    import editor as editor_module
    from image_generation import get_font_charset

    padded = Image.new("RGBA", (4, 4), (0, 0, 0, 0))
    for y in range(1, 3):
        for x in range(1, 3):
            padded.putpixel((x, y), (0, 255, 0, 255))
    monkeypatch.setattr(
        editor_module,
        "create_character_image",
        lambda _char, _paths: padded,
    )
    params = make_params(tmp_path)
    params["text"] = "a"
    dialog = AdvancedEditorDialog(None, params, get_font_charset(1))
    dialog._prompt_save_location = lambda: None
    for item in dialog.items:
        item._dispatcher = None
    try:
        assert dialog.export_image()
        saved = list(tmp_path.glob("*.png"))
        assert len(saved) == 1
        with Image.open(saved[0]) as image:
            assert image.size == (2, 2)
            assert image.convert("RGBA").getpixel((0, 0)) == (0, 255, 0, 255)
            assert image.convert("RGBA").getpixel((1, 1)) == (0, 255, 0, 255)
    finally:
        dialog._dirty = False
        dialog.close()


def test_editor_export_composites_partial_alpha_source_over(
    qapp, tmp_path, monkeypatch
):
    from PIL import Image

    import editor as editor_module
    from image_generation import get_font_charset

    bottom = Image.new("RGBA", (3, 1))
    bottom.putpixel((0, 0), (10, 20, 30, 255))
    bottom.putpixel((1, 0), (0, 0, 0, 0))
    bottom.putpixel((2, 0), (10, 20, 30, 128))
    top = Image.new("RGBA", (3, 1), (200, 100, 50, 128))
    sprites = {"a": bottom, "b": top}
    monkeypatch.setattr(
        editor_module,
        "create_character_image",
        lambda char, _paths: sprites[char],
    )
    params = make_params(tmp_path)
    params["text"] = "ab"
    dialog = AdvancedEditorDialog(None, params, get_font_charset(1))
    dialog._prompt_save_location = lambda: None
    for item in dialog.items:
        item._dispatcher = None
    try:
        first, second = dialog.items
        second.dx = -3
        second.setZValue(1)
        second._place()
        before = set(tmp_path.glob("*.png"))
        assert dialog.export_image() is True
        created = set(tmp_path.glob("*.png")) - before
        assert len(created) == 1
        with Image.open(next(iter(created))) as saved:
            image = saved.convert("RGBA")
        assert image.size == (3, 1)
        assert image.getpixel((0, 0)) == (105, 60, 40, 255)
        assert image.getpixel((1, 0)) == (200, 100, 50, 128)
        assert image.getpixel((2, 0)) == (137, 73, 43, 192)
        assert first.zValue() < second.zValue()
    finally:
        dialog._dirty = False
        dialog.close()


def test_editor_export_failure_cleans_part_and_reports(qapp, tmp_path, monkeypatch):
    from pathlib import Path

    from PIL import Image

    import editor as editor_module

    dialog = make_dialog(tmp_path)
    errors = []
    monkeypatch.setattr(
        editor_module.QMessageBox,
        "critical",
        lambda *args: errors.append(args),
    )

    def fail_save(_self, fp, *_args, **_kwargs):
        Path(fp).write_bytes(b"partial")
        raise OSError("disk full")

    monkeypatch.setattr(Image.Image, "save", fail_save)
    try:
        assert dialog.export_image() is False
        assert errors and "disk full" in errors[0][2]
        assert not list(tmp_path.glob("*.part*"))
        assert not list(tmp_path.glob("*.png"))
    finally:
        dialog._dirty = False
        dialog.close()


def test_snap_engine_covers_edge_center_canvas_spacing_and_threshold():
    from editor import GuideStyle, SnapEngine

    edge = SnapEngine()
    edge.set_statics([(1, QRectF(100, 100, 10, 10))], 1000, 200)
    dx, _dy, guides = edge.find_snap(QRectF(94, 20, 4, 10), 8, 0)
    assert dx == 2
    assert (True, 100.0, GuideStyle.EDGE) in guides

    center = SnapEngine()
    center.set_statics([(1, QRectF(100, 100, 10, 10))], 1000, 200)
    dx, _dy, guides = center.find_snap(QRectF(90, 20, 30, 10), 8, 0)
    assert dx == 0
    assert (True, 105.0, GuideStyle.CENTER) in guides

    canvas = SnapEngine()
    canvas.set_statics([], 100, 80)
    dx, _dy, guides = canvas.find_snap(QRectF(97, 20, 10, 10), 8, 0)
    assert dx == 3
    assert (True, 100.0, GuideStyle.EDGE) in guides

    spacing = SnapEngine()
    spacing.set_statics(
        [(1, QRectF(0, 0, 10, 10)), (2, QRectF(60, 0, 10, 10))],
        1000,
        200,
    )
    dx, _dy, guides = spacing.find_snap(QRectF(25, 0, 20, 10), 8, 0)
    assert dx == 0
    assert [g for g in guides if g[0] is True] == [
        (True, 10.0, GuideStyle.SPACING),
        (True, 60.0, GuideStyle.SPACING),
    ]

    outside = SnapEngine()
    outside.set_statics([(1, QRectF(100, 100, 10, 10))], 1000, 200)
    dx, _dy, guides = outside.find_snap(QRectF(130, 20, 10, 10), 8, 0)
    assert dx == 0
    assert not [g for g in guides if g[0] is True]


def test_edit_character_rejects_unsupported_without_changing_item(
    qapp, tmp_path, monkeypatch
):
    import editor as editor_module

    dialog = make_dialog(tmp_path)
    try:
        item = dialog.items[0]
        warnings = []
        monkeypatch.setattr(
            editor_module.QInputDialog,
            "getText",
            lambda *_args, **_kwargs: ("@", True),
        )
        monkeypatch.setattr(
            dialog,
            "_warn_unsupported_characters",
            lambda chars: warnings.append(chars),
        )
        dialog._edit_character(item)
        assert item.char == "H"
        assert warnings == [["@"]]
        assert not dialog.undo_stack.can_undo()
    finally:
        dialog._dirty = False
        dialog.close()
