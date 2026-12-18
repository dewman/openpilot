"""Selfdrived side of the model-switch interlock, shared by stock and MADS."""
from opendbc.car.structs import car
from openpilot.cereal import log
from openpilot.bluepilot.models.switch import TRANSACTION, REENGAGE

Button = car.CarState.ButtonEvent.Type
ENGAGE_BUTTONS = (Button.accelCruise, Button.resumeCruise, Button.decelCruise, Button.setCruise, Button.lkas)


class ModelSwitchEngagementBP:
  def __init__(self, params):
    self.params = params
    self.token = ""
    self.car_state_mono_time = 0
    self.cruise_disengaged = False
    self.refresh()
    self.wait_for_button = self.snapshot[1]
    self.consumed = False
    self.held = set()
    self.released_after_unlock = False

  def refresh(self):
    transaction = self.params.get(TRANSACTION)
    self.snapshot = (transaction['id'] if transaction else "", self.params.get_bool(REENGAGE))

  @property
  def blocked(self):
    return bool(self.token) or self.wait_for_button

  def observe_car_state(self, message):
    """Relay only a valid received sample, never selfdrived's timeout fallback."""
    self.car_state_mono_time = 0
    self.cruise_disengaged = False
    if message is not None and message.valid and message.carState.canValid and not message.carState.canTimeout:
      self.car_state_mono_time = message.logMonoTime
      self.cruise_disengaged = not message.carState.cruiseState.enabled

  def populate_state(self, state):
    """Publish source freshness separately from the interlock acknowledgment."""
    state.bpModelSwitchToken = self.token
    state.bpModelSwitchCruiseDisengaged = self.cruise_disengaged
    state.bpModelSwitchCarStateMonoTime = self.car_state_mono_time

  def update(self, CS, events):
    """Run before either engagement state machine, including initialization."""
    self.token, latched = self.snapshot
    if not latched or self.token:
      self.consumed = False
    if not (self.token or self.wait_for_button or (latched and not self.consumed)):
      return
    # A short cancelled transaction may finish before this process observes it.
    # The durable re-engagement latch must still be honored on the next sample.
    if not self.wait_for_button and latched and not self.consumed:
      self.wait_for_button = True
      self.released_after_unlock = False
    for button in CS.buttonEvents:
      if button.type in ENGAGE_BUTTONS:
        if button.pressed:
          self.held.add(button.type)
        else:
          self.held.discard(button.type)

    if self.token:
      self.wait_for_button = True
      self.released_after_unlock = False
      events.add(log.OnroadEvent.EventName.bpModelSwitch)
    elif self.wait_for_button:
      if self.released_after_unlock and any(b.pressed and b.type in ENGAGE_BUTTONS for b in CS.buttonEvents):
        self.wait_for_button = False
        self.consumed = True
        self.params.put_bool(REENGAGE, False)
      else:
        events.add(log.OnroadEvent.EventName.bpModelSwitchReady)
      if not self.held:
        self.released_after_unlock = True
