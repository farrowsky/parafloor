# ParaFloor tutorial: narration script and shot list (draft for approval)

Voice: Kokoro `am_michael`, about 150 words per minute. Target length: about 4 minutes (~560 words of narration).
Recording: Playwright drives the live app at 1920 × 1080. Every click shows a cursor and a ripple; typing is shown key by key.
Numbers are spelled out in the narration where the voice would misread a symbol ("percent g", "W twenty-one by forty-four").

Each scene: **what's on screen** (the actions, in order), then the narration the voice reads over it.

---

## 1. What this is (≈ 20 s)

**Screen:** Bay Designer opens with the Start here panel, the whole app in view (no zoom). The cursor points at the three example bays; no clicks.

> ParaFloor is the interactive companion to our paper on carbon-efficient strategies for mitigating footfall vibration in steel-framed floor systems. It runs the paper's own solver right in your browser, so every number you see comes from the same code that produced the published results.

## 2. Run a bay (≈ 25 s)

**Screen:** click **30 × 30 ft composite** in Start here. The status shows "Run the paper's solver", then "Done". The Best design card and the 3D bay fill in.

> Start by picking a bay. This is a thirty by thirty foot composite bay. The solver sizes the infill beams and girders for strength and deflection, then checks walking vibration against Design Guide 11's limit of zero point five percent g. As built, this floor is too lively, so the solver tries each mitigation strategy and keeps the one with the least embodied carbon.

## 3. Read the result (≈ 20 s)

**Screen:** the cursor moves across the Best design card: peak acceleration, frequency, carbon, then the member line.

> The best design meets the limit at zero point four five percent g, with a floor frequency of about five point seven hertz. It uses heavier infills and girders: a W twenty-one by forty-four infill and a W twenty-four by fifty-five girder. Its carbon per square foot is shown right next to it.

## 4. See the floor move (≈ 30 s)

**Screen:** Overlay → **Mode shape**, then **Peak accel.**; Motion → **Vibrate**; then **Walk test**. Click the floor once to stomp. Show → **Neighbours** on, then off.

> The 3D view is the actual bay. The mode-shape overlay shows how the floor bends. The peak-acceleration overlay spreads the solver's result across it, turning red at the limit. Vibrate animates it, exaggerated so you can see it. Walk test sends a walker across the floor. The response builds as they near the middle and peaks just after they pass it, at the design value the solver reports. You can also click anywhere to stomp. Turn on Neighbours to see the surrounding bays: this is an interior bay, and its girders carry half of the next bay as well.

## 5. Step through the mitigation strategies (≈ 30 s)

**Screen:** in the design-state strip under the 3D view, click **Initial**, then **Upsize infills** and drag its step slider from the initial design to the last step; then **Upsize girders**, **Add topping**, **Infills + girders**, and back to **Best**. The 3D members change size each time.

> Under the 3D view is every design the solver considered. Initial is the lightest design that passes strength. From there it tries heavier infills, heavier girders, extra concrete topping, or both kinds of steel. Drag the slider to scrub through any of them, one step at a time. Here, upsizing girders alone runs out of shapes before it passes, and topping works but costs more carbon. Upsizing both wins.

## 6. The trade-off (≈ 20 s)

**Screen:** open the **Trade-off** tab (zoomed in). Hover two or three points, then click the **Add topping** point; zoom out to show the 3D view switched to it, then click **Best ★** again.

> The trade-off chart puts all of those on one plot: peak acceleration across, embodied carbon up. The dashed line is the limit. Click any point to load that design into the 3D view.

## 7. Check the calculations (≈ 35 s)

**Screen:** open the **Calcs** tab. Expand **Floor vibration: AISC Design Guide 11**. Open the peak-acceleration line. Scroll to the Validation box.

> Nothing here is a black box. The Calcs tab shows every line the solver ran, written out like a hand calculation: the symbols, the numbers that went in, and the result. A check mark means the tool re-ran that exact line and got the same value. The validation box confirms that the outputs match the published dataset.

## 8. The calculation report (≈ 25 s)

**Screen:** click **Calc report**. Scroll slowly through the framing plan, the beam diagrams, the composite section, the Design Guide 11 curve and the utilisation chart. Then point at **Print / save as PDF** and **Open in new tab** at the top.

> Calc report puts it all in one printable document: the framing plan, shear and moment diagrams, the composite sections, the utilisation of every check, and the vibration check on its Design Guide 11 curve, with every calculation behind them. It's stamped not for design on every page. To keep a copy, click Print, then choose Save as PDF as the printer, or open it in its own tab.

## 9. Try your own design (≈ 30 s)

**Screen:** close the report. Click **Custom design**. Choose infill **W18X35**; it re-runs on its own. Zoom on the verdict: "✗ exceeds limit · Strength and deflection: all pass".

> Switch to Custom design to choose the members yourself: the spans, the slab, the camber and the studs. Here a W eighteen by thirty-five infill passes every strength and deflection check, but the floor is too lively for the vibration limit.

## 10. What-if (≈ 20 s)

**Screen:** open **What-if**, set damping to 3 %, run. Point at the "changes the paper's results" label.

> What-if lets you change assumptions the paper held fixed, like damping or the carbon factors. Those results are labelled, because they're no longer the paper's.

## 11. The whole study (≈ 15 s)

**Screen:** click the **Design Space** tab; zoom on the heatmap; switch the system from Composite to Non-composite.

> The Design Space tab maps every published design, over forty thousand bays across both systems, so you can see how span, slab and system choices play out across the whole study.

## 12. Close (≈ 10 s)

**Screen:** back to the Bay Designer; reset What-if and show the best design. End card (5 s): the site address, paper title, authors and journal.

> ParaFloor is a research showcase, not a design tool. Explore the study, check the calculations, and read the paper for the full method.

---

### Open questions for you

1. **Length:** about 4 minutes. Cut scenes 10 and 11 for a ~3½ minute version?
2. **Units:** record in ft·in (as above) or SI?
3. **Captions:** burn in subtitles generated from this script? They help when it plays on mute (LinkedIn autoplays muted).
4. **Intro card:** paper title, authors and journal for the first 3 seconds?
