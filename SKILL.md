---
name: raw-cut
description: Turn raw talking-head or multicam podcast footage into a tight, engaging content cut under a minute (or any target length) with no editing on top. Removes fumbles, false starts and dead takes, picks the best take of every line by its words AND the speaker's face, pulls the strongest moments from anywhere in the recording, orders them into a story with a tested hook method (context lean, scroll-stop, snapback; four aligned hook layers; a dopamine-ladder storyline; three hook options graded A to F), and keeps every crucial piece of information. Outputs an MP4 at 100 % scale and a Premiere Pro XML. Use when someone says "raw cut", "rough cut this", "clean up my raw", "remove the fumbles", "cut this down to a minute", "make a 60-second cut", "pick the best takes", "content cut", or hands over raw footage or podcast camera files to be cut down.
---

# raw-cut

**What it makes:** the content cut. The right words, the best takes and a story order, so the cut holds attention before anyone adds B-roll, captions, zooms, music or sound design. The editor does those later in Premiere. This skill never resizes, reframes, zooms or adds anything: every frame plays at 100 %, as it was shot.

**One idea above everything:** the first seconds give the viewer the topic and a reason to stay, and every clip after that continues *that* story to a payoff. A line that doesn't serve that walk is cut, however good it is on its own.

## Hard rules
1. **Real words only.** Every word in the cut is the speaker's own audio, and their meaning is kept. You choose and order whole sentences or clean parts of sentences. Never splice words into a sentence they didn't say. Never cut a "not", "never", "only" or any qualifier that flips the meaning. Never make a joke sound like a claim, or a claim sound like a joke.
2. **Crucial information stays.** Before cutting, list the must-keep facts: names, numbers, the offer, the steps, the call to action, anything the user named. Every one of them must be in the cut. If they can't all fit in the target length, say so and ask. Never drop one silently.
3. **Under the target.** The default target is under 60 s, and the build reports the exact length. Over target is a failure, not a rounding issue.
4. **100 % scale.** The MP4 and the XML keep the source frame size. Jump cuts are expected; the editor covers them.
5. **Never fabricate.** Don't invent a fact, a number or a result. If a word in the transcript is unclear and the meaning depends on it, ask the user.
6. **The take is chosen, never assumed.** The last take is often the clean one, but not always the best one. Every take of a line is judged on words, face and flow (step 4).

## Where you're running
- **Claude Code (or any agent that can run commands):** you run every step yourself. First time on a machine, read `README_FOR_CLAUDE.md`, install the tools, and run `doctor` until it prints READY.
- **Claude chat, free plan (claude.ai):** you can't run anything on the user's computer, and you can't hear audio. The user runs the steps with the double-click launchers in `mac/` or `windows/` (`SOP.txt` walks them through). They upload the files from the job's `for_claude/` folder. You decide the cut and reply with the `cut.json` in one code block, and tell them: "Save this as cut.json in the job folder, next to job.json, then run 2 - Build cut." Even when a video is small enough to upload, the launchers still do the transcription: chat can't time words in audio.

Command form (macOS / Windows; `PY` = the bundled Python, see README_FOR_CLAUDE.md):
```
PY engine/rawcut.py prepare FILE [FILE ...] --out JOB [--angles] [--lang auto|en|hi|...] [--target 60]
PY engine/rawcut.py stills JOB --lines L004,L010
PY engine/rawcut.py build JOB
PY engine/rawcut.py check JOB
```

## 0. Intake (ask in ONE message, only what's missing)
- The file(s), and whether several files are **angles** (cameras that recorded the same moment, like a podcast's host and guest cams) or **clips** (separate takes or parts from one camera, in order).
- The target length (default under 60 s) and the platform (Reels, Shorts, TikTok, or a YouTube cut).
- What the video is for and who watches it: the one point it must land.
- Must-keep information: names, numbers, product, offer, call to action.
- Anything to leave out.
- Optional, makes the hook far better: the creator's channel or handle, or a few of their best and worst performing shorts (step 3a).
- Other cuts already made from this footage (don't repeat their hook or payoff).
- The language. `auto` suits one-language footage. **Hinglish:** use `en`. With the bundled small model, `auto` and `hi` loop and garble mixed speech, and `en` gives clean timing but writes some Hindi phrases as an English *translation*. Cut decisions and timings are still right, but a translated line is not a quote: never present it as the speaker's exact words (captions, on-screen text) without saying so. For literal Hinglish, the user can add `ggml-large-v3-turbo.bin` (about 1.6 GB, from huggingface.co/ggerganov/whisper.cpp) to `models/`, and raw-cut uses it automatically.

## 1. Prepare
Run prepare, or have the user run `1 - Prepare`. It makes a job folder:
- `for_claude/transcript.md`: every line with an id (L001…), times, source, speaker hint, take group and flags.
- `for_claude/takes.md`: lines said more than once, grouped (retake, false start, partial retake).
- `for_claude/sheets/*.jpg`: stills of each line at its start, middle and end, for every angle. `takes_Gxx.jpg` puts every take of a line side by side.
Flags only point at things to check; they don't decide anything. `repeat` means a word was doubled. `filler` is um or uh. `broken word` means a word was cut off. `unsure` means Whisper wasn't confident. `untranscribed sound` means there's speech-like sound with no words, often a fumble Whisper skipped. Listen-worthy lines go near the bottom of your trust list.

## 2. Read everything once (mine the moments)
Read the whole transcript before choosing anything: the best hook line is often far from where the topic starts. The **Hook** column points at hook material, and the transcript header gives the speaker's pace (words per second) and how many words fit the target:
- **C** contrast words (but, actually, not, never, only, most people, nobody, lekin, sirf …): the gap between what people believe and what the speaker says.
- **N** numbers, ranks, money, time: proof and objectivity.
- **@** names (people, brands, places): borrowed attention.
- **Y** you/your: relevance. **?** a question: a ready-made curiosity loop.
- **R** the room laughed or clapped right after: a true audio hook. Keep it with `tail_s`.
For every promising line write one note: what it says · its contrast (A = what the viewer believes, B = what the speaker says) · the power words it holds (subject, action, end state, contrast, proof, time). Then write a short terrain map: topics, stories, claims, numbers, questions, the payoff, and their line ids.

## 3. Hook and storyline (words first)
The hook has one job: get the viewer to opt in and stay. It does that with **topic clarity** and **on-target curiosity** in about the first 4 seconds. The storyline then keeps opening and closing curiosity loops until the payoff.

### 3a. What already wins for this creator (optional, once per creator)
If the user gives a channel or handle, or their best and worst performing shorts, compare the first 1–3 sentences of about 10 winners against about 10 losers. Look at four things: the psychology, trigger words and framing, grammar (statement vs question, payoff up front), and anything non-obvious. Write 5–10 creator rules, save them in the job folder as `creator_rules.md`, and use them in the 3g rubric. Skip boosted posts (high views with very low engagement). Study one creator at a time. With nothing to compare, use the universal rules below and tell the user the hook isn't checked against the creator's own data. Never invent a view count or a retention number.

### 3b. One subject, one question, one key visual
- Pick the cut's single subject, then write the single question every viewer should have after the hook ("how can THAT be true?", "what's the one thing?"). If two viewers could leave the hook with different questions, it isn't done.
- **Key visual:** in raw footage that's a take: the most striking picture the first 1–2 s can show that means the same as the subject. A strong expression, a gesture, a prop held up, the guest mid-laugh. The stills sheets show it. The take you open on is chosen for the picture as much as the words.
- **Simplify first:** if the topic is complex, find the one simplest true sentence in the footage and build the hook on that, not on the jargon.

### 3c. Choose the hook format
Any topic can take any format. Choose the one that gives the BIGGEST contrast with the material you really have:
| format | contrast it uses | cue in the transcript |
|---|---|---|
| Fortune teller | today vs the future | "next", "will", predictions, dates |
| Experimenter | I tried X, here's what happened | a test, a demo, a challenge |
| Teacher | you're doing X wrong, here's the method | steps, "number one…", how-to |
| Magician | a striking visual first, then another format | a strong picture or sound: stack it with one of the others |
| Investigator | you don't know this secret | "nobody knows", "what I noticed", insider access |
| Contrarian | everyone believes A, it's actually B | "not X, Y", "they don't…, they only…" |
| Desire | a relatable person plus a dream outcome, no unfair advantage | "I just…", "if you…", "you can…" |

### 3d. Build the spoken hook from real lines: context lean, scroll-stop, snapback
A spoken hook is 2–4 short lines from one or two speakers:
1. **Context lean** (first line, ideally under 2 s): name the topic plainly AND make them lean in, with common ground, a benefit or pain, a metaphor, a known name, or something surprising. No throat-clearing. Test it: could this line be misunderstood? Is the subject named?
2. **Scroll-stop:** a turn ("but", "not…", "they don't…") that sets up a surprise.
3. **Contrarian snapback:** the line that goes the opposite way from where the lean pointed. It stays on topic, and the bigger the snap, the deeper the hook.
With real footage you rarely get all three in one take. Build them with these moves, in this order of preference:
- Use the **host's or the room's question** as the context lean (it states the topic and the stakes), then cut to the guest's answer as the snapback.
- **Cold open** on the payoff or the biggest-contrast line (1–3 s), then the context. Only when the line makes sense heard first.
- **Trim to the sentence core** (`from`): start on the subject word, and cut fillers inside the line when the meaning holds (`cut_words`).
- The first real payoff (a tip, an answer, a number) lands by about **8–10 s**.
- A laugh or applause after the snapback is kept for 0.5–1 s (`tail_s`) instead of jumping straight to the next word. It's the audio hook, and it's true.

### 3e. Align the four hooks
The viewer sees first, hears second, then looks back to confirm what they heard, so all four layers must mean the same thing. The cut owns two of them; the editor adds the other two, so hand them the words:
- **Visual** (the cut): the key visual from 3b, a take with life and motion in it.
- **Spoken** (the cut): from 3d.
- **Text** (editor, suggested in plan.md): 3–5 big words from frame 1 that say the topic even more simply than the speech (not a copy of the captions). If nobody says the topic in the first 2 s, this carries it.
- **Audio** (editor, suggested): the room's real reaction, or a hit on the snapback.
If any layer points somewhere else, fix it before going on.

### 3f. The storyline: climb the dopamine ladder
Map every clip to a rung and make sure the cut climbs:
1. **Stimulation** (0–1 s): the key visual.
2. **Captivation:** the open question is planted.
3. **Anticipation:** give facts that let the viewer guess, then a twist or a "but" just before the reveal. This is the longest rung.
4. **Validation:** close the loop with a non-obvious answer. Each closed loop opens the next question.
5. **Affection:** the speaker's warmth, humour, the room's laugh: keep the human beat.
6. **Revelation:** end on the strongest proof or payoff, the moment the viewer decides this person is worth following. Not a summary.
Body rules:
- **Order by role, not by time:** hook, stakes or contrast, mechanism / proof / story, escalation, turn, payoff. Reordering whole sentences is the craft; the meaning stays the speaker's.
- **Reality beats expectation:** every point must be new or better than what the viewer already knows. Cut points that repeat common knowledge.
- **Point order:** second-best point first, best point second, then the rest. A rising pattern keeps people watching; a falling one teaches them to leave. If the speaker numbered their points, keep their numbers truthful: don't keep "number two" if it now plays first.
- **Each point is a value loop:** what, how (an example), why it matters.
- **Rehook between points:** a line that ends one point by opening the next ("and even if they're wrong…"). Use the speaker's own transitions.
- **Story locks** (prefer takes and lines that already have them): a named idea ("the value equation"); embedded truths ("when…", "the reason…", rather than "if…", "maybe…"); thought narration ("you're probably thinking…"); negative frames ("the worst thing you can do…" beats "how to…"); a loop opener every 20–30 s ("but that's not even the best part"); contrast words (but, actually, turns out, except).
- **One loop at a time:** never open a new question before the viewer has the facts to follow it.
- **Ruthless exclusion:** cut intros, greetings, tangents, a second example that repeats the first, hedges that add nothing, and any line that needs context the cut doesn't give. Must-keep facts stay, always (hard rule 2).
- **End on a high note:** the strongest payoff, or the line that loops back to the hook (rewatch), finished in tone and sentence. Never end on "so yeah, that's it".
- **Budget:** the transcript header gives the speaker's words per second. Fit the must-keep facts first, then the hook, then the strongest proof.
- **Archetype check:** name what the cut is: a story (start, turn, result), a lesson (claim, proof, takeaway) or a reframe (a relatable moment seen anew). A cut that tries to be two usually runs long.

### 3g. Grade three hook options (A–F) and pick one
Write 3 hook options, each a four-layer table (spoken with line ids, visual take, text, audio). Grade each against the rubric plus any creator rules from 3a, and drop anything at C or below:
- **Delay:** is the subject clear in the first 1–2 s?
- **Confusion:** simple words, active voice, one possible reading?
- **Irrelevance:** does the viewer see their pain, desire or curiosity in it ("you", or a clear benefit)?
- **Disinterest:** is there a real contrast and a single question?
- **Alignment:** do the visual, spoken, text and audio mean the same thing?
- **Speed to value:** does the first payoff land by about 10 s?
- **Truth:** are all spoken words real, with the meaning kept?
Recommend one, say why, and show the runner-up. Write the whole plan to **`plan.md`** in the job folder (in chat, as a message before the cut.json): subject · question · key visual · format · creator rules used · the 3 graded hook options · the beat table (clip, line ids, rung, rehook, why) · the must-keep checklist with the clip that carries each item · suggested text hook and audio hook for the editor.

## 4. Choose every take (words + face + flow)
For each line you keep that has more than one take (a group in takes.md), open its `takes_Gxx.jpg` and judge every take:
- **Words.** Complete, no fumble, no doubled word, clear delivery, the energy the beat needs. A take with one fumble at its very start can still win, with the bad words trimmed (`from`).
- **Face.** Eyes to the lens (or to the other speaker, on a podcast). The expression fits the line: a smile on a light line, intensity on a claim. Look for no blink, no look-away, and no half-open mouth at the in and out frames. The face should feel alive, not reading.
- **Flow.** Look at the *end* frame of the previous kept clip and the *start* frame of this take. Prefer the take whose head position, eye line and energy continue from the previous clip. Matching energy makes the jump cut feel deliberate, and a matching head position makes it almost invisible. The same check applies to this take's end and the next clip.
- **Decide on all three.** Words come first: a fumbled take never wins on looks. Between clean takes, face and flow decide. Write one line per choice in `why` (for example "G03: take 2, cleaner smile, eyes on lens, head matches L014's end").
Lines without a group still get a look on their sheet. Skip a line whose face is wrong (eyes closed, reading off-screen) if another line carries the same information.
Too many lines for stills at prepare (over 160)? Choose your candidate lines from the transcript, then run `stills JOB --lines …` with their ids. On the free plan, give the user the comma-separated list and ask them to run `Extra stills`.

**Multicam (angles):**
- Show the person speaking. The Speaker column comes from the mics when each camera has its own mic. When it says `?`, the cameras share one sound, so decide from the stills: the speaker's mouth changes shape across start, middle and end while the listener's stays still. Use the transcript too: the host usually asks, the guest answers.
- A reaction shot (the listener laughing, shocked or nodding hard) may replace the speaker for a beat. Never cut away in the middle of a key word, or during a number or a name.
- Hold any angle at least 1.5 s unless the speaker changes.
- Set `cam` on every clip. Set `audio` to `mix` when each camera carries its own mic (the transcript header says so); otherwise use the angle with the cleanest sound.

## 5. Write cut.json
Clips play in the order listed. Each clip is one line or several consecutive lines from the same file (consecutive lines play as one continuous shot).
```json
{
  "title": "seed-cycling-60s",
  "audio": "A",
  "tighten_pauses": true,
  "max_pause_s": 0.45,
  "clips": [
    {"lines": ["L031"], "why": "hook: contrarian claim, take 2 of G07 (eyes on lens)", "cam": "B"},
    {"lines": ["L004", "L005"], "from": "the reason", "to": "every month", "why": "stakes"},
    {"lines": ["L019"], "cut_words": ["uh", "I I"], "why": "proof: the number"},
    {"lines": ["L027"], "tail_s": 0.8, "why": "snapback; keep the room's laugh"}
  ]
}
```
- `from` / `to`: the first and last words to keep, copied exactly from the transcript line (a few words are enough).
- `cut_words`: words to drop from inside the clip (fumbles, doubled words, fillers). The first match of each is removed and the clip is split there.
- `tail_s`: seconds kept after the clip's last word for a laugh or reaction (never runs into the next word).
- `cam`: angles only. `audio`: angles only, `A`, `B`, … or `mix`.
- `tighten_pauses`: pauses over `max_pause_s` inside a clip are cut out when the gap is quiet. Set it to false for a slower, breathing cut.
With the cut.json, give the user the short version of plan.md: the chosen hook and its grade, the story beats, what was left out and why, and the must-keep checklist.

## 6. Build
`build` refines every cut point on the audio: in just before the first word, out after the last word has decayed, never into the next word. It then renders `output/<title>_vNN.mp4` (100 %, H.264, AAC), the Premiere XML `output/<title>_vNN.xml`, and `_report.md` with every cut and its timecodes. If it reports OVER TARGET, drop or trim and build again before checking.

## 7. Check (always, before the user sees it)
`check` transcribes the finished cut again and writes `output/<title>_vNN_check.md` (duration, repeated phrases, fillers, words heard but not planned) plus `for_claude/sheets/joins_*.jpg` (the last frame before and the first frame after every cut).
- A repeated phrase or an unplanned word means a fumble or a leftover take: fix it with `from`, `to` or `cut_words`, or by swapping the take.
- On the join sheets, look for a blink, closed eyes, a mouth caught mid-word, or a big head jump into a calm line. Fix it by moving the cut a word earlier or later, or by choosing the other take.
- Rebuild and re-check. Three rounds at most, then report what's left.
On the free plan, ask the user to run `3 - Check cut` and upload the `_check.md` and the `joins_*.jpg` sheets.

## 8. Deliver
Give the full paths of the MP4, the XML and plan.md, the exact length, the hook line and the suggested text and audio hooks for the editor, and anything you weren't sure of (an unclear word, a must-keep that barely fit). Premiere: File > Import the XML. The sequence opens at the source frame size, with every clip at 100 %. On multicam, V1 has the chosen angles and the tracks above hold every angle, switched off, ready to swap. If clips look scaled, Preferences > Media > Default Media Scaling should be "None".

## 9. Learning loop (optional)
After the cut is posted, if the user shares its 3-second hold and average watch time, note them in the job's `creator_rules.md` next to the hook used and the format, so the rules get better with every cut.

## Quality bar (all must be true)
- The first 3 seconds name the topic and open a single question; no warm-up. The hook graded A or B, and its visual and spoken layers agree.
- The first payoff lands by about 10 s, and the cut climbs (best point second, the strongest payoff last).
- Every clip continues the story; nothing is there only because it was said.
- Every must-keep fact is in, and every meaning is the speaker's own.
- No fumble, doubled word, filler or dead take is audible, and check shows no repeats.
- Every take was chosen on words, face and flow, with the reason written.
- Joins look clean: no blinks, no mouth mid-word, no jarring head jumps.
- Under the target, at 100 % scale, with the MP4 and XML delivered.
