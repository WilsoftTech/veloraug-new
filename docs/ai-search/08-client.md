# AI search: the app

**Status:** Phase 8, written in December 2026. The app reads as before unless the server says AI search is on.
**Code:** [search_screen.dart](../../apps/client/lib/screens/search_screen.dart), [velora_search_field.dart](../../apps/client/lib/widgets/velora_search_field.dart), [catalogue_api.dart](../../apps/client/lib/api/catalogue_api.dart) (`AppStatus.searchDescribes`), [app_en.arb](../../apps/client/lib/l10n/app_en.arb), [settings_routes.py](../../services/api/app/settings_routes.py) (`search_describes`), [search_hints_test.dart](../../apps/client/test/search_hints_test.dart)
**Plan:** [00-feasibility-audit.md](00-feasibility-audit.md), sections 3.9 and 12.

---

## What changes

As the audit found, the search screen already had everything search needs: a 300 ms pause before searching, a 2-letter minimum, only the latest answer shown, and loading, empty, error and "show more" states. This phase changes **words only**, and adds three examples to tap. No new screen and no chatbot.

| | AI search off (default) | AI search on (`semantic` or `hybrid`) |
| --- | --- | --- |
| Box label | Search titles and VJs | Search movies, series and VJs |
| Box hint (when focused and empty) | (none) | Search movies, series, VJs or describe what you want to watch… |
| Empty screen | **Find a movie, series or VJ.** Type at least 2 letters of a title or a VJ's name. | **Find something to watch.** Type a title, a VJ's name, or a few words about what you'd like to watch. |
| Examples to tap | (none) | *a funny family movie* · *action with car chases* · *a love story* |
| Nothing found | No title or VJ in VeloraUG matches "…". | Nothing in VeloraUG matches "…". Try a title, a VJ's name, or other words for the story. |

Tapping an example puts it in the box and searches at once. Clearing the box brings the examples back.

---

## Decision: the app asks the server, rather than always inviting descriptions

The audit proposed the new placeholder unconditionally. But AI search is **off by default**, and the `lexical` mode doesn't understand descriptions either. With the switch off, an app inviting "describe what you want to watch" would mostly answer "Nothing matches". That would be a promise the server doesn't keep.

So the server now says what it can do. `GET /api/v1/status`, which the app already reads at startup for maintenance mode and support contacts, gets one more field:

```json
{"maintenance": false, "...": "...", "search_describes": true}
```

`search_describes` is true only while AI search is on, in `semantic` or `hybrid` mode, **and** an embedding provider exists (a key and a database). It is false in `lexical` mode and when AI search is off.

**Compatibility, both ways:**

- **Old apps** ignore a field they don't know. Nothing changes for them.
- **A new app talking to an older server** gets no `search_describes` and reads it as false: the old wording. The same happens if the status can't be loaded at all, or if the value isn't exactly `true`.

The field is a property of the server's settings, so it changes only with a restart. The app reads it once at startup, as it does for maintenance mode.

**What the field doesn't cover:** the budget (Phase 6) and an OpenAI outage (Phase 5's circuit breaker) can turn AI off for a while without a restart. During those times the app still invites descriptions, and they are searched by their words only. That is honest enough: the synopsis-word search (Phase 4) often still finds something.

---

## The examples

They describe kinds of film, never a specific title. They:

- show what is new (describing, not just naming);
- are in English, because the catalogue's synopses are (audit, section 9). Luganda examples will be added only if Phase 9's evaluation shows Luganda descriptions work. The app shouldn't suggest something the data can't deliver;
- live in `app_en.arb` like every other string, so they can be translated or changed without touching code.

Whether these three are the best examples is a product question for the owner. Phase 10's evaluation may suggest better ones.

**Not done: a short-query hint.** The audit mentioned one ("type more for better results"). The server sends only queries of `VELORAUG_SEMANTIC_SEARCH_MIN_LENGTH` letters (4) or more to OpenAI. That number is a server setting the app doesn't know, so a hint hard-coded in the app could become wrong. It can be added later through the same status field if it proves useful.

---

## Accessibility

- The hint is a `TextField` hint, so screen readers announce it with the box.
- The examples are standard `ActionChip`s: each is a button with its text as its label, reachable by keyboard and switch access.
- They wrap onto several lines on narrow phones. A test checks a 320 × 640 screen.
- The existing accessibility test (`accessibility_test.dart`) still passes.

---

## Tests

[search_hints_test.dart](../../apps/client/test/search_hints_test.dart), 8 tests:

- An older server (no status) and a server with AI search off: exactly the old label, empty screen and "nothing found" text, and no examples.
- AI search on: the new label, hint and empty screen, and three examples.
- Tapping an example searches it at once, with the example in the box.
- A title still finds the title.
- Clearing the box brings the examples back.
- The examples fit a 320-pixel-wide phone.
- `search_describes` is read only when it is exactly `true`.

On the server, `test_the_status_says_whether_search_understands_descriptions` covers each mode, and a test checks that no provider means no promise.

All 795 Flutter tests pass, and `flutter analyze` finds no issues.

---

## Trying it

Against a local API with AI search on in `hybrid` mode (which needs a development key, decision D6), the Search tab shows the new wording. With the switch off, it shows the old wording.

## Debugging without an AI assistant

- **The app shows the old wording but AI search is on:** open `/api/v1/status` in a browser. If `search_describes` is `false`, check the mode (`lexical` doesn't count) and the key. If it is `true`, restart the app: it reads the status at startup.
- **Change an example's words:** edit `searchExample…` in `apps/client/lib/l10n/app_en.arb`, then run `flutter gen-l10n`.
