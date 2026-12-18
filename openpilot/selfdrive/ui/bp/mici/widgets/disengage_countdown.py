"""Visible, cancellable warning before a UI action requests disengagement."""
import time
import raylib_nb as rl

from openpilot.selfdrive.ui.mici.widgets.dialog import BigDialogBase
from openpilot.system.ui.lib.application import gui_app, TextAlignment
from openpilot.system.ui.widgets.label import gui_label
from openpilot.system.ui.lib.multilang import tr


class DisengageCountdownBP(BigDialogBase):
  def __init__(self, action, clock=time.monotonic):
    super().__init__()
    self._action, self._clock = action, clock
    self._remaining = 3
    self._tick_time = None
    self._shown = False
    self.set_shown_callback(self._start)

  def _start(self):
    self._shown = True

  def _render(self, rect):
    width = rect.width - 40
    gui_label(rl.Rectangle(rect.x + 20, rect.y + rect.height * .12, width, rect.height * .2),
              tr('comma about to disengage'), font_size=32, alignment=TextAlignment.CENTER)
    gui_label(rl.Rectangle(rect.x + 20, rect.y + rect.height * .32, width, rect.height * .38),
              str(max(1, self._remaining)), font_size=92, alignment=TextAlignment.CENTER, color=rl.ORANGE)
    gui_label(rl.Rectangle(rect.x + 20, rect.y + rect.height * .74, width, rect.height * .15),
              tr('take control • swipe down to cancel'), font_size=24, alignment=TextAlignment.CENTER)

  def _update_state(self):
    super()._update_state()
    if not gui_app.widget_in_stack(self) or self.is_dismissing:
      return
    if not self.enabled or not self.is_visible or gui_app.get_active_widget() is not self:
      # Never count time while another screen covers this warning.
      self._remaining, self._tick_time = 3, None
      return
    if not self._shown:
      return
    now = self._clock()
    if self._tick_time is None:
      self._tick_time = now
    if now - self._tick_time >= 1:
      # Advance only one digit per rendered interval, even after a UI stall.
      self._remaining -= 1
      self._tick_time = now
      if self._remaining == 0:
        self.dismiss(self._action)
