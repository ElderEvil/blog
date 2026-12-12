# Blog

Personal blog powered by [Wagtail](https://wagtail.org/), deployed on k3s at [blog.evillab.tech](https://blog.evillab.tech).

## Stack

- **Python 3.13** + **Django 6.0** + **Wagtail 8.1**
- **uv** for package management, **ruff** for linting/formatting
- **SQLite** (WAL mode) for data, **Whitenoise** for static files in production
- **Docker** + **k3s** (Traefik ingress, cert-manager TLS)
- **wagtail-mcp** exposes the v3 API as MCP tools at `/mcp/` (tailnet only)

The Wagtail v3 API is available at `/api/v3/` for token-authenticated CMS automation;
`/api/v3-preview/` still answers but redirects there. See
[Hermes publishing](docs/hermes-publishing.md).

`/api/v2/`, `/api/blog/`, and `/api/images/` are deprecated compatibility endpoints. Their
responses include a `Deprecation: true` header and point to the v3 API documentation.

## Local development

```bash
# Install dependencies and create venv
uv sync

# Run migrations
uv run manage.py migrate

# Create admin user
uv run manage.py createsuperuser

# Start dev server
uv run manage.py runserver
```

Open http://localhost:8000/admin to access the Wagtail admin.

### Code quality

```bash
uv run ruff check .     # lint
uv run ruff format .    # format
```

`make lint`, `make format`, and `make check` wrap the same commands; `.pre-commit-config.yaml` runs
ruff and the formatter on staged files.

## Page structure

The site uses a Wagtail page tree:

- **HomePage** (1 instance, root) — intro text, links to blog index
- **BlogIndexPage** — lists published blog posts, newest first
- **BlogPage** — individual post with date, intro, and a StreamField body supporting headings, rich text, images, embeds, and code blocks

## Configuration

All settings are driven by environment variables. See `.env.example` for available options.

| Variable | Default | Description |
|---|---|---|
| `DJANGO_SECRET_KEY` | (insecure dev key) | Django secret key |
| `DJANGO_DEBUG` | `true` | Debug mode (set to `false` in prod) |
| `DJANGO_ALLOWED_HOSTS` | `*` | Comma-separated hostnames |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `http://localhost:8000` | Comma-separated origins |
| `WAGTAIL_SITE_NAME` | `Elder.Evil` | Site name in Wagtail admin, tabs, and feed titles |
| `WAGTAILADMIN_BASE_URL` | `http://localhost:8000` | Base URL for admin notifications |
| `DATABASE_DIR` | `./data` | SQLite database directory |
| `MEDIA_DIR` | `./data/media` | Uploaded media directory |

## Deployment (k3s)

Three GitHub Actions workflows, the same shape as falloutProject but smaller.

| Workflow | Trigger | Does |
|---|---|---|
| `ci.yml` | every push and PR | ruff, `manage.py check`, migration drift, `collectstatic`, tests, image build (no push) |
| `build.yml` | tag `vX.Y.Z` | builds and pushes `ghcr.io/elderevil/blog:<tag>` + `:latest` with the workflow's `GITHUB_TOKEN`; fails if the tag and `pyproject.toml` disagree |
| `deploy.yml` | manual dispatch with `image_tag` | verifies the image exists, `kubectl set image` over SSH, rollout status, optional migration, then smoke-tests `/`, `/sitemap.xml`, `/robots.txt`, `/feed/` and rolls back on failure |

Required repository secrets: `HETZNER_HOST`, `HETZNER_USER`, `HETZNER_SSH_KEY`. The registry needs none: images go to GHCR and are pushed with the automatic `GITHUB_TOKEN`. The GHCR package must be public once (Package settings → Change visibility), otherwise the node needs an `imagePullSecret`.

Release:

```bash
# bump pyproject version, commit, then
git tag v0.8.0 && git push origin v0.8.0     # build.yml publishes the image
gh workflow run deploy.yml -f image_tag=v0.8.0
```

The runner never builds anything: it SSHes in as `elder` and runs `kubectl`
under that user's kubeconfig. Nothing on the host requires root any more —
root was only ever needed to import images into containerd by hand.

### Manual fallback

```bash
kubectl -n blog set image deploy/blog blog=ghcr.io/elderevil/blog:v0.8.0
kubectl -n blog rollout status deploy/blog
kubectl -n blog exec deploy/blog -- uv run manage.py migrate
```

The k8s setup expects:
- **Traefik** as the ingress controller (default in k3s)
- **cert-manager** with a `letsencrypt-prod` ClusterIssuer for TLS
- A **PersistentVolumeClaim** `blog-data` (10Gi) for SQLite and media files
- A **nightly backup** (`k8s/cronjob-backup.yaml`) copying the SQLite file to RustFS

## Discovery and machine readers

| Endpoint | Purpose |
|---|---|
| `/sitemap.xml` | every live page, `lastmod` from the last publish |
| `/robots.txt` | allows the site, hides admin, APIs and search, names the sitemap |
| `/feed/` | Atom feed of the 20 newest posts |
| `/api/v3/` | Wagtail write API (was `/api/v3-preview/`, now a redirect) |
| `/mcp/` | wagtail-mcp, bearer-token auth, tailnet only |
| `/healthz` | liveness and readiness probe (also checks SQLite answers) |