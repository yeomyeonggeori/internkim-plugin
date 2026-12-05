# InternKim Workspace

Use your InternKim company workspace from Claude. Ask for this week's work board, find a customer record, look up a meeting, or draft and send a message to a colleague. The workspace skills also cover attendance, company data, people, email, settings, scheduled tasks, and web search.

Sign in through the InternKim connector with an account that belongs to a company. InternKim applies the signed-in member's permissions to each operation. Email actions also require a connected mailbox. Requests that update records, send messages or email, or change settings can affect other people in the workspace.

## Where requests go

The plugin connects Claude to `https://api.intern.kim/v1/mcp`. The hosted service uses Cloudflare to handle requests and Supabase for authentication and workspace data. Creating a task or sending a team message saves it in the signed-in workspace.

- Email operations use the mail provider connected to the workspace. Sending an email delivers the message to the recipients the user selects.
- Web search and web lookup send the search query or requested URL to OpenRouter. Use these tools for public information.
- Uploading a company logo or seal sends only the image the user selects to the signed HTTPS storage address returned by InternKim. The workspace stores a reference to that image.

This bundle contains the hosted workspace workflows from the InternKim plugin. The full Claude Code package also provides the local office document, data room, calculator and weather workflows. Installation and authentication are covered in the [InternKim plugin guide](https://docs.intern.kim/plugin). The [source repository](https://github.com/yeomyeonggeori/internkim-plugin) includes the full package and its license notices.
