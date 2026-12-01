# 03-curl: a Linux shell with curl

The lab for lesson 21,
[curl for Beginners: Test Any API From Your Terminal](https://abhishekkothari.in/courses/networking-fundamentals/curl-for-beginners.html).
It opens a Linux shell in a container built from Debian 13.8 (slim) with `curl` 8.14.1, the `ca-certificates`
bundle curl needs to check HTTPS servers, and `dig` and `nslookup` for DNS checks. You fetch a page and read its
status code and headers, print only the status, follow a redirect, set a time limit, and send JSON to a test API
that echoes it back.

**Ports:** this lab publishes no port, so nothing on your laptop listens for connections. The shell only makes
requests out: HTTPS to port 443 (and plain HTTP to port 80) on `example.com` and `httpbin.org`, a free public test
service that needs no sign-up.

On Linux or macOS you can also type the same commands in your own terminal: both have `curl`. Your version may be
older or newer than 8.14.1, so a few `-v` lines may be worded differently. Windows 10 and later have `curl.exe`, but
Command Prompt and PowerShell treat the single quotes in these commands differently, so use the lab shell there.

## Files

| File | What it does |
| --- | --- |
| `compose.yaml` | One service, `lab`, built from the `Dockerfile`, with the host name `lab` and an interactive terminal |
| `Dockerfile` | `debian:13.8-slim` plus the `curl`, `ca-certificates` and `bind9-dnsutils` packages; starts `bash` |

## Start

```sh
cd 03-curl
docker compose run --rm lab
```

The first run builds the image, which takes a minute or so. You should see a prompt like `root@lab:~#`. Every
command below is typed at that prompt. `--rm` removes the container when you leave the shell.

## Check that it works

```sh
curl -s -o /dev/null -w '%{http_code}\n' https://example.com
```

You should see `200` and nothing else: `-s` hides the progress meter, `-o /dev/null` throws the page away, and
`-w '%{http_code}\n'` prints the status code. `000` means no reply came at all: run `curl -v https://example.com`
to see where it stopped.

## The lesson's commands

```sh
curl https://example.com                          # the page's HTML
curl -i https://example.com                       # status line and headers, then the HTML
curl -I https://example.com                       # a HEAD request: headers only
curl -v https://example.com                       # every step: * notes, > sent, < received
curl -o page.html https://example.com             # save the body to page.html
curl -i https://httpbin.org/redirect/1            # a 302 whose location header points to /get
curl -L https://httpbin.org/redirect/1            # follow it to /get
curl --max-time 2 https://httpbin.org/delay/5     # give up after 2 seconds
curl -i https://httpbin.org/get                   # JSON describing your request
curl -X POST -H 'Content-Type: application/json' -d '{"a":1}' https://httpbin.org/post
curl https://no-such-host.invalid                 # a name that cannot exist
```

You should see, in order: HTML starting `<!doctype html>`; the same HTML after a status line such as `HTTP/2 200`
and headers such as `content-type: text/html`; the status line and headers with no HTML; lines starting with `*`,
`>` and `<` before the HTML; a progress meter and a new file, `page.html` (check it with `ls -l page.html`); a
`302` status line with a `location` header pointing to `/get`; JSON ending with `"url": "https://httpbin.org/get"`;
`curl: (28) Operation timed out after 2002 milliseconds with 0 bytes received` after about 2 seconds (the
milliseconds vary); a `200` status line, `content-type: application/json` and JSON with your request's headers;
JSON that holds `"data": "{\"a\":1}"` and `"json": {"a": 1}` (spread over several lines); and
`curl: (6) Could not resolve host: no-such-host.invalid`.

To time each step, print curl's timers (seconds from the start of the request):

```sh
curl -s -o /dev/null -w 'dns %{time_namelookup}\nconnect %{time_connect}\ntls %{time_appconnect}\nfirst byte %{time_starttransfer}\n' https://example.com
```

You should see four lines, `dns`, `connect`, `tls` and `first byte`, each with a number of seconds such as
`0.012034`, every one larger than the one before.

## Stop and clean up

```sh
exit                              # leave the shell; --rm removes the container (and page.html with it)
docker compose down -v            # remove the lab's network
docker compose down --rmi local   # also delete the image the lab built
```

## Troubleshooting

- **`Cannot connect to the Docker daemon`:** start Docker Desktop (or the Docker service on Linux), then run
  `docker compose run --rm lab` again.
- **`curl: (6) Could not resolve host: example.com`:** the container cannot reach a DNS server. Check that your
  laptop is online and turn off a VPN that blocks outside DNS; `dig example.com` in the shell shows what DNS says.
- **`curl: (60) SSL certificate problem` on an office or school network:** a proxy there may decrypt HTTPS with
  its own certificate, which the lab does not trust. Try another network, such as a phone hotspot. Do not add
  `-k`, which turns certificate checks off.
- **httpbin.org answers `502` or `503`, or times out:** it is a free public service and is sometimes busy. Wait a
  minute and try again.
- **`"json": null` in the POST reply:** httpbin could not read the body as JSON. Check that the
  `-H 'Content-Type: application/json'` part is there and that the JSON sits inside single quotes.
