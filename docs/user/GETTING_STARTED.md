# Getting Started with Polaris PowerPAC Library

This guide installs the integration and adds your first library card.

## Prerequisites

- Home Assistant 2026.12.0 or newer
- A library card from a library whose online catalog is **Polaris PowerPAC**. Its pages have addresses like
  `https://catalog.example.org/polaris/search/default.aspx?ctx=…`.
- The card's PIN

## Installation

### Via the Marketplace (recommended)

1. Go to **Settings** → **Marketplace**
2. Add this repository as a custom repository: `https://github.com/apaperclip/polaris_powerpac_library`, category "Integration". The Marketplace asks you to connect a GitHub account for repositories outside its catalog.
3. Open "Polaris PowerPAC Library" and click "Download"

A restart is not needed for the first installation; updates and removal ask for one.

An installation made through HACS earlier carries over to the Marketplace on its own.

### Manual Installation

1. Download `polaris_powerpac.zip` from the [latest release](https://github.com/apaperclip/polaris_powerpac_library/releases)
2. Unpack it into a new folder `custom_components/polaris_powerpac/` in your Home Assistant configuration directory; its files are at the root of the archive
3. Restart Home Assistant

The folder must be named `polaris_powerpac`. Home Assistant installs the
[aiopolaris-powerpac](https://pypi.org/project/aiopolaris-powerpac/) library the integration uses on first load.

## Add your library card

1. Go to **Settings** → **Devices & services** → **Add integration**
2. Search for "Polaris PowerPAC Library"
3. Enter:
   - **Catalog address**: open the online catalog from your library's website and copy the address of any catalog
     page. It should contain `ctx=`, which tells the catalog which library you belong to. Your library's homepage also
     works if it links to the catalog.
   - **Library card number** (spaces are fine) and **PIN**
4. The integration logs in once to check them. If the PIN is refused, the catalog's message says how many attempts are
   left — after 5 wrong attempts it locks the card for 5 minutes.
5. **Name the card**: prefilled with your Home Assistant name and the card's last four digits, such as `Jane ••1234`.
   The name becomes the device name and starts the card's entity IDs.

Adding a card runs its first full check right away.

### More cards

Add each card the same way. When a card comes from a **different** library's catalog, the setup also asks for the
library's name, adds it to the card's name, and offers to add the other library's name to your existing cards.

## What gets created

One device per card, with:

- **To-do lists**: Checked out, Requested
- **Calendars**: Books, Book stages
- **Sensors**: Checked out, Overdue, Requests waiting, Ready for pickup, Next due date, Next estimated ready date,
  Average wait, Average time kept, Returned on time, Estimate accuracy, Books returned, and Last successful check
  (diagnostic)
- **One sensor per book**, named after its title, showing its status, its dates and its timeline, and its cover when
  the catalog shows one
- With the blocking option on: **Checkouts blocked** and **Checkouts blocked from**

## First steps

- Open the **Checked out** and **Requested** lists from the sidebar's **To-do lists**.
- Turn on the **Books** or **Book stages** calendar in the sidebar's **Calendar**.
- If your library renamed a request status, set **Status label meanings** in the card's options — see
  [CONFIGURATION.md](./CONFIGURATION.md).
- Add the books view as a dashboard or a tab — [The books view](./EXAMPLES.md#the-books-view).
- Ideas for notifications and dashboards: [EXAMPLES.md](./EXAMPLES.md).

## Troubleshooting

### "No Polaris PowerPAC catalog was found"

The address is not a catalog page and does not link to one. Open the catalog from your library's website and copy the
address of a search or account page.

### A notice says requests cannot be counted in line

The catalog address has no `ctx=`. Copy a catalog address from your library's website and enter it with
**Reconfigure** in the card's ⋮ menu.

### Entities show old data

The **Last successful check** sensor shows when the catalog last answered. Failed checks keep the last data; after a
day of failures, a notice appears under **Settings** → **Repairs**.

### Debug logging

```yaml
logger:
  default: warning
  logs:
    custom_components.polaris_powerpac: debug
    aiopolaris_powerpac: debug
```

Add this to `configuration.yaml`, restart, and reproduce the issue.

## Support

- [GitHub Issues](https://github.com/apaperclip/polaris_powerpac_library/issues)
- [GitHub Discussions](https://github.com/apaperclip/polaris_powerpac_library/discussions)
