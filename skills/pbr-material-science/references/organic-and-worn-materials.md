# Organic and worn materials

Principle: natural and aged materials are defined by variation across scales, not by a base colour. Look for structure, direction and history.

## 1. Variation hierarchy

| Scale | Example | Effect on look |
| --- | --- | --- |
| Large (object) | colour zoning, large stains, sun-bleaching | breaks uniformity from afar |
| Medium (centimetres) | planks, grain bands, stone veins, fabric panels | gives character |
| Fine (millimetres) | pores, fibres, grain, micro scratches | visible up close, drives roughness |
[emp] Build in this order. A material with only fine detail looks like sandpaper; with only large variation it looks like a smooth gradient.

## 2. Wood, stone, leather, cloth: what to vary

| Material | Colour | Roughness | Normal or bump | Layers |
| --- | --- | --- | --- | --- |
| Raw wood | rings and plank variation | high, slight variation along grain | pores and fibre direction | none |
| Varnished wood | same colour, deeper | base moderate, coat low | pores faint under the coat | coat |
| Polished stone | veins, specks | low, varies by mineral | none to faint | optional coat; subsurface for translucent stone |
| Rough stone, concrete | patches, pits | high | grain, pits, cracks | none |
| Leather | slight mottling | mid | pores and creases | faint sheen, optional coat |
| Cloth | thread colour, dye variation | high | weave | sheen |
These are design heuristics [heur]; use your own judgement and verify in previews.

## 3. Wear and dirt

[emp] Wear and dirt follow history:
- Edge wear: where parts rub and paint is thin; edges and corners of convex shapes.
- Handling wear: near handles, buttons, grips.
- Crevice dirt: where cleaning does not reach; concave areas, gaps, seams.
- Weathering: top faces, rain streaks, sun-bleached colour on exposed sides.
[heur] Make wear a mask from geometry plus noise, change several channels together (colour, roughness, metallic or coat), and keep the amount small and varied. A single multiply with a dirt colour reads as a filter.

## 4. Metal ageing

Rust, oxide and verdigris are dielectric layers over metal. [phys] Rust is not a conductor. [heur] In masked areas set metallic to 0, shift colour toward the oxide, raise roughness, add fine bump. Clean metal under dirt has lower roughness where it is rubbed.

## 5. Moisture

[heur] Wet surfaces become darker (the base colour appears deeper because light is trapped), smoother (roughness drops) and glossier (a thin coat). Use a mask, drops or puddles as separate shapes, not a uniform change.

## 6. Scale discipline

Tie noise scales to real sizes (see mapping and scale in the textures skill). Compare to a size reference. A believable material at the wrong scale is a wrong material.

## 7. Positive and negative

- Positive: varnished plank floor: per-plank ring offset, coat with faint orange-peel, dust in the gaps as a mask, light edge wear at plank ends.
- Negative: one colour-mapped noise for all of the above.
- Negative: scratches evenly distributed across a polished face, including areas nobody touches.
- Negative: rust that still has a metallic reflection.

## 8. Subtle surface imperfections (cared-for, not flawless)

Principle: a high-quality, well-kept object is not perfect. It carries a few small, plausible marks that tell the viewer it is real. The base material stays correct; the imperfections are a thin, optional layer on top. Too little reads as CG, too much reads as neglected.

### 8.1 Decide the care level first [heur]

| Care level | Meaning | Imperfection budget |
| --- | --- | --- |
| Pristine | new, in a showroom | almost none: faint roughness breakup, a few micro-scratches seen only in raking light |
| Cared for | owned, used gently | micro-scratches, faint fingerprints, tiny edge nicks, slight roughness variation |
| Used | daily use | visible wear paths, small chips, dull areas, light oxidation where the substance allows |
| Worn | long use | clear wear, chips, oxidation, dirt in crevices |
Write the level in the brief. Imperfection amount follows it. A test: toggling the imperfection layer from zero to full should be noticeable in a side-by-side, but not shout at first glance on a cared-for object. [heur]

### 8.2 The effects, what they are and where they belong

| Effect | What it does optically | Where it belongs | Typical handling [heur] |
| --- | --- | --- | --- |
| Micro-scratches and fine abrasion | [phys] scatter light along thin lines; visible mainly in specular highlights and raking light; they change glossiness locally, not body colour | areas that are wiped, touched or slid on: top faces, near handles, around openings; direction follows use (wiping strokes, linear slides, circular swirls on polished flats) | oriented, thin, low-contrast variation in roughness; faint anisotropy on a brushed or polished finish; amplitude small |
| Local roughness variation | [phys] uneven polishing, wear or residue changes micro-roughness patch by patch | everywhere, but unevenly: more on high-contact areas | low-frequency noise at the scale of centimetres to a few decimetres, small amplitude around the base roughness; never uniform |
| Fingerprints and smudges | [emp] a thin oil film left by skin; on glossy surfaces it shows as faint, slightly hazy smears visible in reflections and backlight; on matte surfaces as slightly darker or glossier patches | touch points: glass, buttons, edges and corners of grips, glossy flats at hand height | soft smudge shapes, optional faint ridge pattern at finger scale only if a close-up shows it; very low strength; vary placement and orientation |
| Minimal paint damage | [phys] chips expose the layer below (primer, bare metal, base coat); the coat is gone there | convex edges and corners, near fasteners and seams, where parts knock; clustered, not evenly spread | tiny, irregular shapes; in the mask, coat weight falls to 0, base colour moves to the substrate, metallic to 1 for bare metal |
| Spot oxidation | [phys] metals that oxidise form dielectric films (iron rust, copper patina, aluminium dull oxide); a film is not metallic | only for substances that oxidise; at coating breaks, crevices, fasteners, moisture traps; absent on gold, noble metal and stainless steel in normal use | small points or edge creep; in the mask metallic falls to 0, colour moves to oxide, roughness rises |
| Dust and light dirt | [emp] settles on horizontal faces and collects in crevices | top faces, gaps, recesses | very faint; raises roughness slightly |

### 8.3 Plausible placement [heur]

Ask for each mark: what happened here? A scratch needs a reason (slid object, wiping); a chip needs an edge that gets knocked; a fingerprint needs a place where hands go; oxidation needs a coating break and moisture. If you cannot name the event, remove the mark. Marks must also fit the function: a hinge wears at the pivot, a grip at the fingers' contact, a panel at its edges.

### 8.4 Scale and visibility

[phys] A scratch is far thinner than a pixel at normal viewing distance. It is therefore represented as a statistical change in roughness or as a faint line of highlight variation, not as modelled relief. [emp] Marks become visible only when the lighting gives them contrast: hard key and raking light show scratches and smudges; flat, diffuse light hides them. Judge in three ways: a close view with a hard light, a medium view, and the normal distance with the studio light. At the normal distance, effects must not read as a repeated pattern or a dirty filter.

### 8.5 Layer, not rewrite

The imperfection layer is applied through masks over the existing base material. Base colour, base roughness and the coat stay as designed; the layer adds small, bounded deltas. A single intensity control scales the whole layer, and individual effects have their own weights. Intensity zero must reproduce the base material exactly. See the shader graph skill for the construction.

### 8.6 What to avoid

- One noise texture multiplied over everything.
- The same marks everywhere, equal strength on all faces and edges.
- Marks that ignore function and geometry (scratches on a protected inner face; wear on a hidden underside; chips on concave regions).
- High contrast and saturated colours in dirt on a cared-for object.
- Straight, parallel, perfectly repeating scratch patterns.
- Fingerprints with regular, photographic ridge patterns at low resolution.
- Rust on a substance that cannot rust, or rust that still reflects like metal.

### 8.7 Positive and negative

- Positive: a lacquered housing with a barely noticeable roughness breakup, a pair of faint smudges on the glossy front near the grip, tiny edge nicks on one corner where it was set down, all gone when the layer amount is zero.
- Negative: a "grunge" texture over the whole object so the bright lacquer looks dirty.
