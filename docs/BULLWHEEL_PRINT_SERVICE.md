---
title: USB Print Service
parent: Operations
nav_order: 2
---

# USB Print Service

The **Bullwheel USB Print Service** is a separate Windows program. It runs on a computer with a USB Zebra
printer, receives finished ZPL from Bullwheel and passes it to the printer unchanged. Its code and releases
are in [their own repository](https://github.com/Barries-Development-Team/Bullwheel-USB-Print-Service).

This page is the contract between the two: read it before changing either side. To install the service, use the
[Remote USB Printing](guides/remote-usb-printing.md) guide.

| Label Printer connection | Who connects | How |
|---|---|---|
| **USB** | The Bullwheel **server** | Raw TCP, port **9100** |
| **Browser** | The user's **browser**, on the same computer | HTTP `POST http://127.0.0.1:9110/print` |

"Must" marks what Bullwheel relies on, or what keeps the service safe.

## The program

- A tray application, distributed as one `.exe`. Only one copy can run per computer, and it runs only while
  its user is signed in.
- *Start with Windows* writes a per-user Run registry entry holding the program's path. Don't also put it in
  the Startup folder, or a second copy starts and shows an error.
- Settings and the log are in `%APPDATA%\Bullwheel\USB Print Service\` (`settings.json` and
  `usb_print_service.log`).
- The tray menu sets the target printer and the allowed origins, and both take effect at once. A
  `printer_mapping`, for a computer with several Zebra printers, can only be edited in `settings.json`, and
  needs a restart.
- It must send each job to the Windows spooler whole, as **RAW** UTF-8 data, so that jobs never mix.

## USB: raw TCP on port 9100

The server treats the service as if it were a network printer.

- The service must listen on the computer's network address, not only on `127.0.0.1`. Windows Firewall
  must allow port 9100 from the Bullwheel server, and only from there where practical.
- The computer needs a fixed address (a static IP or DHCP reservation). It goes in the Label Printer's
  *Connected Computer Address*.

**Print job.** The server connects, sends every label at once and closes the connection. The service must
read until the connection closes and print what it received as one job. The server never reads a reply,
so any later failure is visible only in the service's log.

**Test Connection.** The server sends only `~HS` (Zebra's status query) and waits for a reply until the
printer's *Connection Timeout*, 5 seconds by default. The service must accept this without failing. It sends
no reply, so Bullwheel reports the printer as reachable but cannot see paper out, paused or an open
printhead.

## Browser: HTTP on 127.0.0.1:9110

The browser sends the job straight to the service on its own computer. The service must listen **only** on
`127.0.0.1`. Plain HTTP works from the HTTPS site, because browsers trust that address.

### Request

```
POST /print HTTP/1.1
Host: 127.0.0.1:9110
Origin: https://<bullwheel host>
Content-Type: application/json

{"printer_name": "Front Desk", "media_type": "Direct Thermal", "dpi": 203, "zpl": "^XA...^XZ"}
```

| Field | Type | Meaning |
|---|---|---|
| `printer_name` | string | The Label Printer the user chose |
| `media_type` | string or null | `Direct Thermal`, `Thermal Transfer`, or null if not set |
| `dpi` | integer | The resolution the label was laid out for |
| `zpl` | string | Every label in the job, with copies already included |

The service must ignore fields it does not know, so that Bullwheel can add more.

**Choosing the Windows printer:** use the mapping for `printer_name`, then the default printer, and
otherwise fail with `404`. One Browser printer record can be used on many computers, and each computer
maps it to its own printer.

### Response

| Outcome | Status |
|---|---|
| Handed to the spooler | Any `2xx` |
| Malformed JSON, a missing field or empty `zpl` | `400` |
| Origin not allowed | `403` |
| No Windows printer for this job, or a path other than `/print` | `404` |
| Content type is not `application/json` | `415` |
| Unexpected error | `500` |
| Printer offline or spooler error | `503` |

- Bullwheel treats any `2xx` as printed. For anything else it shows the status and the response body, so
  the body must be one short, plain-text sentence that staff can act on.
- Bullwheel sets no time limit, so the service should answer within a few seconds, once the job is spooled.

### Access from the browser

The Bullwheel page and the service have different origins, so the browser first sends an `OPTIONS`
request. The service must answer it with `204` and:

```
Access-Control-Allow-Origin: <the request's Origin, if allowed>
Access-Control-Allow-Methods: POST
Access-Control-Allow-Headers: Content-Type
Access-Control-Max-Age: 600
Vary: Origin
```

Every `POST` response, including errors, must also carry `Access-Control-Allow-Origin` and `Vary`.
Otherwise the browser hides the error and Bullwheel can only say the service could not be reached.

**Local network permission.** From version 142, Chrome asks the user for permission before a website may
contact their own computer or network. If a user declines, printing fails as if the service were not
running. They must then allow it in the site's settings. This prompt replaced Private Network Access, so
the `Access-Control-Allow-Private-Network` header the service still sends is no longer needed. See
[Chrome's announcement](https://developer.chrome.com/blog/local-network-access).

### Security

Without these checks, any website a user visits could print to their printer. The service must:

- keep a list of allowed origins, which starts empty: the production site, and
  `http://barriesdev.localhost:8000` on a development computer
- return the `Origin` only when it is on the list, and never `*`
- refuse a `POST` from any other origin with `403`, without printing. The browser rules alone do not stop
  the request from arriving
- refuse any content type other than `application/json`, which could skip the `OPTIONS` check

## Testing an installation

**USB**

- [ ] A job with several labels and quantities prints every label once.
- [ ] *Test Connection* reports the printer as reachable.
- [ ] The Bullwheel server can reach port 9100.

**Browser**

- [ ] Printing from the production site works.
- [ ] With the service stopped, Bullwheel shows its *Print Service Unavailable* message.
- [ ] With the printer unplugged, Bullwheel shows the service's own message.
- [ ] Another computer cannot reach port 9110.
- [ ] A `POST` from another origin gets `403`, and one sent as `text/plain` gets `415`. Neither prints.

**Both:** a USB job and a Browser job sent at the same moment both print correctly.

## Settings that must match

| Setting | In Bullwheel |
|---|---|
| TCP port | `USB_PRINT_SERVICE_PORT` in `bullwheel/label_printing/ZebraPrinter.py` |
| HTTP address and path | `BROWSER_PRINT_SERVICE_URL` in `bullwheel/public/js/utils/printing.js` |
| Request fields | `deliver_zpl` in `bullwheel/label_printing/__init__.py`, and `send_to_browser_print_service` in `printing.js` |
