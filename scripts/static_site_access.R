# Machine-access files and the accessibility statement.
# Sourced by scripts/build_static_site.R after the page shell exists.

shell_page <- function(title, description, page, body) {
  md <- if (identical(page, "/")) "/index.md" else paste0(page, ".md")
  paste0(
    site_head(title, description, page = page),
    skip_link,
    site_nav(),
    llm_banner(md),
    '<main id="main" tabindex="-1">\n',
    body,
    '\n</main>\n',
    site_foot
  )
}

write_out <- function(name, text) {
  path <- file.path(OUT_DIR, name)
  writeLines(text, path)
  cat("  wrote", path, "\n")
}

page_rows <- function() {
  rows <- list(
    list(path = "/", title = "Home",
         line = "Pharmacovigilance tools and signal analyses."),
    list(path = "/pipeline", title = "Pipeline analysis",
         line = "ClinicalTrials.gov studies for one lead sponsor. role=any includes collaborators. Registry facts, not a safety conclusion."),
    list(path = "/portfolio", title = "Portfolio safety",
         line = "FAERS signals for one company's currently marketed NDA and BLA products, per active ingredient. Hypotheses, not causation; not attributable to that company's product alone."),
    list(path = "/articles", title = "Articles",
         line = "Published signal analyses."),
    list(path = "/setup", title = "Set it up",
         line = "how to add the MCP server to Claude, ChatGPT, Gemini, Grok, Perplexity, Claude Desktop, or Cursor"),
    list(path = "/api", title = "API",
         line = if (PORTFOLIO_LIVE) "How to call GET /pipeline and GET /portfolio. FAERS signals stay on faers.mobi. VAERS signals stay on vaers.globalpatientsafety.com." else "How to call GET /pipeline. FAERS signals stay on faers.mobi. VAERS signals stay on vaers.globalpatientsafety.com."),
    list(path = "/mcp", title = "MCP",
         line = "The hosted MCP server is https://faers.mobi/mcp and includes get_pipeline, get_vaers, vaers_search_vaccine, vaers_get_signal, and vaers_get_profile."),
    list(path = "/accessibility", title = "Accessibility",
         line = "WCAG 2.1 Level AA target, known exceptions, and a contact address.")
  )
  if (!PORTFOLIO_LIVE) rows <- Filter(function(row) row$path != "/portfolio", rows)
  if (nrow(published)) {
    for (i in seq_len(nrow(published))) {
      rows[[length(rows) + 1]] <- list(
        path = paste0("/", published$id[[i]]),
        title = published$title[[i]],
        line = published$subtitle[[i]]
      )
    }
  }
  if (nrow(available_standalone)) {
    for (i in seq_len(nrow(available_standalone))) {
      id <- available_standalone$id[[i]]
      if (id %in% published$id) next
      rows[[length(rows) + 1]] <- list(
        path = paste0("/", id),
        title = available_standalone$title[[i]],
        line = available_standalone$title[[i]]
      )
    }
  }
  rows
}

build_robots <- function() {
  write_out("robots.txt", paste(
    "User-agent: *",
    "Allow: /",
    "",
    "Sitemap: https://globalpatientsafety.com/sitemap.xml",
    "# Machine index: https://globalpatientsafety.com/llms.txt",
    "",
    sep = "\n"
  ))
}

build_sitemap <- function(rows) {
  urls <- vapply(rows, function(row) {
    sprintf(
      "  <url><loc>https://globalpatientsafety.com%s</loc></url>",
      if (identical(row$path, "/")) "/" else row$path
    )
  }, character(1))
  write_out("sitemap.xml", paste0(
    '<?xml version="1.0" encoding="UTF-8"?>\n',
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n',
    paste(urls, collapse = "\n"),
    "\n</urlset>\n"
  ))
}

build_llms <- function(rows) {
  lines <- c(
    "# Global Patient Safety",
    "",
    if (PORTFOLIO_LIVE) "Open pharmacovigilance tools, ClinicalTrials.gov pipeline reports, and FAERS portfolio safety reports."
    else "Open pharmacovigilance tools and ClinicalTrials.gov pipeline reports.",
    "Hypotheses and registry facts, not causation and not medical advice.",
    "",
    "## Pages",
    ""
  )
  for (row in rows) {
    md <- if (identical(row$path, "/")) "/index.md" else paste0(row$path, ".md")
    lines <- c(lines, sprintf(
      "- [%s](https://globalpatientsafety.com%s): %s Markdown: https://globalpatientsafety.com%s",
      row$title, row$path, row$line, md
    ))
  }
  lines <- c(
    lines, "",
    "## Machine endpoints",
    "",
    "- GET https://globalpatientsafety.com/pipeline?sponsor=Sanofi — JSON studies whose lead sponsor matches. role=any includes collaborators",
    "- GET https://globalpatientsafety.com/pipeline?drug=isatuximab — JSON ongoing studies matching a drug or intervention across all sponsors",
    "- GET https://globalpatientsafety.com/pipeline?sponsor=Sanofi&format=brief — text/plain brief",
    if (PORTFOLIO_LIVE) c("- GET https://globalpatientsafety.com/portfolio?sponsor=Sanofi — JSON: the company's currently marketed NDA/BLA products (Drugs@FDA) with top faers.mobi signals per active ingredient, from a cache filled serially",
    "- GET https://globalpatientsafety.com/portfolio?sponsor=Sanofi&format=brief — text/plain brief"),
    "- GET https://faers.mobi/signals — FAERS disproportionality (a different service)",
    "- GET https://vaers.globalpatientsafety.com/signals?vaccine=COVID19&event=Myocarditis — VAERS reporting signals (a different service)",
    "- MCP https://faers.mobi/mcp — one server, tools get_pipeline, get_vaers, vaers_search_vaccine, vaers_get_signal, vaers_get_profile, plus the FAERS tools",
    "",
    "Disclaimer: registry facts from ClinicalTrials.gov are not efficacy or safety conclusions. FAERS signals are statistical patterns, not evidence of causation. VAERS counts are reporting, not incidence."
  )
  write_out("llms.txt", paste(lines, collapse = "\n"))
}

build_openapi <- function() {
  # One document for both services: gps_pipeline.py owns the base spec and
  # gps_portfolio.py contributes its /portfolio path.
  code <- paste(
    "import json, sys",
    sprintf("sys.path.insert(0, %s)", deparse(file.path(PROJ_ROOT, "scripts"))),
    "import gps_pipeline, gps_portfolio",
    "spec = gps_pipeline.openapi_spec()",
    if (PORTFOLIO_LIVE) "spec['paths']['/portfolio'] = gps_portfolio.openapi_path()" else "",
    if (PORTFOLIO_LIVE) "spec['info']['title'] = 'Global Patient Safety pipeline and portfolio safety'" else "",
    "print(json.dumps(spec, indent=2))",
    sep = "\n"
  )
  spec <- system2("python3", c("-c", shQuote(code)), stdout = TRUE)
  if (!length(spec)) stop("openapi merge of gps_pipeline.py and gps_portfolio.py produced nothing")
  write_out("openapi.json", paste(spec, collapse = "\n"))
}

portfolio_api_md <- function() {
  if (!PORTFOLIO_LIVE) return("")
  paste(
    "## GET /portfolio",
    "",
    "sponsor (required for JSON and brief, at least 3 letters or digits):",
    "matched as a substring of the Drugs@FDA application holder name, ignoring",
    "case and punctuation. JANSSEN, not Johnson & Johnson. Not expanded to other companies.",
    "Products: NDA and BLA applications with at least one product marked Prescription",
    "or Over-the-counter. Generics (ANDA) are not listed. One row per active-ingredient set.",
    "limit (optional): drugs per page, default 20, maximum 100. offset (optional): default 0.",
    "format (optional): json, brief, or html, with the same Accept rule as /pipeline.",
    "",
    "Each drug has a state: signals, none_isolated (faers.mobi isolated nothing for",
    "the name), other_products_only (only same-family products came back, none shown),",
    "not_checked (the last faers.mobi call failed), or pending (not checked yet).",
    "A page request never calls faers.mobi. A serial job fills a cache; checked_at",
    "says when each drug was last checked.",
    "top_signals: up to 5 events with n of at least 10, highest EB05 first, with indication, low-information",
    "and medication-error events hidden. n_unique is the distinct-case count when",
    "faers.mobi publishes it; n is the overlapping-window sum, not distinct reports.",
    "novel means not matched in the cached FDA label text, not a previously unknown risk.",
    "Signals are per active ingredient across all manufacturers, not this company's product alone.",
    "If Drugs@FDA cannot be loaded the status is 503 and the body lists no products.",
    "",
    "curl -sS 'https://globalpatientsafety.com/portfolio?sponsor=Sanofi'",
    "curl -sS 'https://globalpatientsafety.com/portfolio?sponsor=Sanofi&format=brief'",
    "",
    sep = "\n"
  )
}

api_md <- function() {
  paste(
    "# Global Patient Safety API",
    "",
    if (PORTFOLIO_LIVE) "Machine paths: GET /pipeline?sponsor= and GET /portfolio?sponsor=" else "Machine path: GET /pipeline?sponsor=",
    "",
    "Pipeline: registry facts from ClinicalTrials.gov. Not efficacy or safety conclusions.",
    if (PORTFOLIO_LIVE) "Portfolio safety: faers.mobi signals for a company's current products. Hypotheses, not causation." else "",
    "FAERS signals are a different service: https://faers.mobi/api",
    "VAERS signals are a different service: https://vaers.globalpatientsafety.com/api",
    "",
    "## GET /pipeline",
    "",
    "At least one of sponsor or drug is required for JSON and brief (otherwise HTTP 400).",
    "sponsor (optional when drug is given): trimmed, then matched against the",
    "lead sponsor name. A family name that contains it counts, such as",
    "Sanofi Pasteur for Sanofi. It is not expanded to other companies.",
    "drug (optional when sponsor is given; alias: intervention): matched against",
    "trial interventions using ClinicalTrials.gov intervention search (query.intr),",
    "case-insensitive, including registry synonyms and brand names (for example",
    "sarclisa matches isatuximab studies). Echoed as drug_query (null when absent).",
    "May be combined with sponsor, role, status, and phase as AND filters.",
    "role (optional): omitted means lead. collaborator means collaborator only.",
    "any means lead or collaborator, which is the ClinicalTrials.gov sponsor search.",
    "For drug-only searches (no sponsor), role is ignored and each study's role is null.",
    "When sponsor is given, each study has role lead or collaborator and n_studies counts that same role.",
    "status (optional): omitted means ongoing studies (RECRUITING,",
    "ENROLLING_BY_INVITATION, NOT_YET_RECRUITING, ACTIVE_NOT_RECRUITING).",
    "ALL means every status. Or one of RECRUITING, ENROLLING_BY_INVITATION,",
    "NOT_YET_RECRUITING, ACTIVE_NOT_RECRUITING, COMPLETED, SUSPENDED, TERMINATED,",
    "WITHDRAWN, UNKNOWN, AVAILABLE, NO_LONGER_AVAILABLE, TEMPORARILY_NOT_AVAILABLE,",
    "APPROVED_FOR_MARKETING, WITHHELD.",
    "phase (optional): EARLY_PHASE1, PHASE1, PHASE2, PHASE3, PHASE4, NA.",
    "limit (optional): default 50, maximum 200.",
    "pageToken (optional): the next_page_token from a previous response.",
    "format (optional): json, brief, or html.",
    "With format omitted, a client that sends Accept: text/html gets HTML.",
    "Any other client gets JSON.",
    "",
    "n_studies is the registry total across all matching studies and stays stable across pages.",
    "by_phase and by_status cover all matching studies for the query (counts_of is \"matching\"),",
    "not just the current page, and do not change with limit or pageToken.",
    "sum(by_status) equals n_studies; a multi-phase study (for example PHASE1, PHASE2) is",
    "counted once per phase in by_phase, so sum(by_phase) can exceed n_studies.",
    "An unknown sponsor or drug is HTTP 200 with n_studies 0 and studies [].",
    "If ClinicalTrials.gov does not respond, the status is 503.",
    "If it returns an error, the status is 502.",
    "Those error bodies have error and source, and no NCT ids.",
    "",
    "## Examples",
    "",
    "curl -sS 'https://globalpatientsafety.com/pipeline?sponsor=Sanofi'",
    "curl -sS 'https://globalpatientsafety.com/pipeline?drug=isatuximab'",
    "curl -sS 'https://globalpatientsafety.com/pipeline?sponsor=Sanofi&drug=isatuximab&role=any'",
    "curl -sS 'https://globalpatientsafety.com/pipeline?sponsor=Sanofi&role=any'",
    "curl -sS 'https://globalpatientsafety.com/pipeline?sponsor=Sanofi&format=brief'",
    "curl -sS -H 'Accept: text/html' 'https://globalpatientsafety.com/pipeline?sponsor=Sanofi'",
    "",
    portfolio_api_md(),
    "OpenAPI: https://globalpatientsafety.com/openapi.json",
    "MCP: https://faers.mobi/mcp (tool get_pipeline). See /mcp.md",
    "",
    sep = "\n"
  )
}

mcp_md <- function() {
  paste(
    "# MCP",
    "",
    "One hosted server, on faers.mobi. This site does not run a second one.",
    "Using an AI app? See step-by-step setup instructions at https://globalpatientsafety.com/setup",
    "",
    "URL: https://faers.mobi/mcp",
    "Transport: Streamable HTTP. Auth: none.",
    "Tool: get_pipeline(sponsor, status, phase, limit, role)",
    "It calls GET https://globalpatientsafety.com/pipeline?format=json",
    "and returns registry facts. It does not turn those facts into a FAERS signal.",
    "Omitted role is lead sponsor. role=any includes collaborator-only trials.",
    "",
    "The same server still has the FAERS tools (get_signal, and the rest).",
    "VAERS tools on that server: get_vaers, vaers_search_vaccine, vaers_get_signal, vaers_get_profile.",
    "They call https://vaers.globalpatientsafety.com/signals. Docs: https://vaers.globalpatientsafety.com/api",
    "Install notes: https://faers.mobi/mcp.md",
    "",
    "```json",
    "{",
    '  "mcpServers": {',
    '    "faers-mobi": { "url": "https://faers.mobi/mcp" }',
    "  }",
    "}",
    "```",
    "",
    sep = "\n"
  )
}

chatgpt_md <- function() {
  paste(
    "# ChatGPT",
    "",
    "Schema: https://globalpatientsafety.com/openapi.json",
    "FAERS schema (separate): https://faers.mobi/openapi.json",
    "",
    "Custom GPT: Actions, import the schema, authentication none.",
    "",
    "Instructions you can paste:",
    "",
    "Use getPipeline when the question is what a company is studying,",
    "or how many of its trials are in a phase or status.",
    "Pass the company name as sponsor. The default role is lead sponsor.",
    "Pass role=any to include collaborator-only trials. Do not invent NCT ids.",
    "If the call fails, say ClinicalTrials.gov was unavailable.",
    "Say that the rows are registry facts, not evidence a drug works or is safe.",
    if (PORTFOLIO_LIVE) paste(c(
    "Use getPortfolioSafety when the question is what FAERS shows for the drugs a",
    "company sells now. Pass the FDA application holder name as sponsor.",
    "Say the signals are statistical hypotheses per active ingredient across all",
    "manufacturers, not evidence of harm and not specific to that company's product.",
    "Treat pending and not_checked as unknown, never as no signals."
    ), collapse = "\n") else "",
    "For one drug and event in depth, use https://faers.mobi/openapi.json instead.",
    "For a vaccine report, use https://vaers.globalpatientsafety.com/openapi.json.",
    "",
    sep = "\n"
  )
}

access_md <- function() {
  paste(
    "# Accessibility",
    "",
    "Target: WCAG 2.1 Level AA.",
    "Status: partial, reviewed 2026-10-10.",
    "",
    "This static site has a skip link, a main landmark, labelled pipeline",
    "controls, table captions, and text colours aimed at 4.5:1.",
    "Known exceptions: some article heat-map cells sit just under 4.5:1,",
    "chart descriptions are generated from the heading above the figure",
    "rather than from an author-written fig-alt, and there has not been a",
    "screen-reader pass. faers.mobi is a separate site and is not covered here.",
    "",
    "Contact: harlananelson@gmail.com",
    "We read that mailbox at least once a week.",
    "",
    sep = "\n"
  )
}

setup_md <- function() {
  paste(
    "# Set it up",
    "",
    "Add Global Patient Safety data to the AI app you already use. It's free, and there is no sign-in.",
    "",
    "MCP server URL (for every app): https://faers.mobi/mcp",
    "Transport: Streamable HTTP. Authentication: none.",
    "",
    "Menu names change from time to time. If one is missing, look in your app's settings for \"connectors\" or \"MCP\".",
    "",
    "## 1. Choose your app",
    "",
    "### Claude",
    "1. Open Settings > Connectors. On a computer it may be Customize > Connectors.",
    "2. Choose Add, then Add custom connector.",
    "3. Name it faers.mobi and paste https://faers.mobi/mcp. Choose Add.",
    "",
    "### ChatGPT",
    "1. Open Settings > Apps & Connectors (or Connectors).",
    "2. Turn on Developer mode, then choose Create.",
    "3. Name it faers.mobi, paste https://faers.mobi/mcp, choose No authentication, and save.",
    "Note: Adding a custom connector needs a paid plan and developer mode. Check your plan.",
    "Alternative: build a Custom GPT with Actions using https://faers.mobi/chatgpt.md and https://faers.mobi/openapi.json.",
    "",
    "### Gemini",
    "1. Open Settings > Connected Apps (or the connectors setting).",
    "2. Choose Add a custom app.",
    "3. Paste https://faers.mobi/mcp.",
    "",
    "### Grok",
    "1. Go to grok.com/connectors.",
    "2. Choose New Connector, then Custom.",
    "3. Paste https://faers.mobi/mcp and save.",
    "",
    "### Perplexity",
    "1. Open Settings > Connectors > Add custom connector.",
    "2. Paste https://faers.mobi/mcp. Transport: Streamable HTTP. Auth: none.",
    "3. Enable the connector in a new chat.",
    "Note: Custom connectors may need a paid Perplexity plan. Check your plan.",
    "",
    "### Claude Desktop / Cursor",
    "1. Open the app's MCP config file (Claude Desktop: claude_desktop_config.json; Cursor: MCP settings).",
    "2. Add this JSON, then restart the app:",
    "```json",
    "{",
    "  \"mcpServers\": {",
    "    \"faers-mobi\": { \"url\": \"https://faers.mobi/mcp\" }",
    "  }",
    "}",
    "```",
    "3. If a desktop client cannot take a remote URL directly, see https://faers.mobi/mcp.md for the stdio server.py install.",
    "",
    "### Another app",
    "Paste into a new chat: Connect to the faers.mobi MCP server at https://faers.mobi/mcp. It needs no sign-in.",
    "Or add https://faers.mobi/mcp in your app's connectors or MCP settings.",
    "",
    "## 2. No sign-in needed",
    "",
    "The server is public and needs no account, key, or sign-in. If your app asks how to sign in, choose None or No authentication.",
    "",
    "## 3. Let it search without asking",
    "",
    "The server only reads public aggregate FAERS, VAERS, and ClinicalTrials.gov data. It can't see your files or change anything in your AI app.",
    "- Claude: when it asks, choose Always allow, or set the connector's tools to Always allow in Connectors.",
    "- ChatGPT: if it asks, choose Confirm (or allow).",
    "- Others: if it asks, choose to allow it.",
    "To approve each call yourself, leave it on Needs approval.",
    "",
    "## Then ask",
    "",
    "Start a new chat. If your app has a tools button by the message box, check faers.mobi is switched on. Then try one of these:",
    "- Use faers.mobi: give me the brief for Tzield × Nausea. Say the data-through quarter. (Hypothesis, not causation.)",
    "- Use faers.mobi: which events reported with semaglutide are not matched on the FDA label? Hide indication and low-information terms. (Hypothesis, not causation.)",
    "- Use faers.mobi: list the ongoing ClinicalTrials.gov studies led by Sanofi. (Hypothesis, not causation.)",
    "- Use faers.mobi: VAERS reports of myocarditis after COVID-19 vaccines. (Hypothesis, not causation.)",
    "",
    "Signals are statistical patterns in spontaneous reports, not evidence of causation. Registry lists are not safety conclusions.",
    "Naming faers.mobi in your first question helps. After that, ask in your own words.",
    "",
    "## Good to know",
    "",
    "- The AI app writes the answer. Check numbers against the source link it gives, or against https://faers.mobi/signals.",
    "- novel means not matched in the cached FDA label text. It does not mean a previously unknown risk.",
    "- Developer docs: /mcp.md, /api, /llms.txt, /openapi.json.",
    "- Contact: harlananelson@gmail.com (see /accessibility).",
    "",
    sep = "\n"
  )
}

copy_box_html <- function(text, aria_label, is_pre = FALSE, display_html = NULL) {
  shown <- if (!is.null(display_html)) display_html else esc(text)
  inner <- if (is_pre) paste0('<pre tabindex="0">', shown, '</pre>') else paste0('<code>', shown, '</code>')
  sprintf(
    '<div class="copy-box" data-copy="%s">%s<button type="button" class="copy-btn" data-copy="%s" aria-label="%s">Copy</button></div>',
    esc(text), inner, esc(text), esc(aria_label)
  )
}

setup_body_html <- function() {
  mcp_url <- "https://faers.mobi/mcp"
  mcp_url_wbr <- "https://<wbr>faers.mobi/<wbr>mcp"
  addr_box <- copy_box_html(mcp_url, "Copy the address", display_html = mcp_url_wbr)
  json_cfg <- paste(
    '{',
    '  "mcpServers": {',
    '    "faers-mobi": { "url": "https://faers.mobi/mcp" }',
    '  }',
    '}',
    sep = "\n"
  )
  json_box <- copy_box_html(json_cfg, "Copy the JSON config", is_pre = TRUE)
  sentence <- "Connect to the faers.mobi MCP server at https://faers.mobi/mcp. It needs no sign-in."
  sentence_box <- copy_box_html(sentence, "Copy the sentence")
  q1 <- "Use faers.mobi: give me the brief for Tzield × Nausea. Say the data-through quarter."
  q2 <- "Use faers.mobi: which events reported with semaglutide are not matched on the FDA label? Hide indication and low-information terms."
  q3 <- "Use faers.mobi: list the ongoing ClinicalTrials.gov studies led by Sanofi."
  q4 <- "Use faers.mobi: VAERS reports of myocarditis after COVID-19 vaccines."

  paste0(
    '<article class="container py-4" style="max-width: 880px;">\n',
    '<h1>Set it up</h1>\n',
    '<p class="lead">Add Global Patient Safety data to the AI app you already use. It\'s free, and there is no sign-in.</p>\n',
    '<p id="copy-status" class="visually-hidden" role="status" aria-live="polite"></p>\n',

    '<h2 id="app" class="mt-4">1. Choose your app</h2>\n',
    '<p class="setup-note">Menu names change from time to time. If one is missing, look in your app\'s settings for &ldquo;connectors&rdquo; or &ldquo;MCP&rdquo;.</p>\n',
    '<div class="setup-grid" role="navigation" aria-label="Choose your AI app">\n',
    '  <a class="setup-card" href="#claude" data-app="claude"><strong>Claude</strong><span>Add it as a custom connector</span></a>\n',
    '  <a class="setup-card" href="#chatgpt" data-app="chatgpt"><strong>ChatGPT</strong><span>Add it as a custom connector, or use a Custom GPT</span></a>\n',
    '  <a class="setup-card" href="#gemini" data-app="gemini"><strong>Gemini</strong><span>As a custom app</span></a>\n',
    '  <a class="setup-card" href="#grok" data-app="grok"><strong>Grok</strong><span>As a custom connector</span></a>\n',
    '  <a class="setup-card" href="#perplexity" data-app="perplexity"><strong>Perplexity</strong><span>As a custom connector</span></a>\n',
    '  <a class="setup-card" href="#desktop" data-app="desktop"><strong>Claude Desktop / Cursor</strong><span>Paste a JSON config</span></a>\n',
    '  <a class="setup-card" href="#other" data-app="other"><strong>Another app</strong><span>Paste one sentence, or add the address</span></a>\n',
    '</div>\n',
    '<button type="button" id="setup-show-all" class="setup-all-btn" hidden>Show all apps</button>\n',

    '<section class="setup-section" id="claude" data-app-section="claude">\n',
    '  <h3>Claude</h3>\n',
    '  <ol>\n',
    '    <li>Open <strong>Settings</strong> &gt; <strong>Connectors</strong>. On a computer it may be <strong>Customize</strong> &gt; <strong>Connectors</strong>.</li>\n',
    '    <li>Choose <strong>Add</strong>, then <strong>Add custom connector</strong>.</li>\n',
    '    <li>Name it <code>faers.mobi</code> and paste this address. Choose <strong>Add</strong>.\n', addr_box, '</li>\n',
    '  </ol>\n',
    '</section>\n',

    '<section class="setup-section" id="chatgpt" data-app-section="chatgpt">\n',
    '  <h3>ChatGPT</h3>\n',
    '  <ol>\n',
    '    <li>Open <strong>Settings</strong> &gt; <strong>Apps &amp; Connectors</strong> (or <strong>Connectors</strong>).</li>\n',
    '    <li>Turn on <strong>Developer mode</strong>, then choose <strong>Create</strong>.</li>\n',
    '    <li>Name it <code>faers.mobi</code>, paste this address, choose <strong>No authentication</strong>, and save.\n', addr_box, '</li>\n',
    '  </ol>\n',
    '  <p class="setup-note">Adding a custom connector needs a paid plan and developer mode. Check your plan.</p>\n',
    '  <details>\n',
    '    <summary>Or build a Custom GPT with Actions</summary>\n',
    '    <p class="mt-2">Follow <a href="https://faers.mobi/chatgpt.md">faers.mobi/chatgpt.md</a> for the paste-ready Actions import of <a href="https://faers.mobi/openapi.json">faers.mobi/openapi.json</a>.</p>\n',
    '  </details>\n',
    '</section>\n',

    '<section class="setup-section" id="gemini" data-app-section="gemini">\n',
    '  <h3>Gemini</h3>\n',
    '  <ol>\n',
    '    <li>Open <strong>Settings</strong> &gt; <strong>Connected Apps</strong> (or the connectors setting).</li>\n',
    '    <li>Choose <strong>Add a custom app</strong>.</li>\n',
    '    <li>Paste this address.\n', addr_box, '</li>\n',
    '  </ol>\n',
    '</section>\n',

    '<section class="setup-section" id="grok" data-app-section="grok">\n',
    '  <h3>Grok</h3>\n',
    '  <ol>\n',
    '    <li>Go to <strong>grok.com/connectors</strong>.</li>\n',
    '    <li>Choose <strong>New Connector</strong>, then <strong>Custom</strong>.</li>\n',
    '    <li>Paste this address and save.\n', addr_box, '</li>\n',
    '  </ol>\n',
    '</section>\n',

    '<section class="setup-section" id="perplexity" data-app-section="perplexity">\n',
    '  <h3>Perplexity</h3>\n',
    '  <ol>\n',
    '    <li>Open <strong>Settings</strong> &gt; <strong>Connectors</strong> &gt; <strong>Add custom connector</strong>.</li>\n',
    '    <li>Paste this address. Transport: Streamable HTTP. Auth: none.\n', addr_box, '</li>\n',
    '    <li>Enable the connector in a new chat.</li>\n',
    '  </ol>\n',
    '  <p class="setup-note">Custom connectors may need a paid Perplexity plan. Check your plan.</p>\n',
    '</section>\n',

    '<section class="setup-section" id="desktop" data-app-section="desktop">\n',
    '  <h3>Claude Desktop / Cursor</h3>\n',
    '  <ol>\n',
    '    <li>Open the app\'s MCP config file (Claude Desktop: <code>claude_desktop_config.json</code>; Cursor: MCP settings).</li>\n',
    '    <li>Add this, then restart the app.\n', json_box, '</li>\n',
    '    <li>Optional local path: if a desktop client cannot take a remote URL directly, see <a href="https://faers.mobi/mcp.md">faers.mobi/mcp.md</a> for the stdio <code>server.py</code> install.</li>\n',
    '  </ol>\n',
    '</section>\n',

    '<section class="setup-section" id="other" data-app-section="other">\n',
    '  <h3>Another app</h3>\n',
    '  <p>Some AI apps can add a connector when you ask in a chat. Paste this into a new chat:</p>\n',
    sentence_box, '\n',
    '  <p class="mt-3">If yours can\'t, look in its settings for &ldquo;connectors&rdquo; or &ldquo;MCP&rdquo; and add this address:</p>\n',
    addr_box, '\n',
    '</section>\n',

    '<h2 id="signin" class="mt-4">2. No sign-in needed</h2>\n',
    '<p>The server is public and needs no account, key, or sign-in. If your app asks how to sign in, choose <strong>None</strong> or <strong>No authentication</strong>.</p>\n',

    '<h2 id="permissions" class="mt-4">3. Let it search without asking</h2>\n',
    '<p>The server only reads public aggregate FAERS, VAERS, and ClinicalTrials.gov data. It can\'t see your files or change anything in your AI app.</p>\n',
    '<ul>\n',
    '  <li><strong>Claude:</strong> when it asks, choose <strong>Always allow</strong>, or set the connector\'s tools to <strong>Always allow</strong> in Connectors.</li>\n',
    '  <li><strong>ChatGPT:</strong> if it asks, choose <strong>Confirm</strong> (or allow).</li>\n',
    '  <li><strong>Others:</strong> if it asks, choose to allow it.</li>\n',
    '</ul>\n',
    '<p>To approve each call yourself, leave it on <strong>Needs approval</strong>.</p>\n',

    '<h2 id="ask" class="mt-4">Then ask</h2>\n',
    '<p>Start a new chat. If your app has a tools button by the message box, check <code>faers.mobi</code> is switched on. Then copy one of these to try it:</p>\n',
    '<div class="mb-2">', copy_box_html(q1, "Copy the question about Tzield and Nausea"), '<span class="setup-hyp">Hypothesis, not causation.</span></div>\n',
    '<div class="mb-2">', copy_box_html(q2, "Copy the question about semaglutide"), '<span class="setup-hyp">Hypothesis, not causation.</span></div>\n',
    '<div class="mb-2">', copy_box_html(q3, "Copy the question about Sanofi clinical trials"), '<span class="setup-hyp">Hypothesis, not causation.</span></div>\n',
    '<div class="mb-2">', copy_box_html(q4, "Copy the question about VAERS myocarditis reports"), '<span class="setup-hyp">Hypothesis, not causation.</span></div>\n',
    '<p class="mt-3">Signals are statistical patterns in spontaneous reports, not evidence of causation. Registry lists are not safety conclusions.</p>\n',
    '<p>Naming <code>faers.mobi</code> in your first question helps. After that, ask in your own words.</p>\n',

    '<h2 id="good-to-know" class="mt-4">Good to know</h2>\n',
    '<ul>\n',
    '  <li>The AI app writes the answer. Check numbers against the source link it gives, or against <a href="https://faers.mobi/signals">faers.mobi/signals</a>.</li>\n',
    '  <li><code>novel</code> means not matched in the cached FDA label text. It does not mean a previously unknown risk.</li>\n',
    '  <li>Developer docs: <a href="/mcp.md">/mcp.md</a>, <a href="/api">/api</a>, <a href="/llms.txt">/llms.txt</a>, <a href="/openapi.json">/openapi.json</a>.</li>\n',
    '  <li>Contact or problem reports: <a href="mailto:harlananelson@gmail.com">harlananelson@gmail.com</a> (see <a href="/accessibility">Accessibility</a>).</li>\n',
    '</ul>\n',
    '</article>\n',
    '<script>\n',
    '(function () {\n',
    '  var cards = Array.prototype.slice.call(document.querySelectorAll(".setup-card[data-app]"));\n',
    '  var sections = Array.prototype.slice.call(document.querySelectorAll(".setup-section[data-app-section]"));\n',
    '  var showAllBtn = document.getElementById("setup-show-all");\n',
    '  var statusEl = document.getElementById("copy-status");\n',
    '  var appIds = sections.map(function (s) { return s.getAttribute("data-app-section"); });\n',
    '  function selectApp(id, updateHash) {\n',
    '    if (appIds.indexOf(id) === -1) return false;\n',
    '    sections.forEach(function (s) { s.hidden = s.getAttribute("data-app-section") !== id; });\n',
    '    cards.forEach(function (c) {\n',
    '      if (c.getAttribute("data-app") === id) c.setAttribute("aria-current", "true");\n',
    '      else c.removeAttribute("aria-current");\n',
    '    });\n',
    '    if (showAllBtn) showAllBtn.hidden = false;\n',
    '    if (updateHash && history.replaceState) history.replaceState(null, "", "#" + id);\n',
    '    return true;\n',
    '  }\n',
    '  function showAll() {\n',
    '    sections.forEach(function (s) { s.hidden = false; });\n',
    '    cards.forEach(function (c) { c.removeAttribute("aria-current"); });\n',
    '    if (showAllBtn) showAllBtn.hidden = true;\n',
    '    if (history.replaceState) history.replaceState(null, "", location.pathname);\n',
    '  }\n',
    '  cards.forEach(function (card) {\n',
    '    card.addEventListener("click", function (ev) {\n',
    '      ev.preventDefault();\n',
    '      var id = card.getAttribute("data-app");\n',
    '      selectApp(id, true);\n',
    '    });\n',
    '  });\n',
    '  if (showAllBtn) showAllBtn.addEventListener("click", showAll);\n',
    '  function syncFromHash() {\n',
    '    var h = (location.hash || "").replace(/^#/, "");\n',
    '    if (appIds.indexOf(h) !== -1) selectApp(h, false);\n',
    '  }\n',
    '  window.addEventListener("hashchange", syncFromHash);\n',
    '  syncFromHash();\n',
    '  function announce(msg) {\n',
    '    if (!statusEl) return;\n',
    '    statusEl.textContent = "";\n',
    '    setTimeout(function () { statusEl.textContent = msg; }, 20);\n',
    '  }\n',
    '  function doCopy(text, btn) {\n',
    '    if (!navigator.clipboard || !navigator.clipboard.writeText) {\n',
    '      announce("Could not copy. Select the text and copy it.");\n',
    '      return;\n',
    '    }\n',
    '    navigator.clipboard.writeText(text).then(function () {\n',
    '      announce("Copied");\n',
    '      if (btn) {\n',
    '        var prev = btn.textContent;\n',
    '        btn.textContent = "Copied";\n',
    '        setTimeout(function () { btn.textContent = prev; }, 1500);\n',
    '      }\n',
    '    }, function () {\n',
    '      announce("Could not copy. Select the text and copy it.");\n',
    '    });\n',
    '  }\n',
    '  Array.prototype.slice.call(document.querySelectorAll(".copy-btn")).forEach(function (btn) {\n',
    '    btn.addEventListener("click", function (ev) {\n',
    '      ev.stopPropagation();\n',
    '      doCopy(btn.getAttribute("data-copy") || "", btn);\n',
    '    });\n',
    '  });\n',
    '  Array.prototype.slice.call(document.querySelectorAll(".copy-box")).forEach(function (box) {\n',
    '    box.addEventListener("click", function () {\n',
    '      var sel = window.getSelection ? String(window.getSelection()) : "";\n',
    '      if (sel) return;\n',
    '      doCopy(box.getAttribute("data-copy") || "", box.querySelector(".copy-btn"));\n',
    '    });\n',
    '  });\n',
    '})();\n',
    '</script>\n'
  )
}

twin_md <- function(title, line, path) {
  paste(
    paste0("# ", title),
    "",
    if (PORTFOLIO_LIVE) "Machine path: GET /pipeline?sponsor= and GET /portfolio?sponsor= on this site, GET https://faers.mobi/signals for FAERS signals, and GET https://vaers.globalpatientsafety.com/signals for VAERS signals." else "Machine path: GET /pipeline?sponsor= on this site, GET https://faers.mobi/signals for FAERS signals, and GET https://vaers.globalpatientsafety.com/signals for VAERS signals.",
    "",
    line,
    "",
    paste0("Full page: https://globalpatientsafety.com", path),
    "",
    "Signals are statistical patterns, not evidence of causation. Not medical advice.",
    "A pipeline report is a ClinicalTrials.gov registry fact, not a safety conclusion.",
    "",
    sep = "\n"
  )
}

build_machine_access <- function() {
  rows <- page_rows()
  build_robots()
  build_sitemap(rows)
  build_llms(rows)
  build_openapi()

  write_out("api.md", api_md())
  write_out("API.md", api_md())
  write_out("api.html", shell_page(
    "API — Global Patient Safety",
    if (PORTFOLIO_LIVE) "Documents GET /pipeline and GET /portfolio, including JSON, format=brief, and what an upstream outage returns."
    else "Documents GET /pipeline, including JSON, format=brief, and what a registry outage returns.",
    "/api",
    paste0(
      '<article class="container py-4">\n',
      '<h1>API</h1>\n',
      '<p>', esc(MACHINE_SENTENCE), '</p>\n',
      '<p>Registry facts from ClinicalTrials.gov. Not efficacy or safety conclusions. ',
      'FAERS signals are a different service: <a href="https://faers.mobi/api">faers.mobi/api</a>. ',
      'VAERS signals are a different service: <a href="https://vaers.globalpatientsafety.com/api">vaers.globalpatientsafety.com/api</a>.</p>\n',
      '<h2>GET /pipeline</h2>\n',
      '<p>At least one of <code>sponsor</code> or <code>drug</code> (alias: <code>intervention</code>) is required for JSON and for a brief. <code>sponsor</code> is trimmed and matched against the lead sponsor name (a family name that contains it counts; not expanded to other companies). <code>drug</code> matches trial interventions via ClinicalTrials.gov <code>query.intr</code>, including synonyms and brand names, and is echoed as <code>drug_query</code>.</p>\n',
      '<p><code>role</code> defaults to <code>lead</code>. <code>collaborator</code> is collaborator-only. <code>any</code> is lead or collaborator. For drug-only searches (no sponsor), <code>role</code> is ignored and each study row has <code>role: null</code>.</p>\n',
      '<p>With no <code>status</code>, the list is ongoing studies. <code>status=ALL</code> includes completed and stopped trials. <code>phase</code> is optional. <code>limit</code> defaults to 50 and stops at 200.</p>\n',
      '<p><code>format</code> is <code>json</code>, <code>brief</code> (text/plain), or <code>html</code>. With no format, a browser gets HTML and other clients get JSON.</p>\n',
      '<p><code>n_studies</code> is the registry total across all matching studies and stays stable across pages. <code>by_phase</code> and <code>by_status</code> cover all matching studies (<code>counts_of</code> is <code>"matching"</code>); multi-phase studies are counted once per phase in <code>by_phase</code>.</p>\n',
      '<p>An unknown sponsor or drug is HTTP 200 with <code>n_studies</code> 0. If ClinicalTrials.gov does not respond the status is 503. If it returns an error the status is 502. Those bodies contain no NCT ids.</p>\n',
      '<h2>Examples</h2>\n',
      '<pre tabindex="0">curl -sS \'https://globalpatientsafety.com/pipeline?sponsor=Sanofi\'\n',
      'curl -sS \'https://globalpatientsafety.com/pipeline?drug=isatuximab\'\n',
      'curl -sS \'https://globalpatientsafety.com/pipeline?sponsor=Sanofi&amp;drug=isatuximab&amp;role=any\'\n',
      'curl -sS \'https://globalpatientsafety.com/pipeline?sponsor=Sanofi&amp;role=any\'\n',
      'curl -sS \'https://globalpatientsafety.com/pipeline?sponsor=Sanofi&amp;format=brief\'</pre>\n',
      if (PORTFOLIO_LIVE) paste0(
      '<h2>GET /portfolio</h2>\n',
      '<p><code>sponsor</code> is matched as a substring of the Drugs@FDA application holder name (for example JANSSEN, not Johnson &amp; Johnson). It is not expanded to other companies.</p>\n',
      '<p>The list is that holder\'s NDA and BLA applications with a product marked Prescription or Over-the-counter, one row per active ingredient. Generics are not listed. <code>limit</code> defaults to 20 and stops at 100; <code>offset</code> pages.</p>\n',
      '<p>Each drug has a <code>state</code>: <code>signals</code>, <code>none_isolated</code>, <code>other_products_only</code>, <code>not_checked</code> (the last faers.mobi call failed) or <code>pending</code> (not checked yet). A page request never calls faers.mobi; a serial job fills a cache and <code>checked_at</code> says when.</p>\n',
      '<p>FAERS signals are statistical hypotheses per active ingredient across all manufacturers, not evidence of harm and not specific to that company\'s product. <code>n</code> is an overlapping-window sum, not a count of distinct reports. <code>novel</code> means not matched in the cached label text.</p>\n',
      '<pre tabindex="0">curl -sS \'https://globalpatientsafety.com/portfolio?sponsor=Sanofi\'\n',
      'curl -sS \'https://globalpatientsafety.com/portfolio?sponsor=Sanofi&amp;format=brief\'</pre>\n'
      ) else '',
      '<p><a href="/openapi.json">OpenAPI</a> · <a href="/mcp.md">MCP</a> · <a href="/chatgpt.md">ChatGPT</a> · <a href="/api.md">Markdown</a></p>\n',
      '</article>'
    )
  ))

  write_out("setup.md", setup_md())
  write_out("setup.html", shell_page(
    "Set it up — Global Patient Safety",
    "Add Global Patient Safety data (FAERS, VAERS, ClinicalTrials.gov) to Claude, ChatGPT, Gemini, Grok, Perplexity, Claude Desktop, or Cursor.",
    "/setup",
    setup_body_html()
  ))

  write_out("mcp.md", mcp_md())
  write_out("mcp.html", shell_page(
    "MCP — Global Patient Safety",
    "How to connect to the one hosted MCP server, which includes get_pipeline.",
    "/mcp",
    paste0(
      '<article class="container py-4">\n<h1>MCP</h1>\n',
      '<p>One hosted server, on faers.mobi. This site does not run a second one. Using an AI app? See <a href="/setup">Set it up</a> for step-by-step setup.</p>\n',
      '<p>URL: <a href="https://faers.mobi/mcp">https://faers.mobi/mcp</a>. Streamable HTTP. No API key.</p>\n',
      '<p>The tool <code>get_pipeline</code> takes a sponsor and calls ',
      '<code>GET /pipeline?format=json</code> on this site. Omitted role is lead sponsor. <code>role=any</code> includes collaborator-only trials. The result is a registry list, not a FAERS signal.</p>\n',
      '<p>VAERS tools on that same server: <code>get_vaers</code>, <code>vaers_search_vaccine</code>, <code>vaers_get_signal</code>, <code>vaers_get_profile</code>. ',
      'They call <a href="https://vaers.globalpatientsafety.com/signals">vaers.globalpatientsafety.com/signals</a>. ',
      'Docs: <a href="https://vaers.globalpatientsafety.com/api">vaers.globalpatientsafety.com/api</a>.</p>\n',
      '<p>Install notes for the FAERS tools on the same server: <a href="https://faers.mobi/mcp.md">faers.mobi/mcp.md</a>.</p>\n',
      '<pre tabindex="0">{ "mcpServers": { "faers-mobi": { "url": "https://faers.mobi/mcp" } } }</pre>\n',
      '</article>'
    )
  ))

  write_out("chatgpt.md", chatgpt_md())
  write_out("accessibility.md", access_md())
  write_out("accessibility.html", shell_page(
    "Accessibility — Global Patient Safety",
    "WCAG 2.1 Level AA target, partial conformance, exceptions, and a contact address.",
    "/accessibility",
    paste0(
      '<article class="container py-4">\n<h1>Accessibility</h1>\n',
      '<p>Target standard: WCAG 2.1 Level AA. Status: partial. Last review: 2026-10-10.</p>\n',
      '<p>This site has a skip link, one main landmark, a labelled pipeline form, tables with captions, and text colours chosen to clear 4.5:1.</p>\n',
      '<h2>Known exceptions</h2>\n<ul>\n',
      '<li>Some heat-map cells in older articles sit just under 4.5:1.</li>\n',
      '<li>Chart text alternatives are taken from the heading above the figure, not from an author-written fig-alt.</li>\n',
      '<li>Nobody has done a screen-reader pass yet.</li>\n',
      '<li>faers.mobi is a separate site and is not covered by this page.</li>\n</ul>\n',
      '<h2>Contact</h2>\n',
      '<p><a href="mailto:harlananelson@gmail.com">harlananelson@gmail.com</a>. We read that mailbox at least once a week.</p>\n',
      '</article>'
    )
  ))

  write_out("pipeline.md", twin_md(
    "Pipeline analysis",
    paste(
      "GET /pipeline?sponsor= or GET /pipeline?drug= (alias: intervention) returns ClinicalTrials.gov studies.",
      "by_phase and by_status cover all matching studies (counts_of is \"matching\"); n_studies stays stable across pages.",
      "format=brief is text/plain. format=html is the same page a browser shows.",
      "An unknown sponsor or drug is an empty list, not an error.",
      "If the registry is down the response is 502 or 503 and contains no NCT ids.",
      api_md(),
      sep = "\n"
    ),
    "/pipeline"
  ))
  if (PORTFOLIO_LIVE) write_out("portfolio.md", twin_md(
    "Portfolio safety",
    paste(
      "GET /portfolio?sponsor= returns one company's currently marketed NDA and BLA products",
      "from Drugs@FDA, with the top faers.mobi signals for each active ingredient.",
      "format=brief is text/plain. format=html is the same page a browser shows.",
      "Signals are per active ingredient across all manufacturers, not this company's product alone.",
      "pending and not_checked mean unknown, not no signals.",
      api_md(),
      sep = "\n"
    ),
    "/portfolio"
  ))
  write_out("index.md", twin_md(
    "Global Patient Safety",
    if (PORTFOLIO_LIVE) "Open tools for pharmacovigilance, plus a ClinicalTrials.gov pipeline report and a FAERS portfolio safety report for one company."
    else "Open tools for pharmacovigilance, plus a ClinicalTrials.gov pipeline report for one sponsor.",
    "/"
  ))
  write_out("articles.md", twin_md(
    "Articles",
    "Published signal analyses. Drafts are not on this site.",
    "/articles"
  ))
  for (row in rows) {
    md_name <- if (identical(row$path, "/")) "index.md" else paste0(sub("^/", "", row$path), ".md")
    dest <- file.path(OUT_DIR, md_name)
    if (file.exists(dest)) next
    write_out(md_name, twin_md(row$title, row$line, row$path))
  }
}
