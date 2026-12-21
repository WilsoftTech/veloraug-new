# Labelling guidelines: AI search evaluation

**For:** the owner and the Luganda reviewer, who judge how well search results match a query.
**Why it matters:** Phase 10 decides whether AI search is better than today's search by using your grades. If the grades are careless, the decision will be wrong.

---

## The job in one sentence

For each query, you look at a short list of titles from VeloraUG and give each one a grade from 0 to 3 for **how well it answers what the viewer typed**.

You don't see which search system suggested a title, and you don't see any ranking. The list is sorted by title, so the order doesn't influence your grade.

---

## The four grades

| Grade | Meaning | Example |
| --- | --- | --- |
| **3** | **Exactly right.** The title the viewer asked for, or a title that fits the whole description | *dunkirk* → Dunkirk |
| **2** | **Clearly relevant.** It fits well, but not every part of the request | *evil dead burn vj junior* → Evil Dead Burn by VJ Emmy (right film, different VJ) |
| **1** | **Loosely related.** A viewer might accept it, but it isn't what they asked for | *evil dead burn* → Evil Dead II (same series, different film) |
| **0** | **Not relevant.** Showing it would be a mistake | *dunkirk* → Runner |

When you're between two grades, pick the **lower** one, and write why in the `note` column.

---

## Rules for each kind of query

The `intent` column says what the viewer meant. Judge against the intent, not just the words.

**A title (exact, partial, misspelt or with odd punctuation).** Every VJ's edition of that title is a 3, and so is every part. "Jailer 2", "Jailer 2.2" and "Jailer 2 2" are the same film in parts. A different film with a similar name is a 0 or a 1. For *atlas*, Atlas is a 3 and Atlas King is a 0.

**A title and a VJ.** The named VJ's edition is a 3. The same film by another VJ is a 2. Other films by that VJ are a 0. The viewer wants a particular film, not the VJ's whole list.

**A VJ.** Every edition by that VJ is a 3. Every other edition is a 0. The sheet lists all of the VJ's titles. You can fill the grade column down quickly.

**A genre or a category** (*horror*, *korean movies*). A 3 if a viewer would call it that kind of film without hesitating. A 2 if it's partly that (a horror comedy for *horror*). Use the film itself, not only the genres column: the genres come from TMDB and are sometimes odd.

**A description** (*blind man fights burglars in his house*). Read the synopsis. A 3 fits the main idea and most details. A 2 fits the main idea. A 1 shares only the setting or the mood. Mood queries (*something scary to watch tonight*, *a funny family movie*) are graded on whether a typical viewer would be happy with the title.

**A character or a person** (*ma seok-do*, *rajinikanth*). A 3 if that character or person is in it. If you know they are in it but the synopsis doesn't say so, it's still a 3. Your knowledge counts, and a good search should find it.

**No answer expected** (*harry potter*). Most titles will be a 0. That is a correct and useful result: it tells us whether a system shows rubbish when it should show nothing. If something really is relevant (the Titan documentary for *titanic*?), grade it honestly.

**Luganda and mixed queries.** Same rules. The question is what a Luganda-speaking viewer who typed this would want to see.

---

## Things that are not relevance

- **Quality.** A bad film that matches is still a 3.
- **The VJ's popularity, or how new the title is.** Grade only the match, unless the query asks for it ("the newest films").
- **Video or picture quality, or a missing poster.**

---

## Blank, not zero

Leave the grade **blank** if you can't decide, or if you don't know the film and the synopsis doesn't help. A blank means "not judged". A 0 means "judged: not relevant". Phase 10 treats them differently and reports how much was left blank.

## Missing titles

If you know a title in VeloraUG that answers the query but isn't on the sheet, **add a row**. Copy the query's `query_id`, find the title's id with:

```
python evaluations/semantic_search/evaltool.py find "title words"
```

paste it into `edition_id`, and grade it. This is very valuable. A missing title is exactly what a weak search system also misses.

## No AI, ever

Grades must be your own judgement. Don't ask ChatGPT, Claude or any other AI to grade or to suggest grades. The point of the evaluation is to check an AI system against people. AI grades would make it check itself. The tool refuses judge names such as `claude`, `gpt` or `auto`.

## Your judge name

Use a role name, not your real name: `owner`, `lg-reviewer-1`, `lg-reviewer-2`. The dataset is kept in git, and a role name is enough.

---

## How long it takes

Most pairs take a few seconds: a title you know, or one look at the synopsis. Expect roughly **an hour for 500 to 700 pairs**. Take breaks. Tired judges drift.

A second person should judge **about one query in five** a second time, without seeing the first person's grades. `stats` then shows how often you agree. Below about 70% the same grade, the guidelines aren't clear enough, so talk it through and improve them before judging more.
