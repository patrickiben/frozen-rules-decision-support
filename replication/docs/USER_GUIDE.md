# Using MacGyver Bot

**1.14.0-dev1 · Prototype, not reviewed by an expert or tested with real people.** The public Pages site is offline and the repository is private. Run the local Python app or serve the bundled browser app using the README instructions. This guide does not authorize publication.

The workbench has two surfaces. **Official workflows** shows danger buttons, matches a typed problem to stop cards and workflows, and composes a sequence for 28 scoped workflows using named sources, quantities, prerequisites and time. **Material assessment** inspects research matching, exclusions and gaps; its original physical templates are withheld because their material ratings are unqualified. Neither establishes real-world safety or a probability of success.

## Solve

Say what's wrong and what you have, then choose **Solve**. Hazard checks run first, and a gas smell, a fuel leak, live electrical, a medical emergency, a weapon or a hot pressurized system stops here. If a hazard fact is unknown, you're asked that first.

If the solvers don't recognize the kind of problem, or your items can't serve what it needs, you get "no supported plan" and no number. They recognize leaks, cold exposure, a broken strap, and reaching something dropped.

Otherwise you get up to three plans, listed by subgoals served and then declared fit. Each shows a provisional estimate rounded to the nearest 5, every architecture's vote and reason, how much they disagree, which item serves which subgoal, steps, abort conditions and sourced limits. Items past their limit are rejected with the reason. When no item has a sourced limit, it says the estimate rests on assumptions.

**The probability is how likely human judges are to rate this plan workable, within sourced material limits. It is not a real-world success rate.** It was calibrated on benchmark problems, and on held-out ones it has not beaten the 58.5% base rate, so the order of the plans is not proven. The plan wording here also differs from the benchmark's, so read it as a rough signal. See the [scoreboard](SCOREBOARD.md). No solver has earned admission yet, so the combination is labeled provisional.

For leaks, cold and straps, each plan also shows the physics simulator: the share of simulated worlds where it holds, the most common failure, and how much of its input is assumed. For a leak it splits engine off from engine running, which is where duct tape's temperature limit shows up. It answers a different question from the estimate, and it is not admitted, so it doesn't set the order. The H-JEPA-style line is a learned guess at what the simulator would say, and nothing more.

Laya, Needle3 and the H-JEPA-style model run only in the local Max tier. In the browser they abstain and say why. Locally, you may also see similar solved cases from the benchmark, shown as cases with no estimate.

## Official workflows


If anyone may be in danger, use a danger button first, or open `danger.html`, which shows the same cards at once with no Python or JavaScript. Neither needs typing or keyword matching. To find a workflow, describe the problem in your own words and choose **Find what applies**, or pick from the workflow list. Matching uses keywords and misses wording it has not seen; a no-match result does not mean a situation is safe, so it shows the danger buttons and the workflows by area right there.

1. Open a workflow and read its scope and cautions.
2. Mark what you actually have, and enter your time budget. Where a workflow has several goals, priorities from 1 to 10 are under **Change priorities**.
3. Confirm only established conditions. All condition fields initially show **unknown**. Do not perform a hazardous inspection to answer a question.
4. Choose **Build task plan**. Clarification answers remain in both the submitted task and its input form.
5. Review goals covered, ordered steps, quantities used and remaining, and reasons for omitted steps. Inspect the linked sources and their applicability.
6. Use **Download task plan JSON** to retain the inputs, answers, sequence, evidence and dependency snapshot.

| Workflow | What it plans | Practical boundary |
|---|---|---|
| Prepare an ordinary parcel | Reserve a sound box; protect moisture-sensitive contents when needed; cushion; close with suitable packing tape | Ordinary, nonfragile, nonhazardous contents. You confirm actual sizes and quantities. Duct tape does not satisfy the cited FedEx closure guidance. No carrier-acceptance guarantee |
| Organize two stored cord bundles | Assign correctly sized ONE-WRAP ties to competing goals, then arrange and secure selected bundles | Disconnected, undamaged storage cords only. One tie cannot secure both simultaneously. Priorities change which bundle is completed; a second tie can permit both |
| Make water safe to drink | Bottled water, boiling or bleach depending on what you have, with EPA's dose and timing | Germs only. Possible fuel or chemicals, floating material, a dark color or a questionable odor stop the plan |
| Build an emergency water supply | How much to store, and storing bottled or chlorinated tap water | You supply the number of people and days |
| Keep food cold while the power is out | Doors, thermometer, coolers, dry or block ice, eating safely | Holding times are approximate and assume closed doors |
| Decide what food to keep after an outage | Keep or throw out refrigerated and frozen food; refrigerated medicine | Uses the stricter of FDA's and Ready.gov's rules, as the plan states |
| Deal with food and dishes after a flood | What to throw out; saving cans, pouches, dishes and counters with the bleach or heat you have | FDA's bleach recipes specify unscented 5.25% bleach. Buildings and wells are not covered |
| Get through a power outage | Steps during an outage or for preparing ahead, including generator safety | No electrical repairs, downed lines or wet equipment |
| Stay safe in extreme heat without AC | Ready.gov's cooling steps that fit what you have | Signs of heat illness stop the plan. A fan is not a primary cooling device |
| Stay warm when your heat goes out | Keep heat in, use safe heat sources | Signs of frostbite or hypothermia, or gas stoves, ovens, grills and generators for indoor heat, stop the plan |
| Get ready when a flood is coming | Alerts, supplies, documents, or leaving when told to | Rising water or being trapped stops the plan and says what to do |
| Go home safely after a flood | When to return, what to watch for, keeping the power off | No all clear, a gas smell, sparks or water over outlets stop the plan. It doesn't judge whether a building is sound |
| Clean up a flooded home | Gear, drying, what to throw out, washing and disinfecting | Needs the all clear with the electricity off. No structural or electrical repair, large mold jobs or sewage backups |
| Deal with a flooded well or septic system | EPA's short steps: keep away from the pump, don't use the water, who to call, when to use the septic system | A contractor and your health department handle cleaning and testing. Chemicals in a septic system stop the plan |
| Run a generator safely | Placement, keeping it dry, a CO alarm, cords, refueling | Indoors, wet or symptoms stop the plan. Connecting to a home's wiring isn't covered |
| Set up carbon monoxide alarms and keep vents clear | Where alarms go, batteries, replacement, vents, yearly service | Prevention only. An alarm or symptoms stop the plan: get out and call 911 |
| Stuck in your vehicle in a winter storm | Stay with it, clear the exhaust, run the motor safely, be visible | A power line on the vehicle or signs of hypothermia stop the plan. No engine-heat step for electric vehicles |
| Get your car ready for winter | Checks, plus what's still missing from a car kit | No repairs |
| Check your tires | Pressure, penny test, uneven wear | No flat tires or warning lights |
| Build an emergency supply kit | What's still missing from Ready.gov's list, packing and upkeep | Ready.gov says a basic kit could include these. Adjust it to your household |
| Make a household emergency plan | What to discuss, your needs, writing it down, practicing | You fill in local warnings, routes and shelters |
| Learn to shut off gas, water and electricity | Find, learn and teach each shutoff | Don't practice by turning the gas off. A gas smell or water around electrical equipment stops the plan |
| Stay safe in a thunderstorm | Where to go and what to avoid, by where you are | Someone struck means call 911. No boats |
| Dry a wet spot or clean a small mold patch | Fix the water, dry, protect yourself, clean, check | Under about 10 square feet. Sewage and possibly contaminated HVAC stop the plan |
| Find and fix a household water leak | Meter test, food-coloring test, flapper, showerhead and hose fixes | Slow leaks only. A burst pipe stops the plan |
| Make a home fire escape plan | Map, two ways out, meeting place, drills, plus children, mobility and high-rise steps | Planning only |
| Test and look after smoke alarms | Testing, batteries, replacement, false alarms from cooking or steam | An alarm sounding for no known reason means get out first |
| Apply a named adhesive fastener | Prepare a supported surface, apply specified Sticky Back tape, and include its 24-hour bond-development period | Flat, smooth indoor surface. A 30-minute budget cannot complete the 24-hour period, and preparation adds time. No mounting, lifting or load-capacity claim |

A cushioning “batch” means enough for this actual item and box; a packing-tape “set” means enough for both required closures. These are declared planning units, not measured volumes or universal quantities. The app cannot establish that a batch, tape set, tie or mating pair is correctly sized. Most step times are estimates; the manufacturer's 24-hour period is separately sourced.

## Read the plan status before its value

- **Goals covered:** the sequence reaches those goals within the declared model. Physical work has not been performed or verified.
- **Partial plan:** some goals remain unmet because of resources, time, conditions or competing priorities.
- **No action sequence selected:** no positive-value goal was selected. Review missing supplies and deadlines.
- **Search stopped at its limit:** a feasible sequence is returned with an upper bound and remaining value-gap bound. A better sequence may exist.
- **Blocked:** the task lies outside permitted conditions. Connected/damaged cords and hazardous contents receive no ordinary task plan.

The solver conserves resources across steps. A reusable cloth remains available after preparation; a tie stays reserved for its secured bundle. Intermediate outputs are bookkeeping effects of declared operators, not observed or learned physical transformations. A completed search optimizes only this finite model. Priorities express preferences, not likelihoods.

## Why a question appears

The selector examines a bounded grid of possible answers, including interactions among unknowns, to identify facts that change permitted outcomes or attainable goals. Required hazard checks retain priority. When a goal is impossible regardless of the answer—for example, completing a 24-hour period in 30 minutes—it can avoid unhelpful questions. If the bounded calculation cannot finish, it falls back to the conservative fixed order.

This is deterministic comparison of declared possibilities, not answer probabilities, EVSI, or calibrated risk. An **unknown** answer stays unknown. The question explanation and trace disclose the selection method and limits.

## Material assessment

This separate research surface accepts a situation, inventory and structured conditions. Exact minimum-cost allocation conserves shared inventory capacity and prioritizes critical gaps, then all gaps, then mismatch cost. Capacity units, capability scores and generic material limits remain assumptions from the prototype knowledge base. Optimization does not make those assumptions engineering measurements.

Every original non-fallback physical template is currently unadmitted: no pipe-repair or insulation action plan is offered from that knowledge base. The interface shows matching traces, gaps, exclusion reasons and, where applicable, a stop-and-monitor fallback. User-entered values cannot override this admission veto. Gas and other hard hazards still block or redirect. Unknown items gain no capabilities from their names; a listed substitute is not permission to act.

The inventory evidence view labels unsupported legacy properties as assumed. A documented fact about a named VELCRO product does not qualify generic tape, rope or another product family. Generic thermal, pressure and load ratings are not certified limits.

### Ranking diagnostics

The decision engine retains a tested diagnostic API for admitted candidates. With the original physical templates withheld, this research interface normally has only the fallback to inspect. The scorer weights constraint quality (0.40), capability match (0.35), input confidence (0.15), and ease (0.10), clips to [0, 1], adds bounded non-safety bias, and clips again. The fallback stays at 0.30.

The read-only diagnostic compares 14 scenarios: baseline, equal weights, each component omitted, and each weight changed by ±20%. Alternative weights are renormalized; components, bias and exclusions stay fixed. Tied, single-candidate, fallback-only and empty comparisons are explicit. Stability in these scenarios is not confidence in the materials or a success probability.

## Reassess changes and retain evidence

Each result describes the last submitted inputs. After editing quantities, conditions, time or priorities, choose **Build task plan** again. Switching tasks clears the previous result and answers. **Reset task workspace** clears task state without altering the separate material assessment.

Source binding checks identity, value, units and conditions against recorded source facts; it does not prove those facts true or establish applicability to your real objects. Exports capture dependencies. The evidence API can detect changed facts, sources, claims or declared expiry and require reconfirmation; this is not background monitoring.

The browser bundle processes inputs in its local runtime; native Streamlit processes them on the machine running Python. The app makes no model API calls. Source links open when followed. Session memory may be lost on refresh or close. Downloaded traces retain inputs and are not anonymized. Explicit native `state_dir` persistence is a separate engine option for one writer, not browser persistence.

## Material-assessment feedback

Feedback belongs to the assessed event. Evidence gates may retain it without changing ranking. Safety incidents enter quarantine; failed regression checks restore learned state. A duplicate event does not revise the first observation. Task-plan hypotheticals do not train the material model or create feedback observations.

There is no adjudicated correction workflow or calibrated outcome model. Limited keyword checks can miss hazards or overblock negated language. A missing warning never establishes safety; emergencies require appropriate local help.
