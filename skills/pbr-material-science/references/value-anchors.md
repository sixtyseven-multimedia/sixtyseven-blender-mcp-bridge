# Value anchors

Principle: numbers are orientation, not law. Each row has a label and a confidence note. Sources are kept in the evidence dossier, not in this text. A value outside a range is a reason to look at the image, not a defect.

## 1. Dielectric reflection and IOR

| Substance | IOR | Normal-incidence reflection | Label |
| --- | --- | --- | --- |
| Water | 1.33 | about 2.0 percent | [phys] |
| Ice | 1.31 | about 1.8 percent | [phys] |
| Common plastic or glass default | 1.5 | 4.0 percent | [shader] default, [phys] typical |
| Window glass | 1.52 | about 4.3 percent | [phys] |
| Borosilicate glass | 1.47 to 1.52 | 3.6 to 4.3 percent | [phys], sources differ |
| Acrylic (PMMA) | 1.49 | about 3.9 percent | [phys] |
| Polycarbonate | 1.58 to 1.60 | about 5.1 to 5.3 percent | [phys], sources differ |
| PET | 1.58 | about 5.0 percent | [phys] |
| Diamond | 2.42 | about 17 percent | [phys] |
| Cooking oils | about 1.47 | about 3.6 percent | [phys] |
| Skin | about 1.4 | about 2.8 percent | [emp] |
| Clear lacquer | about 1.5 | about 4 percent | [shader] convention, no measured source |
Guide ranges checked against the original text [shader/emp]: plastics and glass 4 to 5 percent (IOR 1.5 to 1.58), common liquids 2 to 4 percent, water about 2 percent (IOR 1.33), cloth 4 to 5.6 percent, skin 2.8 percent (IOR 1.4), gemstones 5 to 16 percent; real non-metal reflectance below about 2 percent (a reflectance parameter under about 0.35) should be avoided in the Filament convention. A Substance-origin guide gives dielectric F0 0.02 to 0.05 with 0.04 typical.
Formula [phys]: reflection = ((n - 1) / (n + 1)) squared. Specular reflection range in common shader models: 0 to 8 percent, equal to IOR 1.0 to 1.8 [shader].
Plastic and lacquer with unknown index: stay at 1.5 to 1.6. [heur]

## 2. Base colour (diffuse albedo) of non-metals

Values are linear unless marked sRGB. Reference ranges come from compiled reference tables and shading guides.

| Substance | Linear albedo | Label |
| --- | --- | --- |
| Charcoal, coal | about 0.02 to 0.04 | [emp] |
| Fresh asphalt | about 0.04 | [emp] |
| Worn asphalt | about 0.12 | [emp] |
| Bare soil | about 0.17 | [emp] |
| Green grass | about 0.25 | [emp] |
| Sand, desert | about 0.40 | [emp] |
| New concrete | about 0.5 to 0.55 | [emp] |
| Ice | 0.5 to 0.7 | [emp] |
| Fresh snow | 0.8 to 0.9 | [emp] |
| Milk | about 0.8 | [emp] |
| White paint | no solid measurement found; treat as high but below the snow range | [heur] |
| Skin (Fitzpatrick I to VI) | from 0.85 / 0.64 / 0.55 (I) down to 0.09 / 0.05 / 0.02 (VI), red / green / blue | [emp] |

Guide ranges for non-metal base colour (sRGB, 0 to 255): about 50 to 240 (strict) or 30 to 240 (tolerant) in one guide; the Filament material guide states 10 to 240 in one document and 50 or 30 to 240 in another; a Substance-origin guide gives 30 or 50 to 240. These are display-encoded values and cannot be compared with the linear albedo table above without conversion (linear 0.04 is about sRGB 56; linear 0.8 is about 231). [heur] These ranges differ between guides; use them as a warning level only. Pure black and pure white are almost never right. [heur]

## 3. Metal reflectance

See `metals.md`. Guides give metal reflectance as 67 to 100 percent (base colour about sRGB 170 to 255, linear about 0.66 to 1.0) in one convention and 70 to 100 percent (sRGB 180 to 255) in another; bright metals sit there, dark metals (titanium, chromium) and aged metals sit lower. [emp] Iron, platinum and chromium differ most between sources.

## 4. Roughness scale

| Statement | Label |
| --- | --- |
| Disney-style and Filament-style models set microfacet width to roughness squared; Blender's Principled is modelled on this family but the manual does not state it. | [shader], unverified for Blender |
| Roughness 0.5 corresponds to width 0.25; 0.3 to 0.09; 0.1 to 0.01. | [shader] arithmetic |
| Very low roughness under about 0.05 needs a rich surround and more samples to look clean. | [heur] |
| Typical bands for finishes: see metals and dielectrics files. | [heur] |

## 5. Layer weights and special parameters

| Parameter | Typical | Label |
| --- | --- | --- |
| Metallic | 0 or 1 | [shader] |
| Coat weight | 0 or 1 for a real coat | [shader] |
| Coat roughness | 0.0 to 0.1 for lacquer | [heur] |
| Subsurface weight | 0 or 1 | [shader] |
| Transmission weight | 0 or 1 for glass | [shader] |
| Thin film thickness | about 100 to 1000 nanometres for visible effect | [phys]/[shader] |
| Specular IOR level | 0.5 neutral | [shader] |
| Emission strength | about 1 for exact colour; see emission file | [shader]/[heur] |

## 6. Open items

- No measured albedo for white paint.
- IOR tables beyond the listed plastics (polystyrene, polyethylene, PVC, nylon, epoxy, mineral oil) lack a checked source here.
- Sources disagree for iron, platinum and chromium reflectance.
- Roughness bands are heuristics, not measured.
- Everything is stated for the Blender 5.3 manual; verify in your engine version.
