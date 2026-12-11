"""PSSwitch contract: checkbox semantics, keyboard, motion, accessibility."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QAccessible
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QCheckBox

from phylax.gui.theme.manager import ThemeManager
from phylax.gui.widgets.ps_switch import PSSwitch


def test_switch_is_a_checkbox_and_toggles(qtbot):
    switch = PSSwitch("Labels are kept")
    qtbot.addWidget(switch)
    assert isinstance(switch, QCheckBox)
    assert switch.text() == "Labels are kept"
    assert not switch.isChecked()
    switch.toggle()
    assert switch.isChecked()
    switch.toggle()
    assert not switch.isChecked()


def test_switch_emits_toggled_and_activates_by_keyboard(qtbot):
    switch = PSSwitch("Keyboard")
    qtbot.addWidget(switch)
    switch.show()
    states = []
    switch.toggled.connect(states.append)
    QTest.mouseClick(switch, Qt.LeftButton)
    assert states == [True]
    # Space activates focused checkables; keyClick delivers to the widget even
    # when the offscreen platform withholds window activation.
    switch.setFocus(Qt.TabFocusReason)
    QTest.keyClick(switch, Qt.Key_Space)
    assert states == [True, False]
    assert switch.focusPolicy() == Qt.StrongFocus


def test_switch_exposes_checkbox_accessible_role(qtbot):
    switch = PSSwitch("Accessible")
    qtbot.addWidget(switch)
    iface = QAccessible.queryAccessibleInterface(switch)
    assert iface is not None
    assert iface.role() == QAccessible.CheckBox


def test_switch_paints_and_reports_animation_state(qtbot):
    switch = PSSwitch("Paint me")
    qtbot.addWidget(switch)
    switch.show()
    qtbot.waitExposed(switch)
    assert not switch.animation_active()
    assert not switch.grab().isNull()


def test_switch_snaps_instantly_with_reduced_motion(qtbot, monkeypatch):
    monkeypatch.setenv("PHYLAX_REDUCED_MOTION", "1")
    assert ThemeManager.instance().reduced_motion() is True
    switch = PSSwitch("Reduced")
    qtbot.addWidget(switch)
    switch.toggle()
    assert switch.isChecked()
    assert not switch.animation_active()
    assert switch._knob_t == 1.0


def test_switch_default_constructor_keeps_label_empty(qtbot):
    switch = PSSwitch()
    qtbot.addWidget(switch)
    assert switch.text() == ""
    assert switch.sizeHint().width() > 40
