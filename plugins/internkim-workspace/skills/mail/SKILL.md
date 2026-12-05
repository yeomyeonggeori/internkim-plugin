---
name: mail
description: "Search the signed-in member’s connected mailbox and read selected messages (메일, 받은편지함)."
---

# Connected mail

Check `mail_connection_status` when the mailbox connection is unknown. Use `mail_mailbox_list` for folder names and `mail_message_search` or `mail_message_list` to locate a message. Use the returned mailbox and UID with `mail_message_read` when its content is needed. If a mailbox has not been connected, explain that mail lookups require the member to connect it in InternKim.
