# InternKim Workspace

Connect Claude to your InternKim workspace to look up the week’s tasks, find a customer contact, check a meeting or retrieve a recorded company metric. The directory edition uses InternKim’s read-only MCP endpoint. The tools return only information the signed-in member can access.

## Connect

Sign in to your InternKim account when prompted, check the account on the consent screen and select **Read only**. A workspace membership is required. To remove the connection, open **Settings → Developer** in InternKim and revoke the connected app.

Try asking “What meetings are on my calendar tomorrow?” or “Which company metrics were recorded last quarter?” Mail lookups require a mailbox connected by the member. An empty result means no matching record was returned.

## Data handling

Claude sends tool arguments to `https://api.intern.kim/v1/mcp/read-only` and receives the results. Cloudflare handles requests to the hosted endpoint. Workspace data is retrieved from the deployment configured for the member’s company. Self-hosting organizations choose and operate their own database.

- Mail lookups use the connected mail provider. Any retrieved mail content is returned to the requesting client.
- Web search, web page retrieval and document classification can incur model charges using the company's configured payment method. Web tools send the query or URL to OpenRouter. Document classification sends the supplied title and text to the configured model provider.

See the [InternKim privacy policy](https://intern.kim/privacy), the [public API guide](https://docs.intern.kim/api) and the [plugin guide](https://docs.intern.kim/plugin). The [InternKim plugin repository](https://github.com/yeomyeonggeori/internkim-plugin) also distributes the full workspace tools for other installations.
