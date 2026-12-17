[![make.fun bounty](https://make.fun/badge/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db.svg)](https://make.fun/bounty/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db) [![rank](https://make.fun/badge/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db/Hagai17/sleepy-owl-dec17/rank.svg)](https://make.fun/bounty/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db) [![reward](https://make.fun/badge/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db/Hagai17/sleepy-owl-dec17/reward.svg)](https://make.fun/bounty/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db)

# Half-Asleep, Full Heart

A tiny, sleepy owl barista — one eye half-shut under a heavy lid, feathers
ruffled, Zzz still drifting off its head at five-to-seven in the morning —
stands on the cafe counter in a teal apron and bow tie, tongue poking out
in concentration, carefully pouring steamed milk from a steel pitcher into
a mug nearly as big as itself. The latte art it reveals is a hilariously
crooked heart: one grand proud lobe, one shy drooping lobe, and a tip bent
sideways, with a few lost foam blobs that never made it in.

## How it works

`main.py` is pure Python standard library — no Pillow, no network, no
clock, no randomness. It contains:

- a small supersampling rasterizer (2x) with scanline ellipses and
  polygons, stamped-capsule strokes, bezier ribbons and arcs;
- a hand-rolled PNG encoder (`zlib` + `struct`);
- the scene itself, drawn in layers: morning cafe background (arched
  window, clock, shelf, pendant lamp), counter, the owl, the tipped
  pitcher and milk stream, and the foreground mug with its lopsided
  parametric foam heart.

The output is deterministic: every run produces byte-identical bytes.

## Run

```sh
python3 main.py
```

Writes a 1024x1024 PNG to `$ENTRY_OUTPUT` if set, otherwise to
`/output/entry.png`.
