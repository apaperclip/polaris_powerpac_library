# The demo catalog

`script/demo-catalog` runs a fake Polaris PowerPAC catalog on your machine, filled with made-up books. Point the
integration on the development instance at it and everything works as with a real card — setup, scheduled checks,
events, the logbook, sensors, both calendars and both To-do lists — without a library account and without your
reading list anywhere near the repository. It is the way to build dashboards and try automations.

The demo is a development tool: it lives in `script/` and never ships with the integration.

## Starting it

```bash
script/demo-catalog          # serves .local/demo-catalog.yaml on port 8765; stop with Ctrl+C
```

The first run copies the default scenario, `script/demo-catalog.yaml`, to `.local/demo-catalog.yaml`. That copy is
the one to edit; `.local/` is never committed.

Then add the integration on the development instance (**Settings → Devices & services → Add integration → Polaris
PowerPAC Library**):

| Field           | Value                                                         |
| --------------- | ------------------------------------------------------------- |
| Catalog address | `http://localhost:8765/polaris/default.aspx?ctx=7.1033.0.0.1` |
| Card number     | `1234`                                                        |
| PIN             | `0000`                                                        |

Use `localhost`, not `127.0.0.1`: Home Assistant's web sessions refuse cookies from a bare IP address, so the login
would fail. The first setup takes about 20 seconds, because the library leaves a second between requests and the
first check reads every book's details.

| Option            | What it does                                                                            |
| ----------------- | --------------------------------------------------------------------------------------- |
| `--port N`        | serve on another port; the integration then needs the new address (its **Reconfigure**) |
| `--reset`         | start over from `script/demo-catalog.yaml`, progress included                           |
| `--scenario FILE` | serve another scenario file                                                             |

## How the story moves

Every book can have a `progress:` list. Each step applies after the next check: the integration logs out at the end
of every check, and the demo moves the story on then. The first check shows the scenario as written, the next one
the first step, and so on. The setup screen's card check does not count.

The default scenario loops (`loop: true`), so every phase always has a book in it, however many checks have run:
eight requests share one journey at staggered points — two waiting in line, one copy found, one on its way, one
ready, two just picked up and one returned — and around them a book overdue, one due tomorrow, one paused, one renewed
and then returned and borrowed again, one never collected, and ended requests (cancelled, expired) that come and go.

Each made-up book also gets a plain drawn cover (a coloured board with its title), so the book sensors show pictures
as they would with a real catalog's covers.

To move it on, run a check: **Developer tools → Actions → Polaris PowerPAC Library: Check library now**, or wait for
the scheduled ones. What has happened is kept in `.local/demo-catalog.state.json`, so stopping and starting the demo
keeps it; `--reset` starts over.

To begin again with a clean card as well, run `script/demo-catalog --reset`, delete the integration entry and add it
again under the same name. Its entity IDs come back unchanged, so dashboard cards keep working.

## Writing a scenario

The file is read again on every request, so a saved edit shows at the next check without restarting the demo.

```yaml
checked_out:
  - title: The Lantern Keeper
    author: Marlowe, Ida
    checked_out: -9 # days from today; YYYY-MM-DD works too
    due: 12
    renewals_left: 2
    progress: [{ due: 30, renewals_left: 1 }, {}, { returned: true }]

requests:
  - title: Notes from the Night Train
    author: Abara, Chidi
    status: waiting # waiting, copy_found, in_transit, ready, suspended, cancelled, expired, unclaimed, not_supplied
    position: 3
    of: 9
    placed: -21
    copies: { out: 5, held: 2, in_transit: 1, on_order: 1 }
    progress:
      - { position: 2 }
      - { status: ready, pickup_by: 7 }
      - { picked_up: { due: 21 } }
  - title: A Map of Small Rivers
    starts: 3 # placed after three checks
    status: waiting
    position: 9
    of: 9
```

- **Dates** are days from today. In a progress step they count from the day the step happens, so a ready book's
  pick-up-by date stays put afterwards.
- **A step** changes the fields it names; a status change gets today's date. Special steps: `picked_up: {due: 21}`
  (the request becomes a loan, linked to it), `returned: true` (the loan leaves Items Out), `removed: true` (the
  request leaves the list) and `{}` (nothing at that check).
- **`starts: N`** keeps a book hidden until N checks have passed, then it appears with its dates fixed to that day.
- **`offset: N`** starts a book N steps into its `progress:`, so books sharing the same steps (a YAML anchor,
  `progress: *journey`) can stand at different points of it.
- **`loop: true`** (at the top of the file) starts a book's story again once its steps have run out: a loan is borrowed
  again and a request placed again, dated that day, each time as a new copy or request of the same title. A
  picked-up request can be returned too (`{ returned: true }` after its `picked_up` step), which closes its circle.
- **A date that never changes** stays relative to today: a loan written with `due: -3` and no `progress:` is three days
  overdue every day, which is how the default scenario keeps an overdue book and one due soon.
- **Statuses** show with Polaris's standard labels. `label:` shows your own instead, to try the integration's
  **Status label meanings** option — for example `label: Active` on a `copy_found` request, with `Active=copy_found`
  in the options.
- **`copies:`** sets the per-copy breakdown a waiting request reports (`in`, `out`, `held`, `in_transit`,
  `on_order`, `processing`, `missing`).
- **Editing by hand** works too: moving a book from `requests:` to `checked_out:` is a pickup, removing it from
  `checked_out:` a return. A book's identifiers come from its title, so renaming one makes it a different book.

## What to keep in mind

- **Loan changes need a full check.** After the day's first check (08:00), the others read only the Requests page,
  as they do for a real card. Returns, renewals and new due dates show at the next full check; a pickup makes the
  integration read Items Out at once.
- **Check library now asks the catalog at most once every 5 minutes;** within that it answers from the stored data.
- **A YAML mistake** makes the demo answer with an error, so that check fails and the sensors keep the last good
  data. Fix the file and check again. The demo's terminal logs every request and every step it applies.
- **The check times follow the development instance's time zone** (**Settings → System → General**). Left at UTC,
  08:00, 12:00 and 16:00 are UTC, and "today" changes at midnight UTC.
- **The demo must be running for checks to succeed.** While it is stopped, checks fail, and after a day a Repairs
  notice appears.
- `script/tests/test_demo_catalog.py` reads the demo through the real library client and the integration's
  `run_check`, so the demo cannot drift away from what the parsers expect.
