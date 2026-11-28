# EGIIP – Eswatini Global Information Intelligence Platform (MVP)

**EGIIP** discovers, processes, organises, and presents publicly available information relating to the Kingdom of Eswatini from sources **anywhere in the world**. Coverage is not limited to African media: international reporting, research, government publications, maritime notices, business intelligence, and related signals are in scope.

The platform uses an **agent-led hybrid intelligence model**: automated collection and local News/Media agents can publish high-confidence coverage, while uncertain, low-quality, duplicate, or manually submitted items are routed to human oversight. Every agent decision is recorded for audit.

> **Automated publication is not independent verification.** Public briefs link to their original publishers; admins can review agent decisions, feature stories, or unpublish them.

---

## Features (MVP)

| Area | Capability |
|------|------------|
| Acquisition | Scheduled RSS collection, source registry, live query-time news discovery, manual URL submission, collection history |
| News Agent | Local relevance and quality scoring, readable brief, key points, keyword/category suggestions, duplicate and low-quality routing |
| Media Agent | Selects a safe publisher/feed/OG image URL when available; uses a designed placeholder otherwise |
| Publication | High-confidence, high-quality, directly relevant live-source items can auto-publish; uncertain and manual items enter oversight |
| Human oversight | Exception queue, agent decision log, feature/unpublish controls, verification records, audit log |
| Public portal | Editorial lead story, trending topics, rich image cards, search, story briefs, key points, entities and related stories |
| Admin | Platform overview, collection/source health, review queue, story oversight and platform stats |
| Security | JWT auth, RBAC (Administrator / Analyst / Public), password hashing, SSRF-safe URL checks |
| Ops | Docker Compose, Celery workers, Redis, PostgreSQL |

The application does not seed fictional stories or placeholder feeds. Startup removes legacy sample records and registers live RSS feeds plus clearly identified manual-only social/site references.

---

## Quick start

### Prerequisites

- Docker and Docker Compose v2+
- ~4 GB free disk for images and volumes

### Start

Create a local `.env` and set a unique administrator password before the first start:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and set `ADMIN_PASSWORD` to a strong, unique value and `SECRET_KEY` to a new random value. Compose publishes the web app, PostgreSQL and Redis on loopback only by default. The web app uses port `8001` by default here because port `8000` is already occupied; change `EGIIP_PORT` in `.env` if needed.

```bash
cd EGIIP-MVP
docker compose up --build
```

On first start the API container:

1. Waits for PostgreSQL and Redis
2. Creates database tables
3. Seeds the configured administrator, removes old sample data, and idempotently registers the live feeds and manual references below
4. Serves the API and frontend on **http://localhost:8001





Celery workers and Beat run as separate Compose services. After changing Python dependencies, rebuild all services with `docker compose build api worker beat`.

There are no shipped default passwords or seeded analyst accounts. The first administrator is created from `ADMIN_EMAIL` and `ADMIN_PASSWORD`; create additional accounts through **Admin → Users**. Existing database volumes retain accounts from earlier runs. Set a new `ADMIN_PASSWORD` in `.env` and restart the API to rotate the configured administrator’s password; older analyst accounts must be reviewed or disabled separately before exposing a deployment beyond the local machine.

### Useful URLs

| URL | Description |
|-----|-------------|
| http://localhost:8001/ | Public discovery portal |
| http://localhost:8001/search | Global search |
| http://localhost:8001/login | Sign in |
| http://localhost:8001/admin | Admin dashboard |
| http://localhost:8001/admin/review | Human review queue |
| http://localhost:8001/api/docs | OpenAPI documentation |
| http://localhost:8001/api/health | Health check |

---

## End-to-end workflow

1. Sign in and open **Admin → Sources**. On first startup, live RSS feeds are registered as active sources; social pages without an open feed are listed as manual references and are not scraped. You may also register a vetted public RSS/Atom URL.
2. Click **Collect now** beside an active RSS source to enqueue a one-off run. The API returns JSON with `status`, `source_id`, and Celery `task_id`; inspect outcomes and fetch errors in **Admin → Collection**. Celery Beat checks active RSS sources every five minutes and respects each source's fetch interval.
3. The worker fetches and parses the feed, checks URLs and robots.txt, and extracts a short page excerpt when allowed. It stores fetched metadata and limited excerpts, then queues NLP, relevance, and duplicate processing.
4. The News Agent scores relevance, metadata quality and confidence, and records the decision in the audit log. High-confidence live-source stories become `approved` with an `auto_published_at` timestamp; uncertain or manual submissions become `pending_review`; low-relevance and duplicate records are archived.
5. Monitor **Admin → Dashboard** for platform statistics. Use **Admin → Collection** for source health and collection runs, and the audit log for agent decisions. The **Review queue** is for items that need judgment, not a required step for every story. An analyst can check the original source and approve, reject or archive an exception. Admins can feature or unpublish published stories.
6. Only `approved` articles appear in public listing, search, trending and story pages. Each story displays its publisher name and links to the original report; aggregator feeds are identified as discovery sources in the source registry.

When a search is filtered by words, section, or relevance, Explore checks current public news results as well as saved reporting and merges them without duplicate links. The search bar includes multi-token keyword matching, recognizes accredited media publishers, and maps queries mentioning relevance (e.g. “incidental” or “news and information incidental”) to connection filters rather than failing on rigid verbatim phrase matches. Unfiltered Explore shows the saved briefing, and falls back to live Eswatini news if it has no saved stories. Quick section pills let readers immediately browse Politics, Economy, Technology, Education, Sports, Youth, and Breaking & Shocking News. Opportunity searches (youth, jobs, scholarships, grants, training, tenders, events) contextually reveal location and application deadline filters ("Closing by"), keeping the main news search clean and intuitive. Each result clearly credits its original publisher. Search terms query public discovery feeds while respecting publisher robots policies.

### Agent decisions and media

The News Agent currently runs locally; external LLM access is not required. Its publication thresholds are configurable with `AUTO_PUBLISH_MIN_RELEVANCE` (0.65), `AUTO_PUBLISH_MIN_CONFIDENCE` (0.78), `AUTO_PUBLISH_MIN_QUALITY` (0.65), and `NEEDS_REVIEW_MIN_RELEVANCE` (0.35). High scores are an automation signal, not a claim that the report has been fact-checked. Inspect the decision history under **Admin → Audit** and unpublish a story if an issue is found.

The Media Agent selects only safe image URLs supplied by a feed or public page metadata. It does not download, mirror, or bypass access controls for images. Attribution is shown where available; missing or failed images fall back to EGIIP placeholder artwork. EGIIP stores summaries, limited excerpts, metadata and source links rather than republishing full articles.

Manual URL submission is available to authenticated users via `POST /api/v1/admin/submit-url`.

### Registered live feeds and publisher references

EGIIP tracks reporting from all major, established Eswatini media publishers and reputable international desks. Official media outlets are recognized and accredited in the source registry:

| Publisher / Source | Category / Channel | Link & Access Mode |
|--------------------|--------------------|-------------------|
| Times of Eswatini | National Daily Newspaper | [RSS Feed](https://times.co.sz/feed/) / [Website](https://times.co.sz/) / [Facebook](https://www.facebook.com/TimesOfSwaziland/) |
| Eswatini Observer | National Daily Newspaper | [RSS Feed](https://www.eswatiniobserver.com/feed/) / [Website](https://www.eswatiniobserver.com/) / [Facebook](https://www.facebook.com/EswatiniObserver) |
| Independent News Eswatini | Independent News Publication | [Website](https://independentnews.co.sz/) / [Facebook](https://www.facebook.com/independentnewseswatini/) |
| Eswatini Financial Times | Business & Financial Intelligence | [Website](https://eswatinifinancialtimes.africa/) / [Facebook](https://www.facebook.com/eswatinifinance/) |
| Inside Business Eswatini | Commerce, Trade & Corporate News | [Website](https://insidebiz.co.sz/) / [Facebook](https://www.facebook.com/insidebizeswatini/) |
| Swaziland News | Investigative & Current Affairs | [Website](https://swazilandnews.co.za/) / [Facebook](https://www.facebook.com/sdnapp/) |
| Eswatini Positive News | Constructive & Community Media | [Website](https://eswatinipositivenews.online/) / [Facebook](https://www.facebook.com/eswatinipositivenews/) |
| JTM Media Network | Digital Broadcasting & News | [Website](https://jtmmedianetwork.com/) / [Facebook](https://www.facebook.com/jtmmedianetwork/) |
| The Nation Magazine Eswatini | Monthly Investigative Journal | [Website](https://thenation.co.sz/) / [Facebook](https://www.facebook.com/thenationmagazineswaziland/) |
| Tertiary Hub News | Education & Youth Opportunities | [Website](https://tertiaryhub.co.sz/) / [Facebook](https://www.facebook.com/tertiaryhubeswatini/) |
| Culture Magazine Eswatini | Arts, Heritage & Youth Culture | [RSS Feed](https://eswaculturemagazine.blogspot.com/feeds/posts/default?alt=rss) / [Website](https://eswaculturemagazine.blogspot.com/) |
| Royal Science and Technology Park | Science & Tech Innovation Hub | [Website](https://rstp.org.sz/) / [LinkedIn](https://www.linkedin.com/company/royal-science-and-technology-park/) |
| Deutsche Welle — English news | International Desk | [RSS](https://rss.dw.com/rdf/rss-en-all) |
| Bing News — Global Monitoring | Worldwide Discovery Aggregator | Eswatini, Current Affairs, Economy, Science, and Health feeds |

The source registry is seeded idempotently by `backend/app/utils/seed.py`. All recognized national media are marked as accredited publishers. Automated collection processes live feeds and discovery streams while respecting publisher terms and robot policies; external social and web profiles serve as reference and verification records.

### Trigger and approve through the API

After signing in, use the access token from `POST /api/v1/auth/login`:

```bash
curl -X POST http://localhost:8001/api/v1/admin/sources/1/collect \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN"
```

Inspect outcomes in `GET /api/v1/admin/collection-runs` and review items in the admin UI or `GET /api/v1/admin/review/queue`. Approve an item with:

```bash
curl -X POST http://localhost:8001/api/v1/admin/review/articles/ARTICLE_ID \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"decision":"approved","relevance_confirmed":true}'
```

Collection queues processing; publication depends on the News Agent decision. Public article endpoints always filter to `APPROVED`.

---

## Project structure

```
EGIIP-MVP/
├── backend/
│   ├── app/
│   │   ├── api/          # FastAPI routes & deps
│   │   ├── core/         # config, security, database
│   │   ├── models/       # SQLAlchemy models
│   │   ├── schemas/      # Pydantic schemas
│   │   ├── services/     # collection, NLP, relevance
│   │   ├── tasks/        # Celery tasks
│   │   ├── utils/        # seed script
│   │   └── main.py
│   ├── tests/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── pytest.ini
├── frontend/
│   ├── static/css|js
│   └── templates/        # public, admin, auth HTML
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## Configuration

Copy `.env.example` to `.env` before first startup and configure unique credentials. Existing account passwords are not changed automatically when environment values change.

Important variables:

- `SECRET_KEY` – JWT signing key
- `DATABASE_URL` – PostgreSQL connection string
- `CELERY_BROKER_URL` / `REDIS_URL`
- `ADMIN_EMAIL` / `ADMIN_PASSWORD` – required to create the first administrator; never use a shared or publicly known password

---

## Testing

Unit tests (relevance, NLP, security, URL safety) can be run inside the API container:

```bash
docker compose exec api sh -c "cd /app/backend && pytest -q"
```

Or locally (with dependencies installed and `PYTHONPATH` set):

```bash
cd backend
pip install -r requirements.txt
pytest -q
```

Integration tests that require a live database are exercised by the seed + manual workflow after `docker compose up`.

---

## Architecture notes

- **Modular monolith** with Celery workers for collection and processing.
- **PostgreSQL** holds users, sources, articles, entities, verification records, audit logs.
- **spaCy** is used when the model is available; the system falls back to heuristic NER and extractive summarisation if not.
- External article bodies are treated as **untrusted**. Only metadata, limited excerpts, summaries, and outbound links are stored — not full republication of copyrighted text.
- Stored page excerpts are capped at 3,000 characters by default. Collection refuses non-http(s), private/reserved hosts, unsafe redirects, and pages disallowed by robots.txt, and applies request timeouts, response-size caps, and a per-host delay.

---

## Limitations (honest MVP scope)

- Live RSS collection depends on reachable public feeds; the portal remains empty until real stories have been collected and processed.
- Scrapy is available in the stack design but the MVP path uses **feedparser + httpx** for RSS. Extending to full-page scrapers should still respect robots.txt and terms.
- Entity relationship graph UI (Cytoscape) is prepared for extension; the MVP exposes entity lists via API and simple public pages.
- No production TLS, rate-limit gateway, or multi-region deployment is configured — use a reverse proxy and hardened secrets for real deployments.
- Database backups: use standard `pg_dump` against the `db` service volume.

---

## Troubleshooting

| Symptom | Action |
|---------|--------|
| API not reachable | `docker compose ps` and `docker compose logs api` |
| Seed / login fails | Ensure `db` is healthy; recreate volume `docker compose down -v && docker compose up --build` |
| Collect button reports queue unavailable | Check `docker compose ps -a`, then `docker compose logs worker redis`; rebuild after dependency changes with `docker compose build api worker beat && docker compose up -d` |
| Browser says API response is not JSON | API errors now return JSON; inspect `docker compose logs api` for the request path and traceback. Check database health and the JSON `detail` response rather than parsing a server error page. |
| Collection run failed | Open **Admin → Collection** and inspect the error; check feed reachability, robots.txt, DNS, and outbound access. Failed fetches are logged and are not reported as successful. |
| spaCy model missing | The app uses its built-in heuristic NER fallback; install `en_core_web_sm` separately if a local model is required |
| Port 8000 in use | Change host port mapping in `docker-compose.yml` |

---

## License & ethics

This MVP is provided for research and demonstration. Operators must:

- Respect website terms, robots.txt, rate limits, and copyright.
- Never bypass authentication or paywalls.
- Confirm Bing News RSS/search terms permit the intended use before public or commercial deployment; it is currently a discovery service, not a publisher.
- Treat automated relevance and confidence scores as triage signals, not verified truth. Monitor auto-publications and act on corrections promptly.

© EGIIP MVP contributors.
