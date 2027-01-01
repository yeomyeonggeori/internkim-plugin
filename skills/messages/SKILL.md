---
name: messages
description: Read, search, post, update, react to, and delete messages, inspect the conversation a request arrived on, and manage channels and direct conversations. Use for chat, 채팅, 메시지, 채널, 리액션, channel, thread, or team requests, and for leaving, editing, or removing a visible note in the current conversation (대화/스레드에 메모·노트 남기기, posted with message_send).
compatibility: "Requires InternKim's tool server."
metadata:
  kim.intern.tool-references: "message_context message_search message_send message_update message_delete message_reaction_add message_reaction_delete conversation_hide conversation_reveal conversation_mute conversation_unmute channel_list channel_add channel_join channel_leave channel_delete channel_archive channel_restore channel_member_add channel_member_delete channel_owner_add channel_owner_update"
---

# Messages

Call the typed message operations directly; descriptors define exact fields and results. Use the returned IDs as the only basis for later reads, edits, or deletes. A company runs one messenger and the host is configured with its name, so no operation takes a platform.

## Read and search

- Use `message_context` when the request arrived on a conversation and the channel, thread, or requester is needed. Use `message_search` for channel, person, text, and date clues, then use the observed message IDs for follow-up actions.
- A direct conversation is read with `scope` `directMessage`, naming the other person in `personHint` or leaving it out for the requester's own conversation with the agent. It has no channel name and `channel_list` does not list it, so do not look for its ID first.
- Distinguish no result, an ambiguous match, and a provider error. Never infer a message ID or claim unseen content.

## Write

- Use `message_send` for a new message and `message_update` only with an observed message ID. Do not duplicate a successful post.
- Use `message_reaction_add` and `message_reaction_delete` with an observed message ID to react as the requester.
- Use `message_delete` only when the user explicitly requests deletion. Inside InternKim the runtime asks for approval before it runs. From a coding agent it deletes at once, so have the user's word on exactly the messages you name.
- From a coding agent, a missing `message_delete` means the user let this app read and write only. Ask them to choose read, write and delete for it under connected apps in their intern.kim settings, and say what you will delete then.
- Addressing a person rather than a conversation is the direct-message workflow.
- When the request arrived on no conversation, as it does from a coding agent, a `message_send` with `targetType` `directMessage` and no `personHint` is the requester writing to the company's agent, which is how work is handed to it. The agent answers in a thread under that message: read it with `message_search`, `scope` `directMessage` and `authoredBy` `assistant`, and allow it time before reading.
- A file already in the company goes in `attachments` by its workspace path. From a coding agent, a file on this computer is uploaded first: call `file_upload` with the file names, PUT each file's bytes to its `uploadURL` with the `headers` answered and the file's own Content-Type (`curl --fail --globoff --upload-file`), then name each answered `attachment` in `attachments`. One upload serves several sends for a day. `attachments` never takes a path on this computer.
- When the agent is to use a file in an app or a web page on this computer, and the Intern Kim app is open here under the requester's account, put the full path in the message text instead: the agent opens it here itself.
- To go on with that work, or to answer a question the agent asked, send with `replyToMessageID` set to a message in its thread. Without it the agent takes the message for a new request, so a bare "yes" approves nothing. Answer a question only with what the user decided; approving a deletion needs the same connected app setting as deleting.

## Channels and direct conversations

- Channel tools act as the requester, with the permissions their messenger screen has: `channel_list`, `channel_add`, `channel_join`, `channel_leave`, `channel_delete`, `channel_archive`, `channel_restore`, `channel_member_add`, `channel_member_delete`, `channel_owner_add`, `channel_owner_update`. Name a channel by its exact ID or current name; when the tool asks which channel or person was meant, ask the user rather than guessing.
- `channel_archive` puts a channel away with its messages and `channel_restore` brings it back; `channel_delete` erases it for good. Asked to archive, close or put away a channel, archive it. Delete only when deletion is what was asked.
- A refusal because the requester is not an owner is the answer, not an error to work around.
- `conversation_hide` and `conversation_reveal` change only the requester's own list of direct conversations.
- A channel has no webhook address and no screen that issues one; say so when one is asked for. An outside program posts into a channel as a person: their own Claude Code or Codex calls `message_send` once the Intern Kim plugin is installed there (https://docs.intern.kim/plugin), and any other program calls `message_send` through the API with that person's token (https://docs.intern.kim/api/tools).
- Notifications for one conversation are `conversation_mute` and `conversation_unmute`; whole categories of notice are the settings skill's.

## Reporting

Report successful posts, edits, and deletes only after the operation succeeds. For history, summarize observed messages with channel and timestamp context, and keep pagination or approval failures visible.
