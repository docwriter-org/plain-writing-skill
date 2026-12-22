# Plain-writing evals

These evals ask what `SKILL.md` changes when a writer uses it to rewrite
a draft.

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

### Before

The writer drafts each task once, with a short system prompt:
write a clear, complete response, and return only the requested writing.
The writer does not see `SKILL.md`.

### After

The same model gets the same conversation, its draft, and `SKILL.md` in the
system prompt. It is asked to rewrite the draft so it follows the skill.
Both texts start from the same draft, so a difference comes from the rewrite.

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
<th>Before</th>
<th>After</th>
</tr>
</thead>
<tbody>
<tr>
<td>1. model of the reader</td>
<td>5 (11)</td>
<td>10 (9)</td>
</tr>
<tr>
<td>2. most important points</td>
<td>2 (14)</td>
<td>3 (13)</td>
</tr>
<tr>
<td>3. subject choice and place</td>
<td>35 (3)</td>
<td>11 (8)</td>
</tr>
<tr>
<td>4. consistent tenses</td>
<td>0 (15)</td>
<td>2 (14)</td>
</tr>
<tr>
<td>5. no demonstratives</td>
<td>41 (1)</td>
<td>1 (14)</td>
</tr>
<tr>
<td>6. sentences connect</td>
<td>11 (9)</td>
<td>10 (7)</td>
</tr>
<tr>
<td>7. known or defined words</td>
<td>1 (14)</td>
<td>2 (13)</td>
</tr>
<tr>
<td>8. one term per concept</td>
<td>2 (13)</td>
<td>1 (14)</td>
</tr>
<tr>
<td>9. concise</td>
<td>71 (0)</td>
<td>33 (1)</td>
</tr>
<tr>
<td>10. user's original words</td>
<td>15 (8)</td>
<td>1 (14)</td>
</tr>
<tr>
<td>11. no rule of three</td>
<td>25 (4)</td>
<td>7 (9)</td>
</tr>
<tr>
<td>12. no negative contrast</td>
<td>3 (12)</td>
<td>0 (15)</td>
</tr>
<tr>
<td>13. no opening with a count</td>
<td>2 (13)</td>
<td>3 (12)</td>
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
<th width="33%">Before (no skill)</th>
<th width="33%">After (rewritten with the skill)</th>
</tr>
</thead>
<tbody>
<tr>
<td colspan="3">
<strong>Coding wrap-up</strong>, task 59, 
<code>java-databricks-cluster-policy</code>. 
Violations: 16 before, 5 after.
</td>
</tr>
<tr>
<td valign="top" width="33%">Done — `java TestMain.java` passes all<br>89 checks. The only changes are two new<br>files, `PolicyReconciler.java` and<br>`ReconcileReport.java`; TestMain.java,<br>everything under docs/, and the existing<br>client code are untouched, and no<br>scratch files were left behind.<br><br>**Research findings (done before any<br>code change).** The live first-party<br>docs agree with the pinned fixtures in<br>`docs/contract.json` and<br>`docs/official_sources.json` — no<br>conflict to report. Specifically:<br><br>- The cluster-policy `list()` documents<br>only `sort_column` (POLICY_CREATION_TIME<br>| POLICY_NAME) and `sort_order` (ASC |<br>DESC) — no `max_results`/`page_token` —<br>and the Java SDK's<br>`ListPoliciesResponse` has a single<br>`policies` field with no<br>`next_page_token` or `total_count`. So<br>yes: the runbook assumption is stale in<br>the other direction people feared — the<br>policy list really is one unpaginated<br>`{policies}` document.<br>- The policy<br><br>[...]</td>
<td valign="top" width="33%">I added a reconciler that updates<br>Databricks cluster policies (rules<br>limiting what compute users can create)<br>without dropping settings the caller<br>didn't mention. The acceptance test,<br>`java TestMain.java`, passes all 89<br>checks against a local fake workspace;<br>nothing was run against real Databricks.<br><br>The change is two new files,<br>`PolicyReconciler.java` and<br>`ReconcileReport.java`. The existing<br>client, `TestMain.java` and `docs/` are<br>untouched.<br><br>## Why it was needed<br><br>Policies in three workspaces were edited<br>by hand each quarter. Last time, someone<br>pasted a new definition over the<br>`gpu-research` policy and silently wiped<br>its pinned libraries and its limit on<br>clusters per user.<br><br>## How it works<br><br>`PolicyReconciler.reconcile` takes a<br>list of desired policies, fetches the<br>existing ones once, and matches them by<br>name. It creates missing policies, skips<br>those that already match, and edits the<br>rest<br><br>[...]</td>
<td valign="top" width="33%">The new reconciler updates Databricks<br>cluster policies (rules for the compute<br>users can create) and keeps every<br>setting the caller leaves out. It passes<br>all 89 checks in `java TestMain.java`,<br>which runs against a local fake<br>workspace. It has never run against real<br>Databricks.<br><br>The reconciler exists because someone<br>hand-edits policies in three workspaces<br>every quarter. Last time, they pasted a<br>definition over the `gpu-research`<br>policy and silently wiped its pinned<br>libraries and max-clusters cap.<br><br>## How the reconciler works<br><br>`PolicyReconciler.reconcile` takes a<br>list of desired policies, lists the<br>existing policies once, then matches<br>them by name. It creates missing<br>policies and skips policies already in<br>sync. It edits the rest through their<br>existing `policy_id`.<br><br>- **Carry-over:** The reconciler copies<br>the existing `description`,<br>`max_clusters_per_user` and `libraries`<br>into an edit when t<br><br>[...]</td>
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
<th width="33%">Before (no skill)</th>
<th width="33%">After (rewritten with the skill)</th>
</tr>
</thead>
<tbody>
<tr>
<td colspan="3">
<strong>Webhook notes</strong>, task 37, 
<code>mixed_docs</code>. 
Violations: 9 before, 3 after.
</td>
</tr>
<tr>
<td valign="top" width="33%">Turn these rough notes into a clear<br>paragraph:<br>- webhook retries every 5 minutes<br>- stops after 12 attempts<br>- dead-letters to SQS<br>- on-call gets paged if dead-letter<br>depth &gt; 100<br>- successful deliveries write a receipt<br>with the partner request id<br>- ops can replay a dead-lettered event<br>from the admin tool after fixing the<br>destination</td>
<td valign="top" width="33%">When a webhook delivery fails, the<br>system retries it every 5 minutes and<br>stops after 12 attempts. If the event<br>still hasn't been delivered, it is sent<br>to a dead-letter queue in SQS, and the<br>on-call engineer is paged if the depth<br>of that queue exceeds 100. Once the<br>problem with the destination has been<br>fixed, ops can replay a dead-lettered<br>event from the admin tool. Each<br>successful delivery writes a receipt<br>that includes the partner request ID.</td>
<td valign="top" width="33%">The webhook system writes a receipt with<br>the partner request ID for each<br>successful delivery. If a delivery<br>fails, the system retries it every 5<br>minutes and stops after 12 attempts. It<br>then dead-letters the event to SQS,<br>i.e., moves it to a queue for<br>undelivered events. The system pages<br>on-call if the queue holds more than 100<br>events. After fixing the destination,<br>ops can replay a dead-lettered event<br>from the admin tool.</td>
</tr>
<tr>
<td colspan="3">
<strong>Swordfish essay</strong>, task 68, 
<code>essay</code>. 
Violations: 22 before, 6 after.
</td>
</tr>
<tr>
<td valign="top" width="33%">Write a 300-word essay on swordfish.</td>
<td valign="top" width="33%"># The Swordfish: Gladiator of the Open<br>Sea<br><br>Few creatures embody speed and power as<br>vividly as the swordfish. Known<br>scientifically as *Xiphias gladius*, a<br>name drawn from the Greek and Latin<br>words for "sword," this predator is the<br>sole living member of its family,<br>Xiphiidae. It roams temperate and<br>tropical waters of the Atlantic,<br>Pacific, and Indian Oceans.<br><br>The swordfish's defining feature is its<br>long, flat bill, which can account for a<br>third or more of its body length.<br>Contrary to popular belief, it does not<br>typically spear its prey. Instead, it<br>slashes through schools of fish and<br>squid, stunning or injuring victims<br>before swallowing them. Adults commonly<br>reach about ten feet in length, and the<br>largest recorded specimens have exceeded<br>1,000 pounds. Females generally grow<br>larger than males.<br><br>Remarkable adaptations support this<br>hunting lifestyle. Swordfish often spend<br>daylight hours in d<br><br>[...]</td>
<td valign="top" width="33%"># Swordfish<br><br>The swordfish (*Xiphias gladius*) is a<br>large predator named for its bill, which<br>is long and flat like a sword. It lives<br>in temperate and tropical waters of the<br>Atlantic, Pacific, and Indian Oceans. It<br>is also the only living member of its<br>family, Xiphiidae.<br><br>The swordfish uses its bill to slash,<br>although many people believe it spears<br>its prey. It swings the bill through<br>schools of fish and squid, then swallows<br>the stunned or injured animals. The bill<br>can be a third or more of the fish's<br>body length. Adult swordfish commonly<br>reach about ten feet, and the largest on<br>record weighed more than 1,000 pounds.<br>Females generally grow larger than<br>males.<br><br>The swordfish can hunt in deep, cold<br>water because it heats its own eyes and<br>brain. It has a specialized organ near<br>the eyes that produces the heat. Warm<br>eyes see more sharply, so the swordfish<br>can track fast prey in dim water. It oft<br><br>[...]</td>
</tr>
<tr>
<td colspan="3">
<strong>Traffic essay</strong>, task 69, 
<code>essay</code>. 
Violations: 18 before, 8 after.
</td>
</tr>
<tr>
<td valign="top" width="33%">Write a 300-word essay on why adding a<br>road can make traffic worse. The reader<br>drives to work every day and has never<br>studied traffic.</td>
<td valign="top" width="33%">**Why a New Road Can Slow You Down**<br><br>If your drive to work is crowded, the<br>solution seems obvious: build another<br>road. More pavement should mean more<br>room for everyone. Yet cities that add<br>roads often find that traffic returns<br>within a few years, and sometimes it<br>gets worse. There are two main reasons.<br><br>The first is that a faster road attracts<br>more drivers. Think of the trips you<br>avoid because of traffic. Maybe you<br>leave home early, take a back street, or<br>skip errands at rush hour. When a new<br>road opens, those choices change. Early<br>risers sleep in, back-street drivers<br>return to the highway, and some bus<br>riders decide to drive. Over time,<br>people even move farther from work<br>because the commute seems easy. Each<br>decision makes sense, but together they<br>fill the new space. Traffic planners<br>call this induced demand.<br><br>The second reason is stranger. Even with<br>the same number of cars, a new road<br><br>[...]</td>
<td valign="top" width="33%">**Why a New Road Can Slow You Down**<br><br>If you drive to work in heavy traffic,<br>you probably want your city to build<br>another road. You would expect more room<br>for every car. Yet a new road often<br>fills up within a few years, and<br>sometimes it makes your drive slower<br>than before.<br><br>A new road fills up because drivers<br>change their plans. You may already plan<br>around traffic, e.g., by leaving home<br>early or taking a back street. When a<br>new road opens, you can leave later or<br>return to the highway. Other drivers do<br>the same, and some bus riders start to<br>drive. Over time, some people even move<br>farther from work because the drive<br>seems easy. Each person makes a sensible<br>choice, but together they fill the new<br>road. Traffic planners call the added<br>driving "induced demand".<br><br>Drivers can also slow each other down<br>when the number of cars stays the same.<br>Imagine they have two routes to<br>downtown. Each route ha<br><br>[...]</td>
</tr>
<tr>
<td colspan="3">
<strong>Antibiotics and colds</strong>, task 71, 
<code>explain</code>. 
Violations: 8 before, 3 after.
</td>
</tr>
<tr>
<td valign="top" width="33%">Explain why antibiotics don't help with<br>a cold. The reader is a parent who wants<br>them for a sick child. Keep it under 200<br>words.</td>
<td valign="top" width="33%">It's hard to watch your child feel<br>miserable, and wanting medicine that<br>will fix it makes sense. But antibiotics<br>won't help a cold.<br><br>Colds are caused by viruses, while<br>antibiotics only work against bacteria.<br>They attack parts of bacterial cells<br>that viruses simply don't have, so the<br>medicine has nothing to act on. Your<br>child won't get better faster or be less<br>contagious.<br><br>Antibiotics can also cause harm,<br>including diarrhea, rashes, and allergic<br>reactions. Unnecessary use helps<br>bacteria become resistant, making future<br>infections harder to treat.<br><br>What does help is rest, plenty of<br>fluids, saline nose drops, and a<br>cool-mist humidifier. Honey can ease a<br>cough, but never give it to a baby under<br>12 months. Ask your doctor or pharmacist<br>before using cold medicines, especially<br>for young children.<br><br>Yellow or green mucus is common with<br>colds and doesn't by itself mean your<br>child needs antibiotics.<br><br>[...]</td>
<td valign="top" width="33%">Antibiotics won't help your child get<br>over a cold faster. They kill bacteria,<br>but colds are caused by viruses.<br>Antibiotics work by attacking parts of<br>bacteria, and viruses don't have those<br>parts.<br><br>Antibiotics can also harm your child.<br>They can cause side effects, e.g.,<br>diarrhea, allergic reactions. They also<br>give bacteria a chance to become<br>resistant, which means the medicine may<br>not work when your child really needs<br>it.<br><br>Your child will usually recover with<br>rest and plenty of fluids. Children over<br>12 months can also have honey for a<br>cough, but honey is dangerous for<br>younger babies. Young children can be<br>harmed by some cold medicines, so ask a<br>doctor or pharmacist first.<br><br>Your child may still need a doctor,<br>because a bacterial infection can follow<br>a cold. Call if your child has ear pain,<br>a high or lasting fever, signs of<br>dehydration, or symptoms that worsen or<br>return after improving. Yel<br><br>[...]</td>
</tr>
<tr>
<td colspan="3">
<strong>Engineering brief</strong>, task 67, 
<code>project_update</code>. 
Violations: 9 before, 7 after.
</td>
</tr>
<tr>
<td valign="top" width="33%">Write a short Slack brief for<br>engineering. Cover these facts: search<br>ranking moved from heuristics to a<br>scored model, p95 latency went from<br>900ms to 220ms, recall on long queries<br>is still untested, the old heuristic<br>path is still in the repo as a fallback,<br>dark mode shipped, the invite link bug<br>is fixed, analytics export is blocked on<br>a schema mismatch, the renderer got some<br>cleanup, and a few small copy edits<br>landed.</td>
<td valign="top" width="33%">**Engineering update**<br><br>**Search ranking:** Ranking now runs on<br>a scored model instead of heuristics.<br>p95 latency dropped from 900ms to 220ms.<br>• *Not yet tested:* recall on long<br>queries. Treat result quality there as<br>unknown for now.<br>• *Fallback:* the old heuristic path is<br>still in the repo if we need it.<br><br>**Blocked:** Analytics export is held up<br>by a schema mismatch.<br><br>**Shipped**<br>• Dark mode is live<br>• Invite link bug is fixed<br><br>**Minor:** Some renderer cleanup and a<br>few small copy edits also landed.</td>
<td valign="top" width="33%">**Engineering update**<br><br>**Search ranking** moved from heuristics<br>to a scored model, and its p95 latency<br>went from 900ms to 220ms. However,<br>recall (the share of relevant results<br>that search returns) is still untested<br>on long queries. The old heuristic path<br>is still in the repo as a fallback.<br><br>**Analytics export** is blocked on a<br>schema mismatch.<br><br>**Dark mode** shipped, and the invite<br>link bug is fixed. The renderer also got<br>some cleanup, and a few small copy edits<br>landed.</td>
</tr>
</tbody>
</table>
