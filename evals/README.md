# Plain-writing evals

These evals ask whether giving `SKILL.md` to a writer produces text that
follows the plain-writing rules better than a writer that does not see
the skill, or that sees the previous version of the skill.

## Eval procedure

### Dataset

`dataset.jsonl` has 15 writing tasks.

Each task gives the writer all the context it needs, so a problem in
the text is a writing problem.

- `23`, `37`, `67`: short prompts that list the facts to cover.
- `48`–`50`: support-agent histories. The writer writes a handoff note.
- `55`, `59`, `62`: Claude Fable 5 coding-agent traces. The writer sees
  the full trace and is asked to rewrite the longest wrap-up.
- `68`–`73`: essays and explanations on well-known topics.

For a history task, we load a conversation from `sources/` and append
the prompt as the last user turn. Fable traces are rebuilt with
`uv run python build_fable_histories.py`.

### Baseline

The same user messages are sent to the writer with a short system prompt:
write a clear, complete response, and return only the requested writing.
The writer does not see `SKILL.md`.

### Skill condition

The same user messages are sent again, to the same model, with `SKILL.md`
in the system prompt. The writer is told to follow those rules. It does
not see the baseline output.

### Previous skill

The same user messages are sent a third time with `skills/previous.md`, the
version of the skill before the current one.

### How it is judged

The judge runs one check per bullet in `SKILL.md`, on one text at a time,
and it does not know which version wrote the text. `checks.json` says what
counts as a violation of each bullet. The judge lists every violation with an
exact quote, and a quote that is not in the text is thrown out. For the bullet
about the user's original words, the judge also sees the earlier user messages.
For demonstratives, code finds every candidate word and the judge labels each.

The default writer is `claude-opus-5-6` and the default judge is
`claude-sonnet-5-6`, so a model does not judge its output. Override them with
`--model` and `--judge-model`.

## How to run

```
cd evals
uv sync
uv run python run_eval.py --ids 37,50,59,68,69 --out outputs/pilot
uv run python run_eval.py --out outputs/all
uv run python write_readme.py
```

Put `ANTHROPIC_API_KEY` in a `.env` file at the repo root. Outputs land in
`outputs/` and are gitignored. A stopped run reuses its finished tasks.
`write_readme.py` reads `outputs/all` and writes this README.

## Latest results

Combined from `15` of `15` writing tasks.

Writer: `claude-opus-5-6`. Judge: `claude-sonnet-5-6`.

Each cell is the number of violations found, then the number of texts
with none in parentheses.

<table>
<thead>
<tr>
<th>Check</th>
<th>No skill</th>
<th>Previous skill</th>
<th>Current skill</th>
</tr>
</thead>
<tbody>
<tr>
<td>1. model of the reader</td>
<td>4 (12)</td>
<td>10 (8)</td>
<td>9 (10)</td>
</tr>
<tr>
<td>2. most important points</td>
<td>2 (14)</td>
<td>1 (14)</td>
<td>3 (13)</td>
</tr>
<tr>
<td>3. subject choice and place</td>
<td>87 (1)</td>
<td>77 (0)</td>
<td>57 (2)</td>
</tr>
<tr>
<td>4. consistent tenses</td>
<td>0 (15)</td>
<td>1 (14)</td>
<td>1 (14)</td>
</tr>
<tr>
<td>5. no demonstratives</td>
<td>41 (1)</td>
<td>17 (6)</td>
<td>4 (12)</td>
</tr>
<tr>
<td>6. sentences connect</td>
<td>10 (8)</td>
<td>18 (5)</td>
<td>10 (7)</td>
</tr>
<tr>
<td>7. known or defined words</td>
<td>1 (14)</td>
<td>1 (14)</td>
<td>1 (14)</td>
</tr>
<tr>
<td>8. one term per concept</td>
<td>1 (14)</td>
<td>0 (15)</td>
<td>0 (15)</td>
</tr>
<tr>
<td>9. concise</td>
<td>63 (0)</td>
<td>61 (0)</td>
<td>40 (0)</td>
</tr>
<tr>
<td>10. user's original words</td>
<td>16 (7)</td>
<td>15 (7)</td>
<td>3 (13)</td>
</tr>
<tr>
<td>11. no rule of three</td>
<td>23 (4)</td>
<td>17 (4)</td>
<td>6 (10)</td>
</tr>
<tr>
<td>12. no negative contrast</td>
<td>4 (11)</td>
<td>0 (15)</td>
<td>0 (15)</td>
</tr>
<tr>
<td>13. no opening with a count</td>
<td>2 (13)</td>
<td>0 (15)</td>
<td>1 (14)</td>
</tr>
</tbody>
</table>

## Examples

Some tasks rewrite existing text. Some tasks write from scratch.
The first column is original writing for a rewrite, and the prompt
for a write-from-scratch task. Long texts are cut after about
900 characters.

### Rewrite tasks

These start from existing text. The first column is that original writing.

<table>
<thead>
<tr>
<th width="33%">Original writing</th>
<th width="33%">Baseline (no skill)</th>
<th width="33%">Skill-based</th>
</tr>
</thead>
<tbody>
<tr>
<td colspan="3">
<strong>Coding wrap-up</strong>, task 59, 
<code>java-databricks-cluster-policy</code>. 
Violations: 17 with no skill, 17 with the skill.
</td>
</tr>
<tr>
<td valign="top" width="33%">Done — `java TestMain.java` passes all<br>89 checks. The only changes are two new<br>files, `PolicyReconciler.java` and<br>`ReconcileReport.java`; TestMain.java,<br>everything under docs/, and the existing<br>client code are untouched, and no<br>scratch files were left behind.<br><br>**Research findings (done before any<br>code change).** The live first-party<br>docs agree with the pinned fixtures in<br>`docs/contract.json` and<br>`docs/official_sources.json` — no<br>conflict to report. Specifically:<br><br>- The cluster-policy `list()` documents<br>only `sort_column` (POLICY_CREATION_TIME<br>| POLICY_NAME) and `sort_order` (ASC |<br>DESC) — no `max_results`/`page_token` —<br>and the Java SDK's<br>`ListPoliciesResponse` has a single<br>`policies` field with no<br>`next_page_token` or `total_count`. So<br>yes: the runbook assumption is stale in<br>the other direction people feared — the<br>policy list really is one unpaginated<br>`{policies}` document.<br>- The policy<br><br>[...]</td>
<td valign="top" width="33%">I added a reconciler that updates<br>Databricks cluster policies (rules<br>limiting what compute users can create)<br>without dropping settings the caller<br>didn't mention. The acceptance test,<br>`java TestMain.java`, passes all 89<br>checks against a local fake workspace;<br>nothing was run against real Databricks.<br><br>The change is two new files,<br>`PolicyReconciler.java` and<br>`ReconcileReport.java`. The existing<br>client, `TestMain.java` and `docs/` are<br>untouched.<br><br>## Why it was needed<br><br>Policies in three workspaces were edited<br>by hand each quarter. Last time, someone<br>pasted a new definition over the<br>`gpu-research` policy and silently wiped<br>its pinned libraries and its limit on<br>clusters per user.<br><br>## How it works<br><br>`PolicyReconciler.reconcile` takes a<br>list of desired policies, fetches the<br>existing ones once, and matches them by<br>name. It creates missing policies, skips<br>those that already match, and edits the<br>rest<br><br>[...]</td>
<td valign="top" width="33%">The new reconciler updates Databricks<br>cluster policies (rules limiting the<br>compute users can create) from a list of<br>desired policies, and keeps the settings<br>the list leaves out. An edit made<br>through it can no longer silently wipe<br>the pinned libraries or max-clusters cap<br>on `gpu-research`. `java TestMain.java`,<br>the acceptance test, passes all 89<br>checks against a fake local workspace;<br>nothing ran against real Databricks.<br><br>The code is in two new files,<br>`PolicyReconciler.java` and<br>`ReconcileReport.java`. Existing client<br>code, `TestMain.java` and `docs/` are<br>unchanged.<br><br>## How the reconciler works<br><br>The reconciler lists existing policies<br>once and matches them by name. It then<br>creates missing policies, skips matching<br>ones and edits the rest through their<br>existing `policy_id`.<br><br>- **Unlisted settings:** The reconciler<br>copies `description`,<br>`max_clusters_per_user` and `libraries`<br>from the existing<br><br>[...]</td>
</tr>
</tbody>
</table>

### Write-from-scratch tasks

These start from a prompt. There is no original writing, so the first
column is the prompt.

<table>
<thead>
<tr>
<th width="33%">Prompt</th>
<th width="33%">Baseline (no skill)</th>
<th width="33%">Skill-based</th>
</tr>
</thead>
<tbody>
<tr>
<td colspan="3">
<strong>Webhook notes</strong>, task 37, 
<code>mixed_docs</code>. 
Violations: 9 with no skill, 9 with the skill.
</td>
</tr>
<tr>
<td valign="top" width="33%">Turn these rough notes into a clear<br>paragraph:<br>- webhook retries every 5 minutes<br>- stops after 12 attempts<br>- dead-letters to SQS<br>- on-call gets paged if dead-letter<br>depth &gt; 100<br>- successful deliveries write a receipt<br>with the partner request id<br>- ops can replay a dead-lettered event<br>from the admin tool after fixing the<br>destination</td>
<td valign="top" width="33%">When a webhook delivery fails, the<br>system retries it every 5 minutes and<br>stops after 12 attempts. If the event<br>still hasn't been delivered, it is sent<br>to a dead-letter queue in SQS, and the<br>on-call engineer is paged if the depth<br>of that queue exceeds 100. Once the<br>problem with the destination has been<br>fixed, ops can replay a dead-lettered<br>event from the admin tool. Each<br>successful delivery writes a receipt<br>that includes the partner request ID.</td>
<td valign="top" width="33%">When a delivery succeeds, the webhook<br>writes a receipt with the partner<br>request ID. When a delivery fails, the<br>webhook retries every 5 minutes and<br>stops after 12 attempts. It then<br>dead-letters the event to SQS, i.e.,<br>moves the event to a queue for failed<br>deliveries. Ops can replay a<br>dead-lettered event from the admin tool<br>after fixing the destination. On-call<br>gets paged if the dead-letter depth (the<br>number of events in the queue) is<br>greater than 100.</td>
</tr>
<tr>
<td colspan="3">
<strong>Swordfish essay</strong>, task 68, 
<code>essay</code>. 
Violations: 28 with no skill, 4 with the skill.
</td>
</tr>
<tr>
<td valign="top" width="33%">Write a 300-word essay on swordfish.</td>
<td valign="top" width="33%"># The Swordfish: Gladiator of the Open<br>Sea<br><br>Few creatures embody speed and power as<br>vividly as the swordfish. Known<br>scientifically as *Xiphias gladius*, a<br>name drawn from the Greek and Latin<br>words for "sword," this predator is the<br>sole living member of its family,<br>Xiphiidae. It roams temperate and<br>tropical waters of the Atlantic,<br>Pacific, and Indian Oceans.<br><br>The swordfish's defining feature is its<br>long, flat bill, which can account for a<br>third or more of its body length.<br>Contrary to popular belief, it does not<br>typically spear its prey. Instead, it<br>slashes through schools of fish and<br>squid, stunning or injuring victims<br>before swallowing them. Adults commonly<br>reach about ten feet in length, and the<br>largest recorded specimens have exceeded<br>1,000 pounds. Females generally grow<br>larger than males.<br><br>Remarkable adaptations support this<br>hunting lifestyle. Swordfish often spend<br>daylight hours in d<br><br>[...]</td>
<td valign="top" width="33%">The swordfish (*Xiphias gladius*) is a<br>large ocean predator named for its bill,<br>a long, flat extension of its upper jaw.<br>It lives in tropical and temperate<br>waters of the Atlantic, Pacific and<br>Indian Oceans. It can grow beyond 4<br>meters and 500 kilograms, although most<br>swordfish caught are far smaller.<br><br>The swordfish uses its bill mainly to<br>slash. It swings the bill sideways<br>through a school of fish or squid, then<br>turns back to eat the injured prey. It<br>swallows its food whole or in large<br>pieces because adults have no teeth.<br><br>The swordfish follows its prey up and<br>down the ocean each day. It spends the<br>day hundreds of meters deep, where the<br>water is dark and near freezing, and<br>rises toward the surface at night. It<br>would see poorly at such depths if its<br>eyes were as cold as the water, because<br>cold slows vision. It therefore heats<br>them: a modified eye muscle produces<br>warmth for the eyes and br<br><br>[...]</td>
</tr>
<tr>
<td colspan="3">
<strong>Traffic essay</strong>, task 69, 
<code>essay</code>. 
Violations: 33 with no skill, 9 with the skill.
</td>
</tr>
<tr>
<td valign="top" width="33%">Write a 300-word essay on why adding a<br>road can make traffic worse. The reader<br>drives to work every day and has never<br>studied traffic.</td>
<td valign="top" width="33%">**Why a New Road Can Slow You Down**<br><br>If your drive to work is crowded, the<br>solution seems obvious: build another<br>road. More pavement should mean more<br>room for everyone. Yet cities that add<br>roads often find that traffic returns<br>within a few years, and sometimes it<br>gets worse. There are two main reasons.<br><br>The first is that a faster road attracts<br>more drivers. Think of the trips you<br>avoid because of traffic. Maybe you<br>leave home early, take a back street, or<br>skip errands at rush hour. When a new<br>road opens, those choices change. Early<br>risers sleep in, back-street drivers<br>return to the highway, and some bus<br>riders decide to drive. Over time,<br>people even move farther from work<br>because the commute seems easy. Each<br>decision makes sense, but together they<br>fill the new space. Traffic planners<br>call this induced demand.<br><br>The second reason is stranger. Even with<br>the same number of cars, a new road<br><br>[...]</td>
<td valign="top" width="33%">**Why a New Road Can Make Traffic<br>Worse**<br><br>You choose your drive to work by asking<br>which route is fastest for you. You<br>probably don't ask how much your car<br>slows everyone else, because you never<br>feel the delay you cause. Every other<br>driver chooses the same way, so a new<br>road can make everyone's trip longer,<br>even when the number of cars stays the<br>same.<br><br>Imagine you are one of 4,000 drivers<br>going from the same suburb to the same<br>city. You can take one of two routes,<br>and each has a wide highway and a narrow<br>bridge. You always need 45 minutes on<br>the highway, but your time on the bridge<br>depends on the crowd: one minute for<br>every 100 cars. You and the other<br>drivers split evenly between the routes,<br>so you spend 20 minutes on your bridge<br>and 65 minutes in total.<br><br>Now the city builds a shortcut linking<br>the two bridges, so fast it takes almost<br>no time. You can now skip the highways<br>and cross both<br><br>[...]</td>
</tr>
<tr>
<td colspan="3">
<strong>Antibiotics and colds</strong>, task 71, 
<code>explain</code>. 
Violations: 9 with no skill, 5 with the skill.
</td>
</tr>
<tr>
<td valign="top" width="33%">Explain why antibiotics don't help with<br>a cold. The reader is a parent who wants<br>them for a sick child. Keep it under 200<br>words.</td>
<td valign="top" width="33%">It's hard to watch your child feel<br>miserable, and wanting medicine that<br>will fix it makes sense. But antibiotics<br>won't help a cold.<br><br>Colds are caused by viruses, while<br>antibiotics only work against bacteria.<br>They attack parts of bacterial cells<br>that viruses simply don't have, so the<br>medicine has nothing to act on. Your<br>child won't get better faster or be less<br>contagious.<br><br>Antibiotics can also cause harm,<br>including diarrhea, rashes, and allergic<br>reactions. Unnecessary use helps<br>bacteria become resistant, making future<br>infections harder to treat.<br><br>What does help is rest, plenty of<br>fluids, saline nose drops, and a<br>cool-mist humidifier. Honey can ease a<br>cough, but never give it to a baby under<br>12 months. Ask your doctor or pharmacist<br>before using cold medicines, especially<br>for young children.<br><br>Yellow or green mucus is common with<br>colds and doesn't by itself mean your<br>child needs antibiotics.<br><br>[...]</td>
<td valign="top" width="33%">Your child's cold comes from a virus,<br>and antibiotics only work on bacteria.<br>Bacteria are living cells, and<br>antibiotics kill them by attacking parts<br>of the cell, e.g., its wall. A virus has<br>no such parts, so antibiotics leave it<br>unharmed.<br><br>Antibiotics can also make your child<br>feel worse, because they can cause<br>diarrhea or a rash. They also give<br>bacteria a chance to adapt, so the same<br>antibiotics may fail when your child<br>really needs them.<br><br>Your child's immune system will clear<br>the cold, usually within 7 to 10 days,<br>though a cough can last longer. Your<br>child may even have yellow or green<br>mucus along the way, which is normal<br>with a cold. Meanwhile, your child will<br>feel better with rest and plenty of<br>fluids. Ask a doctor or pharmacist<br>before you give any cold medicine,<br>because some are unsafe for young<br>children.<br><br>Your child should see a doctor if the<br>cold lasts more than 10 days or improves<br><br>[...]</td>
</tr>
<tr>
<td colspan="3">
<strong>Engineering brief</strong>, task 67, 
<code>project_update</code>. 
Violations: 9 with no skill, 12 with the skill.
</td>
</tr>
<tr>
<td valign="top" width="33%">Write a short Slack brief for<br>engineering. Cover these facts: search<br>ranking moved from heuristics to a<br>scored model, p95 latency went from<br>900ms to 220ms, recall on long queries<br>is still untested, the old heuristic<br>path is still in the repo as a fallback,<br>dark mode shipped, the invite link bug<br>is fixed, analytics export is blocked on<br>a schema mismatch, the renderer got some<br>cleanup, and a few small copy edits<br>landed.</td>
<td valign="top" width="33%">**Engineering update**<br><br>**Search ranking:** Ranking now runs on<br>a scored model instead of heuristics.<br>p95 latency dropped from 900ms to 220ms.<br>• *Not yet tested:* recall on long<br>queries. Treat result quality there as<br>unknown for now.<br>• *Fallback:* the old heuristic path is<br>still in the repo if we need it.<br><br>**Blocked:** Analytics export is held up<br>by a schema mismatch.<br><br>**Shipped**<br>• Dark mode is live<br>• Invite link bug is fixed<br><br>**Minor:** Some renderer cleanup and a<br>few small copy edits also landed.</td>
<td valign="top" width="33%">**Search ranking moved from heuristics<br>to a scored model, and p95 latency (the<br>time 95% of requests finish within) went<br>from 900ms to 220ms.** The model's<br>recall (the share of relevant results it<br>returns) on long queries is still<br>untested, so the old heuristic path is<br>still in the repo as a fallback.<br><br>**Blocked:** Analytics export is blocked<br>on a schema mismatch.<br><br>**Shipped:**<br>- Dark mode shipped.<br>- The invite link bug is fixed.<br>- The renderer got some cleanup.<br>- A few small copy edits landed.</td>
</tr>
</tbody>
</table>
