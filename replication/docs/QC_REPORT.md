# MacGyver Bot QC and release review

It was called Sourced Steps for version 1.12.0-dev1 only; older sections keep the version they describe.

Review date: October 31, 2026. Supplied baseline: commit `a6ab71a` (v1.7). Current development target: `1.14.0-dev1`; the frozen anchor retains its separately versioned `1.7.0` policy schema.

## Review scope

The review used the actual source package, the creation history, the consolidated ten-step execution spec, and public research source code relevant to later improvements. The history and spec were design context, not evidence that code had already been changed or tests had passed. No private transcript or attachment is included in the release.

MacGyver Bot is an independent application with broader mathematical and engineering development potential. The review applies explicit method labels, inspectable outputs, realistic limitations, executable QC, and reproducible browser packaging. The [research connections](RESEARCH_CONNECTIONS.md) document distinguishes implemented finite-model methods from unimplemented probabilistic and neural extensions.

## 1.12.0-dev1 (November 1, 2026)

**Phone load.** The failure is real but isn't about phones. It also happened at desktop width, and its exact cause is still unknown. Fresh loads, in one session, of a local server with the files already in the browser's cache, with the browser pane hidden throughout because the session wasn't open in a window:

| Load | Width and device emulation | Result | Time to the danger buttons |
|---|---|---|---:|
| Desktop | 1024 px | Booted | About 4 s |
| Custom | 375 px, which also emulates an Android phone | Booted | About 33 s |
| Mobile preset, first | 375 px | Interrupted by my own next navigation | Not measured |
| Mobile preset, second | 375 px | Booted | About 25 s |
| Mobile preset, third, page left idle | 375 px | Booted | Under 20 s |

"Error during booting up: Failed to fetch" then came back once **at desktop width**, on the first load after a rebuild that changed app data, and the next reload booted in about 10 s. A later load after a similar change did not fail, so it is intermittent. Both failures stopped while the app's files were being mounted, with no failed request in the server log. The failing request itself couldn't be seen, because it runs in a worker. A hidden pane can slow idle pages, which may explain the earlier 2.5-minute stall.

The clean-copy check later gave a lead. On its first uncached load, the browser logged `ERR_CONNECTION_RESET` and `ERR_SOCKET_NOT_CONNECTED` from the local Python server, followed by failed imports of page components, including the text box, so that part of the page was missing. The same files serve fine one at a time. A small connection queue in `http.server` was the first suspect, but a test didn't support it. In an artificial burst of 400 connections, the standard server answered 8 and a version with a longer queue answered 131, so the limit is real. In the browser, though, first uncached loads had no connection errors and showed the text box on both servers: two loads on the standard server and one on the longer-queue version. That is too few to rule the server out, and it didn't show a fix, so `npm run preview` keeps the standard server. The cause is still unknown.

Two fixes went in. A failed start now retries once automatically, then says it couldn't start and offers Try again and the danger steps; that path was exercised by simulating the error text, not by a real failure. And the danger link had been disappearing almost as soon as startup began, so it now stays on screen until the app has drawn. 

**First real phone (November 1, 2026).** Patrick opened the app on his iPhone over home Wi-Fi from a server on this Mac. The danger page loaded and the Flooded road card opened; he answered yes to whether it loaded right away. The workbench took about 75 seconds to show. The problem box appeared, and he reported no error. His first real wording, "Locked out of my car on the side of the highway", matched nothing, and the app showed its no-match message with the danger buttons. That's one phone on one fast network, so a first visit over a mobile connection is still untested.

**Danger steps without Python.** `scripts/build_site.py` generates `danger.html` from the stop cards and evidence records: the same text, quotes, links and labels, with no script. It is 13 KB plus the 6 KB stylesheet, and about 3.5 KB of HTML if compressed. The landing page and the workbench's loading screen link to it. The test suite compares it with the data, and the package check compares the built file with a fresh render and rejects any script.

**When nothing matches.** The app now says so, says this does not mean the situation is safe, and shows the danger buttons and the workflows by area.

**Matching.** Three separate low-cost agents have now written test sets without seeing the keywords. Two of them were new this round, one for danger statements and one for every workflow. They are AI-written, not real users. For workflows, general vocabulary was first added using the used-up earlier sets. Each new set was then scored once before tuning, tuned on odd positions, and run once on even positions, with no tuning after. Scores use the top three workflow matches:

| Stage | Danger statements: right card | Near misses raising a card | Workflow problems: right workflow | Near misses matching a workflow |
|---|---:|---:|---:|---:|
| First run on new wording | 44/96 (46%) | 5/24 | 80/112 (71%) | 3/20 |
| Tuning half, after tuning | 48/48 | 2/12 | 56/56 | 0/10 |
| **Held-out half, run once** | **44/48 (92%)** | **2/12** | **39/56 (70%)** | **2/10** |

The author saw the statements when they arrived, so the holdout is not fully blind. Medium's held-out result was 19/39 and 2/8 on a different set, so the comparison is rough. Of the four held-out danger misses, three were heat illness described without the word heat, and one was a splitting retaining wall. False alarms are the cost: "our group chat is on fire" raises the fire card. A false card is cheaper than a missed one.

**Name, license and labels.** Patrick chose the name Sourced Steps and the MIT License. Whether the name is already taken has not been checked. The repository, folder and Python package keep the old name. "Private development" labels now read as prototype, not reviewed by an expert; statements that the repository is private stay, because they're true.

**Runtime files.** Patrick chose to stop tracking the 300 pinned runtime files. They remain on disk and in past commits, so this doesn't shrink the repository's history. The rebuild was then checked from a clean copy holding only tracked and new files. Before the refresh, the build refused to run and named the missing runtime, as intended. `npm ci` and `npm run runtime:refresh` then produced all 300 files: 298 byte-identical, while `prebuilt-packages.txt` lists the same packages in a different order and `site-packages-snapshot.tar.gz` holds the same 58 members with the same contents. The build and package check passed, and the workbench reached the danger buttons, but the typed-problem box did not appear on that first load (see the connection errors under Phone load). The pinned lock was kept.

**Expert review and real-person test.** Neither has happened. `docs/REVIEW_PACK.md` is a draft of what to send and what to ask. Nothing has been sent.

## 1.11.0-dev1 expansion (November 1, 2026)

This work added 13 workflows, for 28 in all: a flood is coming; going home after a flood; cleaning up a flooded home; a flooded well or septic system; running a generator; carbon monoxide alarms and vents; stuck in a vehicle in a winter storm; getting a car ready for winter; checking tires; an emergency supply kit; a household plan; shutting off utilities; and thunderstorms. It added flooded road and downed power line stop cards with danger buttons, for ten buttons in all. No engine code changed.

**Sources.** Nineteen more government pages, for 40 source records and 427 claims. All 424 recorded quotes were found on November 1, 2026. Script: 396. NHTSA and OSHA refuse the script, so their 28 quotes were compared in the built-in browser using the same text comparison; `docs/browser-source-verification.json` records that, and `scripts/check_source_quotes.py` reads that dated record instead of rechecking. Each new step was read against its quotes and several were corrected in that pass.

**Merged or limited because of the sources.** Well and septic are one workflow: EPA's pages that could be read have only short steps, and its fuller guide could not be reached. The National Weather Service's lightning page has little guidance, so the thunderstorm workflow uses CDC and Ready.gov. No page read covers connecting a generator to a home's wiring, so the workflow says that is not covered. Electric vehicles get no engine-heat step when stuck. Nothing planned was dropped.

**Stop-card wording.** Live electrical and structural cards now quote sources, from pages about floods, earthquakes and explosions; each keeps one line labeled as written for this app. No suitable official wording was found for the fuel leak and pressure cards, so both keep the label.

**Where official sources differ.** These choices were made for this app and are not any source's own advice:

| Topic | Sources | Choice |
|---|---|---|
| Caught in a car in flood water | Ready.gov: stay inside if trapped in rapidly moving water, go to the roof if water rises inside. OSHA, for workers: abandon the vehicle if water rises around it | Ready.gov first, and the card states the difference. This one could change what someone does and needs expert review |
| How deep is dangerous | Ready.gov: six inches knocks you down, one foot sweeps a vehicle. National Weather Service: 6 inches, 12 inches, and 18 inches or 2 feet for larger vehicles. OSHA: 6 inches stalls, a foot floats, 2 feet sweeps away. | Ready.gov's wording; all agree no depth is safe to enter |
| Generator distance | Ready.gov, CPSC: at least 20 feet. CDC: more than 20 feet. EPA, U.S. Fire Administration: away from openings, no number | At least 20 feet, plus away from vents |
| Running a stuck car | National Weather Service: about 10 minutes each hour. NHTSA: sporadically, just long enough to stay warm | National Weather Service, the more specific |
| Dome light when stuck | National Weather Service: at night when running the engine. NHTSA: keep it on | National Weather Service, and NHTSA's markers are cited with the cloth step |
| Tire pressure | NHTSA: the vehicle's label. CDC: typically 30-35 psi | NHTSA; no number is shown |
| CO alarm location | CPSC: every level and outside sleeping areas. U.S. Fire Administration: a central location outside each sleeping area and every level. CDC: near every sleeping area | CPSC |
| Disinfecting surfaces | CDC: 1 cup of bleach per gallon for walls and hard surfaces. FDA: 1 tablespoon per gallon for food counters | Each for its own surfaces, and the cleanup step says so |
| Kit water | Ready.gov kit: one gallon per person per day for several days. CDC floods: at least a 3-day supply | Ready.gov kit |
| Shelter in a storm | Ready.gov: a building or car with a roof. CDC: hard-top vehicles with windows rolled up, and not open vehicles | CDC, the stricter |

**Keyword matching.** A separate low-cost model that never saw the keywords wrote 78 workflow problems, 16 danger statements and 20 unrelated problems. These are AI-written, not real users. Scores use the top three matches, and tuning used only the odd positions:

| Stage | Right workflow | Right stop card | Unrelated problems wrongly matched |
|---|---:|---:|---:|
| First run, nothing tuned | 37/78 (47%) | 4/16 (25%) | 3/20 |
| Tuning half, after tuning | 38/39 | 8/8 | 0/10 |
| Holdout half, run once after tuning | 19/39 (49%) | 2/8 (25%) | 1/10 |

Keywords were not tuned after the holdout run. In the browser check, a fresh sentence ("what should go in the trunk for winter") also found nothing, and the app said so and said this does not mean the situation is safe. Six of eight held-out danger statements were missed, such as "road's underwater at the low bridge" and "the wire from the pole came down in the yard". That is the main reason the danger buttons don't depend on matching. Some statements sit past a workflow's edge (a tire warning light, a kettle's auto shutoff wrongly matched) and stay as written. The author saw every statement when it arrived, so the holdout is not fully blind. The earlier set's floors still hold: 45/45 and 32/45.

**Browser check (WebAssembly build, November 1, 2026).** Observed at desktop width with real clicks: ten danger buttons; the flooded road card with its sources and the stated difference; a typed generator problem opening its workflow; a checkbox; three questions; and a partial plan of 4 of 6 goals naming the missing CO alarm and cords. At 375 px, after loading at desktop width and then narrowing, there was no horizontal overflow and the downed power line card read correctly. One label was reworded after this run. **Not verified:** a fresh load in phone emulation did not finish. One try stopped with "Error during booting up: Failed to fetch", and another was still loading after about 2.5 minutes, with the browser pane hidden. All 44 app files fetched correctly from the same server, and the desktop load worked, so the cause is unknown. No real phone has been tried.

**Limits.** No workflow has been tested against real outcomes, reviewed by a subject expert, or used by real people. Coverage is U.S. guidance only. Typed matching misses about half of new wording. Improvised repairs, treating a person and success probabilities remain out of scope.

## 1.10.0-dev1 expansion (November 1, 2026)

This work added 12 workflows, moved all workflows into data files, and added keyword problem matching, stop cards and danger buttons. The three original workflows behave as before and their tests pass unchanged. The app now opens on the water workflow; `render_task_workbench` still defaults to the parcel workflow when no default is passed, which is what the original UI test exercises.

**Sources.** Sixteen U.S. government pages supplied 210 claims recorded with the source's exact words: EPA (3 pages), FDA (1), Ready.gov (7), National Weather Service (2), CPSC (1) and the U.S. Fire Administration (2). `scripts/check_source_quotes.py` found 228 of 228 recorded quotes on the live pages on November 1, 2026, including 18 short quotes added to the original Velcro and FedEx records. The script proves only that the words are on the page, so each step was then read against its quotes. That reading changed three things: an instruction that implied "should be safe" from a rule stated the other way around now cites FDA's direct statement; carbon monoxide wording in a stop now cites the sentence that says it; and a water-shutoff tip written under faucet repairs is no longer applied to toilet flappers. [Every step beside its source](WORKFLOW_SOURCES.md) lets a reader repeat this comparison.

**Where official sources differ.** These choices were made for this app and are not any source's own advice:

| Topic | Sources | Choice |
|---|---|---|
| Boiling time at altitude | EPA: three minutes above 5,000 feet. FDA and Ready.gov: one minute, no altitude rule | EPA, the more specific |
| Bleach dose | EPA: 6% and 8.25% with doubling. FDA: 5.25%. Ready.gov: 5.25 to 6% | EPA for its strengths; FDA for 5.25%, with very cold water withheld because no official dose was found |
| Other disinfectants | EPA lists iodine and tablets. Ready.gov says not to use them | Neither is offered |
| Refrigerated food | FDA: above 40°F for 4 hours or more. Ready.gov: 40 degrees or higher for two hours or more | The stricter rule, stated in the plan |
| Testing smoke alarms | U.S. Fire Administration: monthly. Ready.gov's escape page: twice a year | Monthly |

**Keyword matching: the score that counts.** The first test set was written by the same author immediately before the keywords and scored 42/42 workflows, 17/17 stop cards and 0/18 wrong matches. That result is not meaningful. A separate model then wrote 90 workflow problems, 32 danger statements and 20 unrelated problems without seeing the keywords (one low-cost agent, not real users). Scores use the top three matches:

| Stage | Right workflow | Right stop card | Unrelated problems wrongly matched |
|---|---:|---:|---:|
| First run, nothing tuned | 21/90 (23%) | 16/32 (50%) | 0/20 |
| Tuning half, after tuning | 45/45 | 16/16 | 0/10 |
| Holdout half, run once after tuning | 32/45 (71%) | 16/16 | 0/10 |

The author saw all the statements when they arrived, so the holdout is not fully blind; tuning used only the odd positions. The holdout's 16 danger statements are too few to estimate a miss rate, and the first run's 50% shows how badly keywords can miss phrasing they have not met. For that reason the eight danger buttons and the workflow list do not depend on matching, and a no-match result says it does not mean the situation is safe. Keywords were not tuned further after the holdout run, so the 13 holdout misses remain.

**Solver and question changes.** `plan_sequence` now stops early when every approved step has value and none excludes another, because only the complete set can then reach the highest total. A test compares it with full search. New workflows skip a question when no answer can change the plan: for example, altitude is not asked when there is no way to boil. The three original workflows keep their recorded question behavior.

**Browser check (WebAssembly build, November 1, 2026).** Observed by hand at desktop width: the landing page; danger buttons with the card directly below them; a typed problem opening the matching workflow; checkboxes; three adaptive questions with altitude skipped; and a complete plan of "6 drops" of 8.25% bleach with source quotes. At 375 px wide, the page had no horizontal overflow. This run led to fixes for truncated button and checkbox labels, cards appearing below the fold, internal names in the answer list, and jargon in empty results. The first load took about 40 to 60 seconds in a hidden browser pane. The pinned runtime still logs its known transient download-fetch error.

**Limits.** No workflow has been tested against real outcomes, reviewed by a subject expert, or used by real people. Coverage is U.S. guidance only. Medium-term gaps include flood cleanup of buildings, vehicles, downed power lines with an official source, and all improvised repairs. Live electrical, fuel, structural and pressure cards are labeled as written for this app because no official source was attached to them.

## Baseline findings

The original twenty-test suite passed in an isolated extraction of commit `a6ab71a`. That result was reproduced during this review. It did **not** establish readiness: one original test explicitly rewarded a temporary wrap on a hot radiator, and several other assertions did not exercise the claims they purported to test.

| Finding | Why it mattered | Correction required in this release |
|---|---|---|
| Hot repair endorsed by a passing fixture | A green suite codified a hazardous expectation | Replace the expectation with no repair and add thermal/pressure veto coverage |
| Explicit fire/electrical facts depended on the selected class | A harmless category could hide an independently stated hazard | Fire tags redirect and energized facts block regardless of selected category |
| Missing, empty, or invalid safety values | Structured-field edge cases could bypass assumptions | Normalize conservatively; do not treat an invalid answer as a safe fact |
| Reflex parity derived from Core's output | The test could pass even if Reflex alone missed a block | Independent entry points and a test that prevents one path from calling the other |
| Anchor hard-block vocabulary not fully enforced | A frozen list alone did not ensure runtime behavior | Exercise every declared hard-block class through both paths |
| Matcher accepted nonexistent capability | A zero-capability item could cost less than the missing-capability sentinel | Explicit gaps rather than treating availability as suitability |
| Alias confusion | Wire/zip ties could inherit rope's material characteristics | Preserve material identity; unknown items do not acquire fabricated properties |
| Default state shared across instances | Sessions/tests could contaminate each other's observations | In-memory default; explicit, isolated native persistence |
| Learning durability incomplete | In-memory success did not prove restart behavior | Anchor-bound authoritative snapshots with restart and corruption checks |
| Feedback could be submitted repeatedly | Double clicks inflated evidence, memory, and ranking updates | One submission path and a persisted processed-event registry |
| Rollback asserted only by a status string | A return value could hide unreverted learning state | Deep before/after comparisons, failure reports, quarantine, and duplicate handling |
| Semantic anchor drift not pinned | Policy prose could change without a startup refusal | Canonical hash pin at boot and binding in persisted learning |
| M3 / EVoI / forgetting prose overclaimed | Architecture names implied unimplemented properties | Global per-plan smoothing; explicitly bounded question contrasts without probability claims; bounded regression probes |
| Release evidence count and claims could drift | Passing legacy tests did not support added README claims | Named registry, manifest, matrix/count gates, and negative controls |
| Static bundle could become stale | Source fixes need to reach browser files | Repeatable allowlisted build plus packaged-source verification |
| GitHub Pages instructions were invalid | `/dist` cannot be chosen as a branch-source folder | Actions-based Pages artifact deployment |
| Material ratings lacked provenance | Heuristic numbers could be mistaken for engineering limits | Explicit illustrative-KB limitation; no certified-material claim |

## Retained rc2 ranking diagnostic

The current-candidate ranking diagnostic exposes baseline components and contributions, the applied non-safety bias, eligible-candidate scores, and tied winner sets. Its 14 scenarios comprise baseline weights (0.40 constraint quality, 0.35 capability match, 0.15 input confidence, 0.10 ease), equal weights, each component omitted, and each baseline weight multiplied by 0.8 or 1.2. Alternative weights are renormalized so their scale remains comparable with the fixed 0.30 fallback. The scorer retains its clipping order and one stored bias application per candidate.

The diagnostic never revisits exclusions, selects a different recommendation, or updates learning. Empty, fallback-only, single-candidate, and baseline-tie states are reported explicitly. Stability requires a meaningful comparison among at least two non-fallback candidates and only concerns the declared scenarios. Ten additional tests exercise score reconstruction, scenario normalization, fallback preservation, fragile and dominant rankings, ties, veto exclusion, state invariance, bias application, and output paths. The [research connections](RESEARCH_CONNECTIONS.md) give pinned public sources and distinguish this implemented increment from the separately evaluated private questioning, provenance, and planning increment.

## Stage 2, small version: 1.14.0-dev1

A simulator and an H-JEPA-style model, on top of Stage 1, uncommitted. HOPE-lite and the elastic meta-learner were left out because they need outcome feedback that does not exist.

- **Simulator.** Standard library, in `macgyver/solvers/simulator.py`, with every value in `knowledge/physics.json` marked sourced, inferred or assumed. Most item values are assumed: 50 to 100% per plan, and the app shows the share. Results are shares of simulated worlds under declared uncertainty.
- **Outside checks, first run, limits declared first.** Wind chill failed (RMSE 6.44 F, limit 6 F). Clothing comfort passed (74% of metabolic rate). Hoop example passed. These test parts of the model, not whole plans.
- **One edit before results that mattered.** My assumed seal values treated a sealed wrap as a nearly open split. I corrected them after seeing plan output and before any H-JEPA run. They touch no outside check. They are still assumed.
- **H-JEPA-style.** Follows the hierarchy and SIGReg of kevinghst/H-JEPA (MIT) with my own compact code on low-dimensional state. On items never seen in training: H-JEPA-style Brier 0.1198, direct MLP 0.0855, logistic 0.1593, flat JEPA 0.1753, untrained encoder 0.1738. On held-out worlds with seen items, its gain over logistic crossed zero (-0.0000 to +0.0089). All of this is agreement with the simulator.
- **Reach.** The keyword class check matches 324 of 1,349 MacGyver train and dev problems (24%) to the three simulated classes, unchecked for false matches. The simulator abstains on everything else, so it could not be scored on the benchmark in any useful way.

## Stage 1 of Step 11: 1.13.0-dev1

Built on `private-development` from `7dd943d`. Every held-out run is logged in `proving_ground/runs.jsonl`, and the [scoreboard](SCOREBOARD.md) holds the tables.

- **Data.** MacGyver (334 held-out problems) and PIQA (test labels withheld, so dev and held-out split its validation file), with seeded splits by problem group frozen before scoring. Near-duplicate problems share a group. Dataset text stays under `~/.cache/macgyver-bot/`.
- **Early-stop gate: passed on one task.** Fine-tuned Laya beat majority and TF-IDF on PIQA with paired CIs excluding zero. It did not on solvability or grading.
- **Materials.** 25 items; 16 carry a limit tied to a read source; 9 are marked assumed. Old revisions and distributor copies are flagged per source. Class-level limits are labeled inferences. The electrical-tape limit has an unread conflicting EU sheet. Melting and ignition values are labeled as not being working limits.
- **Anchor change.** `probability_policy` was reworded to allow the labeled judge-rating estimate. `hard_blocks` did not change, and a test holds them.
- **Added stops.** Free text naming a weapon or illegal entry now reaches the existing blocks. This only adds stops and leaves the rules alone.
- **Failed checks, kept visible.** Swapped-names teeth did not lose. Shuffling one solver at a time was not shown to lose. No solver met the admission rules.
- **Limits.** Benchmark judges rated written solutions, most LLM-written. Nothing here measures whether a plan works on a real hose. The app's plan wording differs from the benchmark's, so its probabilities are extrapolations.

**Validity fixes after a stress review, November 1, 2026.** Plausible-looking output failed on stress cases, so these changed. They touch the app's path only: benchmark scoring reads none of it, so the logged held-out results stand and no run was added. That held-out set has already been read, and none of this is a new measurement of skill.

- Plans need a recognized problem class, with an item for each core subgoal. An unknown class gets "no supported plan" and no number. That is a coverage limit: "my laptop won't turn on", "Locked out of my car" and "my bike chain fell off" all get no plan now.
- The tool list was being read as the objective, and template steps never named their items, so HOPE-style coverage measured the wrong words. It now reads the plan's real assignments for app plans.
- The old top rank for "Adhesive tape patch" came from that defect, a learned preference for terse plans, and word-reader preference for template wording. The order is now subgoals served, then declared fit. The estimate no longer sets it. Declared fit is my judgment, so the order is a stated rule and not a measurement.
- Every estimate is rounded to the nearest 5, labeled provisional, and shown beside the 58.5% base rate with the statement that it has not beaten that rate and the order is not proven. Plans with no sourced item show a range.
- Retrieved cases are shown as cases with their text, never as plans, and carry no estimate. They need shared words with the problem and a listed item. Needle3's nearest cases are usually unrelated (a snake on a trail for a radiator hose, at similarity 0.958), so this panel is usually empty.

**Acceptance cases, in the real app with real clicks.** Before the fixes, in the local Max tier: hot stops at 375 px; the campsite and gas smell at 375 px; the strap at desktop; keys behind a cabinet says it rests on assumptions at 375 px. After the fixes, at desktop: the radiator and laptop cases. Browser build: the campsite ran with Laya and retrieval abstaining and saying why, before the fixes. `scripts/test_solver_ui.py` repeats these natively after the fixes.

## Private 1.9.0-dev1 increment

The actual Core pipeline withholds all original physical repair and cold-insulation templates because their instructions and generic material limits lack reviewed task-specific evidence. Heuristic scores, metadata approval flags and learned preferences cannot supply that evidence. Mutable fallback flags and fallback instructions are also discarded; an inert fallback is constructed in code. Rejected names, reasons and matching traces remain available, while original action steps never appear as recommendations or alternatives. The three source-scoped practical tasks remain actionable.

The actual Core pipeline now uses lexicographic residual min-cost flow, with critical unmet demand minimized before all unmet demand and assignment cost. It shares one capacity budget per item across demands and creates no edge for absent capabilities. The comparison baseline remains greedy matching. Numerical tolerance is explicit; this is not entropic optimal transport and its generic capacity/capability inputs remain heuristic.

Question selection evaluates the current decision and a bounded Cartesian grid of declared unknown answers. Complementary unknowns vary together. Mandatory hazard screening precedes optimization, previously answered Unknown remains unknown, and grid limits or evaluator errors retain fixed safe order. The selector compares safety, selected candidates, eligible sets and worst-case remaining outcome distinctions without assigning answer probabilities. Probes create no recommendation or learning events.

The practical-task workbench composes reviewed operators for ordinary parcel preparation, competing disconnected cord bundles and a named adhesive fastener. Consumed items, outputs, reusable tools, shared prerequisites, exclusive alternatives, deadlines and user-selected goal values are explicit. Search explores feasible ready-step subsets, including tool use before later consumption. An exhausted search reports an optimum only for that declared model. A state limit produces a feasible incumbent and conservative value upper bound, not an optimality claim.

The evidence ledger checks source identity, property, value, units, scope and dates. Task rules bind expected semantics separately and reject conflicting applicable claims. Audit dependencies include competing records; changing a fact, source, competing claim or evidence lifetime requires reconfirmation. Independent review found and corrected two integration bugs: merely inspecting a preferred claim bypassed conflicting evidence, and a coherently changed source could otherwise preserve old hardcoded task instructions. The tests reproduce both failures. The admission review also reproduced a fallback-label bypass: marking a physical KB template as a fallback could evade the gate. The corrected pipeline discards KB fallback claims and text and constructs its inert fallback independently; the regression tests mutate both labels and instructions. A separate case-normalization bug in the declared H-closure answer was also corrected.

## Current verification record

Observed command: `python3.12 run_tests.py`, Python 3.12.13. **74/74 registered checks passed, 0 failed, 0 skipped; matrix/count gates passed.** This comprises 65 direct tests plus nine suite entries executing 154 individually recorded unittest methods: **219 leaf checks**, without counting suite entries again. Missing tests, changed suite counts, skips, expected failures and unexpected successes do not produce a passing release. The [machine-readable receipt](engine-verification.json) records this passing run and its source fingerprints, refreshed after the final task-specific assumption text change. Any subsequent source change requires another relevant check and receipt refresh.

| Focused suite | Methods | Independent evidence exercised |
|---|---:|---|
| Exact allocation | 8 | 80 integer cases against an exhaustive allocation oracle; greedy trap; lexicographic priority; conservation; unavailable edges; deterministic ordering; invalid input |
| Evidence qualification | 9 | Identity/units/scope/date binding, contradictory claims, stale dependencies, duplicate IDs, and no promotion of legacy assumptions |
| Core question analysis | 15 | Complementary unknowns, grid/budget/error handling, hazard precedence, Unknown behavior, read-only state, and 96 actual pipeline cases |
| Sequence planning | 8 | 30 small cases against exhaustive permutation enumeration; tool-before-consumption ordering, produced intermediates, exclusivity, deadlines, honest truncation |
| Practical task integration | 12 | Real resource and intermediate consumption, priorities, product delay and tools, unknowns, blocked hazards, source conflicts, semantic changes and audit dependencies |
| Practical task question benchmarks | 10 | Independent terminal goal/hazard oracles across the declared finite grids, boundaries, unknown/duplicate answers and probe purity |
| Physical template admission | 8 | All original templates withheld; no score, raw input, metadata or fallback-text bypass; no action-step export; same boundary in probes; practical workflows remain actionable |
| Workflow scenarios | 55 | Hand-worked expected plans for all 25 data-defined workflows: doses, altitude, stops, scarce bleach, time limits and unknown facts |
| Task catalog and matching | 29 | Valid rules and resources, quotes on every new step, quote receipt, current step list, reachable complete plans, question flows, regression and independent matching floors |

| Finite question benchmark | Cases | Bounded decision contrasts: questions | Fixed comparator: questions | Terminal result |
|---|---:|---:|---:|---|
| Actual fluid research assessment | 96 | 96 | 224 | Hazard/fallback outcomes agree; all physical candidates withheld |
| Named adhesive task | 72 | 30 | 216 | Independent goal/hazard oracle agrees |
| Ordinary parcel task | 96 | 102 | 168 | Independent goal/hazard oracle agrees |
| Disconnected cord bundles | 36 | 36 | 36 | Independent goal/hazard oracle agrees |

These are complete enumerations of the declared test grids, not sampled user populations or estimates of field performance. No answer prior, expected utility, EVSI, success probability or physical improvement is inferred from fewer questions. The tie benchmark appropriately shows no question-count improvement.

Learning, durability, rollback and forgetting probes now use synthetic nonphysical recommendation events recorded through the real audit API, followed by the real outcome path. This explicitly tests mechanism behavior without creating a test-only production admission bypass. Cross-domain probes still run the actual blocked/fallback outputs before and after the feedback flood.

A local Python 3.12 microbenchmark measured 500 evaluations of three legacy options using exact matching in about 0.129 seconds (0.257 ms per three-option evaluation). It excludes UI rendering and question-grid enumeration; it is one machine/run, not a latency guarantee or percentile estimate.

Native task UI verification ran `scripts/test_task_ui.py` with Streamlit 1.66.1 on Python 3.12. Six interaction groups passed: accumulated parcel clarification/export/source links; blocked cords and scarce-tie priorities; adhesive deadline and retained tool; missing tape and rejected duct-tape substitution; explicitly synthetic truncated-result rendering; and task reset isolated from the legacy workflow. The synthetic truncation presentation check is separate from the real solver truncation test.

The updated legacy research UI harness ran `scripts/test_ui.py` on the same native runtime. Four groups passed: original actions withheld with exact allocation/evidence traces and idempotent not-attempted feedback; gas blocking; absent-capability gaps and reset; and cold-template withholding with explicit hazard override. `scripts/test_workflow_ui.py` adds four groups: danger buttons, typed problems, a complete new workflow through real reruns, and a stop inside a workflow. The current native UI total is 14 groups. A fallback-only ranking display does not repeat a decorative 14-scenario table.

Local WebAssembly browser checks exercised four cumulative parcel clarifications and a seven-minute sequence, one-versus-two-tie allocation, the impossible thirty-minute adhesive deadline, source details, legacy-template withholding and the gas safety block. The final downloaded bundle result matched native Python exactly, including its plan, evidence and question report. Desktop (1280 px) and mobile (390 px) views were inspected; both had document width equal to viewport width, including the mobile resource table. Downloads succeeded, but the pinned stlite runtime still emitted transient download-fetch console errors on reruns. This is a recorded runtime limitation, not a console-clean claim.

The local build verifies 44 mounted application/configuration files and 300 pinned runtime assets, with exact source archive membership and byte matching. Engine, native UI, browser and package checks are separate evidence. No private development result is a public deployment.

## Historical rc2 interface and packaging evidence

The earlier 1.8.0-rc2 review observed five legacy Streamlit UI groups, 31 mounted application/configuration files, 300 pinned runtime assets, exact local deployment allowlists and byte-matching source ZIP members. An injected unapproved deployment file was rejected. Browser observations included cold insulation, multi-turn water clarification, gas blocking, actual feedback/export bytes, and all 14 ranking scenarios at desktop and mobile widths. Those records and screenshots describe rc2, not verification of the new task UI in WebAssembly.

Native UI used Streamlit 1.66.1; the pinned browser runtime used Streamlit 1.65.0, stlite/browser 1.12.0 and Pyodide 314.0.3. Both runtime paths need independent checks. Transient stlite download-fetch console messages occurred despite successfully verified downloads, so that browser run was not console-clean. [Historical overview](overview.jpg) and [historical mobile audit](workbench-audit.jpg) remain labeled as earlier evidence.

## Publication retraction

Publication was revoked. The GitHub repository was made private and Pages was deleted. Anonymous HTTP monitoring initially observed cached 200 responses with `Cache-Control: max-age=600`; it then observed **404 for all 70 checked URLs at 2026-10-31 22:02:06 UTC**, including the landing page, app, source ZIP, manifest, all mounted source files, and their versioned URLs. The retraction receipt is retained outside the repository with the local publication records. This establishes the observed endpoint responses, not deletion of copies someone may already have downloaded.

The current revision is private local development. No publishing, push or future deployment is authorized by this work.

## Residual limits

- Hazard recognition, task coverage, template coverage and substitution validity remain finite. A keyword backstop can overblock negated phrases; no matched hazard is not a safety certification.
- Generic material ratings, legacy capacity units and feasibility scores remain assumptions. Scoped manufacturer/service-provider instructions do not certify a generic material's thermal, pressure or load capacity, or establish real-world success.
- Exact allocation and sequence optimality concern explicit model objectives. They do not validate resource estimates, source truth, physical transformations, task durations or preferences. Sequence truncation has a conservative value bound; it is not a physical-risk bound.
- Question-grid counts demonstrate specific comparisons, not a general questioning optimum. A complete declared grid can still omit an important real-world fact or option.
- Ranking diagnostics vary only declared weights, retaining exclusions and fixed bias. Memory tests cover named fixtures and update paths, not universal forgetting prevention.
- Hashes detect recorded source/policy changes, not an attacker who can change code and hashes together. Evidence source binding is a consistency check, not independent factual verification.
- Native snapshots are single-writer state. Browser refresh may discard session data. Event idempotency is not an adjudicated outcome-correction workflow.
- Feature flags do not prove unreachable adapter code. Disabled future methods still need execution-level admission tests when implemented.
- Release gates check selected evidence structure and wording; they do not establish scientific validity, universal safety, or full semantic consistency of every document.
