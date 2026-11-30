"""Exercise the actual blueprint conditions with representative zone states."""

import math
import unittest
from pathlib import Path
from types import SimpleNamespace

import jinja2
import yaml


class BlueprintLoader(yaml.SafeLoader):
    pass


BlueprintLoader.add_constructor("!input", lambda loader, node: loader.construct_scalar(node))


def numeric(value):
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def zone(temperature, preset="temporary", schedule=17, state="heat", context="original"):
    return SimpleNamespace(
        state=state,
        attributes={
            "temperature": temperature,
            "preset_mode": preset,
            "status": {"setpoints": {"this_sp_temp": schedule}},
        },
        context=SimpleNamespace(id=context, user_id=None, parent_id=None),
    )


class GuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "hr92-reset-guard.yaml"
        cls.blueprint = yaml.load(path.read_text(encoding="utf-8"), Loader=BlueprintLoader)
        cls.detect = cls.blueprint["conditions"][0]["value_template"]
        cls.restore = cls.blueprint["actions"][3]["parallel"][1]
        cls.enabled = cls.restore["if"][0]["value_template"]
        cls.recheck = cls.restore["then"][1]["if"][0]["value_template"]
        cls.env = jinja2.Environment(undefined=jinja2.StrictUndefined)
        cls.env.globals.update(is_number=numeric, integration_entities=lambda _: ["climate.zone"])

    def render(self, template, **values):
        return self.env.from_string(template).render(**values).strip() == "True"

    def detects(self, old, new, entity="climate.zone"):
        event = SimpleNamespace(entity_id=entity, old_state=old, new_state=new)
        return self.render(self.detect, trigger=SimpleNamespace(event=SimpleNamespace(data=event)))

    def rechecks(self, current, scheduled=17, context="original"):
        return self.render(
            self.recheck,
            zone_entity="climate.zone",
            states={"climate.zone": current},
            state_attr=lambda _, key: current.attributes.get(key) if current else None,
            event_context=context,
            scheduled=scheduled,
        )

    def test_detects_suspected_reset_but_not_scheduled_or_unrelated_changes(self):
        self.assertTrue(self.detects(zone(17, "none"), zone(20)))
        self.assertFalse(self.detects(zone(17, "none"), zone(20, schedule=20)))
        self.assertFalse(self.detects(zone(20), zone(20)))
        self.assertFalse(self.detects(zone(17), zone(20, preset="permanent")))
        self.assertFalse(self.detects(zone(17), zone(20), entity="climate.other"))
        self.assertFalse(self.detects(zone(17, state="unavailable"), zone(20)))
        self.assertFalse(self.detects(None, zone(20)))

    def test_explicit_user_and_parent_contexts_are_excluded(self):
        for field in ("user_id", "parent_id"):
            new = zone(20)
            setattr(new.context, field, "origin")
            with self.subTest(field=field):
                self.assertFalse(self.detects(zone(17), new))

    def test_missing_schedule_alerts_but_never_enables_restoration(self):
        self.assertTrue(self.detects(zone(17), zone(20, schedule=None)))
        self.assertFalse(self.render(self.enabled, auto_restore=True, scheduled=None))
        self.assertFalse(self.rechecks(zone(20, schedule=None)))

    def test_restoration_is_opt_in_and_requires_an_unchanged_zone(self):
        self.assertFalse(self.render(self.enabled, auto_restore=False, scheduled=17))
        self.assertTrue(self.render(self.enabled, auto_restore=True, scheduled=17))
        self.assertTrue(self.rechecks(zone(20)))
        self.assertFalse(self.rechecks(zone(20, context="new")))
        self.assertFalse(self.rechecks(zone(19)))
        self.assertFalse(self.rechecks(zone(20, preset="none")))
        self.assertFalse(self.rechecks(zone(20, schedule=18)))
        self.assertFalse(self.rechecks(zone(20, state="unavailable")))
        self.assertFalse(self.rechecks(None))

    def test_extra_actions_are_optional_and_run_in_parallel_with_restoration(self):
        extra = self.blueprint["blueprint"]["input"]["extra_actions"]
        self.assertEqual(extra["default"], [])
        self.assertIn("action", extra["selector"])
        self.assertEqual(self.blueprint["actions"][3]["parallel"][0]["sequence"], "extra_actions")
        self.assertEqual(self.restore["then"][0]["delay"]["seconds"], 8)

    def test_notification_message_describes_detection_and_restoration_accurately(self):
        variables = self.blueprint["actions"][1]["variables"]
        title = self.env.from_string(variables["notification_title"]).render(zone_name="Kitchen")
        self.assertEqual(title, "Possible Evohome HR92 reset: Kitchen")
        for auto_restore, scheduled, expected in (
            (False, 17, "Notification only: no heating settings were changed."),
            (True, 17, "checked before attempting to revert to schedule"),
            (True, None, "No restoration will be attempted"),
        ):
            with self.subTest(auto_restore=auto_restore, scheduled=scheduled):
                message = self.env.from_string(variables["notification_message"]).render(
                    zone_name="Kitchen",
                    zone_entity="climate.kitchen",
                    scheduled=scheduled,
                    auto_restore=auto_restore,
                )
                message = " ".join(message.split())
                self.assertIn("Kitchen (climate.kitchen) jumped to a 20.0°C", message)
                self.assertIn(expected, message)
                self.assertIn(
                    "scheduled for 17°C" if scheduled is not None
                    else "scheduled temperature is unavailable",
                    message,
                )
                self.assertIn("intentional physical adjustment", message)


if __name__ == "__main__":
    unittest.main()
