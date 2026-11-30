"""Hand-written FICTION for the showcase world of the invented researcher Odile Pemberthy.

Nobody here is real. Every entry carries a day offset relative to the build date (0 = today, -1 = yesterday).
The habitat's own seed already covers offsets -44..0 with measurements and a few entries; this file extends the
history back to -89 and adds only qualitative entries (words, not measurements) to the days the seed covers.
"""
from __future__ import annotations

EARLY_FIRST, EARLY_LAST = -89, -45     # days this world adds measurements for
AWAY = (-71, -65)                      # a week at a borrowed cottage up the coast
COLD = (-57, -52)                      # a cold
MISSING_DAYS = (-80, -69, -68, -49)    # no export at all (watch not worn / charger left at home)
SNAP_TO_THURSDAY = (-82,)              # entries about the Thursday swim move to the nearest Thursday

JOURNAL: list[tuple[int, str]] = [
    (-89, "The six boxes came up from the record office basement this morning. Twelve notebooks, 1968 to 1979, "
          "one marsh warden, one pencil by the look of it. Calloway made me sign for each one separately and then "
          "stood there while I opened the first, as if it might bite either of us.\n\n"
          "I have a pipeline that can OCR these in an afternoon and I already know I do not trust it. What I do not "
          "know is what I would do instead that anyone would fund."),
    (-86, "Began transcribing notebook 1 properly. Forty minutes for a page and a half. He abbreviates everything "
          "and dates nothing until the tide table at the back. If I do all twelve at this rate I will finish some "
          "time after I retire."),
    (-84, "Ordinary day. Scanned, renamed files, answered email. Soup."),
    (-82, "Went back to the pool for the first time since the spring. Twenty-two lengths and I had to stop twice. "
          "The Thursday early session is all people who have clearly been coming for thirty years; nobody looks "
          "at anybody. I liked it more than I expected to."),
    (-79, "Submitted the ethics amendment. The notebooks name people: who was shooting on whose land, who owed "
          "the warden for eels, a neighbour he calls 'the widow B.' on nearly every page of 1971. Some of them "
          "will have children in the village. The original approval was written as if the collection were only "
          "about birds.\n\n"
          "I do not know yet whether a retrieval system that can find 'the widow B.' in two seconds is a different "
          "kind of thing from a box in a basement that technically anyone may ask to see. I think it is. I could "
          "not say why in a way that would survive a committee."),
    (-76, "Ines's private view was tonight and I did not go. I told her on Monday I would. At six I was in the "
          "middle of a page and told myself I would leave at half past, and then it was nine. Sent a message that "
          "said sorry and nothing else because everything else I typed was an excuse."),
    (-75, "Twenty-eight lengths this week. No reply from Ines."),
    (-73, "Ines replied: 'It's fine.' It is the second time this year, so it is not fine, and she is right not to "
          "say more. Packed for the cottage instead of thinking about it."),
    (-70, "At the cottage. No signal past the gate, and I have left the watch charger on the hall table at home, so "
          "the next few days will go unrecorded, which bothers me more than it should. Walked to the point and "
          "back before breakfast. Brought notebook 3 in photographs only; have not opened them."),
    (-67, "Maud came up for two nights. We swam off the slip in water cold enough to make us both swear, then ate "
          "chips in the car with the heater on. She asked what the notebooks are actually for and I gave the "
          "grant answer. She waited. I said: I want to know whether you can build a search engine for something "
          "you have actually read, and whether that is better or just slower. She said that sounded more like me."),
    (-65, "Last day. I have slept eight hours every night here and done nothing, and I do not feel behind. I would "
          "like to remember this in a fortnight, and I know roughly how likely that is."),
    (-63, "Back. A hundred and forty emails, of which six mattered. The flat smelled shut."),
    (-60, "The digitisation fund decision came. Partial award: scanning and storage, yes; the line for a second "
          "annotator, no. 'The panel felt the annotation could be absorbed within existing effort.' Existing "
          "effort is me.\n\n"
          "So the judgements will all be mine. I tell myself that is acceptable if the effect is large, and I "
          "half believe it. Tomasz said congratulations and meant it, and I was graceless about it."),
    (-57, "Sore throat by lunch. Went home at three."),
    (-55, "Proper cold now. Read notebook 4 in bed, not transcribing, just reading it like a book. It is a "
          "different document read that way. He stops recording the redshank counts for nine days in March 1972 "
          "and there is no explanation, and then a line: 'Back out. Wall holding.' I would never have issued a "
          "query that found that."),
    (-53, "Missed the swim this week. Still thick-headed. The ethics committee approved the amendment with a condition: "
          "names of anyone who might be living, or have living children, are masked in anything public-facing. "
          "Reasonable. It also means every page needs a human to read it before it can be indexed, which is the "
          "argument I had not managed to make for myself."),
    (-50, "Ines came for dinner. I cooked the lentil thing she likes and did not try to explain. She told me about "
          "the show, which sold four pieces, and then said, quite gently, that she has stopped expecting me at "
          "things and would rather I said no on the Monday than sorry on the Friday. I said I would. I wrote it "
          "here so that it is written somewhere."),
    (-47, "Finished notebook 6. The OCR and I disagree about one word in eleven; in the place names it is nearer "
          "one in three. I have been treating my transcription as the slow path and the pipeline as the real "
          "one. I think it may be the other way round, and that is uncomfortable, because one of them scales."),
    (-45, "Decided to submit to the workshop. A short paper: what changes when the person who builds the test "
          "collection has read every page of it. Deadline is seven weeks off, which feels like plenty, which is "
          "what it always feels like at seven weeks."),
    # -- qualitative additions on days the habitat's seed already measures --
    (-41, "Forty lengths this week, unbroken, for the first time. The woman in the next lane nodded at me. Ten weeks "
          "ago I could not have said what day the early session was."),
    (-34, "Said no to Ines on Monday about Friday, as agreed. It was much harder to type than sorry. She sent "
          "back a thumbs up and a date three weeks out, which I have put in the calendar in ink, so to speak."),
    (-25, "Dad rang to say he does not want a fuss for his seventieth. Maud says that this means he wants a fuss "
          "he can pretend to be surprised by. Found the shoebox of photographs from the lock cottage years; "
          "there are more of the canal than of any of us."),
    (-18, "Went to Ines's studio as promised and stayed two hours. She is making prints from tide tables. I told "
          "her about the nine missing days in March 1972 and she asked the question I had not: who else was "
          "keeping count that week?"),
    (-8, "Kept the nine o'clock rule for two nights and broke it on the third. Noting that the two nights I kept "
         "it I did not get less done; I only felt as if I had."),
    (-2, "The draft says 'the annotator' throughout as though she were somebody else. Changed it to 'I' in the "
         "limitations section and the paragraph got shorter and more honest at once. Too tired to tell whether it "
         "is better."),
]

DREAMS: list[tuple[int, str]] = [
    (-87, "A library with no ceiling. Rain was falling on the books and nobody minded; the librarian was "
          "wringing out a catalogue drawer over a bucket."),
    (-77, "I was late for something at Ines's, and the street kept being a towpath. Every door had a tide table "
          "pinned to it instead of a number."),
    (-68, "Swimming out from the slip and the sea floor was shelved, properly shelved, with spines facing up. I "
          "could read the titles through the water but not once I dived."),
    (-61, "A committee of herons at a long table. One of them slid an envelope across and it was full of pencil "
          "shavings. I thanked them."),
    (-54, "Feverish one. The warden's notebook was open on my chest and the words were walking off the page in "
          "single file, down the bedclothes, like ants. I was trying to count them and kept losing my place at "
          "nine."),
    (-48, "I had a second job in a bakery that I had forgotten about for years, and they were very kind about it."),
    (-28, "The pool again, but outdoors and tidal. At low water the lanes were lines of handwriting on the "
          "bottom, and an attendant was copying them into a book before the tide came back."),
    (-15, "Dad's seventieth was being held in the reading room and everyone had to be silent. Maud passed me the "
          "toast on a request slip. The words on it kept rearranging and each version was a perfectly good toast."),
    (-7, "I was explaining recall at ten to the widow B., who was patient about it and then asked whether I "
         "had asked her permission to be found."),
    (-5, "A horse on a train. Nothing else. It had a ticket."),
]

REFLECTIONS: list[tuple[int, str]] = [
    (-64, "A week without the notebooks and the question I came back with is not about retrieval at all. It is "
          "whether I chose this collection because it is small enough to hold in my head, and whether that is a "
          "method or a temperament."),
    (-52, "Being ill made me read instead of process. I found more in two days of reading in bed than in the "
          "fortnight before. I do not know how to put 'was ill, so paid attention' in a methods section."),
    (-49, "With Ines the failure was never the evening itself. It was saying yes on Monday to be liked and "
          "letting Friday take the cost. I do the same thing with deadlines: agree early, pay late."),
    (-38, "Swimming has become the thing the week hangs from. I am wary of that. Things my week hangs from have "
          "a way of being the first thing I drop."),
    (-11, "The masking condition from the ethics committee has quietly become the design. Every page read by a "
          "person before it is searchable. I resented it for a week and now I would defend it."),
    (-3, "I notice I describe the last fortnight as 'the deadline' as though it were weather. I set the scope of "
         "this paper myself, in a week when I was sleeping eight hours."),
]

# Typed records ingested as JSON (kind self_report). The ordinary JSON path cannot mark a record superseded, so
# the revised belief is two active records joined by a `revises` relationship in relationships.json.
BELIEFS: list[dict] = [
    {"offset": -88, "domain": "belief", "subject": "belief:ocr-is-good-enough", "confidence": 0.7,
     "statement": "The OCR pipeline is good enough to build the test collection from; hand transcription is a "
                  "check on it, not a replacement."},
    {"offset": -47, "domain": "belief", "subject": "belief:ocr-is-good-enough", "confidence": 0.65,
     "statement": "I no longer think the OCR output can be the basis of the test collection. For this hand, my "
                  "transcription is the primary text and the pipeline is the check. I may be over-correcting."},
    {"offset": -79, "domain": "belief", "subject": "belief:findability-changes-the-record", "confidence": 0.6,
     "statement": "Making a named person instantly findable is a different act from keeping a notebook where "
                  "anyone may ask for it, even if the words are the same."},
    {"offset": -60, "domain": "belief", "subject": "belief:funding-shapes-method", "confidence": 0.5,
     "statement": "What the fund declined to pay for will shape the method more than what it paid for."},
    {"offset": -49, "domain": "belief", "subject": "belief:say-no-early", "confidence": 0.8,
     "statement": "An early no is kinder than a late sorry."},
    {"offset": -85, "domain": "priority", "subject": "priority:transcribe-notebooks-1-6",
     "statement": "Transcribe notebooks 1 to 6 by hand before building anything on top of them."},
    {"offset": -62, "domain": "priority", "subject": "priority:keep-thursday-swim",
     "statement": "Keep the Thursday early swim through the autumn, including the weeks when it is inconvenient."},
    {"offset": -45, "domain": "priority", "subject": "priority:workshop-paper",
     "statement": "Submit the short workshop paper on building a test collection from pages I have read myself."},
    {"offset": -24, "domain": "priority", "subject": "priority:dads-seventieth-album",
     "statement": "Make the photograph album for Dad's seventieth from the lock cottage shoebox, and start it "
                  "before the week it is needed."},
]

# Meals she bothered to log. Irregular on purpose. (offset, calories or None, protein g or None, alcohol units
# or None, meals). Days from -44 on carry words only: the seed owns the measurements for those days.
NUTRITION: list[tuple[int, int | None, int | None, float | None, str]] = [
    (-88, 1950, 72, 0, "porridge with stewed apple; cheese and pickle sandwich; lentil and tomato soup, bread"),
    (-87, 2100, 80, 1, "toast and marmalade; leftover soup; baked potato, beans, a glass of red"),
    (-85, 1800, 64, 0, "porridge; nothing at lunch, forgot; pasta with anchovies and breadcrumbs at nine"),
    (-82, 2250, 95, 0, "banana; two eggs on toast, late; chickpea curry and rice"),
    (-81, 2000, 70, 0, "yoghurt and oats; canteen jacket potato; curry again"),
    (-78, 1700, 58, 2, "coffee only until two; cheese toastie; crisps and two glasses of wine, not proud"),
    (-75, 2300, 98, 0, "porridge; two eggs on toast; mackerel, new potatoes, greens"),
    (-74, 1900, 66, 0, "toast; soup from the flask; omelette"),
    (-70, None, None, 1, "bacon roll from the van at the point; apples; tinned sardines on toast, a bottle of stout"),
    (-67, None, None, 2, "kippers; chips in the car with Maud; cheese, oatcakes, wine"),
    (-66, None, None, 1, "porridge made by Maud, better than mine; crab sandwich; stew"),
    (-63, 1850, 60, 0, "motorway services sandwich; beans on toast"),
    (-61, 2050, 78, 0, "porridge; lentil salad; roast vegetables and feta"),
    (-60, 2400, 70, 3, "toast; nothing; takeaway noodles and most of a bottle after the funding letter"),
    (-56, 1300, 40, 0, "honey and lemon; toast; chicken broth from a carton"),
    (-55, 1400, 45, 0, "toast; broth; a clementine"),
    (-53, 1750, 62, 0, "porridge; scrambled eggs; soup"),
    (-50, 2350, 85, 2, "yoghurt; cheese sandwich; lentils with squash and sage for Ines, plum crumble, wine"),
    (-48, 2000, 82, 0, "eggs; leftover lentils; fish fingers, peas, no apology"),
    (-46, 2100, 88, 0, "banana; eggs on toast; dal and flatbread"),
    (-41, None, None, None, "porridge; eggs; roast chicken thighs, leeks, potatoes"),
    (-30, None, None, None, "flask of tea, cheese and chutney sandwiches on the sea wall; fish and chips on the way home"),
    (-19, None, None, None, "toast; soup at Ines's studio; pasta with greens"),
    (-9, None, None, None, "porridge; canteen salad; baked eggs"),
    (-4, None, None, None, "coffee; coffee; a cereal bar at four; toast at midnight"),
    (-2, None, None, None, "toast; nothing until six; oven pizza eaten standing up"),
]
