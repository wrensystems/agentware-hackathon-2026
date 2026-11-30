# Cognitive Habitat film: production manifest

Final file: `cognitive-habitat-film.mp4` (H.264 High, yuv420p, 1920×1080, 30 fps, 157.03 s, silent AAC track).
Assembled 30 November 2026, about 17:22 UTC.

## What each part is

| Film time | Source | Kind |
| --- | --- | --- |
| 0:00–0:13 | `opening.mp4`, rendered from `production/video/opening/` with HyperFrames 0.10.2 | Synthetic motion typography (no footage) |
| 0:12–2:27 | `take5-1080p.webm` | Genuine recording of the live application (see below) |
| 2:27–2:37 | `closing.mp4`, rendered from `production/video/closing/` with HyperFrames 0.10.2 | Synthetic motion typography (no footage) |

Two 0.7 s cross-fades join the three parts.

## The recording (take 5)

- One continuous browser recording, 207.3 s in real time, made with Playwright at 1920×1080 against a live local
  habitat on the frozen interface (tag `interface-freeze-1`, commit `aeae8ba`), started about 17:16 UTC.
- Model-backed: every reply and the unattended mission were produced by `gpt-6.2-sol` through the habitat's gateway
  during the take. Runtimes that answered: `openai-agents`, then `reference`; the approval turn was a third process.
- The unattended Vault Steward mission was triggered at 7 s into the take and was verified by the habitat before
  2 min 55 s into the take; the film shows the trigger, the verified result and its 11 checks from the same run.
- Stop and Resume were pressed through the application's own controls during a second live mission.
- The owner (Odile Pemberthy) is fictional; all personal data is synthetic; the home is a simulation.

Added at recording time, in the browser, by the recording script (`film_take.js`):

- the caption card at the bottom of the frame;
- the chip "Waiting on the model · shown at 4× speed";
- typing of the owner's three messages and the clicks (scripted, but they drive the real application);
- the two file drops, made by a helper (`stagehand.py`) that copies one of the repository's own demo sources into
  the habitat's inbox folder when asked. Everything after the file lands is the habitat's own behaviour.

## What was changed in the edit

- The first 1.4 s (page load) and the last 0.4 s were trimmed.
- Three stretches where the screen is waiting for a model reply are played at 4× speed. Each carries the on-screen
  chip for its whole length. In take time: 46.0–64.6 s, 75.9–102.1 s and 111.8–160.4 s (93.4 s shown in 23.4 s).
- Nothing was reordered, composited or combined from another run.

## Audio

Silent. The file carries an empty AAC stereo track for player compatibility. No music or narration was added.

## Fallback

`fallback-take3.mp4`: an earlier continuous real-time take (H.264, 1440×900, 162.4 s), unedited apart from
re-encoding, made before the interface layout correction. It shows the same sequence with plain captions.

## Other recordings kept

`../take1.webm`, `../cognitive-habitat-demo-take2.webm`, `../cognitive-habitat-demo-take3.webm`,
`take4-1080p.webm` (a 1080p take in which the unattended mission ended blocked, not verified; not used),
`take5-1080p.webm`, `body.mp4` (the edited middle section before titles).

## Verification

`ffprobe`: container MP4, video H.264 High 1920×1080 yuv420p 30 fps, 4711 frames, 157.03 s; audio AAC LC.
Seventeen frames were extracted across the film (`frames/`); seven were inspected: the title, runtime continuity,
an accelerated stretch with its chip, the verified mission, the stopped state, and the closing card. The film was
not watched in motion by its editor.
