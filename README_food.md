# Mappa Retiche – protected and endangered food products

Source code and data for the map **Protected and endangered food products in the Rhaetian Alps**: PDO/PGI
designations and the Slow Food Ark of Taste (PhD thesis, *Food Heritage: Cultures and Identities*, University of Coimbra).

![Food map](output/Rhaetian_alps_food_map.png)

Same base as Figure 1 and the hut map (`rhaetian_map.py`, `huts_map.py`). One marker per product from
`data/food_products.csv`:

- **shape/colour** = recognition: PDO (circle), PGI (square), Ark of Taste (triangle), Slow Food Presidium (diamond);
- **filled** = tied to a valley or locality and placed there; **hollow** = designation covering a whole province,
  canton or Land, grouped in a box in that territory;
- **green ring** = product also carrying the Qualità Parco label of the Adamello Brenta Nature Park;
- **label** (D = designation, A = Ark, P = Presidium) keyed to `output/Rhaetian_alps_food_map_list.pdf` / `.csv`.

## Scope and method

- **Foods only**: wines, grape varieties and spirits are left out.
- **PDO/PGI**: eAmbrosia export (30 Nov 2026, Italy and Austria) and the Swiss register (aop-igp.ch) for
  Switzerland and Liechtenstein. A designation is mapped when its production area is a study-area valley or a
  whole study-area territory. Designations whose area merely includes a study-area province (Asiago, Taleggio,
  Gorgonzola, Provolone Valpadana, etc.) are listed in the annex, not mapped.
- **Ark of Taste / Presidia**: Slow Food Foundation for Biodiversity catalogue, Slow Food Austria, Slow Food
  Alto Adige. A product is mapped when its locality lies in the study area or within 2 km of its limit (the valley
  floors that bound it). `locality_source` and `note` say where a position comes from; "Locality to verify" or
  "Locality not stated" mark products placed from the name only or grouped by territory.
- Markers are indicative positions, not production boundaries.

## Running it

```bash
cd output
python ../food_map.py ../ne_data
```
