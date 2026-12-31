# Deployment

FiBoard is a single-user, local-first tool and has no login yet. The
default bind is localhost; for access from elsewhere, put an
authenticating reverse proxy in front and keep FiBoard itself reachable
only through it. Anyone who can reach the FiBoard port directly can read
your ledger — never publish it on a public interface as-is.

## Docker

An image is published to the GitHub Container Registry:
`ghcr.io/jonahar/fiboard` (`latest` for releases, `edge` for the current
`main`). Mount your ledger directory read-only and publish the port on
localhost:

```bash
docker run -d --name fiboard \
  -p 127.0.0.1:8765:8765 \
  -v "$PWD/ledger:/ledger:ro" \
  ghcr.io/jonahar/fiboard:latest /ledger/ledger.beancount
```

Then open <http://127.0.0.1:8765>. The ledger path is the container
argument; any FiBoard CLI flags can precede it, e.g.
`--prefix /fiboard /ledger/main.beancount` to serve under a sub-path
behind a reverse proxy (see below). `fiboard.toml` is read from next to
the ledger file inside the mount, as usual. A ready-made
[`docker-compose.yml`](../docker-compose.yml) is in the repo root.

**Security:** inside the container FiBoard binds all interfaces so the
published port works; what protects it is how you publish that port.
Keep the `127.0.0.1:` host binding (or don't publish the port at all and
let a reverse proxy on the same Docker network reach it), and put an
authenticating proxy in front for access from elsewhere.

### Ledgers whose plugins need extra Python packages

The stock image contains only FiBoard's own dependencies. If your ledger
plugins import other packages, build a small derived image:

```dockerfile
FROM ghcr.io/jonahar/fiboard:latest
USER root
RUN pip install --no-cache-dir some-plugin-dependency
USER fiboard
```

and point FiBoard at your plugin code with `--python-path` (the ledger
directory is already on the path automatically), e.g. as the container
argument: `--python-path /ledger /ledger/ledger.beancount`. See
[configuration.md](configuration.md#ledgers-with-python-plugins).

## Behind a reverse proxy

For server deployment, let the proxy handle authentication and keep
FiBoard bound to localhost (the default) so the proxy is the only way
in — `--allow-insecure-remote` is not needed for this setup.

To mount FiBoard on a sub-path of a shared origin (for example
`https://example.com/fiboard/`), start it with `--prefix`:

```bash
uvx fiboard --prefix /fiboard path/to/your-ledger.beancount
```

The whole app — pages, assets, API, redirects — then lives under
`/fiboard/*`. The only route outside the prefix is `GET /`, which
redirects (307) to `/fiboard/<default_page>`. The proxy must
forward the path **unchanged** (no stripping): FiBoard expects to see
the full prefixed path, the same contract as Fava's `--prefix`. With
nginx, for example:

```nginx
# Bare /fiboard (no trailing slash) -> /fiboard/
location = /fiboard {
    return 307 /fiboard/;
}

location /fiboard/ {
    # Authentication goes here: auth_basic, auth_request, an SSO
    # module, or whatever your proxy provides. The proxy is the gate.
    proxy_pass http://127.0.0.1:8765;  # no URI part: path forwarded as-is
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
}
```

Redirects FiBoard emits are path-only, so they stay correct behind a
TLS-terminating proxy; sending `X-Forwarded-Proto`/`Host` as above is
still good practice for logs and future absolute URLs. Without
`--prefix`, FiBoard serves at the origin root, which also works behind a
proxy on its own subdomain.

**Allowed hosts:** as a DNS-rebinding guard, FiBoard only answers
requests whose `Host` is `localhost` (or a `*.localhost` name), an IP
literal, or an allowlisted domain; anything else gets a 400 explaining
how to allowlist it. A proxy forwarding a domain `Host` (as in the
nginx example above) therefore needs that domain allowlisted:

```bash
uvx fiboard --allowed-host example.com path/to/your-ledger.beancount
# or, e.g. in Docker Compose:
#   environment:
#     FIBOARD_ALLOWED_HOSTS: example.com
```

`--allowed-host` is repeatable and `*.example.com` matches subdomains;
`FIBOARD_ALLOWED_HOSTS` takes a comma-separated list. Direct access by
IP (LAN, Tailscale) needs no allowlist entry. API writes additionally
require a custom header the web UI sends, so other websites cannot
trigger a ledger reload cross-site.

## Install as an app

FiBoard ships a web app manifest, so when it is served over HTTPS (for
example behind the proxy above) a browser can install it as a standalone
app — on Android, Chrome's **Install** option; elsewhere, the browser's
add-to-home-screen / install equivalent. The manifest's URLs are
relative, so the installed app is scoped to wherever FiBoard is mounted
(the origin root, or the `--prefix` sub-path) and opens on the default
page. There is deliberately no service worker: nothing is cached for
offline use, and every launch talks to the server as usual.

One proxy caveat: browsers fetch the manifest without cookies by
default, so FiBoard links it with `crossorigin="use-credentials"` to
keep installation working behind an authenticating proxy.
