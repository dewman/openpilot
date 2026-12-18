import json
import unittest
from unittest.mock import patch

from opendbc.bluepilot_lateral.classic.values import ANGLE_GAIN_CANFD_BOF, FORD_PINION_GEOMETRY_INDEX, FORD_PINION_GEOMETRY_SHIFT
from opendbc.bluepilot_lateral.core.values_ext import FordSafetyFlagsSP
from opendbc.car import structs
from opendbc.car.can_definitions import CanData
from opendbc.car.car_helpers import get_car
from opendbc.car.ford.fingerprints import FW_VERSIONS
from opendbc.car.ford.values import CAR, DBC, FordSafetyFlags
from opendbc.sunnypilot.car.platform_list import CAR_LIST_JSON_OUT


class TestRaptorProfile(unittest.TestCase):
  @patch.dict("os.environ", {"SKIP_FW_QUERY": "1"})
  def _select(self, name, settings):
    with open(CAR_LIST_JSON_OUT) as catalog:
      platform = json.load(catalog)[name]["platform"]
    frames = [[CanData(0x5A, bytes(8), 0), CanData(0x3D6, bytes(8), 2), CanData(0x186, bytes(8), 2)]]
    return get_car(lambda wait_for_one=False: frames, lambda messages: None, lambda enabled: None,
                   False, False, fixed_fingerprint=platform, init_params_list_sp=[settings])

  def test_manual_raptor_uses_f150_defaults_with_its_own_geometry(self):
    ci = self._select("Ford F-150 Raptor 2023", {})
    base = self._select("Ford F-150 2021-23", {})
    self.assertEqual(ci.CP.carFingerprint, CAR.FORD_F_150_RAPTOR_MK3)
    self.assertEqual(ci.CP.fingerprintSource, structs.CarParams.FingerprintSource.fixed)
    self.assertNotIn(ci.CP.carFingerprint, FW_VERSIONS)
    self.assertAlmostEqual(ci.CP.wheelbase, 3.69316, delta=1e-6)
    self.assertAlmostEqual(ci.CP.steerRatio, 17.2, delta=1e-6)
    self.assertAlmostEqual(base.CP.wheelbase, 3.69, delta=1e-6)
    self.assertEqual(base.CP.steerRatio, 17.0)
    self.assertEqual(DBC[ci.CP.carFingerprint], DBC[base.CP.carFingerprint])
    self.assertEqual(ci.CP.maxLateralAccel, base.CP.maxLateralAccel)
    self.assertEqual(ci.CP.safetyConfigs[-1].safetyParam, FordSafetyFlags.CANFD)
    self.assertFalse(ci.CP.dashcamOnly)
    self.assertEqual(ci.CP_SP.safetyParam, FordSafetyFlagsSP.BP_LATERAL)
    tuning = structs.CarControlSP.Param(key="FordHighSpeedDampening_ang", value=b"0.87")
    ci.CC.bp.update(structs.CarControlSP(params=[tuning]))
    classic = ci.CC.bp.classic
    self.assertFalse(classic.inputs.bp_pinion_curvature_enabled)
    self.assertAlmostEqual(classic.angle.user_dampening_factor, 0.87)
    self.assertEqual((classic.angle.path_angle_gain_lowC_highV, classic.angle.path_angle_gain_highC_highV), ANGLE_GAIN_CANFD_BOF)

  def test_optional_pinion_uses_raptor_geometry(self):
    ci = self._select("Ford F-150 Raptor 2023", {"FordPrefSteerAngleCurvature": "1"})
    index = FORD_PINION_GEOMETRY_INDEX[CAR.FORD_F_150_RAPTOR_MK3]
    self.assertNotEqual(index, FORD_PINION_GEOMETRY_INDEX[CAR.FORD_F_150_MK14])
    self.assertEqual(ci.CP_SP.safetyParam, FordSafetyFlagsSP.BP_LATERAL | FordSafetyFlagsSP.STEER_ANGLE_CURVATURE |
                     (index << FORD_PINION_GEOMETRY_SHIFT))
    ci.CC.bp.update(structs.CarControlSP())
    inputs = ci.CC.bp.classic.inputs
    self.assertTrue(inputs.bp_pinion_curvature_enabled)
    self.assertEqual(inputs.VM.l, ci.CP.wheelbase)
    self.assertEqual(inputs.VM.sR, ci.CP.steerRatio)
