"""Generator inputs for the SYNTHETIC life of the fictional researcher Odile Pemberthy.

Odile is invented. Nothing here is a real person's data. Dates are not stored: every entry carries a day offset
relative to the seeding clock ("0" is today, "-1" yesterday), so "last night" means last night whenever the
habitat is started. Text may contain ``{date+N}`` / ``{weekday+N}`` placeholders, resolved at seed time.

The story: weeks of steady routine on the field-notebook retrieval project; two rest days with a long walk on the
marsh are her best days; then over the last five nights, with a workshop paper deadline closing in and a habit
of re-running experiments late in the evening, sleep falls to about five hours, HRV drops, caffeine rises and
her own mood ratings slip.
"""
from __future__ import annotations

DAYS = 45                      # offsets -44 .. 0
RNG_SEED = 1729
WALK_DAYS = (-30, -23)         # rest days with a long walk on the marsh
CRUNCH_START = -4              # the last five nights: offsets -4 .. 0

# The last five nights, oldest first (sleep hours, HRV ms, resting HR bpm, bedtime).
CRUNCH_NIGHTS = [
    (5.5, 47, 59, "00:50"),
    (5.3, 45, 60, "01:10"),
    (5.4, 44, 61, "01:05"),
    (5.1, 43, 62, "01:35"),
    (5.2, 44, 61, "01:25"),
]
# Daytime values for the last days before today (offsets -5 .. -1): caffeine mg, mood, energy, steps.
CRUNCH_DAYS = [
    (290, 3, 3, 5200),
    (330, 3, 2, 4600),
    (360, 2, 2, 4100),
    (410, 2, 2, 3900),
    (380, 2, 1, 4300),
]

JOURNAL: list[tuple[int, str]] = [
    (-43, "Started a clean transcription log for notebook 7 of the marsh series. The 1974 hand is cramped but "
          "consistent once you learn the way he writes 'redshank'. I want the retrieval set to be built from "
          "things I have actually read, not just OCR output."),
    (-40, "Worked until nearly midnight again and it felt good. I am sure I think best late, when the house is "
          "quiet and nobody is emailing."),
    (-37, "A whole day transcribing notebooks by hand, pencil and the magnifier. Slow, and the best day's work in "
          "weeks. I noticed three place names the OCR pipeline has been mangling all along."),
    (-33, "Swim this morning, forty lengths. Thursday swims are the one fixed point in the week and I want to "
          "keep it that way."),
    (-30, "Took the day off and walked the whole sea-wall loop on the marsh, five hours, flask and sandwiches. "
          "Saw the avocets. Came home tired in the good way and slept like a stone."),
    (-27, "Looked again at the agreement numbers. With one annotator - me - I cannot tell whether the relevance "
          "judgements mean anything beyond my own habits. The results look good, which is exactly what worries "
          "me."),
    (-23, "Second marsh day. Went out at dawn this time. I should do this every fortnight; I say that every time."),
    (-20, "Reviewer 2 on the journal version wants 'a comparison with state-of-the-art dense retrievers' on a "
          "collection of 1,900 pages. Irritated all afternoon. Wrote a reply, deleted it, will write a calmer one."),
    (-16, "Long call with Maud about Dad's 70th on {date+21} ({weekday+21}). Maud is organising the lunch at "
          "the Ferry Inn and the guest list; I said I would do the toast and put together the photo album. I "
          "have not started the album."),
    (-13, "Call with Tomasz. He might be willing to annotate a second set of queries after the deadline. That "
          "would let me say something honest about agreement."),
    (-10, "Promise to myself: no work after 21:00. Laptop stays in the study. Writing it down so I can see "
          "whether I keep it."),
    (-6, "The workshop deadline is in under two weeks and the ablation table is still half empty. Re-ran the "
         "BM25 sweep at 22:40. So much for the 21:00 promise."),
    (-4, "Re-running experiments past midnight again because the numbers moved after a tokenisation fix. "
         "Third coffee at four in the afternoon. I know."),
    (-1, "Tired and scratchy. That is two Thursday swims missed now. The paper is nearly there but I do not "
         "feel nearly there. Have not called Maud back about the album."),
]

DREAMS: list[tuple[int, str]] = [
    (-35, "I was reading a field notebook whose pages were wet sand; each time I turned one the words slid to "
          "the bottom of the page and arranged themselves into a list of birds I did not know."),
    (-22, "Dad was teaching me to work the lock gates, except the canal was full of index cards and he kept "
          "saying the water level was 'recall at ten'."),
    (-12, "A swimming pool in the library basement. Lanes marked with Dewey numbers. I could not find my lane."),
    (-3, "Reviewer 2 was at the Ferry Inn, wearing Maud's coat, and asked me to annotate the menu twice."),
]

# Typed self-reports. ``key`` gives a stable id (life_r_<key>); ``supersedes`` names the earlier record this one
# replaced (that earlier record is stored as superseded, linked by superseded_by).
SELF_REPORTS: list[dict] = [
    # aspirations
    {"key": "asp_next_year", "domain": "aspiration", "subject": "aspiration:next-year", "offset": -38,
     "statement": "Next year I want the field-notebook retrieval work published with a second annotator, a "
                  "steadier working week, and more days on the marsh than in front of a screen."},
    {"key": "asp_book", "domain": "aspiration", "subject": "aspiration:notebook-edition", "offset": -26,
     "statement": "Some day I would like to produce a proper transcribed edition of the 1970s marsh notebooks, "
                  "for the people who wrote them as much as for retrieval research."},
    {"key": "asp_teaching", "domain": "aspiration", "subject": "aspiration:teaching", "offset": -18,
     "statement": "I would like to teach a short evening course on reading old handwriting, if I ever have the "
                  "evenings back."},
    # priorities, in order
    {"key": "prio_1", "domain": "priority", "subject": "priority:1:workshop-paper", "offset": -9,
     "tags": ["rank:1"],
     "statement": "First priority this month: submit the workshop paper on retrieval over the marsh notebooks."},
    {"key": "prio_2", "domain": "priority", "subject": "priority:2:dad-birthday", "offset": -9,
     "tags": ["rank:2"],
     "statement": "Second: Dad's 70th birthday on {date+21} - the toast and the photo album are mine to do."},
    {"key": "prio_3", "domain": "priority", "subject": "priority:3:swimming", "offset": -9, "tags": ["rank:3"],
     "statement": "Third: do not let the Thursday swim lapse, however busy it gets."},
    # relationships
    {"key": "rel_maud", "domain": "relationship", "subject": "person:maud", "offset": -30,
     "statement": "Maud is my older sister. She lives two hours away, is better than I am at family logistics, "
                  "and is organising Dad's birthday lunch. We talk most weeks."},
    {"key": "rel_ansel", "domain": "relationship", "subject": "person:ansel", "offset": -30,
     "statement": "My father, Ansel, was a lock-keeper for thirty years and turns 70 on {date+21}. He is the "
                  "reason I care about old handwritten records."},
    {"key": "rel_tomasz", "domain": "relationship", "subject": "person:tomasz-wren-okafor", "offset": -14,
     "statement": "Tomasz Wren-Okafor is my collaborator on the annotation protocol. Careful, slow to reply, and "
                  "the most likely second annotator."},
    {"key": "rel_supervisor", "domain": "relationship", "subject": "person:imogen-hartsell", "offset": -41,
     "statement": "Dr Imogen Hartsell supervised my doctorate. I still hear her asking 'how many annotators?' "
                  "whenever I read a results table."},
    # history
    {"key": "hist_phd", "domain": "history", "subject": "history:doctorate", "offset": -44,
     "statement": "I did a doctorate in information retrieval, then left the university to work independently "
                  "on small, odd collections that larger groups ignore."},
    {"key": "hist_marsh", "domain": "history", "subject": "history:marsh", "offset": -44,
     "statement": "I grew up near the marsh; the field notebooks I work on were kept by birders my father knew."},
    {"key": "hist_swim", "domain": "history", "subject": "history:swimming", "offset": -44,
     "statement": "I started swimming on Thursdays three years ago after a winter when I barely left the desk."},
    # preferences (personal)
    {"key": "pref_mornings", "domain": "preference", "subject": "preference:quiet-mornings", "offset": -25,
     "statement": "I like the first hour of the day without a screen: tea, the window, nothing urgent."},
    {"key": "pref_checkins", "domain": "preference", "subject": "preference:check-ins", "offset": -10,
     "statement": "If you notice something about how I am doing, tell me what you saw plainly and briefly. Do not "
                  "diagnose me and do not lecture."},
    # reflections
    {"key": "refl_late", "domain": "reflection", "subject": "reflection:working-late", "offset": -2,
     "statement": "When a deadline is close I start trading sleep for one more run, and every time I tell myself "
                  "it is the last one."},
    {"key": "refl_walks", "domain": "reflection", "subject": "reflection:marsh-days", "offset": -22,
     "statement": "The marsh days do more for my thinking than another day at the desk would. I keep forgetting "
                  "that."},
    # beliefs, with stated confidence; three have changed
    {"key": "belief_late_old", "domain": "belief", "subject": "belief:work-best-late", "offset": -40,
     "confidence": 0.8, "status": "superseded", "superseded_by": "belief_late_new",
     "statement": "I work best late at night."},
    {"key": "belief_late_new", "domain": "belief", "subject": "belief:work-best-late", "offset": -2,
     "confidence": 0.4,
     "statement": "I am less sure I work best late at night. The late runs feel productive, but the mornings after "
                  "are worse, and I am not certain the trade is worth it."},
    {"key": "belief_annot_old", "domain": "belief", "subject": "belief:single-annotator-results", "offset": -36,
     "confidence": 0.7, "status": "superseded", "superseded_by": "belief_annot_new",
     "statement": "Single-annotator relevance judgements are good enough to report if the effect is large."},
    {"key": "belief_annot_new", "domain": "belief", "subject": "belief:single-annotator-results", "offset": -27,
     "confidence": 0.6,
     "statement": "I doubt the single-annotator results mean much on their own; I want a second annotator before I "
                  "claim anything beyond 'promising'."},
    {"key": "belief_family_old", "domain": "belief", "subject": "belief:family-logistics", "offset": -39,
     "confidence": 0.7, "status": "superseded", "superseded_by": "belief_family_new",
     "statement": "Maud is better at family occasions; it is fine to leave them to her."},
    {"key": "belief_family_new", "domain": "belief", "subject": "belief:family-logistics", "offset": -16,
     "confidence": 0.6,
     "statement": "I should carry part of Dad's birthday myself rather than leaving all of it to Maud."},
    {"key": "belief_swim", "domain": "belief", "subject": "belief:exercise-and-thinking", "offset": -33,
     "confidence": 0.75,
     "statement": "I think more clearly in the week when I have swum."},
    {"key": "belief_small", "domain": "belief", "subject": "belief:small-collections-matter", "offset": -42,
     "confidence": 0.9,
     "statement": "Small handwritten collections deserve retrieval research of their own; they are not just "
                  "scaled-down benchmarks."},
]

# Proposed interpretations from a fictional past inhabitant session. ``evidence`` names metrics and day offsets;
# the seeder resolves them to record ids.
PAST_SESSION = "ses_synthetic_past01"
INTERPRETATIONS: list[dict] = [
    {"key": "hyp_caffeine_sleep", "domain": "sleep", "subject": "hypothesis:late-caffeine-short-nights",
     "offset": -1, "confidence": 0.35,
     "statement": "Possibly: the rise in caffeine over the last five days goes with the shorter nights. The data "
                  "show both together; they do not show which, if either, causes the other.",
     "evidence": [("caffeine_mg", -5, -1), ("sleep_hours", -4, 0)]},
    {"key": "hyp_marsh_days", "domain": "activity", "subject": "hypothesis:marsh-days-best-days",
     "offset": -20, "confidence": 0.5,
     "statement": "Possibly: the two long marsh walks coincide with her best mood ratings and longest sleep of "
                  "the period. Two days is very little evidence.",
     "evidence": [("steps", -30, -30), ("steps", -23, -23), ("mood", -30, -30), ("mood", -23, -23)]},
    {"key": "hyp_deadline", "domain": "reflection", "subject": "hypothesis:deadline-common-cause",
     "offset": -1, "confidence": 0.3,
     "statement": "Possibly: the workshop deadline, rather than caffeine itself, is behind both the late bedtimes "
                  "and the lower mood ratings. This is a guess from the journal and the dates.",
     "evidence": [("bedtime", -4, 0), ("mood", -3, -1)]},
]
