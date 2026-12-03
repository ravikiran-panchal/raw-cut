# raw-cut

Raw talking-head or podcast footage in, a tight content cut out: fumbles and false takes removed, the best take of every line chosen by its words **and** the speaker's face, the strongest moments ordered into a story with a hook, every crucial fact kept, under a minute by default. You get an MP4 at 100 % scale and a Premiere Pro XML to finish the edit in.

Works with **Claude Code** (Claude runs everything) and with the **free Claude chat** (you double-click three launchers; Claude makes the editorial decisions).

## Get it
Either download works, with nothing to install by hand:
- **Code > Download ZIP** (small): the first double-click of any launcher in `mac/` or `windows/` downloads the tools (ffmpeg, whisper.cpp, Python) and the speech model from this project's release, once (~600 MB, needs internet).
- **raw-cut.zip** from [Releases](../../releases) (~700 MB): everything already inside, works offline.

## Start here
- People: **`SOP.txt`**, step by step.
- Claude: **`README_FOR_CLAUDE.md`**, then **`SKILL.md`**.

## How it works
1. **Prepare**: transcribes with word-accurate timing (whisper.cpp + DTW), splits the speech into lines, groups retakes and false starts, flags fumbles, syncs podcast cameras by their audio, guesses who speaks, and makes still sheets of every take.
2. **Claude decides**: the hook (three options built from the speaker's real lines, context lean, scroll-stop, snapback, graded A–F), a storyline that climbs to the payoff with rehooks between points, story order, which take of each line (words + face + flow into the next cut), which camera, what to drop. Writes `cut.json`.
3. **Build**: frame-exact cuts placed on the audio (never mid-word), MP4 + Premiere XML, at 100 %.
4. **Check**: re-listens to the cut for leftovers and photographs every join so bad joins get fixed before you see them.

MIT licence. Bundled tools keep their own licences (`THIRD_PARTY_LICENSES.txt`).
