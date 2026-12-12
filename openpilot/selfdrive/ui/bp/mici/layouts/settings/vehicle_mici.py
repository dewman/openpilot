"""BluePilot MICI vehicle selection and settings."""

from collections.abc import Callable

from opendbc.bluepilot_lateral.core.values_ext import FORD_PINION_GEOMETRY_INDEX
from openpilot.common.params import Params
from openpilot.selfdrive.ui.bp.mici.widgets.button_bp import BigButtonBP, BigParamControlBP
from openpilot.selfdrive.ui.bp.mici.widgets.floatbutton import BigParamFloatControl
from openpilot.selfdrive.ui.bp.mici.widgets.vehicle_select_mici import VehicleMakeSelectMici, load_car_platforms
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app
from openpilot.system.ui.lib.multilang import tr
from openpilot.system.ui.widgets.scroller import NavScroller


class VehicleLayoutMici(NavScroller):
  def __init__(self, back_callback: Callable[[], None] | None = None):
    super().__init__()
    if back_callback is not None:
      self.set_back_callback(back_callback)
    self._params = Params()

    self.select_vehicle = BigButtonBP(tr("Select vehicle"), icon="icons_mici/settings/device_icon.png")
    self.select_vehicle.set_click_callback(self._select_vehicle)
    self.select_vehicle.set_enabled(ui_state.is_offroad)

    self.show_hands_free_ui = BigParamControlBP("Show BlueCruise UI on Cluster", "send_hands_free_cluster_msg")
    # Init-time param (read once at car init, mirrored into panda safety); takes effect after restart.
    # Enable this setting only for platforms with pinion geometry in the startup configuration.
    self.steer_angle_curvature = BigParamControlBP("Use Pinion Yaw Sensor", "FordPrefSteerAngleCurvature")
    self.steer_angle_curvature.set_enabled(self._pinion_yaw_sensor_supported)
    self.vbatt_pause_charging = BigParamFloatControl("12V Battery Limit", "vbatt_pause_charging", min=11.0, max=14.0, step=0.1)

    self._scroller.add_widgets([
      self.select_vehicle,
      self.show_hands_free_ui,
      self.steer_angle_curvature,
      self.vbatt_pause_charging,
    ])

    self._refresh_toggles = (
      ("send_hands_free_cluster_msg", self.show_hands_free_ui),
      ("FordPrefSteerAngleCurvature", self.steer_angle_curvature),
    )

    ui_state.add_offroad_transition_callback(self._update_toggles)

  def _select_vehicle(self):
    if ui_state.is_offroad():
      gui_app.push_widget(VehicleMakeSelectMici(load_car_platforms(), on_stack_done=self._update_toggles))

  @staticmethod
  def _pinion_yaw_sensor_supported() -> bool:
    return ui_state.CP is None or ui_state.CP.carFingerprint in FORD_PINION_GEOMETRY_INDEX

  def show_event(self):
    super().show_event()
    self._update_toggles()

  def _update_toggles(self):
    ui_state.update_params()
    bundle = self._params.get("CarPlatformBundle") or {}
    self.select_vehicle.set_value(bundle.get("name") or tr("Automatic"))
    for key, item in self._refresh_toggles:
      item.set_checked(ui_state.params.get_bool(key))
