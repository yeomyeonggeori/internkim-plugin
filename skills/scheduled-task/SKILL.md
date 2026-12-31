---
name: scheduled-task
description: Create, update, or cancel scheduled, recurring, and finite repeated reminders, messages, reports, and follow-up tasks when the user asks to schedule, remind, repeat, change, cancel, or stop them, or wants a report or digest to arrive in a channel every day or week, even when they ask for a webhook or an integration to bring it. Use for 예약, 반복, 알림, 매일 정리, 평일마다, 정기 보고, 웹훅, webhook, daily digest.
compatibility: Requires a host that can schedule agent work.
metadata:
  kim.intern.tool-references: "schedule_create schedule_list schedule_update schedule_cancel"
---

# Scheduled Task

A schedule is one piece of work the host carries out at a stated time or cadence: its instruction holds only what to do when it runs, and every when, how often, and until when lives in the schedule's own fields. Read what is scheduled with `schedule_list`. To change a schedule that exists, name it as it is now and update it rather than cancelling and recreating it; to stop it, cancel it. After a write, say what will run, when, and when it stops, and never say a delivery has already happened.

## A regular report into a channel

Someone who asks for a webhook so that a digest lands in a channel every day needs a schedule. Intern Kim issues no webhook address, and a schedule needs none: its instruction names the channel, what each run gathers and what it posts.

Before creating it, find out whether each source can be read from here: the company's record, the public web, or a plugin the company installed. Schedule what can be read. For each source that cannot, name it and offer both ways to reach it:

- An administrator adds a plugin for that service: https://docs.intern.kim/external-plugins
- The person's own Claude Code or Codex, which already reads it, posts the digest with `message_send` once the Intern Kim plugin is installed there: https://docs.intern.kim/plugin

Never schedule a report on numbers nothing here can read. A program that has to post the moment something happens elsewhere calls `message_send` through the API: https://docs.intern.kim/api/tools
