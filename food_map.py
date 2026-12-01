"""
Rhaetian Alps — protected and endangered food products: PDO/PGI designations and the
Slow Food Ark of Taste.

Companion to Figure 1 (rhaetian_map.py) and the hut map (huts_map.py), on the same base.
Adds one marker per product from data/food_products.csv:

  * shape/colour = recognition: PDO (circle), PGI (square), Ark of Taste (triangle),
    Slow Food Presidium (diamond);
  * filled = product tied to a valley or locality, placed there;
  * hollow = designation covering a whole province, canton or Land, grouped in its territory;
  * green ring = product also carrying the Qualità Parco label (Adamello Brenta Nature Park);
  * a label (D.. designations, A.. Ark, P.. Presidium) keyed to the annex list.

Foods only: wines, grape varieties and spirits are left out. Wide-area designations whose
area merely includes a province of the study area (e.g. Taleggio, Gorgonzola) are listed in
the annex, not mapped.

Usage
-----
    python food_map.py <natural-earth-geojson-dir> [--data data/food_products.csv] [--out Rhaetian_alps_food_map]
"""

import argparse
import csv
import os

from matplotlib.backends.backend_pdf import PdfPages
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Patch
import matplotlib.patheffects as pe

import rhaetian_map as rm
from rhaetian_map import C, proj
from huts_map import FRAME, COUNTRY_LABELS, LI_LABEL, place_numbers

# ════════════════════════════════════════════════════════════════════════════
# CONFIG
# ════════════════════════════════════════════════════════════════════════════

TINT = 0.12
TYPES = {   # marker, colour, legend label
    "PDO":       dict(m="o", col="#B3262E", label="PDO / DOP / g.U. / AOP"),
    "PGI":       dict(m="s", col="#1F4E9C", label="PGI / IGP / g.g.A."),
    "ARK":       dict(m="^", col="#7A4B12", label="Slow Food Ark of Taste"),
    "PRESIDIUM": dict(m="D", col="#D07A16", label="Slow Food Presidium"),
}
MS = 8.0
QP_GREEN = "#4E7D3A"

# Where territory-wide products are grouped (lon, lat), inside the study-area part of each territory
GROUP_AT = {"LI": (9.60, 47.115), "VBG": (9.80, 47.165), "TIR": (10.80, 47.06), "GR": (9.62, 46.62),
            "SO": (9.70, 46.235), "BZ": (11.24, 46.82), "TN": (10.94, 46.285), "BS": (10.40, 46.02)}
# Territory names drawn by this map (lon, lat), clear of the product groups
TERR_LABEL_AT = {"VBG": (9.70, 47.33), "TIR": (11.15, 47.22), "GR": (9.98, 46.90), "SO": (9.45, 46.11),
                 "BS": (10.18, 45.93), "BZ": (11.55, 46.98), "TN": (11.22, 46.02)}
GROUP_COLS, GROUP_STEP_KM = 3, 4.2

TERR_NAMES = {"LI": "Liechtenstein", "VBG": "Vorarlberg", "TIR": "Tyrol", "GR": "Graubünden", "SO": "Sondrio",
              "BS": "Brescia", "BZ": "South Tyrol", "TN": "Trentino"}
TERR_ORDER = ["LI", "VBG", "TIR", "GR", "SO", "BS", "BZ", "TN"]

# Designations whose area includes a study-area province but which are not specific to it (annex only)
WIDE_AREA = [
    ("Asiago", "PDO", "PDO-IT-0001", "Whole province of Trento (and Vicenza; parts of Padova, Treviso)"),
    ("Provolone Valpadana", "PDO", "PDO-IT-0021", "Provinces incl. Trento and Brescia"),
    ("Taleggio", "PDO", "PDO-IT-0025", "Lombard provinces incl. Brescia"),
    ("Gorgonzola", "PDO", "PDO-IT-0010", "Lombard and Piedmont provinces incl. Brescia"),
    ("Quartirolo Lombardo", "PDO", "PDO-IT-0022", "Lombard provinces incl. Brescia"),
    ("Salva Cremasco", "PDO", "PDO-IT-0639", "Lombard provinces incl. Brescia"),
    ("Grana Padano (outside Trentino)", "PDO", "PDO-IT-0011", "Po valley provinces incl. Sondrio and Brescia"),
    ("Mortadella Bologna", "PGI", "PGI-IT-0325", "Several regions incl. Lombardy and Trento"),
    ("Salame Cremona", "PGI", "PGI-IT-0265", "Lombardy, Emilia-Romagna, Piedmont, Veneto (to verify)"),
    ("Salamini italiani alla cacciatora", "PDO", "PDO-IT-1301", "Central-northern regions incl. Lombardy (to verify)"),
]
WIDE_GROUP = {"Mortadella Bologna": "Cured meat", "Salame Cremona": "Cured meat",
              "Salamini italiani alla cacciatora": "Cured meat"}   # the others are cheeses
NEARBY_EXCLUDED = ("Considered and left out (production area outside the study area): Puzzone di Moena PDO, Susina di "
                   "Dro PDO, Garda PDO (olive oil), Laghi Lombardi PDO, Formai de Mut PDO, Strachitunt PDO, Nostrano "
                   "Valtrompia PDO;\nArk of Taste products east of the Adige/Isarco (e.g. Lagorai, Valsugana, Val "
                   "Pusteria), in the Orobie and Valchiavenna, on Lake Garda, and in the Bregenzerwald and Rhine valley.")

SOURCE = ("PDO/PGI: eAmbrosia, EU register of geographical indications (export of 30 Nov 2026; Italy, Austria); Swiss "
          "register of AOP/IGP (aop-igp.ch; Switzerland, Liechtenstein). Ark of Taste and Presidia: Slow Food Foundation for "
          "Biodiversity catalogue,\nSlow Food Austria, Slow Food Alto Adige. "
          "Products placed at their valley or locality as named in the source; markers are indicative, not production "
          "boundaries. Foods only (no wines, grape varieties or spirits).\nStudy area: SOIUSA (Marazzi 2005). "
          "Base map: Natural Earth (public domain). Projection: ETRS89-LAEA Europe. Map: author's elaboration.")


def read_products(path):
    return list(csv.DictReader(open(path, encoding="utf-8")))


def write_annex(rows, csv_path, pdf_path):
    cols = ["id", "name", "type", "product_group", "category", "territory", "scope", "place", "lon", "lat", "register_no", "locality_source",
            "presidium", "qualita_parco", "note"]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
        for n, t, reg, area in WIDE_AREA:
            w.writerow(dict(id="", name=n, type=t, product_group="Meat and cured meat" if n in WIDE_GROUP else "Dairy",
                            category=WIDE_GROUP.get(n, "Cheese"), territory="", scope="wide (not mapped)", place=area,
                            register_no=reg, locality_source="register", qualita_parco="", note=""))
    tl = {"PDO": "PDO", "PGI": "PGI", "ARK": "Ark", "PRESIDIUM": "Presidium"}
    def type_label(r):
        lab = tl[r["type"]]
        return lab + " + Presidium" if r.get("presidium") == "yes" and r["type"] != "PRESIDIUM" else lab
    body = [[r["id"], r["name"][:42], type_label(r), r["product_group"], TERR_NAMES[r["territory"]],
             (r["place"] + (" · Qualità Parco" if r.get("qualita_parco") == "yes" else ""))[:44],
             r["register_no"] or "–"] for r in rows]
    body += [["–", n[:44], t, ("Meat and cured meat" if n in WIDE_GROUP else "Dairy"), "wide area", a[:46], reg] for n, t, reg, a in WIDE_AREA]
    head = ["Id", "Product", "Type", "Product type", "Territory", "Area / locality", "Register no."]
    per = 46
    with PdfPages(pdf_path) as pdf:
        for i in range(0, len(body), per):
            fig = plt.figure(figsize=(8.27, 11.69))
            fig.text(0.05, 0.955, "Protected and endangered food products in the Rhaetian Alps: key to the food map",
                     size=11, weight="bold", va="top")
            fig.text(0.05, 0.93, "D = PDO/PGI designation · A = Slow Food Ark of Taste ('Ark + Presidium' = also a Presidium) · P = Slow Food Presidium only. "
                     "\nRows marked 'wide area' are designations covering a study-area province but not mapped.",
                     size=8, va="top", color=C["muted"])
            ax = fig.add_axes([0.05, 0.04, 0.90, 0.87]); ax.axis("off")
            t = ax.table(cellText=body[i:i + per], colLabels=head, loc="upper center", cellLoc="left",
                         colWidths=[0.04, 0.28, 0.105, 0.145, 0.085, 0.255, 0.09])
            t.auto_set_font_size(False); t.set_fontsize(6.5); t.scale(1, 1.17)
            for (r, c), cl in t.get_celld().items():
                cl.set_edgecolor("#D9D4CA"); cl.set_linewidth(0.4)
                if r == 0:
                    cl.get_text().set_weight("bold"); cl.set_facecolor("#F1EEE8")
            fig.text(0.95, 0.02, f"{i // per + 1}", size=8, ha="right")
            pdf.savefig(fig); plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ne_dir")
    here = os.path.dirname(os.path.abspath(__file__))
    ap.add_argument("--data", default=os.path.join(here, "data", "food_products.csv"))
    ap.add_argument("--out", default="Rhaetian_alps_food_map")
    args = ap.parse_args()

    rm.use_laea()
    rm.set_fonts()
    rm.TINT = TINT
    rows = read_products(args.data)

    fig = plt.figure(figsize=(11.5, 11.75), facecolor=C["paper"])
    ax = fig.add_axes([0.025, 0.2263, 0.95, 0.7477])
    soiusa = rm.load_soiusa()
    rm.draw_base(ax, args.ne_dir, FRAME, territory_labels=False, section_labels=None, soiusa_groups=soiusa,
                 country_labels=COUNTRY_LABELS, li_label=LI_LABEL, relief=False)
    for k, (lon, lat) in TERR_LABEL_AT.items():
        ax.text(*proj(lon, lat), TERR_NAMES[k], ha="center", va="center", size=9.5, style="italic",
                color=C["muted"], zorder=6, path_effects=[pe.withStroke(linewidth=2.4, foreground="white")])

    # positions: local products at their locality, territory-wide ones in a grid per territory
    groups = {}
    for r in rows:
        if r["scope"] == "territory":
            groups.setdefault(r["territory"], []).append(r)
    for terr, items in groups.items():
        gx, gy = proj(*GROUP_AT[terr])
        step = GROUP_STEP_KM * rm.KM
        ncol = min(GROUP_COLS, len(items))
        for i, r in enumerate(items):
            row, col = divmod(i, GROUP_COLS)
            r["_x"] = gx + (col - (ncol - 1) / 2) * step
            r["_y"] = gy - row * step
        nrow = (len(items) - 1) // GROUP_COLS + 1
        pad = step * 0.62
        x0, x1 = gx - (ncol - 1) / 2 * step - pad, gx + (ncol - 1) / 2 * step + pad
        y0, y1 = gy - (nrow - 1) * step - pad, gy + pad
        ax.add_patch(FancyBboxPatch((x0, y0), x1 - x0, y1 - y0, boxstyle=f"round,pad=0,rounding_size={step * 0.3}",
                                    fc="white", ec="#8C8577", lw=0.7, alpha=0.85, zorder=8.5))
        ax.text((x0 + x1) / 2, y1 + step * 0.12, f"all {TERR_NAMES[terr]}", ha="center", va="bottom", size=6.4,
                color=C["muted"], zorder=8.6, path_effects=[pe.withStroke(linewidth=2, foreground="white")])
    for r in rows:
        if r["scope"] == "local":
            r["_x"], r["_y"] = proj(float(r["lon"]), float(r["lat"]))

    num_items = []
    for r in rows:
        t = TYPES[r["type"]]
        local = r["scope"] == "local"
        if r.get("qualita_parco") == "yes":
            ax.plot(r["_x"], r["_y"], "o", ms=MS + 9.5, mfc="none", mec=QP_GREEN, mew=1.8, zorder=9)
        if r.get("presidium") == "yes" and r["type"] != "PRESIDIUM":
            ax.plot(r["_x"], r["_y"], "o", ms=MS + 5, mfc="none", mec=TYPES["PRESIDIUM"]["col"], mew=1.8, zorder=9.2)
        ax.plot(r["_x"], r["_y"], t["m"], ms=MS if t["m"] != "D" else MS - 1, mfc=t["col"] if local else "white",
                mec=C["text"] if local else t["col"], mew=0.7 if local else 1.8, zorder=10 + int(local))
        num_items.append((r["_x"], r["_y"], r["id"], t["col"], MS))

    rm.draw_scale_north(ax, FRAME, km=25)
    rm.draw_locator(fig, ax, args.ne_dir, FRAME, width=0.17)
    place_numbers(ax, num_items, fs=6.6)

    # legend
    hs, ls = [], []
    for k, t in TYPES.items():
        n = sum(r["type"] == k for r in rows)
        hs.append(Line2D([], [], ls="none", marker=t["m"], ms=8, mfc=t["col"], mec=C["text"], mew=0.7))
        if k == "PRESIDIUM":
            n_all = sum(r.get("presidium") == "yes" for r in rows)
            ls.append(f"{t['label']} only  ({n}; {n_all} Presidia in all)")
        else:
            ls.append(f"{t['label']}  ({n})")
    fig.legend(hs, ls, loc="lower left", bbox_to_anchor=(0.03, 0.0167), frameon=False, fontsize=9,
               labelcolor=C["text"], title="Recognition (number of products)", title_fontsize=9.5, alignment="left")
    sym_h = [Line2D([], [], ls="none", marker="o", ms=8, mfc="#9A9A9A", mec=C["text"], mew=0.7),
             Line2D([], [], ls="none", marker="o", ms=8, mfc="white", mec="#555555", mew=1.8),
             Line2D([], [], ls="none", marker="o", ms=13, mfc="none", mec=TYPES["PRESIDIUM"]["col"], mew=1.8),
             Line2D([], [], ls="none", marker="o", ms=13, mfc="none", mec=QP_GREEN, mew=1.8),
             Line2D([], [], color=C["study"], lw=1.6),
             Line2D([], [], color=C["section"], lw=0.9, ls=(0, (6, 2, 1.2, 2)))]
    sym_l = ["Tied to a valley or locality (placed there)",
             "Covers a whole province, canton or Land (grouped in it)",
             "Ark of Taste product that is also a Slow Food Presidium",
             "Also Qualità Parco (Adamello Brenta Nature Park)",
             "Rhaetian Alps (study area)",
             "Limit between SOIUSA sections"]
    fig.legend(sym_h, sym_l, loc="lower left", bbox_to_anchor=(0.36, 0.0167), frameon=False, fontsize=9,
               labelcolor=C["text"], title="Symbols", title_fontsize=9.5, alignment="left")

    # territory colours: hut-governing entities, as on Figure 1 and the hut map
    ter_h, ter_l, hmap = [], [], {}
    for lvl, ctry, name, ents in rm.F1_TERRITORIES:
        if name in ("Germany",):
            continue
        lab = {"Italy": "Lombardy (Sondrio, Brescia)", "Bozen": "South Tyrol", "Trento": "Trentino",
               "Tirol": "Tyrol", "Switzerland": "Graubünden"}.get(name, name)
        lab = f"{lab}: " + " + ".join(rm.ENTITIES[e]["label"] for e in ents)
        h = Patch(fc=rm.tint(rm.ENTITIES[ents[0]]["colour"]), ec="#BBBBBB", lw=0.5)
        if len(ents) > 1:
            hmap[h] = rm.HandlerStripes([rm.tint(rm.ENTITIES[e]["colour"]) for e in ents])
        ter_h.append(h); ter_l.append(lab)
    fig.legend(ter_h, ter_l, handler_map=hmap, loc="lower left", bbox_to_anchor=(0.03, 0.1464),
               ncol=4, frameon=False, fontsize=8.6, handlelength=2.2, handleheight=1.1, columnspacing=1.4,
               labelcolor=C["text"], alignment="left",
               title="Background colour: territory and the hut-governing entities operating huts there (as on Figure 1)",
               title_fontsize=9.5)

    # count table: products per territory and type
    tax = fig.add_axes([0.73, 0.0278, 0.25, 0.1095]); tax.axis("off")
    cols = list(TYPES)
    def hit(r, k):   # the Presidia column counts every Presidium, also those that are Ark products
        return r.get("presidium") == "yes" if k == "PRESIDIUM" else r["type"] == k
    cell = [[str(sum(r["territory"] == t and hit(r, k) for r in rows)) for k in cols] for t in TERR_ORDER]
    cell = [[c if c != "0" else "–" for c in row] for row in cell]
    cell.append([str(sum(hit(r, k) for r in rows)) for k in cols])
    tab = tax.table(cellText=cell, rowLabels=[TERR_NAMES[t] for t in TERR_ORDER] + ["Total"],
                    colLabels=["PDO", "PGI", "Ark", "Presidia"], loc="upper right", cellLoc="center")
    tab.auto_set_font_size(False); tab.set_fontsize(7.6); tab.scale(1, 0.86)
    for (rr, cc), cl in tab.get_celld().items():
        cl.set_edgecolor("#D9D4CA"); cl.set_linewidth(0.5)
        if rr == 0 and cc >= 0:
            cl.set_facecolor(rm.tint(TYPES[cols[cc]]["col"], 0.35)); cl.get_text().set_weight("bold")
        if rr == len(TERR_ORDER) + 1 or cc == -1:
            cl.get_text().set_weight("bold")

    wide = "; ".join(n for n, *_ in WIDE_AREA)
    note = (f"Not mapped (area covers a study-area province but is not specific to it): {wide}.\n"
            + NEARBY_EXCLUDED + "\n")
    # sources and notes go in the thesis text (see SOURCE, WIDE_AREA, NEARBY_EXCLUDED), not on the figure

    for ext in ("png", "pdf", "svg"):
        fig.savefig(f"{args.out}.{ext}", dpi=300, facecolor=fig.get_facecolor())
    write_annex(rows, f"{args.out}_list.csv", f"{args.out}_list.pdf")
    print("saved", args.out, "| products:", len(rows),
          {k: sum(r["type"] == k for r in rows) for k in TYPES})


if __name__ == "__main__":
    main()
