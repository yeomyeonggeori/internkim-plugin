---
name: scheduled-task
description: Create, update, or cancel scheduled, recurring, and finite repeated reminders, messages, reports, and follow-up tasks when the user asks to schedule, remind, repeat, change, cancel, or stop them.
compatibility: Requires a host that can schedule agent work.
metadata:
  kim.intern.tool-references: "schedule_create schedule_list schedule_update schedule_cancel"
---

# Scheduled Task

A schedule is one piece of work the host carries out at a stated time or cadence: its instruction holds only what to do when it runs, and every when, how often, and until when lives in the schedule's own fields. Read what is scheduled with `schedule_list`. To change a schedule that exists, name it as it is now and update it rather than cancelling and recreating it; to stop it, cancel it. After a write, say what will run, when, and when it stops, and never say a delivery has already happened.

## A regular report into a channel

First settle who can read what the report is made of. A schedule posts only what is readable from here: the company's record, the public web, or a plugin the company installed.

- Readable here: create the schedule. Its instruction names the channel, what each run gathers and what it posts.
- Read by the person's own Claude Code or Codex: that agent posts the digest with `message_send` once the Intern Kim plugin is installed there: https://docs.intern.kim/plugin
- Read by neither: an administrator adds a plugin for that service: https://docs.intern.kim/external-plugins

Say which source falls where before offering anything, and never schedule a report on numbers nothing here can read. None of these uses a webhook address, and Intern Kim issues none. A program that has to post the moment something happens calls `message_send` through the API: https://docs.intern.kim/api/tools
