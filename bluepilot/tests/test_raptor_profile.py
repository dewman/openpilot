import json
from pathlib import Path

import pytest

from opendbc.bluepilot_lateral.core.values_ext import ANGLE_GAIN_CANFD_BOF, FordSafetyFlagsSP
from opendbc.car import structs
from opendbc.car.can_definitions import CanData
from opendbc.car.car_helpers import get_car
from opendbc.car.ford.fingerprints import FW_VERSIONS
from opendbc.car.ford.values import CAR, FordSafetyFlags
from opendbc.sunnypilot.car.ford.fingerprints_ext import match_vin_to_car


def test_manual_raptor_selection_uses_published_geometry_and_yaw(monkeypatch):
  car_list = Path(__file__).resolve().parents[2] / "openpilot/sunnypilot/selfdrive/car/car_list.json"
  selection = json.loads(car_list.read_text())["Ford F-150 Raptor 2023"]
  assert selection["platform"] == CAR.FORD_F_150_RAPTOR_MK3
  assert CAR.FORD_F_150_RAPTOR_MK3 not in FW_VERSIONS
  assert CAR.FORD_F_150_RAPTOR_MK3 not in match_vin_to_car("1FTFW1RG0PFA00000")
  monkeypatch.setenv("SKIP_FW_QUERY", "1")
  frames = [[CanData(0x5A, bytes(8), 0), CanData(0x3D6, bytes(8), 2), CanData(0x186, bytes(8), 2)]]
  interface = get_car(lambda wait_for_one=False: frames, lambda messages: None, lambda enabled: None,
                      False, False, fixed_fingerprint=selection["platform"],
                      init_params_list_sp=[{"FordPrefSteerAngleCurvature": "1"}])

  assert interface.CP.carFingerprint == CAR.FORD_F_150_RAPTOR_MK3
  assert interface.CP.fingerprintSource == structs.CarParams.FingerprintSource.fixed
  assert interface.CP.wheelbase == pytest.approx(3.69316)
  assert interface.CP.steerRatio == pytest.approx(17.2)
  assert interface.CP.safetyConfigs[-1].safetyParam == FordSafetyFlags.CANFD
  assert not interface.CP.dashcamOnly
  assert interface.CP_SP.safetyParam == FordSafetyFlagsSP.BP_LATERAL
  assert not interface.CC.bp.inputs.bp_pinion_curvature_enabled
  interface.CS.out = structs.CarState(vEgoRaw=25.0, yawRate=0.025, steeringAngleDeg=0.0)
  assert interface.CC.bp.inputs.get_current_curvature(interface.CS) == pytest.approx(-0.001)
  interface.CC.bp.update(structs.CarControlSP(), 0)
  angle = interface.CC.bp.angle
  assert (angle.path_angle_gain_lowC_highV, angle.path_angle_gain_highC_highV) == ANGLE_GAIN_CANFD_BOF
