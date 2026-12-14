#!/usr/bin/env python3
"""WeekLoad: weekly meeting load per person from an .ics calendar export.

Reads an .ics file and a date range, expands timed occurrences, and
totals meeting hours per person per ISO week, flagging any person-week
over a stated threshold. Pure local, standard library only. Pairs with
MeetCost (batch32/meet-cost): MeetCost prices the meetings in a
calendar, WeekLoad counts their hours instead of their money. The
.ics parsing and RRULE expansion code below is copied from
gap_finder.py (batch29/gap-finder), so WeekLoad expands exactly what
GapFinder and MeetCost expand.

Usage:
    python3 week_load.py <calendar.ics> --from YYYY-MM-DD
        --to YYYY-MM-DD [--tz ZONE] [--max-hours HOURS] [--out PATH]
"""

import argparse
import os
import re
import sys
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

VERSION = "0.1.0"

DATETIME_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})?$")
DATE_VALUE_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
DURATION_RE = re.compile(
    r"^([+-])?P(?:(\d+)W)?(?:(\d+)D)?"
    r"(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")
DATE_ARG_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

WEEKDAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
RRULE_ALLOWED_KEYS = {"FREQ", "INTERVAL", "COUNT", "UNTIL", "BYDAY"}
MAX_OCCURRENCES = 200000

CENT = Decimal("0.01")

TIME_RULE = (
    "Timezone rule: floating times (no Z suffix, no TZID parameter) are "
    "wall-clock local time, taken as written in the --tz zone. Z-suffixed "
    "times are UTC and are converted into the --tz zone for display and "
    "comparison. Times with a TZID parameter are in that zone and are "
    "converted into the --tz zone. All-day DATE values block the whole "
    "day or days they span, and the DTEND date is exclusive.")
UNFOLD_RULE = (
    "Parsing: line unfolding follows RFC 5545 (a line starting with a "
    "space or tab continues the previous line), the same rule ICSMend uses.")
RRULE_RULE = (
    "RRULE rule: expanded: FREQ=DAILY and FREQ=WEEKLY, with INTERVAL, "
    "COUNT, UNTIL, and BYDAY (for WEEKLY). Occurrences are generated only "
    "inside the asked range (plus enough margin to catch events that "
    "start before the range but overlap it). Anything else "
    "(FREQ=MONTHLY/YEARLY/HOURLY, BYMONTHDAY, BYSETPOS, complex "
    "combinations, unparseable RRULE) is NOT expanded: the event is "
    "listed in a NOT EXPANDED section with its summary and its RRULE "
    "text, and contributes NO hours. Never silently treat a "
    "recurring event as a single occurrence.")
LIMIT_LINE = (
    "Load is the invite list in the file, not who actually showed up.")


class CleanError(Exception):
    """User-facing error, reported without a traceback."""


# ---------------------------------------------------------------- parsing
# The unfolding and property parsing below follow ICSMend (ics_mend.py).

def unfold(text):
    """Split decoded text into unfolded logical lines (RFC 5545)."""
    lines = []
    for phys in text.splitlines():
        if phys[:1] in (" ", "\t") and lines:
            lines[-1] += phys[1:]  # drop the single leading space/tab
        else:
            lines.append(phys)
    return lines

def parse_property(text):
    """Return (name, params dict, value) for one unfolded property line."""
    if ":" in text:
        head, value = text.split(":", 1)
    else:
        head, value = text, ""
    parts = head.split(";")
    name = parts[0].strip().upper()
    params = {}
    for part in parts[1:]:
        if "=" in part:
            key, val = part.split("=", 1)
            params[key.strip().upper()] = val.strip()
    return name, params, value

class Event:
    def __init__(self, props):
        self.props = props  # list of (name, params, value)

    def _prop(self, name):
        for prop in self.props:
            if prop[0] == name:
                return prop
        return None

    def _all(self, name):
        return [p for p in self.props if p[0] == name]

    def get(self, name):
        prop = self._prop(name)
        return prop[2] if prop else None

    @property
    def summary(self):
        val = self.get("SUMMARY")
        return val.strip() if val is not None else None

    def label(self):
        dt = self._prop("DTSTART")
        return '"%s" starting %s' % (
            self.summary or "(no summary)",
            dt[2].strip() if dt else "(no DTSTART)")

def find_events(lines):
    """Locate VEVENT blocks and parse their top-level properties."""
    events = []
    i = 0
    n = len(lines)
    while i < n:
        if lines[i].strip().upper() == "BEGIN:VEVENT":
            depth = 1
            j = i + 1
            while j < n and depth > 0:
                t = lines[j].strip().upper()
                if t == "BEGIN:VEVENT":
                    depth += 1
                elif t == "END:VEVENT":
                    depth -= 1
                j += 1
            end_idx = j - 1
            props = []
            sub_depth = 0
            for k in range(i + 1, end_idx):
                t = lines[k].strip()
                upper = t.upper()
                if upper.startswith("BEGIN:"):
                    sub_depth += 1
                    continue
                if upper.startswith("END:"):
                    sub_depth -= 1
                    continue
                if sub_depth == 0 and (":" in t or ";" in t):
                    props.append(parse_property(t))
            events.append(Event(props))
            i = j
        else:
            i += 1
    return events


# ------------------------------------------------------------ time values

def is_date_value(value, params):
    if params.get("VALUE", "").upper() == "DATE":
        return True
    return bool(value and DATE_VALUE_RE.match(value.strip()))

def parse_date_value(value):
    m = DATE_VALUE_RE.match(value.strip())
    if not m:
        raise CleanError("unparseable date value: %s" % value)
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        raise CleanError("unparseable date value: %s" % value)

def load_zone(name):
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        raise CleanError("unknown timezone: %s" % name)

def parse_datetime_value(value, params, display_tz):
    """Parse a date-time value into an aware datetime in display_tz.

    Floating (no Z, no TZID): wall-clock time taken as written, placed in
    the display zone. Z-suffixed: UTC, converted. TZID: that zone,
    converted. Same forms ICSMend recognises.
    """
    v = value.strip()
    is_utc = v.endswith("Z")
    if is_utc:
        v = v[:-1]
    m = DATETIME_RE.match(v)
    if not m:
        raise CleanError("unparseable date-time value: %s" % value)
    try:
        naive = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)),
                         int(m.group(4)), int(m.group(5)),
                         int(m.group(6) or 0))
    except ValueError:
        raise CleanError("unparseable date-time value: %s" % value)
    tzid = params.get("TZID")
    if tzid:
        zone = load_zone(tzid.strip().strip('"'))
        return naive.replace(tzinfo=zone).astimezone(display_tz)
    if is_utc:
        return naive.replace(tzinfo=timezone.utc).astimezone(display_tz)
    return naive.replace(tzinfo=display_tz)

def parse_duration(value):
    """Parse an ISO 8601 DURATION value into a timedelta, or None."""
    m = DURATION_RE.match(value.strip())
    if not m:
        return None
    sign, weeks, days, hours, minutes, seconds = m.groups()
    if weeks is None and days is None and hours is None \
            and minutes is None and seconds is None:
        return None
    delta = timedelta(weeks=int(weeks or 0), days=int(days or 0),
                      hours=int(hours or 0), minutes=int(minutes or 0),
                      seconds=int(seconds or 0))
    return -delta if sign == "-" else delta

def parse_value_list(prop, display_tz):
    """Parse a comma-separated RDATE/EXDATE property.

    Returns (dates, datetimes): DATE values as date objects, date-time
    values as aware datetimes in display_tz. PERIOD values are skipped.
    """
    _name, params, value = prop
    dates = []
    datetimes = []
    for item in value.split(","):
        item = item.strip()
        if not item or "/" in item:
            continue
        if is_date_value(item, params):
            try:
                dates.append(parse_date_value(item))
            except CleanError:
                continue
        else:
            try:
                datetimes.append(
                    parse_datetime_value(item, params, display_tz))
            except CleanError:
                continue
    return dates, datetimes


# ------------------------------------------------------------------ RRULE

def parse_rrule(text):
    """Parse an RRULE value.

    Returns a dict for a supported rule, or None if the rule is outside
    the supported set (caller lists the event as NOT EXPANDED).
    Supported: FREQ=DAILY or FREQ=WEEKLY, with INTERVAL, COUNT, UNTIL,
    and BYDAY (WEEKLY only, plain weekday codes only).
    """
    parts = {}
    for chunk in text.strip().split(";"):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "=" not in chunk:
            return None
        key, val = chunk.split("=", 1)
        key = key.strip().upper()
        val = val.strip()
        if key in parts:
            return None
        parts[key] = val
    if not set(parts) <= RRULE_ALLOWED_KEYS:
        return None
    freq = parts.get("FREQ", "").upper()
    if freq not in ("DAILY", "WEEKLY"):
        return None
    rule = {"freq": freq, "interval": 1, "count": None, "until_raw": None,
            "byday": None}
    if "INTERVAL" in parts:
        try:
            rule["interval"] = int(parts["INTERVAL"])
        except ValueError:
            return None
        if rule["interval"] < 1:
            return None
    if "COUNT" in parts:
        try:
            rule["count"] = int(parts["COUNT"])
        except ValueError:
            return None
        if rule["count"] < 1:
            return None
    if "UNTIL" in parts:
        rule["until_raw"] = parts["UNTIL"]
    if "BYDAY" in parts:
        if freq != "WEEKLY":
            return None
        days = []
        for token in parts["BYDAY"].split(","):
            token = token.strip().upper()
            if token not in WEEKDAYS:
                return None  # numeric prefixes (2MO, -1FR) unsupported
            days.append(WEEKDAYS[token])
        if not days:
            return None
        rule["byday"] = sorted(set(days))
    return rule

def parse_until(raw, display_tz):
    """Return ('date', date) or ('datetime', aware datetime) for UNTIL."""
    v = raw.strip()
    if DATE_VALUE_RE.match(v):
        return ("date", parse_date_value(v))
    return ("datetime", parse_datetime_value(v, {}, display_tz))

def expand_timed(rule, start_dt, duration, range_start, range_end):
    """Occurrence start datetimes (aware, display zone) for a timed event.

    Recurrence is stepped in wall-clock time in the display zone, so a
    weekly 11:00 meeting stays at 11:00 local across DST changes.
    Occurrences are returned when they overlap [range_start, range_end).
    COUNT and UNTIL are honoured from the first occurrence onward.
    """
    if rule is None:
        if start_dt < range_end and start_dt + duration > range_start:
            return [start_dt]
        return []
    until = None
    if rule["until_raw"] is not None:
        try:
            until = parse_until(rule["until_raw"], start_dt.tzinfo)
        except CleanError:
            return None  # unparseable UNTIL: treat rule as unsupported
    wall = start_dt.replace(tzinfo=None)
    zone = start_dt.tzinfo
    out = []
    made = 0

    def accept(occ_wall):
        """Count one occurrence; return its aware start if in range."""
        nonlocal made
        made += 1
        occ = occ_wall.replace(tzinfo=zone)
        if occ < range_end and occ + duration > range_start:
            out.append(occ)
        return occ

    def past_until(occ_wall):
        if until is None:
            return False
        kind, val = until
        if kind == "date":
            return occ_wall.date() > val
        return occ_wall.replace(tzinfo=zone) > val

    if rule["freq"] == "DAILY" or rule["byday"] is None:
        step = timedelta(days=rule["interval"]) if rule["freq"] == "DAILY" \
            else timedelta(weeks=rule["interval"])
        cur = wall
        while made < MAX_OCCURRENCES:
            if rule["count"] is not None and made >= rule["count"]:
                break
            if past_until(cur):
                break
            accept(cur)
            if cur.replace(tzinfo=zone) >= range_end:
                break  # later occurrences only get later
            cur += step
        return out

    # WEEKLY with BYDAY: weeks start on Monday (RFC 5545 default WKST).
    monday = wall.date() - timedelta(days=wall.weekday())
    week_step = timedelta(weeks=rule["interval"])
    cur_monday = monday
    while made < MAX_OCCURRENCES:
        if rule["count"] is not None and made >= rule["count"]:
            break
        stop = False
        for weekday in rule["byday"]:
            occ_date = cur_monday + timedelta(days=weekday)
            occ_wall = datetime.combine(occ_date, wall.time())
            if occ_wall < wall:
                continue  # before DTSTART in the first week: not an occurrence
            if rule["count"] is not None and made >= rule["count"]:
                stop = True
                break
            if past_until(occ_wall):
                stop = True
                break
            accept(occ_wall)
        if stop:
            break
        if datetime.combine(cur_monday, time.min).replace(tzinfo=zone) \
                >= range_end and made > 0:
            break
        cur_monday += week_step
    return out

def expand_allday(rule, start_date, span_days, range_from, range_to):
    """Occurrence start dates for an all-day event, overlapping the range."""
    if rule is None:
        if start_date <= range_to and \
                start_date + timedelta(days=span_days) > range_from:
            return [start_date]
        return []
    until = None
    if rule["until_raw"] is not None:
        try:
            kind, val = parse_until(rule["until_raw"], timezone.utc)
            until = val if kind == "date" else val.date()
        except CleanError:
            return None
    out = []
    made = 0

    def accept(occ_date):
        nonlocal made
        made += 1
        if occ_date <= range_to and \
                occ_date + timedelta(days=span_days) > range_from:
            out.append(occ_date)

    if rule["freq"] == "DAILY" or rule["byday"] is None:
        step = timedelta(days=rule["interval"]) if rule["freq"] == "DAILY" \
            else timedelta(weeks=rule["interval"])
        cur = start_date
        while made < MAX_OCCURRENCES:
            if rule["count"] is not None and made >= rule["count"]:
                break
            if until is not None and cur > until:
                break
            accept(cur)
            if cur > range_to:
                break
            cur += step
        return out

    monday = start_date - timedelta(days=start_date.weekday())
    week_step = timedelta(weeks=rule["interval"])
    cur_monday = monday
    while made < MAX_OCCURRENCES:
        if rule["count"] is not None and made >= rule["count"]:
            break
        stop = False
        for weekday in rule["byday"]:
            occ = cur_monday + timedelta(days=weekday)
            if occ < start_date:
                continue
            if rule["count"] is not None and made >= rule["count"]:
                stop = True
                break
            if until is not None and occ > until:
                stop = True
                break
            accept(occ)
        if stop or cur_monday > range_to:
            break
        cur_monday += week_step
    return out


# --------------------------------------------------------------- attendees

def parse_person(prop):
    """Return {email, name, key} for one ATTENDEE or ORGANIZER property.

    The display name is the CN parameter when present, else the local
    part of the email address (the text before the @). The dedupe key
    is the email, case-insensitive, falling back to the name when
    there is no email.
    """
    _name, params, value = prop
    email = value.strip()
    if email.lower().startswith("mailto:"):
        email = email[len("mailto:"):].strip()
    cn = params.get("CN", "").strip().strip('"')
    if cn:
        name = cn
    elif email:
        name = email.split("@", 1)[0] if "@" in email else email
    else:
        name = "(no name or email)"
    return {"email": email, "name": name,
            "key": email.lower() if email else name.lower()}


def event_people(ev):
    """The event's people: ATTENDEE properties plus the ORGANIZER if
    present and not already listed as an attendee (dedupe by email,
    case-insensitive; falls back to the name when there is no email).
    An event with no attendees and no organizer counts for nobody."""
    people = []
    seen = set()
    for prop in ev._all("ATTENDEE"):
        person = parse_person(prop)
        if person["key"] not in seen:
            seen.add(person["key"])
            people.append(person)
    organizer = ev._prop("ORGANIZER")
    if organizer is not None:
        person = parse_person(organizer)
        if person["key"] not in seen:
            seen.add(person["key"])
            people.append(person)
    return people


# ------------------------------------------------------------------ hours

def duration_hours(duration):
    """Exact Decimal hours from a timedelta's exact seconds / 3600."""
    seconds = Decimal(duration.days * 86400 + duration.seconds) \
        + Decimal(duration.microseconds) / Decimal(1000000)
    return seconds / Decimal(3600)


def fmt_hours(hours):
    return format(hours.quantize(CENT, rounding=ROUND_HALF_UP), "f")


# ------------------------------------------------------------- occurrences
# Modelled on MeetCost's collect_priced / GapFinder's collect_busy, but
# occurrences are kept separate (start plus duration per occurrence)
# and all-day events are kept as block days instead of busy intervals.

def collect_load(events, display_tz, range_from, range_to):
    """Return (timed, not_expanded, allday).

    timed: list of dicts with the event, its people, its duration, and
    its sorted occurrence start datetimes in range.
    not_expanded: list of (event, rrule_text).
    allday: list of dicts with the event, its people, its span in
    days, and its occurrence start dates in range.
    """
    range_start = datetime.combine(range_from, time.min, tzinfo=display_tz)
    range_end = datetime.combine(range_to + timedelta(days=1), time.min,
                                  tzinfo=display_tz)
    timed = []
    not_expanded = []
    allday = []

    for ev in events:
        dtstart = ev._prop("DTSTART")
        if dtstart is None:
            continue
        _n, s_params, s_value = dtstart
        s_value = s_value.strip()
        rrule_text = ev.get("RRULE")
        rule = None
        if rrule_text is not None:
            rule = parse_rrule(rrule_text)
            if rule is None:
                not_expanded.append((ev, rrule_text.strip()))
                continue

        dtend = ev._prop("DTEND")
        duration_prop = ev.get("DURATION")

        ex_dates, ex_datetimes = [], []
        for prop in ev._all("EXDATE"):
            d, t = parse_value_list(prop, display_tz)
            ex_dates.extend(d)
            ex_datetimes.extend(t)
        rd_dates, rd_datetimes = [], []
        for prop in ev._all("RDATE"):
            d, t = parse_value_list(prop, display_tz)
            rd_dates.extend(d)
            rd_datetimes.extend(t)

        if is_date_value(s_value, s_params):
            # All-day event: block days, never meeting hours.
            try:
                start_d = parse_date_value(s_value)
            except CleanError:
                continue
            if dtend is not None and is_date_value(dtend[2], dtend[1]):
                try:
                    end_d = parse_date_value(dtend[2].strip())
                except CleanError:
                    end_d = start_d
                span = max((end_d - start_d).days, 0)
            elif duration_prop is not None:
                dur = parse_duration(duration_prop)
                span = max(int(dur.total_seconds() // 86400), 0) \
                    if dur is not None else 0
            else:
                # RFC 5545: a DATE DTSTART with no DTEND lasts one day.
                span = 1
            occ_dates = expand_allday(rule, start_d, span,
                                      range_from, range_to)
            if occ_dates is None:
                not_expanded.append((ev, rrule_text.strip()))
                continue
            occ_set = set(occ_dates)
            occ_set -= set(ex_dates)
            occ_set |= set(rd_dates)
            in_range = [occ for occ in sorted(occ_set)
                        if occ <= range_to
                        and occ + timedelta(days=span) > range_from]
            if in_range:
                allday.append({
                    "event": ev,
                    "people": event_people(ev),
                    "span": span,
                    "dates": in_range,
                })
            continue

        # Timed event.
        try:
            start_dt = parse_datetime_value(s_value, s_params, display_tz)
        except CleanError:
            continue
        if dtend is not None:
            try:
                end_dt = parse_datetime_value(dtend[2].strip(), dtend[1],
                                              display_tz)
            except CleanError:
                end_dt = start_dt
            duration = end_dt - start_dt
            if duration < timedelta(0):
                duration = timedelta(0)
        elif duration_prop is not None:
            dur = parse_duration(duration_prop)
            duration = dur if dur is not None and dur > timedelta(0) \
                else timedelta(0)
        else:
            duration = timedelta(0)  # zero duration, never guessed

        occ_starts = expand_timed(rule, start_dt, duration,
                                  range_start, range_end)
        if occ_starts is None:
            not_expanded.append((ev, rrule_text.strip()))
            continue
        occ_set = set(occ_starts)
        occ_set -= set(ex_datetimes)
        occ_set |= {t for t in rd_datetimes
                    if range_start - duration < t < range_end}
        occurrences = sorted(occ_set)
        if not occurrences:
            continue
        timed.append({
            "event": ev,
            "people": event_people(ev),
            "duration": duration,
            "occurrences": occurrences,
        })
    return timed, not_expanded, allday


# ------------------------------------------------------------- aggregation

def aggregate(timed):
    """Return {(iso_year, iso_week): {person_key: slot}}.

    A slot holds the person's name, total Decimal hours, meeting
    count, and per-day Decimal hours for the busiest-day pick. The
    week of an occurrence is the ISO week of its local date in the
    display zone (occurrences are already in that zone).
    """
    weeks = {}
    for item in timed:
        hours = duration_hours(item["duration"])
        for occ in item["occurrences"]:
            day = occ.date()
            iso = day.isocalendar()
            week = weeks.setdefault((iso[0], iso[1]), {})
            for person in item["people"]:
                slot = week.setdefault(person["key"], {
                    "name": person["name"], "hours": Decimal("0"),
                    "count": 0, "days": {}})
                slot["hours"] += hours
                slot["count"] += 1
                slot["days"][day] = slot["days"].get(
                    day, Decimal("0")) + hours
    return weeks


# ----------------------------------------------------------------- report

def allday_line(item):
    ev = item["event"]
    head = ev.label()
    names = ", ".join(p["name"] for p in item["people"])
    if names:
        head += " (%s)" % names
    parts = []
    for occ in item["dates"]:
        if item["span"] > 1:
            end = occ + timedelta(days=item["span"] - 1)
            parts.append("%s to %s (%d block days)"
                         % (occ.isoformat(), end.isoformat(),
                            item["span"]))
        else:
            parts.append("%s (1 block day)" % occ.isoformat())
    return "  - %s: %s" % (head, ", ".join(parts))


def build_report(input_path, range_from, range_to, tz_name, max_hours,
                 weeks, allday, not_expanded):
    out = []
    out.append("WeekLoad report")
    out.append("Input: %s" % input_path)
    out.append("Range: %s to %s (inclusive)" % (range_from.isoformat(),
                                                range_to.isoformat()))
    out.append("Timezone: %s" % tz_name)
    out.append("Overload threshold: over %s hours in one week"
               % fmt_hours(max_hours))
    out.append(LIMIT_LINE)
    out.append(TIME_RULE)
    out.append(UNFOLD_RULE)
    out.append(RRULE_RULE)
    out.append("")

    for wkey in sorted(weeks):
        iso_year, iso_week = wkey
        monday = date.fromisocalendar(iso_year, iso_week, 1)
        sunday = monday + timedelta(days=6)
        out.append("Week %d-W%02d (%s to %s)"
                   % (iso_year, iso_week, monday.isoformat(),
                      sunday.isoformat()))
        rows = sorted(weeks[wkey].values(),
                      key=lambda s: (-s["hours"], s["name"]))
        for slot in rows:
            busiest = min(slot["days"],
                          key=lambda d: (-slot["days"][d], d))
            line = "  - %s: %s hours, %d meeting%s, busiest day %s " \
                   "(%s hours)" % (
                       slot["name"], fmt_hours(slot["hours"]),
                       slot["count"], "" if slot["count"] == 1 else "s",
                       busiest.isoformat(),
                       fmt_hours(slot["days"][busiest]))
            if slot["hours"] > max_hours:
                line += " OVERLOAD"
            out.append(line)
        out.append("")

    out.append("ALL-DAY: %d (block days, no meeting hours)" % len(allday))
    for item in allday:
        out.append(allday_line(item))
    out.append("")

    out.append("NOT EXPANDED: %d (contributes no hours)"
               % len(not_expanded))
    for ev, rrule_text in not_expanded:
        out.append("  - %s RRULE:%s" % (ev.label(), rrule_text))
    return "\n".join(out) + "\n"


# -------------------------------------------------------------------- CLI

def parse_date_arg(text, flag):
    if not DATE_ARG_RE.match(text or ""):
        raise CleanError("%s expects YYYY-MM-DD, got: %s" % (flag, text))
    try:
        return date(int(text[0:4]), int(text[5:7]), int(text[8:10]))
    except ValueError:
        raise CleanError("%s is not a real date: %s" % (flag, text))


class CleanArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise CleanError(message)


def run(argv):
    parser = CleanArgumentParser(
        prog="week_load.py",
        description="Total meeting hours per person per ISO week in "
                    "an .ics calendar export over a date range.")
    parser.add_argument("input", help="path to the .ics calendar export")
    parser.add_argument("--from", dest="from_date", required=True,
                        help="first date, YYYY-MM-DD")
    parser.add_argument("--to", dest="to_date", required=True,
                        help="last date, YYYY-MM-DD, inclusive")
    parser.add_argument("--tz", default="UTC",
                        help="display timezone (default: UTC)")
    parser.add_argument("--max-hours", dest="max_hours", default="20",
                        help="weekly overload threshold in hours; a "
                             "person-week strictly over it is flagged "
                             "OVERLOAD (default: 20)")
    parser.add_argument("--out", default=None,
                        help="also write the report to this path")
    args = parser.parse_args(argv)

    if not os.path.isfile(args.input):
        raise CleanError("input file not found: %s" % args.input)
    display_tz = load_zone(args.tz)
    range_from = parse_date_arg(args.from_date, "--from")
    range_to = parse_date_arg(args.to_date, "--to")
    if range_to < range_from:
        raise CleanError("--to %s is before --from %s"
                         % (range_to.isoformat(), range_from.isoformat()))
    try:
        max_hours = Decimal(args.max_hours)
    except (InvalidOperation, TypeError):
        raise CleanError("--max-hours expects a number of hours, got: %s"
                         % args.max_hours)
    if not max_hours.is_finite() or max_hours < 0:
        raise CleanError("--max-hours must be a non-negative number: %s"
                         % args.max_hours)

    with open(args.input, "rb") as fh:
        raw = fh.read()
    if not raw.strip():
        raise CleanError("input file is empty: %s" % args.input)
    text = raw.decode("utf-8", errors="surrogateescape")
    lines = unfold(text)
    if not any(l.strip().upper() == "BEGIN:VCALENDAR" for l in lines):
        raise CleanError("no VCALENDAR found in: %s" % args.input)
    events = find_events(lines)

    timed, not_expanded, allday = collect_load(
        events, display_tz, range_from, range_to)
    weeks = aggregate(timed)
    report = build_report(args.input, range_from, range_to, args.tz,
                          max_hours, weeks, allday, not_expanded)
    if args.out:
        try:
            with open(args.out, "w", encoding="utf-8") as fh:
                fh.write(report)
        except OSError as exc:
            raise CleanError("cannot write output file %s: %s"
                             % (args.out, exc))
    return report


def main(argv=None):
    try:
        report = run(argv)
    except CleanError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    except OSError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
