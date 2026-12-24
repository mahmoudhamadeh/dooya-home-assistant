"""ESPHome radio bridge for the DD7006 radio board on J3 (115200 8N1, frames `!<ID><cmd>;` + NUL).

The bridge publishes no blind entities. It keeps the paired-alias list in flash, polls the blinds,
and reports everything through `on_event` (wired to a Home Assistant event in YAML). Home Assistant's
`dooya_local` integration turns those events into one device per blind.

Safety: frames are only built by fixed command builders. The radio wipe (`!000*;`) is never sent.
Delete (`!<ID>$;`) is only sent by `delete_blind()`, which needs the alias typed twice.
"""
import esphome.codegen as cg
import esphome.config_validation as cv
from esphome import automation
from esphome.components import output, uart, text_sensor
from esphome.const import CONF_ID, CONF_TRIGGER_ID, ENTITY_CATEGORY_DIAGNOSTIC

DEPENDENCIES = ["uart"]
AUTO_LOAD = ["text_sensor"]
MULTI_CONF = False

CONF_RADIO_VERSION = "radio_version"
CONF_LAST_FRAME = "last_frame"
CONF_PAIRING_RESULT = "pairing_result"
CONF_POLL_INTERVAL = "poll_interval"
CONF_STANDBY_POLL_INTERVAL = "standby_poll_interval"
CONF_SEED_ALIASES = "seed_aliases"
CONF_ON_EVENT = "on_event"
CONF_DURATION = "duration"
CONF_STATUS_LED = "status_led"

dooya_ns = cg.esphome_ns.namespace("dooya_j3")
DooyaJ3 = dooya_ns.class_("DooyaJ3", cg.Component, uart.UARTDevice)
EventTrigger = dooya_ns.class_(
    "EventTrigger", automation.Trigger.template(cg.std_string, cg.std_string, cg.std_string)
)
StartPairingAction = dooya_ns.class_("StartPairingAction", automation.Action)
StopPairingAction = dooya_ns.class_("StopPairingAction", automation.Action)


def alias_validator(value):
    value = cv.string_strict(value).upper()
    if len(value) != 3 or not value.isalnum() or value == "000":
        raise cv.Invalid("alias must be the 3-character ID the radio board assigned, e.g. PLK")
    return value


CONFIG_SCHEMA = (
    cv.Schema(
        {
            cv.GenerateID(): cv.declare_id(DooyaJ3),
            cv.Optional(CONF_POLL_INTERVAL, default="10min"): cv.positive_time_period_milliseconds,
            cv.Optional(CONF_STANDBY_POLL_INTERVAL, default="60min"): cv.positive_time_period_milliseconds,
            # Used only while the alias list in flash is still empty (first boot / migration).
            cv.Optional(CONF_SEED_ALIASES, default=[]): cv.ensure_list(alias_validator),
            cv.Optional(CONF_RADIO_VERSION): text_sensor.text_sensor_schema(
                entity_category=ENTITY_CATEGORY_DIAGNOSTIC, icon="mdi:radio-tower"
            ),
            cv.Optional(CONF_LAST_FRAME): text_sensor.text_sensor_schema(
                entity_category=ENTITY_CATEGORY_DIAGNOSTIC, icon="mdi:message-text"
            ),
            cv.Optional(CONF_PAIRING_RESULT): text_sensor.text_sensor_schema(
                entity_category=ENTITY_CATEGORY_DIAGNOSTIC, icon="mdi:link-variant"
            ),
            cv.Optional(CONF_STATUS_LED): cv.use_id(output.BinaryOutput),
            cv.Optional(CONF_ON_EVENT): automation.validate_automation(
                {cv.GenerateID(CONF_TRIGGER_ID): cv.declare_id(EventTrigger)}
            ),
        }
    )
    .extend(cv.COMPONENT_SCHEMA)
    .extend(uart.UART_DEVICE_SCHEMA)
)

FINAL_VALIDATE_SCHEMA = uart.final_validate_device_schema(
    "dooya_j3", baud_rate=115200, require_tx=True, require_rx=True
)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    await uart.register_uart_device(var, config)
    cg.add(var.set_poll_interval(config[CONF_POLL_INTERVAL]))
    cg.add(var.set_standby_poll_interval(config[CONF_STANDBY_POLL_INTERVAL]))
    for alias in config[CONF_SEED_ALIASES]:
        cg.add(var.add_seed_alias(alias))
    for key, setter in (
        (CONF_RADIO_VERSION, "set_version_sensor"),
        (CONF_LAST_FRAME, "set_last_frame_sensor"),
        (CONF_PAIRING_RESULT, "set_pairing_sensor"),
    ):
        if key in config:
            sens = await text_sensor.new_text_sensor(config[key])
            cg.add(getattr(var, setter)(sens))
    if CONF_STATUS_LED in config:
        led = await cg.get_variable(config[CONF_STATUS_LED])
        cg.add(var.set_status_led(led))
    for conf in config.get(CONF_ON_EVENT, []):
        trigger = cg.new_Pvariable(conf[CONF_TRIGGER_ID], var)
        await automation.build_automation(
            trigger, [(cg.std_string, "type"), (cg.std_string, "alias"), (cg.std_string, "data")], conf
        )


@automation.register_action(
    "dooya_j3.start_pairing",
    StartPairingAction,
    cv.Schema(
        {
            cv.GenerateID(): cv.use_id(DooyaJ3),
            cv.Optional(CONF_DURATION, default="60s"): cv.positive_time_period_milliseconds,
        }
    ),
)
async def start_pairing_to_code(config, action_id, template_arg, args):
    paren = await cg.get_variable(config[CONF_ID])
    var = cg.new_Pvariable(action_id, template_arg, paren)
    cg.add(var.set_duration(config[CONF_DURATION]))
    return var


@automation.register_action(
    "dooya_j3.stop_pairing",
    StopPairingAction,
    cv.Schema({cv.GenerateID(): cv.use_id(DooyaJ3)}),
)
async def stop_pairing_to_code(config, action_id, template_arg, args):
    paren = await cg.get_variable(config[CONF_ID])
    return cg.new_Pvariable(action_id, template_arg, paren)
