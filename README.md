# Evohome HR92 reset guard

A Home Assistant automation blueprint that watches Evohome zones for a possible
HR92 reset to a 20°C temporary override. It can notify you or optionally try to
clear the override and return the zone to its schedule.

The blueprint has not yet been tested end to end with an Evohome controller.
Start with notification-only mode and verify its behavior before enabling
automatic restoration.

This is independent of Evohome Plus and its dashboard cards. It uses the
standard [Evohome integration](https://www.home-assistant.io/integrations/evohome/).

## Important limitations

**A deliberate physical adjustment to 20°C can look exactly like a reset.**
The blueprint cannot reliably distinguish the two. Notification-only is the
default; only enable automatic restoration if you accept that an intentional
override could be cleared.

The blueprint monitors all climate zones exposed by the standard Evohome
integration. It detects a transition from a known target temperature to a
20°C temporary override, excluding changes with a Home Assistant user or
parent context. Those context checks are not proof of where a change came
from. It ignores startup transitions from unknown or unavailable states and
does not alert when the reported scheduled temperature is 20°C.

When automatic restoration is enabled, it waits eight seconds and checks the
zone again. It will not restore if the scheduled temperature is missing or
has changed, or if the entity state or context has changed. This conservative
check can skip a genuine reset. A restoration is reported as verified only
when Home Assistant subsequently reports the zone is following its schedule.
A timeout or action error requires checking the logs and controller. Cloud
polling means detection and verification can be delayed.

## Requirements

- Home Assistant 2024.10 or later with the standard Evohome integration and
  its zones configured.
- The integration must expose each zone's `status.setpoints` and preset mode.
- Persistent notifications must be available.

## Install

Import the blueprint from:

`https://github.com/benwillcox/evohome-hr92-reset-guard/blob/main/hr92-reset-guard.yaml`

In Home Assistant, go to **Settings > Automations & scenes > Blueprints**,
select **Import blueprint**, and paste the URL. Create an automation from the
blueprint. It starts in notification-only mode; the automatic restore option
must be enabled explicitly.

Blueprints are imported directly, not installed through Marketplace or HACS.
To update an imported blueprint, use **Re-import blueprint** from its menu.

## How restoration works

The blueprint uses `climate.set_preset_mode` with `none` on the affected zone.
For the standard Evohome integration this requests FollowSchedule; it does not
change the controller's system mode. The automation does not repeatedly send
reset commands. A successful action call alone is not treated as confirmation.

If a zone is unavailable, its current schedule is unknown, or its state
changes during the delay, no automatic restoration is attempted. Review the
controller and Home Assistant logs before intervening.

Because zones are discovered dynamically, the trigger observes Home Assistant
state-change events and filters them to Evohome zones. On a busy installation,
unrelated events can fill the automation trace history.

