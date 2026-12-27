# Examples

Automations and dashboard cards for the Polaris PowerPAC Library integration. Replace `jane_1234` with the start of
your card's entity IDs.

## Automations

### Notify when a request is ready for pickup

```yaml
automation:
  - alias: "Library book ready"
    triggers:
      - trigger: event
        event_type: polaris_powerpac_request_ready
    actions:
      - action: notify.notify
        data:
          title: "📬 Library book ready"
          message: >-
            {{ trigger.event.data.title }} is ready
            {%- if trigger.event.data.pickup_by %}, pick up by {{ trigger.event.data.pickup_by }}{% endif %}.
```

### Remind before a book is due

The `due_soon` event fires once per book, the number of days set in the card's **Due soon** option before its due date.

```yaml
automation:
  - alias: "Library book due soon"
    triggers:
      - trigger: event
        event_type: polaris_powerpac_due_soon
    actions:
      - action: notify.notify
        data:
          message: >-
            {{ trigger.event.data.title }} is due {{ trigger.event.data.due_date }}
            {%- if trigger.event.data.can_renew %} — it can still be renewed{% endif %}.
```

### Warn a week before checkouts are blocked

Needs **Overdue days before checkouts are blocked** set in the card's options.

```yaml
automation:
  - alias: "Library card about to be blocked"
    triggers:
      - trigger: time
        at: "09:00:00"
    conditions:
      - condition: template
        value_template: >-
          {% set day = states('sensor.jane_1234_checkouts_blocked_from') %}
          {{ day not in ['unknown', 'unavailable'] and (as_datetime(day).date() - now().date()).days == 7 }}
    actions:
      - action: notify.notify
        data:
          message: >-
            Return {{ state_attr('sensor.jane_1234_checkouts_blocked_from', 'title') }} —
            the card is blocked from {{ states('sensor.jane_1234_checkouts_blocked_from') }}.
```

### Check the library at your own times

Turn off **Enable polling for changes** in the card's system options, then:

```yaml
automation:
  - alias: "Check the library after work"
    triggers:
      - trigger: time
        at: "17:30:00"
    actions:
      - action: polaris_powerpac.refresh_data
        data:
          config_entry_id: 01JG3T2Q6Z9K4V8P0N5R7X2M1A
```

### Copy pickups and due dates to another calendar

Home Assistant automations can create calendar events but not change them, so copy only what will not move — here, the
day a request became ready.

```yaml
automation:
  - alias: "Library pickups to the family calendar"
    triggers:
      - trigger: event
        event_type: polaris_powerpac_request_ready
    actions:
      - action: calendar.create_event
        target:
          entity_id: calendar.family
        data:
          summary: "📬 Pick up {{ trigger.event.data.title }}"
          start_date: "{{ trigger.event.data.on }}"
          end_date: "{{ (as_datetime(trigger.event.data.on) + timedelta(days=1)).date() }}"
```

## Dashboard cards

### The books view

The integration brings its own dashboard view: what needs you, the counts, every book on loan and on the way, the
selected book's cover and journey, and what is coming up. It uses Home Assistant's own cards only, so nothing else
needs installing, and new books appear in it by themselves.

You can add it as a dashboard of its own, or as one tab in a dashboard you already have.

#### As a dashboard of its own

1. Go to **Settings** → **Dashboards** and select **Add dashboard**.
2. Choose **New dashboard from scratch**, give it a title such as `Books`, and select **Create**.
3. Open the new dashboard from the sidebar and select the pencil (**Edit dashboard**).
4. Open the three-dot menu and select **Raw configuration editor**.
5. Replace everything in the editor with the lines below, then select **Save** and close the editor.

```yaml
strategy:
  type: custom:polaris-powerpac
```

The dashboard gets one tab per library card. It is not edited card by card: it always shows the current books.

#### As a tab in a dashboard you already have

1. Open the dashboard and select the pencil (**Edit dashboard**).
2. Open the three-dot menu and select **Raw configuration editor**.
3. At the end of the `views:` list, add the lines below — indented like the other views, each starting with `- title:`
   — then select **Save** and close the editor.

```yaml
- title: Books
  path: books
  icon: mdi:bookshelf
  strategy:
    type: custom:polaris-powerpac
```

With several library cards the tab shows the first one. To choose, add `device_id:` under `strategy:`; the ID is the
last part of the address when you open the card's device page under **Settings** → **Devices & services**:

```yaml
strategy:
  type: custom:polaris-powerpac
  device_id: 0123456789abcdef0123456789abcdef
```

#### Choosing the layout

Two options under `strategy:` change how the books are shown; they work for a whole dashboard and for one tab alike.

`list:` sets how the books at home and on the way are listed:

| Value            | Shows each book as                                                                                                                                            |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| left out         | a compact row: cover, title and a short date ("📬 by Dec 30", "⚠️ Dec 24", "~Dec 25", "#2")                                                                   |
| `tiles`          | a tile: cover with a coloured stage badge, title, a status line ("Checked out · 2 renewals left", "Waiting in line · #1 of 5") and the full date on the right |
| `shelf`          | its cover, five to a row, with the date on the cover                                                                                                          |
| `[shelf, tiles]` | several layouts, one after the other                                                                                                                          |

`shelf:` adds the covers as a card of their own in the selected book's column: `above_detail` puts them over the book's
cover and journey, where they stay in place whichever book is selected; `below_detail` puts them under it, where they
move with the length of the journey.

Where the options go depends on how you added the books view.

**A dashboard of its own:** open it and select the pencil (**Edit dashboard**). The editor that opens holds only what
belongs under `strategy:`, so leave that word out and do not indent the lines:

```yaml
type: custom:polaris-powerpac
list: tiles
shelf: above_detail
```

Select **Save** and reload the page. "Visual editor not supported" is normal here. "Configuration error" or "No strategy
type found" usually means `strategy:` was pasted in too. **Take control** is not needed: it turns the dashboard into a
copy you edit card by card, which no longer follows layout changes in updates.

**A tab in another dashboard:** in the **Raw configuration editor**, add the options under the tab's `strategy:`, level
with `type:`:

```yaml
strategy:
  type: custom:polaris-powerpac
  list: tiles
  shelf: above_detail
```

#### The parts as cards of their own

Every part of the books view is also a card you can place, move and combine on any dashboard, next to your own
cards. In the dashboard editor, **Add card** offers it as **Polaris PowerPAC books**; in YAML, `part:` says which part
it shows:

```yaml
type: custom:polaris-powerpac-section
part: shelf
```

| `part:`                  | Shows                                                                                                                                    |
| ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `summary`                | the counts (at home, on the way, ready, overdue) and the next due and next to arrive books; `columns: 4` puts the four counts in one row |
| `attention`              | what needs you: books ready to pick up, and books due within three days or overdue                                                       |
| `list`, `tiles`, `shelf` | the books at home and on the way, as in the layouts above                                                                                |
| `pane`                   | the selected book's title, author, cover and journey                                                                                     |
| `track`                  | the selected book's seven stages in a row; best full width; to hide it on phones, give the card a screen visibility condition            |
| `coming`                 | what is coming up, day by day                                                                                                            |
| `reading`                | books returned, returned on time, average time kept and waited, and books over the last 30 days                                          |
| `check`                  | when the catalog was last checked; tap it to check now                                                                                   |

The cards find the library card's sensors themselves; with several library cards they show the first, and
`device_id:` chooses another, as for the view. They share the selected book: tapping a book in one card shows it in
the `pane` and `track` cards on the same page.

#### Using it

- **Tap a book** in any list to show its cover and journey beside the list; **hold it** for all its details.
- The page address then ends in the book's entity ID (`#sensor.…`), so a bookmark or a shared link opens the same
  book, and each browser tab or screen keeps its own choice.
- On screens narrower than a tablet, the stage track above the lists is hidden.
- After an update of the integration, reload the page once if the view looks unchanged.

### Books and calendars

```yaml
type: vertical-stack
cards:
  - type: todo-list
    entity: todo.jane_1234_checked_out
  - type: todo-list
    entity: todo.jane_1234_requested
  - type: calendar
    entities:
      - calendar.jane_1234_book_stages
```

### Requests waiting, as a table

The count sensors list the status sensors of the books they count, so a Markdown card can show each book's details.

```yaml
type: markdown
content: |
  | Book | Status | Place | Estimated ready |
  |---|---|---|---|
  {% for book in expand(state_attr('sensor.jane_1234_requests_waiting', 'entity_id')) -%}
  | {{ book.name }} | {{ states(book.entity_id) }} | {{ book.attributes.position or '' }} of {{ book.attributes.queue_length or '?' }} | {{ book.attributes.estimated_ready or 'estimating…' }} |
  {% endfor %}
```

### At a glance

```yaml
type: glance
entities:
  - sensor.jane_1234_checked_out
  - sensor.jane_1234_overdue
  - sensor.jane_1234_requests_ready
  - sensor.jane_1234_next_due_date
```
