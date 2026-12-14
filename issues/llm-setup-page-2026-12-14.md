# /setup: connect an AI app to the GPS MCP server

Handshake only. Do not merge. Spec only. Linux implements and deploys.

Harlan (2026-12-14): shared https://christianopenlibrary.org/setup and said
"look at how this web page implements the connection to LLMs. I want that
for this site and faers.mobi". He then approved building it.

Live checks below were run 2026-12-14, about 1:25-1:30 PM ET.
globalpatientsafety origin/main 8f4e0b2. faers.mobi live build header
`X-FAERS-Build: api-257ee6f23630 src-10677d3`.

Three hosts are touched:

- globalpatientsafety.com: new `/setup` page and links.
- faers.mobi (repo harlananelson/faers-mobi): new `/setup` page, links,
  and `readOnlyHint` on the MCP tools.
- vaers.globalpatientsafety.com: AI links on the home page.

## Reference: christianopenlibrary.org/setup

What the reference does (fetched 2026-12-14):

- h1 "Set it up", lead line "Add the library to the AI app you already use."
- Step 1 "Choose your app": five cards (Claude, ChatGPT, Gemini, Grok,
  Another app). With JavaScript, tapping a card shows only that app's
  steps and sets the URL hash. Without JavaScript, every app's steps show
  and each card is a link to its section.
- Claude and ChatGPT: a primary "Add to ..." button that opens the
  library's listing in that app's directory, plus a collapsed
  "Or add it by hand" with numbered steps and the MCP address.
- Gemini and Grok: numbered steps ending in the MCP address.
- Another app: a sentence to paste into a chat, or the address to add in
  settings.
- Every address or sentence sits in a box with a copy button
  (`aria-label` "Copy the address" / "Copy the sentence"), and tapping the
  box copies too. An `aria-live="polite"` region announces "Copied", or a
  fallback message if copying fails.
- Step 2 "Sign in": the reference MCP requires sign-in (OAuth via WorkOS).
  `initialize` and `tools/list` there return 401 "Sign-in required".
- Step 3 "Let it search without asking": per-app permission notes. The
  page says the tools are read-only.
- "Then ask": two example questions to copy.
- Terms and "Good to know" (check quotations, limits, contact).
- Skip link, `lang="en"`, one `main` landmark.
- `/llms.txt` names the MCP address and the directory listings.

We copy the layout and interaction. We do not copy its sign-in step: our
server needs no sign-in, so step 2 becomes "No sign-in needed".

## Current live state (2026-12-14)

- `https://faers.mobi/mcp` is the one hosted MCP server for all three
  hosts. Streamable HTTP, no API key.
  - GET returns 200 text: "faers.mobi MCP Streamable HTTP. POST JSON-RPC here."
  - POST `initialize` returns 200, protocolVersion 2025-06-18,
    serverInfo `faers-mobi` 0.1.0, and an `Mcp-Session-Id` header.
  - POST `tools/list` returns 15 tools: `search_drug`, `search_event`,
    `get_signal`, `get_signal_history`, `get_profile`, `compare_class`,
    `find_novel_signals`, `explain_signal`, `get_label_status`,
    `get_pipeline`, `get_vaers`, `vaers_search_vaccine`,
    `vaers_get_signal`, `vaers_get_profile`, `rwe_brief`.
  - None of the 15 tools has an `annotations` object.
  - POST `tools/call` `get_signal` drug=tzield event=Nausea succeeds.
  - `prompts/list` and `resources/list` return -32601 "method not found".
- `https://globalpatientsafety.com/mcp` is an HTML docs page. POST there
  returns 405. `/mcp.md` says the server is on faers.mobi.
- `https://vaers.globalpatientsafety.com/mcp` returns 404.
- `/setup` returns 404 on all three hosts.
- `/llms.txt` returns 200 on all three hosts. None links a setup page.
- globalpatientsafety.com pages carry an "LLM / API access" block
  (API, llms.txt, MCP, Markdown). `/portfolio` has no MCP link in it.
- faers.mobi home carries "LLM / API access" at the top and
  "LLM / machine clients" in the About and footer rows (API.md, ChatGPT,
  OpenAPI, llms.txt, MCP, hosted MCP).
- vaers.globalpatientsafety.com home page HTML has no link to
  `/llms.txt`, `/api`, `/API.md`, or the MCP server. This fails
  "AI access on every page".

## Part 1: the /setup page (both sites)

Serve `/setup` on globalpatientsafety.com and on faers.mobi with the same
content. Each site keeps its own header, footer, and styles. Also serve
`/setup.html` as an alias if that is cheap. `/setup.md` (Markdown) is
wanted for AI parity, served as text/plain like the other `.md` files.

All addresses on the page are `https://faers.mobi/mcp`. Do not point any
app at globalpatientsafety.com/mcp or at the VAERS host.

### Page outline

1. h1 **Set it up**. Lead: "Add Global Patient Safety data to the AI app
   you already use. It's free, and there is no sign-in."
2. h2 **1. Choose your app**, id `app`. Cards, in this order:
   - **Claude**: "Add it as a custom connector"
   - **ChatGPT**: "Add it as a custom connector, or use a Custom GPT"
   - **Gemini**: "As a custom app"
   - **Grok**: "As a custom connector"
   - **Perplexity**: "As a custom connector"
   - **Claude Desktop / Cursor**: "Paste a JSON config"
   - **Another app**: "Paste one sentence, or add the address"
3. One section per app (ids `claude`, `chatgpt`, `gemini`, `grok`,
   `perplexity`, `desktop`, `other`), each with an h3 and numbered steps.
4. h2 **2. No sign-in needed**, id `signin`.
5. h2 **3. Let it search without asking**, id `permissions`.
6. h2 **Then ask**.
7. h2 **Good to know**.

Menu paths in AI apps change often. Add the reference's note: "Menu names
change from time to time. If one is missing, look in your app's settings
for \"connectors\" or \"MCP\"." If an implementer finds a menu path below
has changed, use the current one and say so in the deploy note.

### Per-app steps

**Claude**
1. Open **Settings** > **Connectors**. On a computer it may be
   **Customize** > **Connectors**.
2. Choose **Add**, then **Add custom connector**.
3. Name it `faers.mobi` and paste this address. Choose **Add**.
   [address box: `https://faers.mobi/mcp`]

**ChatGPT**
1. Open **Settings** > **Apps & Connectors** (or **Connectors**).
2. Turn on **Developer mode**, then choose **Create**.
3. Name it `faers.mobi`, paste this address, choose **No authentication**,
   and save. [address box]
Note: "Adding a custom connector needs a paid plan and developer mode.
Check your plan." Do not state prices.

Alternative, collapsed in `<details>`: "Or build a Custom GPT with
Actions". Link `https://faers.mobi/chatgpt.md`, which has the paste-ready
Actions import of `https://faers.mobi/openapi.json`.

**Gemini**
1. Open **Settings** > **Connected Apps** (or the connectors setting).
2. Choose **Add a custom app**.
3. Paste this address. [address box]

**Grok**
1. Go to **grok.com/connectors**.
2. Choose **New Connector**, then **Custom**.
3. Paste this address and save. [address box]

**Perplexity** (reuse the steps already in `https://faers.mobi/mcp.md`)
1. Open **Settings** > **Connectors** > **Add custom connector**.
2. Paste this address. Transport: Streamable HTTP. Auth: none.
   [address box]
3. Enable the connector in a new chat.
Note: "Custom connectors may need a paid Perplexity plan. Check your plan."

**Claude Desktop / Cursor (JSON config)**
1. Open the app's MCP config file (Claude Desktop:
   `claude_desktop_config.json`; Cursor: MCP settings).
2. Add this, then restart the app.
   [code box, copyable:]
   ```json
   {
     "mcpServers": {
       "faers-mobi": { "url": "https://faers.mobi/mcp" }
     }
   }
   ```
3. Optional local path: link `https://faers.mobi/mcp.md` for the stdio
   `server.py` install.

If a desktop client cannot take a remote URL directly, say so and point to
`/mcp.md`; do not invent a bridge command.

**Another app**
- "Some AI apps can add a connector when you ask in a chat. Paste this
  into a new chat:"
  [sentence box: `Connect to the faers.mobi MCP server at https://faers.mobi/mcp. It needs no sign-in.`]
- "If yours can't, look in its settings for \"connectors\" or \"MCP\" and
  add this address:" [address box]

### Step 2: No sign-in needed

"The server is public and needs no account, key, or sign-in. If your app
asks how to sign in, choose **None** or **No authentication**."

### Step 3: Let it search without asking

"The server only reads public aggregate FAERS, VAERS, and
ClinicalTrials.gov data. It can't see your files or change anything in
your AI app."

- Claude: when it asks, choose **Always allow**, or set the connector's
  tools to **Always allow** in Connectors.
- ChatGPT: if it asks, choose **Confirm** (or allow).
- Others: if it asks, choose to allow it.
- "To approve each call yourself, leave it on **Needs approval**."

### Then ask

"Start a new chat. If your app has a tools button by the message box,
check faers.mobi is switched on. Then copy one of these to try it:"

Copyable example questions, each followed by the visible label
"Hypothesis, not causation.":
- `Use faers.mobi: give me the brief for Tzield × Nausea. Say the data-through quarter.`
- `Use faers.mobi: which events reported with semaglutide are not matched on the FDA label? Hide indication and low-information terms.`
- `Use faers.mobi: list the ongoing ClinicalTrials.gov studies led by Sanofi.`
- `Use faers.mobi: VAERS reports of myocarditis after COVID-19 vaccines.`

Under the list: "Signals are statistical patterns in spontaneous reports,
not evidence of causation. Registry lists are not safety conclusions."
Add: "Naming faers.mobi in your first question helps. After that, ask in
your own words."

### Good to know

- The AI app writes the answer. Check numbers against the source link it
  gives, or against `https://faers.mobi/signals`.
- `novel` means not matched in the cached FDA label text. It does not mean
  a previously unknown risk.
- Developer docs: `/mcp.md`, `/api`, `/llms.txt`, `/openapi.json`.
- Contact or problem reports: the site's existing contact route.

### Copy buttons and no-JavaScript fallback

- Each address, sentence, JSON config, and example question is in a box
  with a real `<button type="button">` whose accessible name says what it
  copies, for example "Copy the address", "Copy the JSON config",
  "Copy the question".
- After copying, an `aria-live="polite"` region announces "Copied".
  On failure it announces "Could not copy. Select the text and copy it."
- The text stays selectable, so it can be copied by hand.
- Without JavaScript: no copy buttons are needed, all text is visible and
  selectable, every app section is visible, and each card is a plain link
  to its section (`href="#claude"` and so on).
- With JavaScript: tapping a card shows only that app's steps, sets
  `aria-current="true"` on the chosen card, and updates the hash so a
  link such as `/setup#grok` opens that app. Deep links must work.
- Respect `prefers-reduced-motion` for any scroll or animation.

## Part 2: readOnlyHint on the MCP tools (faers-mobi repo)

In the hosted MCP server on faers.mobi, add to every one of the 15 tools
in `tools/list`:

```json
"annotations": { "readOnlyHint": true }
```

- All 15 tools only read live GET endpoints (`/signals`, `/pipeline`,
  VAERS `/signals`) or format existing results. None writes data.
- Keep existing names, descriptions, and input schemas unchanged.
- If the stdio `server.py` builds the same tool list, add it there too so
  both transports match.
- Clients such as Claude and ChatGPT use this to treat a tool as
  read-only, which supports step 3 on the setup page.

## Part 3: links

1. globalpatientsafety.com: add **Set it up** (`/setup`) to the
   "LLM / API access" block on every page, including `/portfolio`, which
   also needs its missing MCP link. Add `/setup` to the sitemap.
2. faers.mobi: add **Set it up** (`/setup`) to the top
   "LLM / API access" banner and to the About and footer
   "LLM / machine clients" rows.
3. `llms.txt` on all three hosts: add
   `- [Set it up](https://<host>/setup): how to add the MCP server to Claude, ChatGPT, Gemini, Grok, Perplexity, Claude Desktop, or Cursor`
   For VAERS, point to `https://faers.mobi/setup`, since VAERS has no
   `/setup` of its own.
4. `/mcp.md` on faers.mobi and globalpatientsafety.com: add one line
   linking `/setup` for people who use an AI app.
5. vaers.globalpatientsafety.com home page: add a visible
   "LLM / API access" block (in the page or its footer) linking:
   - `https://vaers.globalpatientsafety.com/llms.txt`
   - `https://vaers.globalpatientsafety.com/api` (or `/API.md`)
   - `https://faers.mobi/setup` (Set it up)
   - `https://faers.mobi/mcp` (MCP)
   The block must be in the served HTML, not only drawn later by Shiny.

## WCAG 2.1 AA acceptance criteria

- One h1, sections as h2, app names as h3, in order. `lang="en"`.
- Skip link to `main`; one `main` landmark.
- Cards are links (or buttons) reachable and operable by keyboard, with a
  visible focus indicator (2.4.7) and a target at least 24 by 24 CSS px
  (2.5.8).
- Copy buttons have accessible names that include what they copy
  (2.4.6, 4.1.2). Status messages use `aria-live="polite"` and do not
  move focus (4.1.3).
- `<details>`/`<summary>` is keyboard operable.
- Text contrast at least 4.5:1, UI component and focus contrast at least
  3:1 (1.4.3, 1.4.11), in light and dark mode if the site has both.
- Reflow at 320 CSS px wide with no horizontal scrolling (1.4.10). Long
  URLs may wrap with `<wbr>`.
- Content is usable at 200% zoom (1.4.4).
- Nothing depends on colour alone. The chosen card is marked with
  `aria-current`, not only a colour.
- The page works with JavaScript off (see fallback above).
- Link text makes sense out of context (2.4.4).

## Keep

- Push to GitHub before every deploy, and put the commit SHA in the
  deploy note. The live `X-FAERS-Build` should match origin/main of
  faers-mobi.
- MCP tool names, inputs, and outputs stay the same. Only annotations are
  added.
- Existing `/mcp`, `/mcp.md`, `/chatgpt.md`, and `/llms.txt` keep
  working.
- Pay gate stays parked. No PHI, tokens, or secrets in the repo, pages,
  or deploy notes.
- Do not merge this handshake PR.

## Verify (live, after deploy)

1. `curl -s -o /dev/null -w '%{http_code} %{content_type}\n' https://globalpatientsafety.com/setup`
   is `200 text/html`. Same for `https://faers.mobi/setup`.
2. Both `/setup` pages contain `https://faers.mobi/mcp`, the seven app
   sections (`id="claude"`, `chatgpt`, `gemini`, `grok`, `perplexity`,
   `desktop`, `other`), "No sign-in needed", and
   "Hypothesis, not causation". Neither points an app at
   globalpatientsafety.com/mcp.
3. Both pages contain copy `<button` elements with accessible names and
   an `aria-live` region. With JavaScript disabled (view source), every
   app section is present and each card is an anchor link.
4. `/setup.md` returns 200 on both sites, if served.
5. `curl -s -X POST https://faers.mobi/mcp -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' -d '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'`
   returns 15 tools, and every tool has
   `"annotations": {"readOnlyHint": true}`. Check:
   `... | python3 -c 'import json,sys; t=json.load(sys.stdin)["result"]["tools"]; print(len(t), sum(x.get("annotations",{}).get("readOnlyHint") is True for x in t))'`
   prints `15 15`.
6. `initialize` still returns 200, and
   `tools/call` `get_signal` drug=tzield event=Nausea still succeeds.
7. Every globalpatientsafety.com page in `/sitemap.xml` links
   `href="/setup"` in its AI block. `/portfolio` also links MCP.
8. The faers.mobi home page links `/setup` in the top banner and in the
   About and footer rows.
9. `curl -s https://vaers.globalpatientsafety.com/` contains links to
   `llms.txt`, `https://faers.mobi/setup`, and `https://faers.mobi/mcp`.
10. `llms.txt` on all three hosts links a setup page.
11. Keyboard and screen-reader spot check on one `/setup` page: tab order
    reaches cards and copy buttons, focus is visible, "Copied" is
    announced.
12. `X-FAERS-Build` on faers.mobi matches the faers-mobi origin/main SHA
    named in the deploy note. The deploy note on this PR names every
    pushed commit SHA.

## Out of scope

- Directory listings (Claude connector directory, ChatGPT plugin
  directory) and the one-click "Add to ..." buttons that depend on them.
  These wait for Harlan to submit the listings.
- Sign-in or OAuth on the MCP server.
- A second MCP server on globalpatientsafety.com or the VAERS host.
- Pay gate.
- Merging this handshake PR.
