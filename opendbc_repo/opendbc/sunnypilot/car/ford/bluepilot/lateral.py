from opendbc.bluepilot_lateral.core.values_ext import ANGLE_GAIN_CANFD_BOF
from opendbc.bluepilot_lateral.hosts.sunnypilot.lateral import BluePilotLateral


class RaptorLateralBP(BluePilotLateral):
  """Keep the body-on-frame Ford gains for the host's manual Raptor profile."""

  def update(self, CC_SP, frame):
    active = super().update(CC_SP, frame)
    self.angle.path_angle_gain_lowC_highV, self.angle.path_angle_gain_highC_highV = ANGLE_GAIN_CANFD_BOF
    return active
