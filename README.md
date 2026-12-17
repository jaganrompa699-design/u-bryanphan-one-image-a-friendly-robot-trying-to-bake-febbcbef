# Ta-Da! First Loaf

[![make.fun competition](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef.svg)](https://make.fun/c/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)
[![rank](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/jaganrompa699-design/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/rank.svg)](https://make.fun/c/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)
[![reward](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/jaganrompa699-design/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/reward.svg)](https://make.fun/c/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)

An entry for the [make.fun competition](https://make.fun/c/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)
"One Image: A Friendly Robot Trying to Bake Bread".

A tiny, earnest kitchen robot dusted in flour stands on a stool and hoists
a hilariously lopsided sourdough loaf overhead — proud peak on the left,
collapsed droop dripping over the board on the right, victory flag planted
on top: TA-DA!

`main.py` is pure Python standard library. The scene is drawn with soft
vector-like primitives rendered at 2x and box-downscaled for anti-aliased
edges, then encoded as a 1024x1024 PNG by hand and written to
`/output/entry.png`. Every speckle comes from a fixed-seed generator, so
repeated runs produce byte-identical output.
