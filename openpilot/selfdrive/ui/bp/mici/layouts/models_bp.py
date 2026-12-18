"""
BluePilot: the comma four's Models page with Camera Offset and prepared Favorites.

sunnypilot puts CameraOffset (meters, + moves the model's center left) on the comma 3X's Models page and on
sunnylink, but not on the comma four's. Same param, range and condition as the comma 3X
(selfdrive/ui/sunnypilot/layouts/settings/models.py): shown while a model bundle is active. It moves where the model
steers: modeld_v2's CameraOffsetHelper shears the model's input transform, re-reading the param about every 3 s.
"""
import time

from openpilot.bluepilot.models.cache import favorite_refs, pinned_favorites, offline_status
from openpilot.bluepilot.models.warmup import switch_ready_bundle
from openpilot.bluepilot.models.switch import ACTIVE_KEYS, STATUS, ERROR, TRANSACTION, RETRY, STATUS_TEXT, stage_bundle, switch_busy
from openpilot.selfdrive.ui.mici.widgets.button import BigButton, BigToggle
from openpilot.selfdrive.ui.mici.widgets.dialog import BigDialog
from openpilot.selfdrive.ui.bp.mici.widgets.disengage_countdown import DisengageCountdownBP
from openpilot.selfdrive.ui.sunnypilot.mici.layouts.models import ModelsLayoutMici
from openpilot.selfdrive.ui.sunnypilot.model_info import bundles_for_source
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.lib.multilang import tr
from openpilot.selfdrive.ui.bp.mici.widgets.floatbutton import BigParamFloatControl
from openpilot.selfdrive.ui.ui_state import ui_state

CAMERA_OFFSET_PARAM = "CameraOffset"
CAMERA_OFFSET_RANGE = (-0.35, 0.35)  # meters, as the comma 3X's control (-35..35 cm) and sunnylink
CAMERA_OFFSET_STEP = 0.01


def format_camera_offset(value: float) -> str:
  """The value as the comma 3X's description puts it: + moves the model's center left, - right."""
  if round(value, 2) == 0:
    return "0.00 m"
  return f"{abs(value):.2f} m {'left' if value > 0 else 'right'}"


class CameraOffsetControl(BigParamFloatControl):
  def _format_value(self, value: float) -> str:
    return format_camera_offset(value)


def selection_block_reason():
  if ui_state.is_offroad():
    return None
  if ui_state.params.get('JetlinkLink'):
    return tr('unavailable with JetLink')
  sm = ui_state.sm
  names = ['selfdriveState', 'selfdriveStateSP', 'carState', 'deviceState']
  now = time.monotonic()
  if not (sm.all_alive(names) and sm.all_valid(names) and sm['deviceState'].started and
          all(0 <= now - sm.logMonoTime[s] / 1e9 < 1 for s in names)):
    return tr('waiting for current vehicle state')
  return None


def set_favorite(ref, enabled):
  if ui_state.is_offroad():
    refs = favorite_refs(ui_state.params)
    if enabled:
      refs.add(ref)
    else:
      refs.discard(ref)
    ui_state.params.put('ModelManager_Favs', ';'.join(sorted(refs)), block=True)


class ModelsLayoutMiciBP(ModelsLayoutMici):
  def __init__(self):
    super().__init__()
    low, high = CAMERA_OFFSET_RANGE
    self.camera_offset = CameraOffsetControl("Camera Offset", CAMERA_OFFSET_PARAM, min=low, max=high, step=CAMERA_OFFSET_STEP)
    # the comma 3X shows it only with a model bundle active (models.py: camera_offset = active_bundle is not None)
    self.camera_offset.set_visible(lambda: ui_state.active_bundle is not None)
    self._scroller.add_widget(self.camera_offset)
    self.favorites_btn = BigButton(tr('manage favorites'))
    self.favorites_btn.set_click_callback(self._manage_favorites)
    self.favorites_btn.set_visible(ui_state.is_offroad)
    self.retry_btn = BigButton(tr('retry previous model'))
    self.retry_btn.set_click_callback(lambda: ui_state.params.put_bool(RETRY, True))
    self.retry_btn.set_visible(False)
    self._scroller.add_widgets([self.favorites_btn, self.retry_btn])
    self._next_refresh = 0.
    self._cache_status = ''

  def show_event(self):
    super().show_event()
    if not switch_busy(ui_state.params):
      ui_state.params.remove(STATUS)

  def _manage_favorites(self):
    if not ui_state.is_offroad():
      return
    refs = favorite_refs(ui_state.params)
    buttons = [BigToggle(bundle.displayName.lower(), value=label, initial_state=bundle.ref in refs,
                         toggle_callback=lambda enabled, ref=bundle.ref: set_favorite(ref, enabled))
               for source, label in (('qcom', tr('small model')), ('chestnut', tr('big model')))
               for bundle in bundles_for_source(source) if str(bundle.runner) == 'tinygrad']
    if buttons:
      self._push_selection_view(buttons)
    else:
      gui_app.push_widget(BigDialog(tr('no models available'), tr('Connect to the internet and refresh the model list.')))

  def _show_folders(self):
    if selection_block_reason() or switch_busy(ui_state.params):
      return
    if ui_state.is_offroad():
      super()._show_folders()
      return
    source = 'chestnut' if ui_state.sm['deviceState'].chestnutPresent else 'qcom'
    active = (ui_state.params.get(ACTIVE_KEYS[source]) or {}).get('ref')
    buttons = []
    for entry in pinned_favorites(ui_state.params).values():
      bundle = entry['bundle']
      if entry['source'] == source and switch_ready_bundle(ui_state.params, bundle, source):
        selected = bundle['ref'] == active
        btn = BigButton(bundle['displayName'].lower(), value=tr('selected') if selected else tr('switch model'))
        btn.set_enabled(not selected)
        btn.set_click_callback(lambda b=bundle: self._request_switch(b, source))
        buttons.append(btn)
    if buttons:
      self._push_selection_view(buttons)
    else:
      gui_app.push_widget(BigDialog(tr('no prepared favorites'), tr('Choose favorites and let them download and prepare while parked.')))

  def _request_switch(self, bundle, source):
    if ui_state.is_offroad() or selection_block_reason() or switch_busy(ui_state.params):
      return
    sm = ui_state.sm
    picker = gui_app.get_active_widget()
    active = ui_state.engaged or sm['selfdriveStateSP'].mads.active or sm['carState'].cruiseState.enabled

    def apply():
      if (ui_state.is_offroad() or selection_block_reason() or not gui_app.widget_in_stack(self) or
          gui_app.get_active_widget() is not picker or sm['deviceState'].chestnutPresent != (source == 'chestnut')):
        return
      try:
        stage_bundle(ui_state.params, bundle, source, warned=active)
      except ValueError as exc:
        gui_app.push_widget(BigDialog(tr('model unavailable'), str(exc)))
        return
      self._pop_to_main()

    if active:
      gui_app.push_widget(DisengageCountdownBP(apply))
    else:
      apply()

  # A picker opened while parked can outlive an ignition transition.
  def _select_model(self, bundle):
    if ui_state.is_offroad() and not switch_busy(ui_state.params):
      super()._select_model(bundle)

  def _select_default(self, source):
    if ui_state.is_offroad() and not switch_busy(ui_state.params):
      super()._select_default(source)

  def _update_state(self):
    super()._update_state()
    params = ui_state.params
    reason = selection_block_reason()
    self.select_model_btn.set_enabled(not reason and not switch_busy(params))
    if (now := time.monotonic()) >= self._next_refresh:
      self._cache_status = offline_status(params)
      self._next_refresh = now + 1
    self.select_model_btn.set_value(reason or self._cache_status)
    txn = params.get(TRANSACTION)
    self.retry_btn.set_visible(bool(txn and txn['phase'] == 'failed'))
    if txn:
      self.retry_btn.set_enabled(not reason and not params.get_bool(RETRY))
      self.refresh_btn.set_enabled(False)
      self.clear_cache_btn.set_enabled(False)
    if txn or not ui_state.is_offroad():
      status = params.get(STATUS)
      if status in STATUS_TEXT:
        if txn:
          self.current_model_info.current_model_header.set_text(tr('drive manually'))
        self.current_model_info.info_header.set_text(tr('model switch'))
        self.current_model_info.info_text.set_text(params.get(ERROR) if status == 'failed' else STATUS_TEXT[status])
