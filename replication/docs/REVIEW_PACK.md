# Expert review and real-person test pack

Nothing in this pack has been sent to anyone, and no review or test has taken place. Patrick chooses who gets it. Until both are done, the app stays labeled as not reviewed by an expert.

## Expert review

**Who.** Ideally one emergency-management or public-health professional for the whole app, plus a licensed electrician or utility safety person for the gas, electrical and generator content. An hour each should cover the priorities below.

**What to send.** [Every step beside its source](WORKFLOW_SOURCES.md), the table of source differences in the [QC report](QC_REPORT.md), and the danger page (`danger.html`).

**Questions, most important first**

1. **Car in flood water.** The flooded road card puts Ready.gov first: stay inside if trapped in rapidly moving water, and go to the roof if water rises inside. It also states OSHA's advice to workers: abandon the vehicle if water rises around it. Is that the right way to show the difference?
2. **Stop cards with text not from a source.** Fuel leak and pressure danger have no official wording attached, and live electrical and structural danger each have one line written for the app. Are those lines right? Which official source should replace them?
3. **Borrowed context.** Some stop-card lines come from pages about floods, earthquakes or explosions, and are used for the same hazard outside that event. Does any of them mislead outside its original setting?
4. **Stuck vehicle.** Is it right to follow the National Weather Service's "about 10 minutes each hour" over NHTSA's less specific advice, and to give electric vehicles no engine-heat step?
5. **What's missing.** Is anything dangerous left out of a workflow because no source was found? Connecting a generator to a home's wiring is one known gap.
6. **Any step that shouldn't be followed as written** in a real situation.

**How to record it.** For each comment: the step or card, what's wrong, what it should say, and the source. Log the reviewer's name, role and date in the QC report only with their permission.

## Real-person test

**Who.** Five people who haven't seen the app, including at least one older adult and one person using their own phone. Nobody should be in a real emergency, and nobody should act out a task physically.

**Setup.** Up to 30 minutes each. Say: "We're testing the app, not you. Think out loud. This is pretend, so don't do anything physically."

**Tasks.** Read each one aloud, and don't use the app's words.

1. There's water across the road on your way home. Find out what to do.
2. A wire came down in your yard after a storm. Find out what to do.
3. Type this in your own words: your power has been out since last night, and you're wondering about the food in your fridge.
4. You're lending a generator to a neighbor. Find out what they should know.
5. Type a problem of your own that you've actually had at home.

**Record for each task**

| Measure | How |
|---|---|
| Found the right card or workflow? | Yes, or no with where they went |
| Time to find it | Rough seconds |
| Exact words they typed | Copy them. Real wording is the best test set the app could have |
| Could they say back what to do first? | Their words |
| Did they trust it, and why? | Their words |
| Phone load | Device, connection, seconds to the danger page and to the workbench, and any error |

**Afterward.** Ask what confused them, whether the name "MacGyver Bot" says what the app does, and whether they'd use it. Keep the typed wording, without names, in a new test set in `tests/independent_problems.py`.

**Don't collect** names, addresses or health details beyond what the person volunteers.
