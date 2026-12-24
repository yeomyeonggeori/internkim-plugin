---
name: meeting
description: Book a meeting with a Google Meet video link on the requester's own Google Calendar and share the link, and find, move, change, cancel or answer an event already on it. Use when someone asks for a meeting, call or interview with a video link, a Google Meet link, 화상회의, 화상 미팅, 미트 링크, 구글 미트, asks to put something on their Google Calendar or find a time everyone is free there, or wants an event made there moved, changed, deleted, accepted or declined.
compatibility: Requires InternKim's tool server with the google-workspace plugin installed and its Calendar tools accepted.
metadata:
  kim.intern.tool-references: "googlecalendar__create_event googlecalendar__list_events googlecalendar__suggest_time googlecalendar__search_events googlecalendar__list_calendars googlecalendar__update_event googlecalendar__delete_event googlecalendar__respond_to_event connection_request person_list"
---

# Meeting with a Google Meet Link

The event goes on the requester's own Google Calendar, signed in as them. Attendees get Google's own invitation and connect nothing. Use this skill when the request needs Google: a Meet link, or the requester's Google Calendar by name. An event with no video link stays on the company calendar, the calendar skill's, unless the requester keeps their schedule in Google.

## Steps

1. Settle the date, start and length, resolving relative dates from the runtime's temporal context. When the requester named attendees but no time, call `googlecalendar__suggest_time` with their addresses and a window, offer the first few slots, and let the requester choose. When they want only a link, with no time and nobody to invite, the meeting starts now and lasts an hour. Pass local times with no offset, and set `timeZone` only when the requester named one.
2. Find each attendee's address: a colleague's from `person_list`, anyone else's from the requester. Never guess an address.
3. Call `googlecalendar__create_event` with `summary`, `startTime`, `endTime`, `attendees` as `[{"email": "..."}]` and `addGoogleMeetUrl: true`. Leave `calendarId` unset, so the event lands on the requester's primary calendar. The call asks the requester first, because Google emails every attendee an invitation; the question names who will be invited.
4. Share the Meet link from the result's `conferenceData.videoEntryPoint.uri`, with the time and the attendees. Add the event's `htmlLink` when the requester may want to open it.

`googlecalendar__list_events` reads the requester's calendar, for "what do I have tomorrow" or to check a slot before booking. For a calendar other than their primary one, take its `calendarId` from `googlecalendar__list_calendars` and pass it on every call about that calendar.

## An event already on the calendar

An event made here exists only in Google Calendar. The company calendar's `event_update` and `event_delete` do not reach it, and the tools below do not reach the company calendar.

1. Find it and take its `id`: `googlecalendar__list_events` when the requester gave a time or a title, `googlecalendar__search_events` when they remember only what it was about. When several match, ask which one. An occurrence of a repeating event carries `recurringEventId`; ask whether they mean that one, by its own `id`, or the whole series, by that one.
2. Act on it with the `id` as `eventId`:
   - Move or change it with `googlecalendar__update_event`, passing only what changes. The Meet link stays the same.
   - Cancel it with `googlecalendar__delete_event`.
   - Answer an invitation with `googlecalendar__respond_to_event`.
3. Say what changed, with the event's title and time, and that Google tells the guests when there are any.

## When a call is refused

- `not_connected`: the requester has not connected their Google account yet. Call `connection_request` with the `server` the refusal names as `serverHint`. When it ends `done`, make the refused call again unchanged. When it ends `abandoned` or `expired`, say nothing was booked and offer to try again.
- Connecting is refused because the company has no OAuth client: an administrator sets Google Workspace up once, and the google-workspace setup skill walks them through it. Say so to the requester.
- Any other refusal or error from Google: tell the requester what Google said. Do not book the meeting some other way without asking.
