# iOS re-draws an identical border bitmap for every view

React Native 0.89.1, New Architecture (Fabric), iOS.

`RCTViewComponentView` only uses Core Animation (`layer.borderWidth`) for a
border when widths, colors and styles are uniform, radii are circular, and the
border is 0, the view clips, or the color is transparent. Every other border
goes through `RCTGetBorderImage` → `RCTGetSolidBorderImage`
(`React/Views/RCTBorderDrawing.m`), which renders a new bitmap with
`UIGraphicsImageRenderer` on the main thread for each view, with no cache.

In the common case the image is "stretchable": a few points wide, independent of
the view's size, and identical for every view with the same border style. Two
very ordinary styles hit this path:

- a row separator, `borderTopWidth: StyleSheet.hairlineWidth` (non-uniform widths)
- a card, `borderWidth: 1, borderRadius: 12, borderColor` without
  `overflow: 'hidden'`

This app mounts a `ScrollView` of 300 rows (each with a hairline separator), and
every 5th row has a card. That's 360 views with 2 distinct border styles, so 2
images are enough, but every mount draws 360 of them (720 on the first mount:
newly created views go through `invalidateLayer` twice).

## Run it

```sh
cd ReproducerApp
yarn install
cd ios && bundle install && bundle exec pod install && cd ..
```

The `Podfile` sets `RCT_USE_PREBUILT_RNCORE=0`, so React Native is built from
source and the optional patch below is compiled in.

Tap **Mount list** to see it. For measurement, use a Release build on a
simulator, launched with `-autoMount N`: the app waits 5s, then mounts and
unmounts the list N times on its own, so no interaction is needed.

```sh
UDID=<booted iPhone simulator udid>   # xcrun simctl list devices booted
cd ReproducerApp/ios
xcodebuild -workspace ReproducerApp.xcworkspace -scheme ReproducerApp \
  -configuration Release -sdk iphonesimulator \
  -destination "id=$UDID" -derivedDataPath build
cd ../..
scripts/profile.sh $UDID traces/stock-1.trace 5
```

`scripts/profile.sh` installs the build, records it with Time Profiler via
`xcrun xctrace record --launch`, and runs `scripts/measure.py`, which exports
the `time-profile` table and sums 1ms main-thread samples per mount burst: all
samples under `RCTMountingManager`, those under `RCTGetSolidBorderImage`, and
those under `UIGraphicsImageRenderer` inside it (the bitmap drawing itself).

## With the fix

`ReproducerApp/patches-optional/react-native+0.89.1.patch` adds a cache of
stretchable border images to `RCTBorderDrawing.m`, keyed on the insets, corner
radii, resolved colors, background color, `drawToEdge` and screen scale. It isn't
applied on install. To toggle it, then rebuild with the `xcodebuild` command
above (no `pod install` needed):

```sh
cd ReproducerApp
npx patch-package --patch-dir patches-optional            # apply
npx patch-package --patch-dir patches-optional --reverse  # remove
```

## Results

iPhone 17 simulator (iOS 27.3, Xcode 27.3) on an Apple Silicon Mac, Release, 3
runs of 5 mounts each. Main-thread ms per mount, from 1ms samples:

|                                 | stock   | patched    |
| ------------------------------- | ------- | ---------- |
| mount, average                  | 31.9 ms | **15.0 ms** |
| in `RCTGetSolidBorderImage`     | 17.3 ms | **0.8 ms** |
| first mount                     | 49.3 ms | **20.0 ms** |
| first mount, in border drawing  | 27.3 ms | **2.0 ms** |
| bitmaps drawn per mount         | 360 (720 first) | **2, once** |

Borders are pixel-identical with and without the patch (`screenshots/stock.png`,
`screenshots/patched.png`; the only differing pixels are the status bar clock).
A simulator runs on the Mac's CPU, so expect several times these numbers on a
phone.

## New views run `invalidateLayer` twice (iOS 26+)

The doubled draw count on first mount is the whole of `invalidateLayer`
running twice for every newly created view. Fabric's `Insert` mutation runs
`finalizeUpdates:` (→ `invalidateLayer`) before the view is added to its
parent. When the view first joins the window, its private `UITraitVibrancy`
trait goes from `0` to `-1`, with every public trait unchanged. That trait is in
`UITraitCollection.systemTraitsAffectingColorAppearance`, so
`hasDifferentColorAppearanceComparedToTraitCollection:` returns `YES` and
`traitCollectionDidChange:` runs `invalidateLayer` again. Recycled views were
attached before, so they only run it once. On iOS 18.5, new views get no trait
callback at all.

`ReproducerApp/patches-logging/react-native+0.89.1.patch` adds a log of
`invalidateLayer` calls by caller, and the traits that changed:

```sh
cd ReproducerApp
npx patch-package --patch-dir patches-logging            # apply
# Release build as above, then:
xcrun simctl launch --console $UDID <bundle id> -autoMount 3 | grep '\[repro\]'
npx patch-package --patch-dir patches-logging --reverse  # remove
```

iPhone 17 Pro simulator, iOS 27.3:

```
[repro] invalidateLayer: 722 from finalizeUpdates, 722 from traitCollectionDidChange; changed traits: (UITraitVibrancy [722])
[repro] invalidateLayer: 722 from finalizeUpdates, 0 from traitCollectionDidChange; changed traits: ()
[repro] invalidateLayer: 722 from finalizeUpdates, 0 from traitCollectionDidChange; changed traits: ()
```
