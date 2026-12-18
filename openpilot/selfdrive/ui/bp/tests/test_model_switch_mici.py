"""Comma four selection and visible countdown, without a device or model downloads."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import raylib_nb as rl
from openpilot.selfdrive.ui.bp.mici.layouts import models_bp as menu
from openpilot.selfdrive.ui.bp.mici.widgets import disengage_countdown as warning
from openpilot.system.ui.lib.application import gui_app


class TestDisengageCountdown(unittest.TestCase):
  def setUp(self):
    self.now = 100.
    self.action = Mock()
    self.dialog = warning.DisengageCountdownBP(self.action, clock=lambda: self.now)
    self.dialog.set_enabled(True)
    self.dialog._start()
    for p in (patch.object(warning.BigDialogBase, '_update_state', return_value=None),
              patch.object(gui_app, 'widget_in_stack', return_value=True),
              patch.object(gui_app, 'get_active_widget', return_value=self.dialog)):
      p.start()
      self.addCleanup(p.stop)

  def test_all_digits_visible_before_callback(self):
    for elapsed, number in [(0, 3), (.99, 3), (1, 2), (1.99, 2), (2, 1), (2.99, 1)]:
      self.now = 100 + elapsed
      self.dialog._update_state()
      with patch.object(warning, 'gui_label') as label:
        self.dialog._render(rl.Rectangle(0, 0, 536, 240))
        self.assertEqual(label.call_args_list[1].args[1], str(number))
      self.assertFalse(self.dialog.is_dismissing)
      self.action.assert_not_called()
    self.now += .01
    self.dialog._update_state()
    self.assertTrue(self.dialog.is_dismissing)
    self.action.assert_not_called()
    assert self.dialog._dismiss_callback is not None
    self.dialog._dismiss_callback()
    self.action.assert_called_once()

  def test_cancel_does_not_schedule_action(self):
    self.dialog._update_state()
    self.dialog.dismiss()
    self.now += 10
    self.dialog._update_state()
    self.assertIsNone(self.dialog._dismiss_callback)
    self.action.assert_not_called()

  def test_stall_and_covered_screen_do_not_skip_digits(self):
    self.dialog._update_state()
    self.now += 10
    self.dialog._update_state()
    self.assertEqual(self.dialog._remaining, 2)
    self.dialog.set_enabled(False)
    self.now += 10
    self.dialog._update_state()
    self.dialog.set_enabled(True)
    self.dialog._update_state()
    self.assertEqual(self.dialog._remaining, 3)
    self.assertFalse(self.dialog.is_dismissing)


class TestModelPicker(unittest.TestCase):
  def setUp(self):
    self.menu = Mock()
    self.bundle = {'ref': 'favorite'}
    self.state = Mock(engaged=False)
    self.state.is_offroad.return_value = False
    self.state.params.get.return_value = None
    self.state.sm = {'carState': SimpleNamespace(cruiseState=SimpleNamespace(enabled=False)),
                     'selfdriveStateSP': SimpleNamespace(mads=SimpleNamespace(active=False)),
                     'deviceState': SimpleNamespace(chestnutPresent=False)}
    self.stage = Mock()
    self.push = Mock()
    for p in (patch.object(menu, 'ui_state', self.state), patch.object(menu, 'stage_bundle', self.stage),
              patch.object(gui_app, 'push_widget', self.push), patch.object(gui_app, 'widget_in_stack', return_value=True),
              patch.object(menu, 'selection_block_reason', return_value=None)):
      p.start()
      self.addCleanup(p.stop)

  def request(self):
    menu.ModelsLayoutMiciBP._request_switch(self.menu, self.bundle, 'qcom')

  def test_inactive_can_request_without_warning(self):
    self.request()
    self.push.assert_not_called()
    self.stage.assert_called_once_with(self.state.params, self.bundle, 'qcom', warned=False)

  def test_active_or_cruise_requires_warning_and_rechecks_ignition(self):
    for kind in ('engaged', 'cruise', 'mads'):
      with self.subTest(kind=kind):
        self.state.engaged = kind == 'engaged'
        self.state.sm['carState'].cruiseState.enabled = kind == 'cruise'
        self.state.sm['selfdriveStateSP'].mads.active = kind == 'mads'
        self.request()
        dialog = self.push.call_args.args[0]
        self.assertIsInstance(dialog, warning.DisengageCountdownBP)
        self.stage.assert_not_called()
        self.state.is_offroad.return_value = True
        dialog._action()
        self.stage.assert_not_called()
        self.state.is_offroad.return_value = False
        self.request()
        self.push.call_args.args[0]._action()
        self.stage.assert_called_once_with(self.state.params, self.bundle, 'qcom', warned=True)
        self.stage.reset_mock()

  def test_favorite_edit_only_while_parked(self):
    self.state.params.get.return_value = 'first'
    menu.set_favorite('second', True)
    self.state.params.put.assert_not_called()
    self.state.is_offroad.return_value = True
    menu.set_favorite('second', True)
    self.state.params.put.assert_called_once_with('ModelManager_Favs', 'first;second', block=True)

  def test_picker_shows_only_prepared_favorites_for_current_hardware(self):
    entries = {ref: {'source': source, 'bundle': {'ref': ref, 'displayName': ref}}
               for ref, source in [('one', 'qcom'), ('two', 'qcom'), ('big', 'chestnut'), ('cold', 'qcom')]}
    self.state.params.get.side_effect = lambda key: {'ref': 'one'} if key == menu.ACTIVE_KEYS['qcom'] else None
    with (patch.object(gui_app, 'font', return_value=rl.Font()), patch.object(gui_app, 'texture', return_value=rl.Texture()),
          patch.object(menu, 'pinned_favorites', return_value=entries),
          patch.object(menu, 'switch_ready_bundle', side_effect=lambda params, b, source: b['ref'] != 'cold')):
      menu.ModelsLayoutMiciBP._show_folders(self.menu)
    buttons = self.menu._push_selection_view.call_args.args[0]
    self.assertEqual(len(buttons), 2)
    self.assertFalse(buttons[0].enabled)
    self.assertTrue(buttons[1].enabled)
    self.stage.assert_not_called()
