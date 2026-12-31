# Valheim Party Suite — Cinematic Steam-Style Trailers (Remotion)

Interactive Remotion Studio project containing **5 full `1920×1080` @ `30fps` cinematic trailers**, **22 connected scene compositions**, **5 Steam/YouTube `1920×1080` poster stills**, bespoke dark-Nordic key-art plates, and an original D-minor Norse score + foley synthesizer.

## Lineup

| Composition ID | Length | Hook |
|---|---|---|
| `PartySuiteTrailer` | `48.0s` (`1440f`) | **One World. Four Party Games. One Viking Crown.** (Flagship anthology sizzle) |
| `PropHuntTrailer` | `34.0s` (`1020f`) | **Hide in Plain Sight.** (Barrel mimics, seeker suspense, whistle taunt & smoke decoy) |
| `TttTrailer` | `34.0s` (`1020f`) | **Trust No Viking.** (Secret roles, social deduction, Detective clue scan & traitor unmasking) |
| `FloodTrailer` | `34.0s` (`1020f`) | **Build. Sail. Sink Them All.** (40s raft building, rising boiling tide, Drakkar & sea serpents) |
| `DeathrunTrailer` | `34.0s` (`1020f`) | **One Friend Controls Every Trap.** (Sky gauntlets, Loki's levers, crumbling ice Spleef & duels) |

## Interactive Preview (Remotion Studio)

```bash
cd trailers
npm run studio
# Open http://localhost:3100 in Google Chrome
```

Every scene and title card is editable directly inside Remotion Studio (double-click any scene clip in the timeline to jump into its connected composition).

## Export MP4s or Poster Stills

```bash
cd trailers
npm run render:all      # Exports all 5 MP4 trailers into trailers/out/
npm run render:posters  # Exports all 5 1920x1080 PNG thumbnails into trailers/out/
npm run audio           # Re-synthesizes all 13 stereo 48kHz Norse WAV stems
```
