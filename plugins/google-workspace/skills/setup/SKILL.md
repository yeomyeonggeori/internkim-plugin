---
name: setup
description: Set up Google Workspace for the company once, as an administrator — the Google Cloud project, consent screen and OAuth client Google's MCP servers need, entered as a secret the company owns. Use when plugin_add or a Google tool answers client_missing, or when an administrator asks to set up, connect or configure Google Workspace, Google Calendar or Google Meet for the company, 구글 워크스페이스 설정, 구글 캘린더 연동, 구글 미트 설정, OAuth 클라이언트.
compatibility: Requires InternKim's tool server with the google-workspace plugin installed.
metadata:
  kim.intern.tool-references: "secret_request secret_list plugin_list"
---

# Google Workspace Setup

Google's authorization server offers neither a client metadata document nor dynamic registration, so each company makes its own OAuth client in the Google Cloud console and enters it here once. Only an administrator can: the client is a secret the company owns. If the requester is not an administrator, say an administrator has to do this and stop.

The console is the administrator's to operate. Walk them through it one step at a time in their language, wait for each step to be done, and quote the console's labels exactly as written below.

## Before the console

Call `secret_list`. A company secret already bound to the token endpoint host means the client exists; skip to the end unless the administrator wants to replace it.

## In the Google Cloud console

Ask the administrator to sign in to https://console.cloud.google.com with an account of the company's Google Workspace, and to pick or create a project that belongs to the company's organization. Audience Internal is offered only for such a project.

1. **Enable the APIs.** In **APIs & Services** > **Library**, search for and enable `calendarmcp.googleapis.com`, the Calendar MCP service, and `calendar-json.googleapis.com`, the Google Calendar API. Someone with `gcloud` can instead run `gcloud services enable calendarmcp.googleapis.com calendar-json.googleapis.com --project=PROJECT_ID`.
2. **Consent screen.** Open **Google Auth Platform** > **Branding**; on "Google Auth Platform not configured yet" click **Get Started**. Enter an app name people will recognize, such as the company's name with "Intern Kim", and a user support email. Under **Audience** choose **Internal**, so only the company's own accounts can sign in and Google need not verify the app. Enter a contact email, accept the User Data Policy, then **Create**.
3. **Scopes.** In **Data Access** > **Add or Remove Scopes**, under **Manually add scopes**, paste the scopes `plugin_list` shows for the `googlecalendar` server, click **Add to Table**, **Update**, then **Save**.
4. **Client.** In **Clients** > **Create Client**, choose application type **Web application** and a name. Under **Authorized redirect URIs** click **+ Add URI** and enter the redirect URI `client_missing` gave, `https://<zone>/oauth/callback` with the company's own address. Select **Use this client for an AI-powered agent**, then **Create**.
5. Google now shows the **Client ID** and **Client Secret**. Tell the administrator to keep the dialog open and not to paste either into this conversation.

If the company's Google Workspace restricts third-party apps, a Workspace super administrator may also have to trust the client under **Security** > **Access and data control** > **API controls** in the Google Admin console.

## Entering the client

Call `secret_request` with:

- `owner`: `company`
- `name`: `google oauth client`
- `purpose`: a few words in the administrator's language, such as "Google Workspace sign-in for the company"
- `bindingKind`: `host`, and `bindingTarget`: the token endpoint host `client_missing` named, `oauth2.googleapis.com` for Google
- `plainFields`: `["client ID"]`, and `secretFields`: `["client secret"]`, written exactly so: the runtime reads the client by these labels, so they are not translated

The call waits while the administrator has the page. If they paste the secret into the conversation anyway, request it this way all the same and suggest they reset it in the console under **Clients**.

## After

When the request ends `done`, say the company is set up and that each person connects their own Google account the first time they ask for something on their calendar; nobody's meeting ever uses the administrator's account. If it ended `abandoned` or `expired`, say nothing was kept and offer to ask again.
