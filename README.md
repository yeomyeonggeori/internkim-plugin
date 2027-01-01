# Intern Kim for Claude

Intern Kim is an agent that works inside a company. It keeps the tasks, the calendar, the customers, the data room and the mail. This plugin connects Claude to the company's Intern Kim tool server and adds the skills that say how those tools fit together. Every call carries your account, and your company's permissions decide what it may do.

## Sign in

The `internkim` server asks for sign-in at the first tool call, which opens intern.kim in the browser. Claude keeps the token, and the plugin holds no credential. An account that belongs to no company gets `403` from every tool, with the reason.

## Skills

- `attendance`: Clock in and out, correct attendance, and request, decide and count leave, with the company's working hours, leave types and holidays they are judged against.
- `calendar`: Read or write the workspace calendar with calendar capability operations.
- `company-data`: Record and look up company master data — metrics time series (연매출, 영업이익, MAU), history and assets (연혁, 투자 유치, 제품 출시, 특허, 인증, 수상, 레퍼런스), and the company document ledger.
- `crm`: Keep the company's customer and partner relationships — organizations it sells to, partners with or buys from, the people it talks to there, the deals in its pipeline, and the work recorded against them.
- `direct-message`: Send or schedule a message to an approved workspace person other than the one the agent is answering.
- `internkim-task`: Add, find, update, or complete weekly work items when the user asks to add, record, request, find, change, or complete work, todos, 업무, deadlines, or task notes.
- `people`: Find colleagues and keep the company directory and organization chart — who works here, job titles, teams, who reports to whom, start and last days, administrator rights — and bring people in or out of the company.
- `product-guide`: Answer how Intern Kim itself works: what it has and does not have, where a screen, menu, setting, address or token is, what a plan or limit allows, and how to connect another program, device or coding agent to it.
- `scheduled-task`: Create, update, or cancel scheduled, recurring, and finite repeated reminders, messages, reports, and follow-up tasks when the user asks to schedule, remind, repeat, change, cancel, or stop them.
- `settings`: Read and change how the company and the agent are set up — the company's name in the app, time zone, language, currency, work locations and annual leave; what the requester is notified about; the agent's name, handle and introduction; and how the agent works with the requester, what to call them, tone, reply language and the morning briefing.
- `web-search`: Search the public web or fetch a specific URL when the user's request needs external or current information that is not already available in the conversation, an attachment, or another skill.

## Source

This folder is version 0.5.29, built from https://github.com/yeomyeonggeori/internkim-plugin on every change to its main branch. The full plugin there also carries `calculator`, `card`, `dataroom`, `mail`, `messages`, `office` and `weather`, which this edition leaves out because they run bundled scripts or call tools only the Intern Kim agent has. Documentation is at https://docs.intern.kim/plugin and the privacy policy at https://intern.kim/privacy.
